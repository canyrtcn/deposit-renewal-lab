"""Single-user review context and one-shot, human-approved scenario branching."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
import json
import secrets
import threading
import time
from time import perf_counter

from pydantic import Field

from .audit import binding, elapsed
from .engine import evaluate
from .explain import explain
from .harness import Harness, SCHEMA
from .mapping import Strict
from .market import market_fact
from .model import Balance, Case, Offer, Profile, Retained, Retention, Scenario, Term
from .record import _digest, decision_record
from .store import evidence
from .tables import Invalid


class Question(Strict):
    preview_id: str = Field(pattern="^[a-f0-9]{64}$")
    question: str = Field(min_length=1, max_length=96)
    saved: bool = False
    scenario: str | None = Field(default=None, max_length=12)
    offer: str | None = Field(default=None, max_length=48)
    use_provider: bool = False


class Approval(Strict):
    preview_id: str = Field(pattern="^[a-f0-9]{64}$")
    draft_id: str = Field(pattern="^[a-f0-9]{32}$")
    diff_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool


class Dismiss(Strict):
    draft_id: str = Field(pattern="^[a-f0-9]{32}$")


class StaleReview(Invalid):
    pass


def restore(record):
    """Replay recorded inputs only, without loading today's profile or source."""
    try:
        raw = record["decision"]
        i = raw["inputs"]
        t = i["renewal_term"]
        term = Term(date.fromisoformat(t["start"]), date.fromisoformat(t["end"]))
        p = i["profile"]
        profile = Profile(p["institution"], p["version"], *(D(p[k]) for k in
                          ("capacity", "min_retention", "min_rate", "max_rate", "step")))

        def scenario(s):
            rows = tuple(Retention(r["offer"], r["group"], D(r["share"])) for r in s["assumptions"])
            totals = tuple(Retained(r["offer"], D(r["amount"])) for r in s.get("totals", ()))
            cap = None if s["available"] is None else D(s["available"])
            return Scenario(s["id"], term, D(s["funding_rate"]), s["draw_after_renewal"],
                            s["rate_locked"], rows, cap, totals)

        case = Case(profile, term, tuple(Balance(b["group"], D(b["principal"])) for b in i["balances"]),
                    tuple(Offer(o["id"], D(o["rate"])) for o in i["offers"]), scenario(i["base"]),
                    tuple(scenario(s) for s in i["stresses"]), tuple(i["required"]))
        decision = evaluate(case)
        if json.loads(decision_record(decision)) != raw:
            raise ValueError
        return decision
    except (KeyError, ValueError, TypeError, ArithmeticError):
        raise StaleReview("Kayıt bu yöntemle doğrulanamadı. Açıklama üretilmedi.") from None


