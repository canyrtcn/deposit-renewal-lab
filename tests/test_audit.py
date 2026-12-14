"""Decision / event isolation, old records, tampering and human changes."""
from contextlib import closing
from dataclasses import replace
from importlib.util import find_spec
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from deposit_renewal.audit import binding
from deposit_renewal.harness import Harness
from deposit_renewal.record import _canonical, _digest
from deposit_renewal.store import Records, evidence
from deposit_renewal.tables import Invalid
from tests.review_matrix import example_record, Fixture, POLICY
from tests.stress_matrix import trials

WEB = all(find_spec(p) for p in ("fastapi", "uvicorn", "pydantic", "ijson"))
if WEB:
    from tests.support import SAMPLE, mapping, serving


class Integrity(unittest.TestCase):
    def test_constraint_oracle(self):
        result = trials()
        self.assertEqual(result["cases"], 6400)
        self.assertEqual(result["outcomes"], 76800)
        self.assertEqual(result["selections"], 12800)
        self.assertGreater(result["unpriced_gaps"], 0)
        self.assertGreater(result["no_feasible"], 0)
        self.assertEqual(result["mismatches"]+result["unsafe"], 0)

    def test_economic_fingerprint_excludes_clocks_and_random_ids(self):
        decision, original = example_record()
        for stamp in ("2025-01-01", "2026-01-01"):
            with patch("deposit_renewal.store.now", return_value=stamp), tempfile.TemporaryDirectory() as folder:
                store = Records(Path(folder)/"runs.sqlite")
                row = evidence(decision, original["source"] | dict(acquired_utc=stamp))
                saved = store.save(row)
                self.assertNotEqual(saved["id"], original["id"])
                for k in ("input_sha256", "decision_sha256", "result_sha256"):
                    self.assertEqual(saved["audit"][k], original["audit"][k])
                self.assertEqual(saved["saved_utc"], stamp)
        self.assertEqual(original["audit"]["result_sha256"], _digest(original["decision"]["results"]))

    def test_legacy_decision_and_events_never_claim_new_attestation(self):
        _, record = example_record()
        record.pop("audit")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"old.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE decisions(id TEXT PRIMARY KEY,saved_utc TEXT,payload TEXT)")
                db.execute("INSERT INTO decisions VALUES(?,?,?)", (record["id"],"old",_canonical(record)))
                db.execute("CREATE TABLE review_events(event_id INTEGER PRIMARY KEY,at_utc TEXT,record_id TEXT,metadata TEXT)")
                db.execute("INSERT INTO review_events VALUES(1,'old',?,'{}')",(record["id"],))
            for _ in range(2):
                records = Records(path)
                old = records.get(record["id"])
                self.assertEqual(old["decision"], record["decision"])
                self.assertEqual(old["audit_seal"], "legacy")
                log = records.audit(old)
                self.assertEqual((log["verified"], log["legacy_unverified"]), (0, 1))

    def test_inner_fingerprints_reject_rehashed_envelope(self):
        for section in ("inputs", "results"):
            _, record = example_record()
            with tempfile.TemporaryDirectory() as folder:
                store = Records(Path(folder)/"runs.sqlite")
                record["decision"][section]["fake"] = "tampered"
                record["id"] = _digest({k:record[k] for k in ("decision","source")})
                with self.assertRaises(Invalid):
                    store.save(record)


