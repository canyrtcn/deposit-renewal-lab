"""Opt-in Go routing checks. No active decision, user question or prior conversation."""
import secrets
import re
from time import monotonic

from .copilot import Chat, compute, intent, prompt, routing_detail, tool_selection
from .engine import evaluate
from .examples import example
from .providers import Connection, Failure, invoke, MODEL

MODELS = ("deepseek-v4.1-flash", "kimi-k3", "gpt-6-luna")
CASES = (
    ("Başabaş faizi nedir?", "find_break_even", "base"),
    ("Birleşik streste kapasite 18 milyon TL olursa?", "run_stress", "joint"),
)


async def compare(c, transport=None, models=None):
    """Two single-shot requests per model. Charge attempts against the existing session."""
    if c.settings.provider != "go":
        raise Failure("provider")
    if models is None:
        # Never silently add a contributor model to the user's test selection.
        candidates = dict.fromkeys((c.settings.model, *MODELS))
        models = [m for m in candidates if not c.go_routes or m in c.go_routes][:3]
        if not models:
            raise Failure("go_protocol")
    secret = c.settings.key.get_secret_value()
    if secret and any(m==secret or len(secret)>=8 and secret in m for m in models):
        raise Failure("key")
    if len(set(models)) != len(models) or not all(re.fullmatch(MODEL, m) for m in models):
        raise Failure("invalid")
    if c.busy:
        raise Failure("busy")
    if c.settings.calls and c.settings.calls - c.used < len(models) * len(CASES):
        raise Failure("budget")
    c.busy = True
    try:
        rows = []
        decision = evaluate(example())
        for model in models:
            thread = secrets.token_hex(16)
            for text, tool, scenario in CASES:
                started = monotonic()
                settings = c.settings.model_copy(update={
                    "model": model, "timeout": min(40, c.settings.timeout or 40),
                    "price_in": "", "price_out": ""})
                sample = Connection(settings, go_routes=c.go_routes)
                q = Chat(preview_id="0"*64, thread=thread, text=text)
                expected, view, amount = intent(q)
                if (expected, view or "base") != (tool, scenario):
                    raise Failure("invalid")
                row = dict(model=model, tool=tool, status="invalid", numeric=False)
                reply = None
                try:
                    async for part in invoke(sample, f"route:{tool}:{scenario}", prompt(q, scenario, "", expected, synthetic=True),
                                             q.thread, settings.key.get_secret_value(), transport):
                        if not isinstance(part, str):
                            reply = part
                    chosen, actual = tool_selection(reply, expected, scenario, amount)
                    result = compute(decision, chosen, actual, amount)
                    ok = (result["cross"]["rate"] == "0.56" if tool == "find_break_even"
                          else result["protected"] is None and result["rows"][-1]["gap"] == "2000000.00")
                    row.update(status="ok" if ok else "numeric", numeric=ok)
                except Failure as exc:
                    row["status"] = (routing_detail(reply) if str(exc) == "invalid"
                                     and reply is not None else str(exc))
                finally:
                    c.used += sample.used
                    c.tokens += sample.tokens
                    c.unknown += sample.unknown
                    if sample.used:
                        c.unpriced = True
                rows.append(dict(row, tokens=None if sample.unknown else sample.tokens,
                                 ms=round((monotonic()-started)*1000)))
                if row["status"] in ("key", "quota", "budget", "connection", "timeout", "denied", "go_session"):
                    return dict(rows=rows, stats=c.stats())
        return dict(rows=rows, stats=c.stats())
    finally:
        c.busy = False
