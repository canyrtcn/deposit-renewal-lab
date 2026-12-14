"""Opt-in transports. No redirects, ambient proxies, secret persistence or retries."""
import asyncio
from dataclasses import dataclass, field
from decimal import Decimal
import ipaddress
import json
import re
import secrets
from urllib.parse import urlsplit

from pydantic import Field, SecretStr

from .mapping import Strict
from . import go_protocol as go
from .tables import Invalid, parse_json

BASES = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "go": "https://opencode.ai/inference/go/openai/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    "lmstudio": "http://127.0.0.1:1234/v1",
    "custom": "",
    "chatgpt": "https://api.openai.com/v1",
}
TOOLS = {
    "compare_offers": "Compare base and protected offers and the extra cost.",
    "check_constraints": "Check funding limits, retention threshold and shortfalls.",
    "run_stress": "Evaluate a what-if capacity change locally without saving.",
    "find_break_even": "Find the replacement rate where two offers cost the same.",
    "inspect_portfolio": "Inspect the active portfolio totals, coverage and input quality.",
    "analyze_market": "Check the published market benchmark, basis and spread.",
    "calibrate_model": "Fit renewal models locally from attested outcomes.",
    "backtest_model": "Score current and candidate models on common future dates.",
    "propose_equation": "Draft a fitted renewal equation for human review. Never activate it.",
    "generate_report": "Prepare a local decision report with source and stress evidence.",
}
ACTIONS = {
    "preview_scenario": "Preview the user's explicit terms locally without saving a decision.",
    "fetch_market": "Fetch a named official local market connector, no arbitrary addresses.",
    "workspace_action": "Open the requested local view. Never authorize a transaction.",
}
SCENARIOS = ["base", "joint", "severe", "review"]
SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "scenario": {"type": "string", "enum": SCENARIOS}}, "required": ["scenario"]}
PROBE = {"type": "object", "additionalProperties": False,
         "properties": {"status": {"type": "string", "enum": ["ready"]}}, "required": ["status"]}
MODEL = r"^[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119}$"


def catalog():
    """MCP tool descriptors. Host supplies the selected, immutable local context."""
    return [dict(name=name, description=text, inputSchema=SCHEMA) for name,text in TOOLS.items()]


class Failure(Exception):
    """Only fixed reason codes cross the HTTP boundary."""


class Settings(Strict):
    provider: str
    model: str = Field(pattern=MODEL)
    endpoint: str = Field(default="", max_length=500)
    key: SecretStr = SecretStr("")
    timeout: int | None = Field(default=None, ge=1, le=90)
    calls: int | None = Field(default=None, ge=1, le=200)
    output: int | None = Field(default=None, ge=64, le=2048)
    price_in: str = Field(default="", pattern=r"^(\d{1,5}(\.\d{1,6})?)?$")
    price_out: str = Field(default="", pattern=r"^(\d{1,5}(\.\d{1,6})?)?$")

    def checked(self):
        p = self.provider
        if p not in BASES:
            raise Failure("provider")
        local = p in ("ollama", "lmstudio")
        key = self.key.get_secret_value()
        # Model IDs and base URLs can be displayed or recorded. Reject an accidental key paste.
        if key and (key == self.model or len(key) >= 8 and (key in self.model or key in self.endpoint)):
            raise Failure("key")
        if p == "chatgpt" and key or key and not re.fullmatch(r"[!-~]{1,2048}", key):
            raise Failure("key")
        if not key and not local and p not in ("custom", "chatgpt"):
            raise Failure("key")
        base = (self.endpoint or BASES[p]).rstrip("/")
        if not local and p != "custom" and base != BASES[p]:
            raise Failure("address")
        try:
            u = urlsplit(base)
            host = u.hostname
            if (not host or u.port == 0 or u.username is not None or u.query or u.fragment
                    or not re.fullmatch(r"https?://[a-zA-Z0-9.:\[\]-]+(?:/[\w./-]*)?", base, re.ASCII)
                    or ".." in u.path or u.scheme not in ("http", "https")):
                raise ValueError
            loop = host in ("127.0.0.1", "localhost", "::1")
            if (local or u.scheme == "http") and not loop:
                raise ValueError
            if host.endswith((".local", ".internal")) or host.startswith("metadata."):
                raise ValueError
            if re.fullmatch(r"[\d.]+", host) or ":" in host:
                address = ipaddress.ip_address(host)
                if address.is_link_local or address.is_unspecified or address.is_multicast:
                    raise ValueError
        except ValueError:
            raise Failure("address") from None
        return self.model_copy(update={"endpoint": base})


