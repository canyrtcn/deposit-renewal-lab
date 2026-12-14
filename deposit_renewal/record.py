"""Stable, self-contained decision evidence. No storage or transport layer."""

from dataclasses import asdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json

from .engine import Decision

METHOD = "single-term-try/1"


def _scalar(value: object) -> str:
    if isinstance(value, Decimal):
        if value.is_zero():
            return "0"
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _canonical(value: object) -> str:
    return json.dumps(value, default=_scalar, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _digest(value: object) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def decision_record(decision: Decision) -> str:
    """Canonical UTF-8 JSON text. Fingerprints are not signatures or access controls."""
    results = asdict(decision)
    inputs = results.pop("case")
    # Preserve the original evidence bytes for ordinary (non-aggregated) cases.
    for scenario in (inputs["base"], *inputs["stresses"]):
        if not scenario["totals"]:
            del scenario["totals"]
    payload = {
        "schema": 2 if any(s.totals for s in (decision.case.base, *decision.case.stresses)) else 1,
        "method": METHOD,
        "scope": "assumption_based_simulation",
        "incremental_cost_try": "0",
        "selection_policy": "min_base_cost_then_higher_base_retention_lower_rate_id",
        "inputs": inputs,
        "input_sha256": _digest(inputs),
        "results": results,
    }
    return _canonical({**payload, "decision_sha256": _digest(payload)})
