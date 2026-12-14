"""OpenCode Go wire contracts. Catalog entries describe capabilities, never destinations."""
from dataclasses import dataclass
from hashlib import sha256
import re
import secrets

from . import __version__

ROOT = "https://opencode.ai/inference/go"
CHAT = "chat-completions"
RESPONSES = "responses"
MESSAGES = "messages"
GEMINI = "generate-content"
PATHS = {
    CHAT: "/openai/v1/chat/completions",
    RESPONSES: "/openai/v1/responses",
    MESSAGES: "/anthropic/v1/messages",
    GEMINI: "/google/v1beta/models/{model}:generateContent",
}
ID = r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}"


def session(value=""):
    """The browser owns the thread ID. Probes use independent random IDs."""
    if not value:
        value = secrets.token_hex(16)
    value = value.removeprefix("ses_")
    if not re.fullmatch("[0-9a-f]{32}", value):
        value = sha256(value.encode()).hexdigest()[:32]
    return "ses_" + value


def headers(value):
    return {"User-Agent": "DepositRenewalLab/" + __version__, "x-opencode-session": session(value)}


@dataclass(frozen=True)
class Route:
    api: str = CHAT
    choice: str = "auto"
    strict: bool = False
    tools: bool = True
    minimal: bool = False
    temperature: bool = False

    @property
    def url(self):
        return ROOT + PATHS[self.api]


# Restoring an encrypted connection can precede the first catalog refresh.
# No named call for an unknown model or a missing choice list.
def fallback(model):
    if model.startswith(("muse-spark-", "muse-ember-", "subq-savant-")):
        return Route(RESPONSES, minimal=model.startswith("muse-spark-"), temperature=True)
    if model in {"gpt-6-luna", "gpt-5.6-luna", "grok-4.7"}:
        return Route(RESPONSES, "tool", model.startswith("gpt-"))
    if model == "minimax-m3":
        return Route(MESSAGES)
    if model in {"qwen4-max", "qwen3.8-max", "qwen3.8-flash", "qwen3.7-plus", "claude-haiku-5-5"}:
        return Route(MESSAGES, "tool", model.startswith("claude-"))
    if model == "gemini-4-argon":
        return Route(GEMINI, "tool")
    if model in {"deepseek-v4-pro", "deepseek-v4.1-flash", "beam-contributor"}:
        return Route(CHAT, "tool")
    if model in {"kimi-k3", "kimi-k3.1-pro"}:
        return Route(CHAT, "required", True)
    return Route()


def route(item):
    """Use the selected protocol's capabilities, never another protocol's choices."""
    model = item["id"]
    if (not re.fullmatch(ID, model) or item.get("type", "chat") != "chat"
            or model.endswith("-free")):
        return None
    if "api" not in item:
        return fallback(model)
    api = item["api"]
    if not isinstance(api, dict):
        return None
    name = next((p for p in PATHS if p in api), None)
    if not name or not isinstance(api[name], dict):
        return None
    shared = item.get("capabilities", {}).get("tools", {})
    native = api[name].get("capabilities", {}).get("tools", {})
    choices = native.get("choice", shared.get("choice", []))
    if not isinstance(choices, list):
        choices = []
    choice = next((x for x in ("tool", "required", "auto") if x in choices), "auto")
    return Route(name, choice, native.get("strict") is True,
                 shared.get("supported") is not False and native.get("supported") is not False
                 and (not choices or choice in choices),
                 "minimal" in (item.get("capabilities", {}).get("reasoning", {}).get("effort") or []),
                 item.get("capabilities", {}).get("temperature") is True)


def request(route, model, prompt, tools, target, schema, limit, stream, token):
    """Build a single native request. No SDK translation, no paid retries."""
    api, mode = route.api, route.choice
    url = route.url.format(model=model)
    extra = {"Authorization": "Bearer " + token}
    body = dict(model=model, stream=stream)
    messages = [dict(role="user", content=prompt)]
    if api == CHAT:
        body.update(messages=messages)
        if stream:
            body["stream_options"] = {"include_usage": True}
        if limit:
            body["max_tokens"] = limit
        if tools:
            body["tools"] = [dict(type="function", function=t) for t in tools]
        if target:
            body["tool_choice"] = dict(type="function", function=dict(name=target)) if mode == "tool" else mode
        if schema:
            body["response_format"] = dict(type="json_schema", json_schema=dict(name="probe", strict=True, schema=schema))
    elif api == RESPONSES:
        body.update(input=messages, store=False)
        if route.minimal:
            body["reasoning"] = {"effort": "minimal"}
        if target:
            if route.temperature and mode == "auto":
                body["temperature"] = 0
            body["instructions"] = ("Tool-only mode. Your entire response must be one function call. "
                                    "No commentary, preamble, progress update or final message.")
        if limit:
            body["max_output_tokens"] = limit
        if tools:
            body["tools"] = [dict(type="function", **t) for t in tools]
            if route.strict:
                for tool in body["tools"]:
                    tool["strict"] = True
        if target:
            body["tool_choice"] = dict(type="function", name=target) if mode == "tool" else mode
        if schema:
            body["text"] = {"format": dict(type="json_schema", name="probe", strict=True, schema=schema)}
    elif api == MESSAGES:
        extra = {"x-api-key": token, "anthropic-version": "2023-06-01"}
        body.update(messages=messages, max_tokens=limit or 4096)
        if tools:
            body["tools"] = [dict(name=t["name"], description=t["description"],
                                  input_schema=t["parameters"]) for t in tools]
        if target:
            body["tool_choice"] = (dict(type="tool", name=target) if mode == "tool"
                                   else dict(type="any" if mode == "required" else "auto"))
        if schema:
            body["output_config"] = {"format": dict(type="json_schema", schema=schema)}
    else:
        extra = {"x-goog-api-key": token}
        config = {}
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if limit:
            config["maxOutputTokens"] = limit
        if tools:
            body["tools"] = [{"functionDeclarations": [
                dict(name=t["name"], description=t["description"], parametersJsonSchema=t["parameters"])
                for t in tools]}]
        if target:
            call = {"mode": "AUTO" if mode == "auto" else "ANY"}
            if mode == "tool":
                call["allowedFunctionNames"] = [target]
            body["toolConfig"] = {"functionCallingConfig": call}
        if schema:
            config.update(responseMimeType="application/json", responseJsonSchema=schema)
        if config:
            body["generationConfig"] = config
    return url, extra, body


def error_code(raw):
    """Never reflect a response body, its arbitrary code, or credential echoes."""
    msg = raw.lower()
    if any(x in msg for x in (b"sessionid", b"x-opencode-session", b"session id", b"session_id")):
        return "go_session"
    if any(x in msg for x in (b"tool_choice", b"tool choice", b"toolchoice", b"functioncallingconfig")):
        return "go_choice"
    if any(x in msg for x in (b"json_schema", b"response_format", b"output_config", b"structured output")):
        return "go_schema"
    if any(x in msg for x in (b"protocol", b"endpoint", b"unsupported api", b"not supported on")):
        return "go_protocol"
    return "provider"