@dataclass
class Connection:
    settings: Settings
    handle: str = field(default_factory=lambda: secrets.token_hex(16))
    used: int = 0
    tokens: int = 0
    unknown: int = 0
    cost: Decimal = Decimal(0)
    busy: bool = False
    unpriced: bool = False

    go_routes: dict = field(default_factory=dict, repr=False)
    probe_session: str = field(default_factory=go.session, repr=False)

    def reserve(self):
        if self.settings.calls and self.used >= self.settings.calls:
            raise Failure("budget")
        self.used += 1
        self.unknown += 1

    def account(self, usage):
        s = self.settings
        a = usage.get("input_tokens", usage.get("prompt_tokens"))
        b = usage.get("output_tokens", usage.get("completion_tokens"))
        if all(type(n) is int and 0 <= n < 10**8 for n in (a, b)):
            self.tokens += a + b
            self.unknown -= 1
            if s.price_in and s.price_out:
                self.cost += (Decimal(s.price_in)*a + Decimal(s.price_out)*b) / 1_000_000
            if s.output and b > s.output:
                raise Failure("limit")

    def stats(self):
        s = self.settings
        return dict(provider=s.provider, model=s.model, handle=self.handle, used=self.used,
                    limit=s.calls, tokens=self.tokens, unknown=self.unknown,
                    usd=str(self.cost) if s.price_in and s.price_out and not self.unknown and not self.unpriced else None)


