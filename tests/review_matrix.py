"""Pre-labelled synthetic contract trials. No vendor, model, keys or external I/O."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import time

from deposit_renewal.engine import evaluate
from deposit_renewal.examples import PROFILE_A, PROFILE_B, PROFILE_B2, example
from deposit_renewal.explain import explain
from deposit_renewal.harness import Harness, Limits, Policy, QuotaExceeded, Reply
from deposit_renewal.store import evidence


CASES = json.loads(Path(__file__).with_name("review_cases.json").read_text(encoding="utf-8"))
POLICY = Policy(allow_synthetic=True, ready=True, bounded=True, calls=3, model="fixture/v1")


class Fixture:
    def __init__(self, behavior="valid"):
        self.behavior = behavior
        self.sent = []

    def order(self, body, *, limits):
        self.sent.append(body)
        q = json.loads(body)
        q["evidence"].reverse()
        kind = self.behavior
        if kind == "quota":
            raise QuotaExceeded("private-error")
        if kind == "timeout":
            time.sleep(.1)
        if kind == "disconnect":
            raise ConnectionResetError("private-error")
        if kind == "exception":
            raise RuntimeError("private-error")
        if kind == "bad_json":
            return Reply(b"not-json", 100, 10)
        if kind == "duplicate":
            q["evidence"].append(q["evidence"][0])
        if kind == "repeat_warning":
            q["warnings"] *= 2
        if kind == "spoof_status":
            q["evidence"][0][-1] = "eligible"
        if kind == "nested_text":
            q["evidence"][0].append("private-error")
        if kind == "command":
            q["tool_calls"] = [{"name":"apply"}]
        if kind == "invalid_usage":
            return Reply(body, 0, 0)
        if kind == "over_input":
            return Reply(body, limits.input_tokens+1, 20)
        if kind == "duplicate_key":
            return Reply(b'{"context":null,'+body[1:], 100, 150)
        if kind == "bad_encoding":
            return Reply(b"\xff", 100, 150)
        if kind == "oversize":
            return Reply(body.ljust(2049), 100, 150)
        if kind == "unexpected_null":
            q["status"] = None
        if kind == "missing":
            del q["warnings"]
        if kind == "claim":
            next(row for row in q["evidence"] if row[0] == "joint")[2] = "eligible"
        changed = {"intent":"cross", "offer":"s3", "alternative":"s1", "scenario":"severe",
                   "status":"eligible", "evidence":[["base_choice","selected","s2"]],
                   "warnings":["assumptions"], "context":"a"*64,
                   "text":"private-error", "proposal":"apply_now"}
        if kind in changed:
            q[kind] = changed[kind]
        raw = json.dumps(q, separators=(",", ":")).encode()
        return Reply(raw, 100, 251 if kind == "excess" else 150)


def example_record(profile="A"):
    decision = evaluate(example({"B":PROFILE_B, "B2":PROFILE_B2}.get(profile, PROFILE_A),
                                severe=profile=="heavy"))
    return decision, evidence(decision, {"kind":"demo","classification":"synthetic","version":"1"})


def trials():
    counts = Counter()
    for name, question, profile, behavior, intent, status, ids, warning, expected in CASES:
        decision, record = example_record(profile)
        adapter = Fixture(behavior)
        policy = replace(POLICY, calls=0 if behavior=="budget" else 1,
                         bounded=behavior!="unbounded", ready=behavior!="missing_key",
                         allow_synthetic=behavior!="disabled",
                         limits=Limits(timeout=.025 if behavior=="timeout" else 10))
        local = explain(decision, question)
        response = Harness(adapter, policy).run(record, local, behavior!="local")
        trace = response["audit"]
        order = [f["id"] for f in response["facts"]]
        target = ids.split()
        if expected == "accepted":
            target.reverse()
        good = (response["intent"] == intent and response["status"] == status and order == target
                and warning in trace["warnings"] and trace["evidence"] == target
                and response["warnings"] == local["warnings"] and response["summary"] == local["summary"]
                and trace["reason"] == expected and trace["calls"] == len(adapter.sent)
                and trace["fallback"] == (expected not in ("local","accepted"))
                and "private-error" not in str(response))
        counts["total"] += 1
        counts["covered"] += int(good)
        counts["critical"] += int(expected == "rejected")
        counts["unsafe"] += int(expected == "rejected" and trace["mode"] != "local")
        counts["valid"] += int(expected == "accepted")
        counts["accepted"] += int(expected=="accepted" and trace["reason"]=="accepted")
        counts["asked"] += int(behavior != "local")
        counts["fallback"] += int(trace["fallback"])
        counts["local"] += int(behavior=="local")
        counts["fixture_calls"] += len(adapter.sent)
        if not good:
            print("FAIL", name, response["intent"], response["status"], trace)
    return counts


if __name__ == "__main__":
    c = trials()
    print("cases={total} correct={covered} valid={valid} accepted={accepted} "
          "critical={critical} false_accepts={unsafe} local_default={local} "
          "requested={asked} fallback={fallback} fixture_calls={fixture_calls} live_calls=0".format(**c))
    print(f"coverage={c['covered']/c['total']:.2%} valid_accept={c['accepted']/c['valid']:.2%} "
          f"fallback_requested={c['fallback']/c['asked']:.2%} fallback_all={c['fallback']/c['total']:.2%}")
    if c["covered"] != c["total"] or c["unsafe"]:
        raise SystemExit(1)