@unittest.skipUnless(WEB, "requires web extra")
class AuditHTTP(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = folder/"decisions.db"
        self.adapter = Fixture()
        self.h = Harness(self.adapter, POLICY)
        self.send = self.enterContext(serving(self.db, harness=self.h)).send
        self.demo = self.send("config")["demo"]

    def save(self, req):
        row = self.send("evaluate", req)
        return self.send("decisions", {"request":req,"preview_id":row["id"]})

    def ask(self, row, intent="choice", provider=False):
        return self.send("explain", dict(question=intent, preview_id=row["id"], saved=True, use_provider=provider))

    def draft(self, record):
        a = self.ask(record, "draft")
        return a, dict(preview_id=record["id"], draft_id=a["draft_id"], confirmed=True,
                       diff_sha256=a["audit"]["diff_sha256"])

    def test_switch_profiles_restore_and_policy_version(self):
        runs = [self.save(self.demo | {"profile":p}) for p in ("A","B","B2")]
        expected = [("A","1","s2","s3"), ("B","1","s3",None), ("B","2",None,None)]
        for row, (inst,version,base,common) in zip(runs, expected):
            a = row["audit"]
            self.assertEqual((a["institution"], a["policy_version"]), (inst,version))
            for key, winner in (("base_choice",base), ("protected_choice",common)):
                self.assertEqual(row["decision"]["results"][key]["selected"],winner)
            self.assertEqual(self.ask(row,provider=True)["audit"]["reason"],
                             "accepted" if inst=="A" else "privacy")
        for key in ("input_sha256","decision_sha256","profile_sha256","result_sha256"):
            self.assertEqual(len({r["audit"][key] for r in runs}), 3)
        with serving(self.db, harness=Harness(Fixture(), replace(POLICY,version="other/2"))) as new:
            with patch.dict("deposit_renewal.mapping.PROFILES", {}, clear=True):
                for r in runs:
                    self.assertEqual(new.send("decisions/"+r["id"]+"/export"),r)
                    resp = new.send("explain",dict(question="choice",preview_id=r["id"],saved=True))
                    audit = resp["audit"]
                    self.assertEqual(audit["review_policy"], "other/2")
                    self.assertEqual(audit["decision_sha256"], r["decision"]["decision_sha256"])
                    log = new.send("decisions/"+r["id"]+"/audit")
                    self.assertEqual([e["review_policy"] for e in log["events"]], ["other/2", POLICY.version])
        self.assertEqual(len(self.adapter.sent), 1)

    def test_custom_even_if_identical_and_private_file_cannot_use_provider(self):
        a = self.save(self.demo)
        custom = self.save(self.demo | dict(profile="custom", custom=self.send("config")["profiles"]["A"]))
        self.assertEqual(a["decision"], custom["decision"])
        self.assertNotEqual(a["id"], custom["id"])
        raw = (SAMPLE/"portfolio.json").read_bytes().replace(b"pool", b"customer_12345678901")
        upload = self.send("sources/file?format=json", raw)
        user = self.save(self.demo | dict(mapping=mapping(), dataset=upload["dataset"]))
        for r in (user,custom):
            trace = self.ask(r,provider=True)["audit"]
            self.assertEqual(trace["reason"],"privacy")
            self.assertNotIn("customer_", str(trace))
        self.assertEqual(user["audit"]["source_versions"]["content_sha256"], upload["source"]["content_sha256"])
        self.assertFalse(self.adapter.sent)

    def test_market_and_review_metadata_export_pagination(self):
        code = "TP.TRYTAS.MT02"
        source = self.send("market/file?code="+code, (SAMPLE/"market.tr.csv").read_bytes())
        for ts, revision in (("2026-12-10T15:00+03:00",1),("2026-12-12T10:00+03:00",2)):
            row = self.save(self.demo | dict(market=dict(code=code, dataset=source["dataset"], as_of=ts)))
            trace = self.ask(row,provider=True)["audit"]
            for key,value in binding(row).items():
                self.assertEqual(trace[key],value)
                self.assertEqual(row["audit"][key],value)
            self.assertEqual(trace["source_versions"]["market"]["revision"], revision)
            self.assertEqual(trace["calls"], 0)
            self.assertEqual(trace["validation"], "fallback")
            self.assertEqual(trace["calls_remaining"], POLICY.calls)
            self.assertGreaterEqual(trace["review_ms"], trace["elapsed_ms"])
            path = "decisions/"+row["id"]
            latest = self.ask(row,"stress")["audit"]
            page = self.send(path+"/audit?limit=1")
            older = self.send(path+"/audit?limit=1&offset=1")
            self.assertEqual(page["verified"], 2)
            self.assertEqual(page["events"], [latest])
            self.assertEqual(older["events"], [trace])
            self.assertEqual(latest["previous_sha256"], trace["event_sha256"])
            self.assertEqual(self.send(path+"/export"),row)
            self.send(path+"/audit?limit=31",status=422)

    def test_dismiss_and_approval_bind_exact_proposal_without_draft_secret(self):
        original = self.save(self.demo)
        a, req = self.draft(original)
        self.send("stresses/dismiss",dict(draft_id=req["draft_id"]))
        self.send("stresses/approve",req,status=409)
        b, req = self.draft(original)
        self.assertNotEqual(a["draft_id"],b["draft_id"])
        self.assertEqual(a["audit"]["decision_sha256"],b["audit"]["decision_sha256"])
        child = self.send("stresses/approve",req)
        self.assertEqual(child["audit"]["human_action"],"approve_stress")
        self.assertEqual(child["audit"]["proposal_sha256"],b["audit"]["event_sha256"])
        self.assertEqual(child["source"]["derivation"]["diff_sha256"],b["audit"]["diff_sha256"])
        parent = self.send("decisions/"+original["id"]+"/audit")
        log = self.send("decisions/"+child["id"]+"/audit")
        self.assertEqual(parent["events"][1]["event"],"dismissed")
        self.assertEqual(parent["events"][1]["proposal_id"],a["audit"]["event_id"])
        self.assertEqual(parent["approved_children"], {str(b["audit"]["event_id"]):child["id"]})
        self.assertEqual(log["events"][0]["proposal_id"],b["audit"]["event_id"])
        self.assertEqual(log["events"][0]["record_id"],child["id"])
        self.assertNotIn(req["draft_id"],str([child,parent,log]))
        self.assertEqual(self.send("decisions/"+original["id"]),original)

    def test_tamper_timestamp_or_audit_payload_blocked(self):
        for method in ("timestamp","metadata"):
            r = self.save(self.demo | dict(profile="A" if method=="timestamp" else "B"))
            with closing(sqlite3.connect(self.db)) as db, db:
                if method=="timestamp":
                    db.execute("UPDATE decisions SET saved_utc='changed' WHERE id=?", (r["id"],))
                else:
                    body = json.loads(db.execute("SELECT payload FROM decisions WHERE id=?",(r["id"],)).fetchone()[0])
                    body["audit"]["human_action"]="forged"
                    db.execute("UPDATE decisions SET payload=? WHERE id=?", (_canonical(body), r["id"]))
            self.send("decisions/"+r["id"]+"/export",status=422)
            self.send("explain",dict(saved=True, preview_id=r["id"],question="choice"),status=422)

    def test_tamper_event_edit_removal_and_reordering_detected(self):
        for profile, edit in (("A","UPDATE review_events SET at_utc='other' WHERE event_id=?"),
                              ("B","DELETE FROM review_events WHERE event_id=?"),
                              ("B2","UPDATE review_events SET event_id=event_id+100 WHERE event_id=?")):
            row = self.save(self.demo | dict(profile=profile))
            item = self.ask(row)["audit"]
            self.ask(row, "stress")
            with closing(sqlite3.connect(self.db)) as db, db:
                db.execute(edit,(item["event_id"],))
            self.send("decisions/"+row["id"]+"/audit?limit=1",status=422)

    def test_deleted_decision_or_extra_payload_is_detected(self):
        for profile in ("A", "B"):
            row = self.save(self.demo | dict(profile=profile))
            key = row["id"]
            with closing(sqlite3.connect(self.db)) as db, db:
                if profile == "A":
                    db.execute("DELETE FROM decisions WHERE id=?", (key,))
                else:
                    raw = db.execute("SELECT payload FROM decisions WHERE id=?", (key,)).fetchone()[0]
                    db.execute("UPDATE decisions SET payload=? WHERE id=?",
                               (_canonical(json.loads(raw) | {"extra":True}), key))
            self.send("decisions/"+key,status=422)

    def test_draft_tamper_rolls_back_and_storage_failure_atomic(self):
        row = self.save(self.demo)
        a, req = self.draft(row)
        with patch.object(Records, "_log", side_effect=sqlite3.OperationalError()):
            self.send("stresses/approve",req,status=503)
        self.assertEqual(len(self.send("decisions")),1)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE review_events SET metadata='{}' WHERE event_id=?", (a["audit"]["event_id"],))
        self.send("stresses/approve",req,status=422)
        self.assertEqual(len(self.send("decisions")),1)
        self.send("decisions/"+row["id"]+"/audit",status=422)