def payload(s, task, text, session, token, routes=None):
    p = s.provider
    prompt = {"chat": "Reply with only the word READY.",
              "tool": "Call compare_offers with scenario base. Do not write any text.",
              "schema": 'Return the JSON object {"status":"ready"} using the supplied schema.'}.get(task, text)
    tools = [{"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}
             for t in catalog() if task == "answer" or task == "tool" and t["name"] == "compare_offers"]
    target = None
    if task.startswith("route:") or task == "tool":
        _,target,scope = ("route:compare_offers:base" if task=="tool" else task).split(":")
        desc = {**TOOLS,**ACTIONS}[target]
        parameters = {**SCHEMA,"properties":{"scenario":{"type":"string","enum":[scope]}}}
        tools = [dict(name=target,description=desc,parameters=parameters)]
        if task == "tool":
            prompt = f'Call {target} now with {{"scenario":"{scope}"}}. Only emit the function call.'
        else:
            prompt = f"Only call {target} with scenario {scope}. No text. " + prompt
    headers = {"User-Agent": "DepositRenewalLab/1.0", "Accept": "text/event-stream, application/json"}
    if p == "go":
        if not re.fullmatch(go.ID, s.model):
            raise Failure("go_protocol")
        route = (routes or {}).get(s.model, go.fallback(s.model))
        if tools and not route.tools:
            raise Failure("go_tools")
        # For native Responses/Messages use one authoritative tool result.
        # Educational text still streams. The gateway buffers it until validated.
        stream = route.api == go.CHAT or task == "explain"
        url, auth, body = go.request(route, s.model, prompt, tools, target,
                                     PROBE if task == "schema" else None, s.output, stream, token)
        return url, headers | go.headers(session) | auth, body
    if token:
        headers["Authorization"] = "Bearer " + token
    messages = [{"role": "user", "content": prompt}]
    body = dict(model=s.model, stream=True)
    if p == "chatgpt":
        path = "/responses"
        body.update(input=messages, store=False)
        if tools:
            body["tools"] = [dict(type="namespace", name="treasury", description="Local calculations",
                                  tools=[dict(type="function", strict=True, **t) for t in tools])]
        if task == "schema":
            body["text"] = {"format": dict(type="json_schema", name="probe", strict=True, schema=PROBE)}
    elif p == "anthropic":
        path = "/messages"
        headers.pop("Authorization", None)
        headers.update({"x-api-key": token, "anthropic-version": "2023-06-01"})
        body.update(messages=messages, max_tokens=s.output or 4096)
        if tools:
            body["tools"] = [dict(name=t["name"], description=t["description"], input_schema=t["parameters"]) for t in tools]
        if task == "schema":
            body["output_config"] = {"format": {"type": "json_schema", "schema": PROBE}}
    else:
        path = "/chat/completions"
        body.update(messages=messages, stream_options={"include_usage": True})
        if s.output:
            body["max_completion_tokens" if p == "openai" else "max_tokens"] = s.output
        if tools:
            body["tools"] = [dict(type="function", function=t) for t in tools]
        if task == "schema":
            body["response_format"] = {"type": "json_schema", "json_schema":
                                       {"name": "probe", "strict": True, "schema": PROBE}}
    if target and p in ("openai","gemini"):
        body["tool_choice"] = {"type":"function","function":{"name":target}}
    if target and p=="anthropic":
        body["tool_choice"] = {"type":"tool","name":target}
    return s.endpoint + path, headers, body


@dataclass
class Reply:
    text: str = ""
    tool: str = ""
    args: str = ""
    usage: dict = field(default_factory=dict)
    done: bool = False

    protocol: str = ""
    call_id: str = ""
    block_has_input: bool = False

    def function(self, name, args):
        if self.tool or not isinstance(name, str) or not name or not isinstance(args, (str, dict)):
            raise Failure("invalid")
        self.tool = name
        self.args = json.dumps(args) if isinstance(args, dict) else args

    def responses(self, res):
        self.usage.update(res.get("usage") or {})
        if res.get("error") is not None or res.get("status") != "completed":
            raise Failure("incomplete")
        text = ""
        for out in res["output"]:
            # Reasoning metadata can lack a lifecycle status. A tool or a
            # visible message still has to be complete in the final envelope.
            if out["type"] == "reasoning" and out.get("status") is None:
                continue
            if out.get("status", "completed") != "completed":
                raise Failure("incomplete")
            if out["type"] == "function_call":
                if out.get("namespace") not in (None, "treasury"):
                    raise Failure("invalid")
                self.function(out["name"], out["arguments"])
            elif out["type"] == "message":
                for part in out["content"]:
                    if part.get("type") not in (None, "output_text", "text"):
                        raise Failure("invalid")
                    text += part["text"]
            elif out["type"] != "reasoning":
                raise Failure("invalid")
        if text and self.text and self.text != text:
            raise Failure("invalid")
        self.text = text or self.text
        self.done = True

    def block(self, part, *, start=False):
        kind = part["type"]
        if kind == "tool_use":
            args = part.get("input")
            if start and args is None:
                args = {}
            if not isinstance(args, dict):
                raise Failure("invalid")
            self.function(part["name"], "" if start and not args else args)
            self.block_has_input = bool(args)
        elif kind == "text":
            self.text += part["text"]
        elif kind not in ("thinking", "redacted_thinking"):
            raise Failure("invalid")

    def gemini(self, item):
        if len(item["candidates"]) != 1:
            raise Failure("invalid")
        candidate, = item["candidates"]
        if candidate.get("finishReason") != "STOP":
            raise Failure("incomplete")
        for part in candidate["content"]["parts"]:
            if (set(part) <= {"thought", "thoughtSignature"}
                    and (part.get("thought") is True or isinstance(part.get("thoughtSignature"), str))):
                continue
            if "functionCall" in part:
                fn = part["functionCall"]
                if not isinstance(fn.get("args"), dict) or "text" in part or part.get("thought"):
                    raise Failure("invalid")
                self.function(fn["name"], fn["args"])
            elif "text" not in part:
                raise Failure("invalid")
            if "text" in part and part.get("thought") is not True:
                self.text += part["text"]
        usage = item.get("usageMetadata", {})
        if "promptTokenCount" in usage and "candidatesTokenCount" in usage:
            self.usage.update(input_tokens=usage["promptTokenCount"],
                              output_tokens=usage["candidatesTokenCount"] + usage.get("thoughtsTokenCount", 0))
        self.done = True

    def accept(self, item):
        """Normalize SSE fragments. Incomplete streams and parallel actions fail closed."""
        kind = item.get("type")
        if item.get("error") is not None or kind in ("error", "response.failed", "response.incomplete"):
            raise Failure("provider")
        if self.protocol:
            # A response must not smuggle a second result using a different envelope.
            envelopes = set()
            if "choices" in item:
                envelopes.add(go.CHAT)
            if "candidates" in item:
                envelopes.add(go.GEMINI)
            if item.get("object") == "response" or (kind or "").startswith("response."):
                envelopes.add(go.RESPONSES)
            if kind == "message" or (kind or "").startswith(("message_", "content_block_")):
                envelopes.add(go.MESSAGES)
            if envelopes and envelopes != {self.protocol}:
                raise Failure("go_protocol")
        self.usage.update(item.get("usage") or {})
        if self.done and (kind or item.get("candidates") or item.get("object") == "response"):
            raise Failure("invalid")
        if "candidates" in item:
            self.gemini(item)
        elif kind == "message":
            if item.get("stop_reason") not in ("end_turn", "tool_use", "stop_sequence"):
                raise Failure("incomplete")
            for part in item["content"]:
                self.block(part)
            self.done = True
        elif item.get("object") == "response":
            self.responses(item)
        elif kind == "response.completed":
            self.responses({"status": "completed", **item["response"]})
        elif kind == "response.output_text.done":
            # A final text event can arrive without deltas. Never discard it
            # if the following summary omits the message but includes a tool.
            if not self.text:
                self.text = item["text"]
            elif item["text"] not in self.text:
                raise Failure("invalid")
        elif kind == "response.refusal.delta":
            raise Failure("invalid")
        elif kind == "response.output_text.delta":
            self.text += item["delta"]
        elif kind == "message_start":
            self.usage.update(item["message"]["usage"])
        elif kind == "content_block_start":
            self.block(item["content_block"], start=True)
        elif kind == "content_block_delta":
            self.text += item["delta"].get("text", "")
            fragment = item["delta"].get("partial_json", "")
            if fragment and (self.block_has_input or not self.tool):
                raise Failure("invalid")
            self.args += fragment
        elif kind == "message_stop":
            self.done = True
        elif kind == "message_delta" and item["delta"].get("stop_reason") in ("max_tokens", "refusal"):
            raise Failure("limit")
        choices = item.get("choices", [])
        if not isinstance(choices,list) or len(choices)>1 or (choices and self.done):
            raise Failure("invalid")
        for choice in choices:
            if choice.get("index", 0) != 0:
                raise Failure("invalid")
            if choice.get("delta") and choice.get("message"):
                raise Failure("invalid")
            delta = choice.get("delta") or choice.get("message") or {}
            if delta.get("refusal") or delta.get("audio"):
                raise Failure("invalid")
            self.text += delta.get("content") or ""
            calls = delta.get("tool_calls") or []
            if delta.get("function_call"):
                if calls:
                    raise Failure("invalid")
                calls = [{"function":delta["function_call"]}]
            if len(calls)>1:
                raise Failure("invalid")
            for call in calls:
                if call.get("index", 0) != 0:
                    raise Failure("invalid")
                if call.get("type", "function") != "function":
                    raise Failure("invalid")
                if call.get("id"):
                    if self.call_id and self.call_id != call["id"]:
                        raise Failure("invalid")
                    self.call_id = call["id"]
                fn = call["function"]
                self.tool += fn.get("name") or ""
                args = fn.get("arguments")
                self.args += json.dumps(args) if isinstance(args,dict) else args or ""
            finish = choice.get("finish_reason")
            if finish:
                if finish not in ("stop", "tool_calls", "function_call"):
                    raise Failure("limit")
                self.done = True


async def invoke(conn, task, text, session, token, transport=None):
    try:
        import httpx
    except ImportError:
        raise Failure("dependency") from None
    s = conn.settings
    url, headers, body = payload(s, task, text, session or conn.probe_session, token, conn.go_routes)
    reply = Reply()
    if s.provider == "go":
        reply.protocol = conn.go_routes.get(s.model, go.fallback(s.model)).api
    try:
        async with asyncio.timeout(s.timeout), httpx.AsyncClient(
                timeout=s.timeout, trust_env=False, follow_redirects=False, transport=transport) as client:
            conn.reserve()
            async with client.stream("POST", url, headers=headers, json=body) as response:
                if response.status_code != 200:
                    if s.provider == "go" and response.status_code in (400, 422):
                        raise Failure(await go_error(response))
                    raise Failure({401: "key", 403: "denied", 429: "quota"}.get(response.status_code, "provider"))
                stream = "event-stream" in response.headers.get("content-type", "")
                buf = b""
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > 512_000:
                        raise Failure("limit")
                    buf += chunk
                    if not stream:
                        continue
                    lines = buf.split(b"\n")
                    buf = lines.pop()
                    for line in lines:
                        if not line.startswith(b"data:"):
                            continue
                        val = line[5:].strip()
                        if val and val != b"[DONE]":
                            before = len(reply.text)
                            reply.accept(parse_json(val))
                            if (s.output and len(reply.text) > s.output * 8) or len(reply.args) > 256:
                                raise Failure("limit")
                            if len(reply.text) > before:
                                yield reply.text[before:]
                if not stream:
                    reply.accept(parse_json(buf))
                elif buf.startswith(b"data:") and buf[5:].strip() not in (b"",b"[DONE]"):
                    reply.accept(parse_json(buf[5:].strip()))
                if not reply.done:
                    raise Failure("incomplete")
                conn.account(reply.usage)
                if (s.output and len(reply.text) > s.output * 8) or len(reply.args) > 256:
                    raise Failure("limit")
                yield reply
    except (TimeoutError, httpx.TimeoutException):
        raise Failure("timeout") from None
    except Failure:
        raise
    except (Invalid, AttributeError, ValueError, TypeError, KeyError):
        raise Failure("invalid") from None
    except Exception:
        raise Failure("connection") from None


async def go_error(response):
    buf = bytearray()
    async for block in response.aiter_bytes(4096):
        buf.extend(block)
        if len(buf) >= 8192:
            break
    return go.error_code(buf)


async def discover(provider, key="", transport=None, *, session="", routes=None):
    """Enumerate text candidates on a fixed origin. No model invocation."""
    import httpx
    if provider not in ("openai", "anthropic", "go", "gemini", "ollama", "lmstudio"):
        raise Failure("provider")
    url = BASES[provider] + "/models"
    headers = {"Accept": "application/json"}
    if provider == "go":
        url = go.ROOT + "/v1/models"
        headers.update(go.headers(session))
    else:
        Settings(provider=provider, model="catalog", key=key).checked()
        if provider == "anthropic":
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        elif key:
            headers["Authorization"] = "Bearer " + key
    try:
        async with asyncio.timeout(12), httpx.AsyncClient(
                trust_env=False, transport=transport, follow_redirects=False) as client:
            async with client.stream("GET", url, headers=headers) as response:
                if response.status_code != 200:
                    if provider == "go" and response.status_code == 400:
                        raise Failure(await go_error(response))
                    raise Failure({401:"key", 403:"denied", 429:"quota"}.get(response.status_code,"connection"))
                buf = bytearray()
                async for block in response.aiter_bytes(65536):
                    buf.extend(block)
                    if len(buf) > 2_000_000:
                        raise Failure("invalid")
        found = set()
        learned = {}
        for item in parse_json(buf)["data"]:
            name = item["id"]
            if (re.fullmatch(MODEL,name) and not re.search(
                    "embed|image|audio|whisper|tts|moderation|dall-e|realtime|transcribe|decision|rerank|sora|video",name,re.I)
                    and not (key and (name == key or len(key)>=8 and key in name))):
                if provider == "go":
                    route = go.route(item)
                    if not route:
                        continue
                    if name in learned and learned[name] != route:
                        raise Failure("invalid")
                    learned[name] = route
                found.add(name)
        if not found:
            raise Failure("invalid")
        names = sorted(found, key=str.casefold)[:500]
        if provider == "go" and routes is not None:
            routes.clear()
            routes.update({n: learned[n] for n in names})
        return names
    except (TimeoutError, httpx.TimeoutException):
        raise Failure("timeout") from None
    except httpx.HTTPError:
        raise Failure("connection") from None
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Failure("invalid") from None
