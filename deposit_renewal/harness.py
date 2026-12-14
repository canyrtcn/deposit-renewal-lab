"""Provider-neutral, opt-in evidence ordering. No provider dependencies or networking."""
from dataclasses import asdict, dataclass
import queue
import re
import secrets
import threading
import time
from functools import lru_cache
from typing import Protocol

from .audit import binding, elapsed
from .engine import evaluate
from .examples import example
from .explain import explain
from .record import _canonical, _digest
from .tables import parse_json

# Release-pinned full envelope digest of the reviewed demo A v1, including provenance.
APPROVED = "8e6b946cf3a7fd1e3ab8b9ad0082dee15b32a1ba2740b20945eee265c5a0480d"
SCHEMA, PROMPT = "review/1", "order-evidence/tr/1"
REASONS = {
    "local": "Yerel şablon seçildi.",
    "accepted": "Sağlayıcının kanıt sırası doğrulandı. Hesap ve metin yerelde üretildi.",
    "cached": "Daha önce doğrulanmış kanıt sırası kullanıldı.",
    "disabled": "Sağlayıcı bağlı değil veya dış deneme kapalı.",
    "privacy": "Yalnızca onaylı sentetik örnek dış denemeye açık.",
    "role": "İnceleme yetkisi dış deneme için yeterli değil.",
    "budget": "Çağrı veya token bütçesi yetersiz.",
    "missing_key": "Sağlayıcı erişim bilgisi eksik.",
    "quota": "Sağlayıcı kotası tükendi.",
    "timeout": "Sağlayıcı zaman aşımına uğradı.",
    "connection": "Sağlayıcı bağlantısı kesildi.",
    "error": "Bağdaştırıcı çalıştırılamadı.",
    "busy": "Önceki sağlayıcı çağrısı sürüyor.",
    "unbounded": "Bağdaştırıcı tüketim sınırlarını garanti edemiyor.",
    "rejected": "Yanıt, kararın kanıt ve uyarı sözleşmesiyle eşleşmedi.",
}


@dataclass(frozen=True)
class Limits:
    input_tokens: int = 1200
    output_tokens: int = 250
    timeout: float = 10.0

    def __post_init__(self):
        if (type(self.input_tokens) is not int or not 1 <= self.input_tokens <= 1200 or
                type(self.output_tokens) is not int or not 1 <= self.output_tokens <= 250 or
                type(self.timeout) not in (float, int) or not 0 < self.timeout <= 10):
            raise ValueError("Invalid provider limits")


@dataclass(frozen=True)
class Reply:
    body: bytes
    input_tokens: int
    output_tokens: int


class MissingKey(Exception):
    pass


class QuotaExceeded(Exception):
    pass


class BudgetExceeded(Exception):
    pass


class Adapter(Protocol):
    """Trusted operator plugin. Enforce full prompt/token caps before dispatch.
    One timed call, no retries/tools. Return only the JSON body and actual usage.
    """
    def order(self, body: bytes, *, limits: Limits) -> Reply: ...


@dataclass(frozen=True)
class Policy:
    allow_synthetic: bool = False
    role: str = "analyst"
    bounded: bool = False
    ready: bool = False
    calls: int = 0
    model: str = "none"
    limits: Limits = Limits()
    version: str = "review-policy/1"

    def __post_init__(self):
        if (type(self.calls) is not int or self.calls < 0 or not isinstance(self.limits, Limits)
                or self.role not in ("analyst", "viewer")
                or any(type(v) is not str or not re.fullmatch(r"[a-zA-Z0-9._/-]{1,48}", v)
                       for v in (self.model, self.version))
                or any(type(v) is not bool for v in (self.allow_synthetic, self.bounded, self.ready))):
            raise ValueError("Invalid operator policy")


def _claims(plan):
    # No question text, history, scenario values, names, free text or financial fields.
    return {**{k: plan[k] for k in ("intent", "scenario", "offer", "alternative", "status")},
            "evidence": [[f["id"], *f["claim"]] for f in plan["facts"]],
            "warnings": [w["id"] for w in plan["warnings"]],
            "proposal": plan["draft"]["recipe"] if plan["draft"] else None}


@lru_cache(maxsize=1)
def _approved_example():
    return evaluate(example())


def _valid_for_demo(claims):
    # Even a direct caller cannot widen the wire schema with arbitrary values.
    try:
        intent = claims["intent"]
        view = claims["scenario"] if intent in ("capacity", "draft", "stress") else None
        offer = claims["offer"] if intent == "capacity" else None
        canonical = explain(_approved_example(), intent, view, offer)
        return claims == _claims(canonical)
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def _validate(raw, expected):
    if type(raw) is not bytes or not 1 <= len(raw) <= 2048:
        return None
    try:
        result = parse_json(raw)
        if type(result) is not dict or type(result.get("evidence")) is not list:
            return None
        claims = result.pop("evidence")
        required = {k: v for k, v in expected.items() if k != "evidence"}
        # Only permutation of complete evidence tuples is allowed.
        if (result != required or len(claims) != len(expected["evidence"])
                or any(type(row) is not list for row in claims)
                or sorted(claims) != sorted(expected["evidence"])):
            return None
        return tuple(entry[0] for entry in claims)
    except (ValueError, TypeError, IndexError, RecursionError):
        return None