class ReviewDesk:
    """One active preview and one draft per local analyst. No raw table here."""

    def __init__(self, records, harness: Harness):
        self.records, self.harness = records, harness
        self.lock = threading.Lock()
        self.preview = self.pending = None
        self.generation = 0

    def remember(self, record, decision):
        with self.lock:
            self.generation += 1
            self._close("superseded")
            self.preview = (record, decision, time.monotonic() + 900)
        return record

    def sweep(self):
        with self.lock:
            if self.preview and self.preview[-1] <= time.monotonic():
                self.preview = None
            if self.pending and self.pending[-1] <= time.monotonic():
                self._close("expired")

    def _action(self, record, name, proposal, start):
        return dict(**binding(record), event=name, role=self.harness.policy.role,
                    review_policy=self.harness.policy.version,
                    review_policy_sha256=self.harness.policy_sha256,
                    proposal_id=proposal["event_id"], proposal_sha256=proposal["event_sha256"],
                    diff_sha256=proposal["diff_sha256"], human_action=name if name in
                    ("approved", "dismissed") else None, validation="verified",
                    model=None, schema=SCHEMA, prompt=None, elapsed_ms=elapsed(start),
                    calls=0, input_tokens=0, output_tokens=0, **self.harness.quota())

    def _close(self, reason):
        if self.pending:
            started = perf_counter()
            self.records.log_review(self._action(self.pending[2], reason, self.pending[-2], started))
            self.pending = None

    def ask(self, req: Question):
        started = perf_counter()
        self.sweep()
        with self.lock:
            if not req.saved:
                if not self.preview or self.preview[0]["id"] != req.preview_id:
                    raise StaleReview("Önizleme değişti veya süresi doldu. Yeniden hesaplayın.")
                record, decision, expires = self.preview
            self.generation += 1
            turn = self.generation
            self._close("superseded")
        if req.saved:
            try:
                record = self.records.get(req.preview_id)
            except KeyError:
                raise StaleReview("Kayıt bulunamadı. Geçmişten tekrar açın.") from None
            decision = restore(record)
            expires = time.monotonic() + 900
        plan = explain(decision, req.question, req.scenario, req.offer)
        if market := record["source"].get("market"):
            fact, warning = market_fact(market)
            plan["facts"].append(fact)
            plan["warnings"].append(warning)
        answer = self.harness.run(record, plan, req.use_provider)
        with self.lock:
            trace = answer["audit"]
            trace.update(event="explain", saved_context=req.saved, review_ms=elapsed(started))
            if turn != self.generation or time.monotonic() >= expires:
                self.records.log_review({**trace, "event": "discarded_stale", "validation": "stale"})
                raise StaleReview("İnceleme bağlamı değişti. Yeniden sorun.")
            if diff := answer["draft"]:
                token = secrets.token_hex(16)
                trace["diff_sha256"] = _digest([record["id"], diff])
                answer["draft_id"] = token
            answer["audit"] = self.records.log_review(trace)
            if diff:
                self.pending = (token, trace["diff_sha256"], record, decision, diff, answer["audit"],
                                min(expires, time.monotonic() + 300))
        return answer

    def dismiss(self, req: Dismiss):
        with self.lock:
            if self.pending and secrets.compare_digest(req.draft_id, self.pending[0]):
                self._close("dismissed")
        return {"dismissed": True}

    def approve(self, req: Approval):
        started = perf_counter()
        if self.harness.policy.role != "analyst":
            raise Invalid("Stresi onaylamak için analist yetkisi gerekiyor.")
        if not req.confirmed:
            raise Invalid("Eski ve yeni koşulları inceleyip açıkça onaylayın.")
        with self.lock:
            if not self.pending:
                raise StaleReview("Etkin taslak yok. Yeni taslak oluşturun.")
            token, digest, parent, decision, diff, proposal, expires = self.pending
            if time.monotonic() >= expires:
                self._close("expired")
                raise StaleReview("Taslağın süresi doldu. Yeniden inceleyin.")
            if (req.preview_id != parent["id"] or
                    not secrets.compare_digest(req.draft_id, token) or
                    not secrets.compare_digest(req.diff_sha256, digest)):
                raise StaleReview("Taslak veya karar değişti. Yeniden inceleyin.")
            case = decision.case
            original = next(s for s in (case.base, *case.stresses) if s.id == diff["from"])
            stress = replace(original, id=diff["to"], available=D(diff["after"]))
            new_case = replace(case, stresses=(*case.stresses, stress), required=(*case.required, stress.id))
            lineage = {"parent_id": parent["id"], "diff": diff, "diff_sha256": digest}
            child = evidence(evaluate(new_case), {**parent["source"], "derivation": lineage},
                             started=started, action="approve_stress")
            event = self._action(child, "approved", proposal, started)
            event.update(parent_id=parent["id"], recipe=diff["recipe"])
            child["audit"].update(parent_id=parent["id"], diff_sha256=digest,
                                  proposal_sha256=proposal["event_sha256"], proposal_id=proposal["event_id"])
            saved = self.records.save_branch(parent, child, event)
            self.preview = self.pending = None
            self.generation += 1
            return saved
