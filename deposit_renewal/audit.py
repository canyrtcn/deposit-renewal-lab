"""Stable economic references shared by saved decisions and review events."""
from datetime import datetime, timezone
import time

from .record import _digest
from .tables import Invalid

TRACE = "audit/1"
BAD_RECORD = "Kayıt bütünlüğü doğrulanamadı."
BAD_HISTORY = "Denetim zinciri doğrulanamadı. Olaylar gösterilmedi."


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def elapsed(start):
    return round((time.perf_counter()-start)*1000, 3)


def binding(record):
    """Reference the full local evidence without copying raw data into the log."""
    d, src = record["decision"], record["source"]
    profile = d["inputs"]["profile"]
    versions = {k: src[k] for k in ("kind", "version", "as_of", "content_sha256",
                                    "snapshot_sha256", "aggregation") if k in src}
    if "mapping" in src:
        versions["mapping_sha256"] = _digest(src["mapping"])
    if m := src.get("market"):
        versions["market"] = {k: m[k] for k in (
            "code", "kind", "as_of", "status", "vintage", "observed_on", "published_at",
            "revision", "point_origin", "release_origin", "catalog", "normalization",
            "comparison_rule", "raw_sha256", "normalized_sha256", "context_sha256") if k in m}
    results = d["results"]
    return dict(audit_schema=TRACE, record_id=record["id"], method=d["method"],
                decision_schema=d["schema"], policy_version=profile["version"],
                institution=profile["institution"], profile_sha256=_digest(profile),
                selection_policy=d["selection_policy"], input_sha256=d["input_sha256"],
                decision_sha256=d["decision_sha256"], result_sha256=_digest(results),
                source_sha256=_digest(src), source_versions=versions,
                base_status=results["base_choice"]["status"],
                protected_status=results["protected_choice"]["status"])


def decision_trace(record, started, action, role):
    return dict(**binding(record), validation="calculated", human_action=action, role=role,
                elapsed_ms=elapsed(started), calls=0, input_tokens=0, output_tokens=0,
                model=None, prompt=None, schema=None)


def verify_record(data):
    d = data["decision"]
    if (data["id"] != _digest({k: data[k] for k in ("source", "decision")})
            or d["input_sha256"] != _digest(d["inputs"])
            or d["decision_sha256"] != _digest({k:v for k,v in d.items() if k != "decision_sha256"})):
        raise Invalid(BAD_RECORD)
    if "audit" in data and any(data["audit"][k] != v for k,v in binding(data).items()):
        raise Invalid(BAD_RECORD)
    if link := data["source"].get("derivation"):
        if link["diff_sha256"] != _digest([link["parent_id"], link["diff"]]):
            raise Invalid(BAD_RECORD)