class Harness:
    def __init__(self, adapter: Adapter | None = None, policy: Policy = Policy()):
        self.adapter, self._policy = adapter, policy
        self.policy_sha256 = _digest(asdict(policy))
        self._remaining = policy.calls
        self._lock = threading.Lock()
        self._busy = threading.Lock()
        self._cache = {}

    @property
    def policy(self):
        return self._policy

    def quota(self):
        with self._lock:
            return dict(calls_limit=self.policy.calls, calls_remaining=self._remaining,
                        limits=asdict(self.policy.limits))

    @property
    def enabled(self):
        return self.adapter is not None and self.policy.allow_synthetic and self.policy.role == "analyst"

    def run(self, record, plan, requested=False):
        start = time.perf_counter()
        requested = requested is True
        trace = {**binding(record), "schema": SCHEMA, "prompt": PROMPT,
                 "model": self.policy.model if requested else "none", "requested": requested,
                 "review_policy": self.policy.version, "review_policy_sha256": self.policy_sha256,
                 "role": self.policy.role, "human_action": "request_review",
                 "intent": plan["intent"], "claims_sha256": _digest(_claims(plan)),
                 "calls": 0, "input_tokens": 0, "output_tokens": 0}
        reason, order = self._attempt(record, plan, trace) if requested else ("local", None)
        if order:
            by_id = {f["id"]: f for f in plan["facts"]}
            plan = {**plan, "facts": [by_id[key] for key in order]}
        trace.update(reason=reason, mode=("provider" if reason == "accepted" else
                                          "cache" if reason == "cached" else "local"),
                     fallback=bool(requested and not order), elapsed_ms=elapsed(start),
                     validation="validated" if order else "fallback" if requested else "local",
                     status=plan["status"], response_sha256=_digest(plan), **self.quota(),
                     evidence=[f["id"] for f in plan["facts"]], warnings=[w["id"] for w in plan["warnings"]])
        return {**plan, "audit": trace, "reason_text": REASONS[reason]}

    def _attempt(self, record, plan, trace):
        p = self.policy
        if self.adapter is None or not p.allow_synthetic:
            return "disabled", None
        if p.role != "analyst":
            return "role", None
        if (record["id"] != APPROVED or
                _digest({k: record[k] for k in ("decision", "source")}) != APPROVED):
            return "privacy", None
        if not p.bounded:
            return "unbounded", None
        if not p.ready:
            return "missing_key", None
        claims = _claims(plan)
        if not _valid_for_demo(claims):
            return "rejected", None
        key = _digest([APPROVED, SCHEMA, PROMPT, self.policy_sha256, claims])
        trace["contract_sha256"] = key
        # Fresh challenge rejects replay even for the same economic result.
        expected = dict(claims, context=_digest([key, secrets.token_hex(16)]))
        payload = _canonical(expected).encode()
        with self._lock:
            if key in self._cache:
                return "cached", self._cache[key]
            if self._remaining < 1 or len(payload) > p.limits.input_tokens:
                return "budget", None
            if not self._busy.acquire(blocking=False):
                return "busy", None
            self._remaining -= 1
        trace.update(calls=1, input_tokens=None, output_tokens=None)
        responses = queue.Queue(maxsize=1)

        def invoke():
            try:
                reply = self.adapter.order(payload, limits=p.limits)
                result = ("received", reply)
            except MissingKey:
                result = ("missing_key", None)
            except QuotaExceeded:
                result = ("quota", None)
            except BudgetExceeded:
                result = ("budget", None)
            except TimeoutError:
                result = ("timeout", None)
            except OSError:
                result = ("connection", None)
            except Exception:
                result = ("error", None)
            finally:
                self._busy.release()
            responses.put_nowait(result)

        deadline = time.monotonic() + p.limits.timeout
        try:
            threading.Thread(target=invoke, daemon=True, name="evidence-order").start()
        except RuntimeError:
            self._busy.release()
            return "error", None
        try:
            reason, reply = responses.get(timeout=max(0, deadline-time.monotonic()))
        except queue.Empty:
            return "timeout", None
        if time.monotonic() > deadline:
            return "timeout", None
        if reason != "received":
            return reason, None
        if type(reply) is not Reply or any(type(n) is not int or n <= 0 or n > 10**9
                                           for n in (reply.input_tokens, reply.output_tokens)):
            return "rejected", None
        trace.update(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
        if reply.input_tokens > p.limits.input_tokens or reply.output_tokens > p.limits.output_tokens:
            return "budget", None
        order = _validate(reply.body, expected)
        if not order:
            return "rejected", None
        with self._lock:
            self._cache[key] = order
        return "accepted", order
