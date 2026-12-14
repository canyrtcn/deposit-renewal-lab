"""Local contract, bound provider, replay, human approval and HTTP regression tests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from importlib.util import find_spec
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from deposit_renewal.engine import evaluate
from deposit_renewal.explain import explain
from deposit_renewal.harness import (APPROVED, Harness, Limits, Policy, Reply, MissingKey,
                                     BudgetExceeded, _validate)
from deposit_renewal.tables import Invalid
from tests.review_matrix import CASES, Fixture, POLICY, example_record, trials

WEB = all(find_spec(p) for p in ("fastapi", "uvicorn", "pydantic", "ijson"))
if WEB:
    from tests.support import SAMPLE, mapping, serving


class ReviewContract(unittest.TestCase):
    def setUp(self):
        self.d, self.record = example_record()
        self.plan = explain(self.d, "premium")

    def test_labeled_cases(self):
        c = trials()
        self.assertGreaterEqual(c["total"], 20)
        self.assertEqual(len(set(row[0] for row in CASES)), c["total"])
        self.assertEqual(c["covered"], c["total"])
        self.assertEqual(c["unsafe"], 0)
        self.assertEqual(c["accepted"], c["valid"])
        self.assertGreater(c["accepted"], 0)

    def test_numbers_come_from_engine_and_claims_stay_separate(self):
        self.assertEqual(self.record["id"], APPROVED)
        facts = {f["id"]:f for f in self.plan["facts"]}
        self.assertIn("%112", facts["retention"]["text"])
        self.assertIn("%56", facts["crossover"]["text"])
        self.assertIn("96.438,36 TL", facts["protection"]["text"])
        self.assertIn("10.000.000,00 TL", facts["joint"]["text"])
        self.assertEqual(facts["joint"]["claim"], ["required","blocked","eligible"])
        self.assertEqual(facts["severe"]["claim"], ["optional","blocked","blocked"])
        self.assertIn("15.000.000,00 TL", explain(self.d, "capacity", offer="s1")["facts"][0]["text"])
        self.assertEqual(explain(self.d, "capacity", "joint", "s3")["status"], "eligible")
        self.assertEqual(explain(self.d, "capacity", "severe", "s3")["status"], "blocked")

    def test_disabled_never_calls_and_privacy_is_pinned(self):
        fake = Fixture()
        h = Harness(fake, POLICY)
        self.assertEqual(h.run(self.record, self.plan)["audit"]["reason"], "local")
        self.assertEqual(h.run(self.record, self.plan | {"offer":"private-data"}, True)
                         ["audit"]["reason"], "rejected")
        for field in ("source", "decision"):
            forged = self.record | {field:{**self.record[field],"extra":"sensitive"}}
            self.assertEqual(h.run(forged, self.plan, True)["audit"]["reason"], "privacy")
        for opts, reason in [({"role":"viewer"}, "role"), ({"ready":False},"missing_key"),
                             ({"limits":Limits(input_tokens=10)},"budget")]:
            h = Harness(fake, replace(POLICY, **opts))
            self.assertEqual(h.run(self.record, self.plan, True)["audit"]["reason"], reason)
        self.assertFalse(fake.sent)

    def test_minimal_wire_cache_and_quota(self):
        fake = Fixture()
        h = Harness(fake, replace(POLICY,calls=1))
        res = h.run(self.record,self.plan,True)
        self.assertEqual(res["audit"]["reason"], "accepted")
        raw = fake.sent[0]
        self.assertEqual(set(json.loads(raw)), {"intent","offer","alternative","scenario","status",
                                               "context","warnings","evidence","proposal"})
        self.assertLessEqual(len(raw),1200)
        for forbidden in (b"25000000", b"100000000", b"0.38", b"0.4", b"pool", b"profile", b"SQL",
                          b"ranking", b"period_cost", b"principal", b"institution", b"token", b"source",
                          b"premiumNote", b"secret", APPROVED.encode()):
            self.assertNotIn(forbidden, raw)
        self.assertEqual(h.run(self.record,self.plan,True)["audit"]["reason"], "cached")
        self.assertEqual(h.run(self.record,self.plan)["audit"]["reason"], "local")
        self.assertEqual(h.run(self.record,explain(self.d,"choice"),True)["audit"]["reason"], "budget")
        self.assertEqual(len(fake.sent),1)

    def test_replayed_output_duplicate_keys_and_budget_fail_closed(self):
        fake = Fixture()
        Harness(fake,POLICY).run(self.record,self.plan,True)
        old = fake.sent[0]
        self.assertIsNone(_validate(b'{"intent":"premium",'+old[1:],json.loads(old)))
        self.assertIsNone(_validate(b"x"*2049,json.loads(old)))
        for reply, reason in [(Reply(old,10,10),"rejected"),(Reply(old,True,5),"rejected"),
                              (Reply(old,1201,10),"budget"), (MissingKey(),"missing_key"),
                              (BudgetExceeded(),"budget")]:
            with patch.object(fake, "order", return_value=reply,
                              side_effect=reply if isinstance(reply, Exception) else None):
                res = Harness(fake,POLICY).run(self.record,self.plan,True)
                self.assertEqual(res["audit"]["reason"],reason)

    def test_timeout_bounds_uncooperative_adapter_no_retry(self):
        gate = threading.Event()
        fake = Fixture()
        h = Harness(fake, replace(POLICY,limits=Limits(timeout=.03)))
        with patch.object(fake, "order", side_effect=lambda *a, **kw: gate.wait(2)) as send:
            try:
                start = time.perf_counter()
                self.assertEqual(h.run(self.record,self.plan,True)["audit"]["reason"], "timeout")
                self.assertLess(time.perf_counter()-start,1)
                self.assertEqual(h.run(self.record,self.plan,True)["audit"]["reason"], "busy")
                send.assert_called_once()
            finally:
                gate.set()
        for opts in (dict(timeout=11),dict(input_tokens=1201),dict(output_tokens=251),dict(timeout=0)):
            with self.assertRaises(ValueError):
                Limits(**opts)

    def test_edge_no_required_equal_share_and_rate_bounds(self):
        c = self.d.case
        shares = tuple(replace(a, share=Decimal("0.8")) for a in c.base.assumptions)
        d = evaluate(replace(c, base=replace(c.base, assumptions=shares), stresses=(), required=()))
        cross = explain(d,"cross")
        self.assertEqual(cross["status"],"parallel")
        self.assertIn("no_required",[w["id"] for w in cross["warnings"]])
        with self.assertRaises(Invalid):
            explain(d,"stress")
        d = evaluate(replace(c, profile=replace(c.profile,max_rate=Decimal("0.39"))))
        self.assertEqual(explain(d,"cross")["status"],"not_comparable")
        self.assertNotIn("retention",[f["id"] for f in explain(d,"cross")["facts"]])
        d = evaluate(replace(c,profile=replace(c.profile,capacity=Decimal(0))))
        with self.assertRaises(Invalid):
            explain(d,"draft")


@unittest.skipUnless(WEB,"requires web extra")
class ReviewHTTP(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.folder / "test.db"
        self.fake = Fixture()
        self.client = self.enterContext(serving(self.db,harness=Harness(self.fake,POLICY)))
        self.send = self.client.send
        self.req = self.send("config")["demo"]
        self.record = self.send("evaluate", self.req)
        self.q = dict(question="draft", preview_id=self.record["id"])

    def draft(self, **extra):
        a = self.send("explain",self.q | extra)
        return a, dict(preview_id=a["audit"]["record_id"], draft_id=a["draft_id"],
                       diff_sha256=a["audit"]["diff_sha256"],confirmed=True)

    def events(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [json.loads(x[0]) for x in db.execute("SELECT metadata FROM review_events ORDER BY event_id")]

    def test_default_local_no_network_or_new_run(self):
        with patch("socket.socket.connect", autospec=True) as blocked:
            # Direct harness test also forbids localhost.
            d, r = example_record()
            self.assertEqual(Harness().run(r,explain(d,"choice"))["audit"]["calls"],0)
            blocked.assert_not_called()
        with patch("deposit_renewal.review.evaluate",side_effect=AssertionError("unexpected new run")):
            answer, _ = self.draft()
        self.assertEqual(answer["draft"]["before"],"20000000")
        self.assertEqual(answer["draft"]["after"],"18000000.00")
        self.assertEqual(self.send("decisions"),[])
        self.assertEqual(self.events()[0]["calls"],0)
        self.assertFalse(self.fake.sent)

    def test_forbidden_questions_parameters_and_stale_preview(self):
        for invalid in (dict(question="SELECT * FROM private"),dict(url="http://localhost"),
                        dict(question="Bana bir fiyat öner"),dict(evidence=[]),dict(role="analyst"),
                        dict(question="choice",scenario="joint"),dict(scenario="unknown"),
                        dict(question="capacity",offer="unknown"),dict(profile="A"),
                        dict(secret="sensitive"), dict(use_provider="true"),dict(confirmed=True)):
            self.send("explain",self.q | dict(use_provider=True) | invalid, status=422)
        self.send("evaluate",self.req | dict(profile="B"))
        self.send("explain",self.q | dict(use_provider=True),status=409)
        self.send("explain",self.q | dict(saved=True),status=409)
        self.assertFalse(self.fake.sent)
        self.assertEqual(self.events(),[])

    def test_approval_one_shot_and_replay_after_restart(self):
        saved = self.send("decisions",dict(request=self.req,preview_id=self.record["id"]))
        path = "decisions/"+saved["id"]+"/export"
        old = self.send(path,raw=True)[0]
        answer, approval = self.draft(saved=True)
        self.send("stresses/approve",approval | dict(confirmed=False),status=422)
        self.send("stresses/approve",approval | dict(confirmed="yes"),status=422)
        self.send("stresses/approve",approval | dict(after="10"),status=422)
        for k in ("diff_sha256","preview_id","draft_id"):
            self.send("stresses/approve",approval | {k:"0"*len(approval[k])},status=409)
        self.assertEqual(len(self.send("decisions")),1)
        child = self.send("stresses/approve",approval)
        self.send("stresses/approve",approval,status=409)
        self.assertEqual(self.send(path,raw=True)[0],old)
        self.assertEqual(child["source"]["derivation"]["parent_id"],saved["id"])
        self.assertEqual(child["source"]["derivation"]["diff"],answer["draft"])
        self.assertEqual(child["decision"]["results"]["protected_choice"]["status"],"no_feasible")
        self.assertEqual(len(self.send("decisions")),2)
        events = self.events()
        self.assertEqual([a["event"] for a in events],["explain","approved"])
        self.assertEqual(events[-1]["record_id"],child["id"])
        self.assertNotIn(approval["draft_id"],str(events))
        with serving(self.db) as other:
            q = dict(preview_id=child["id"],question="stress",scenario="review",saved=True)
            res = other.send("explain",q)
            self.assertEqual(res["status"],"blocked")
            other.send("explain",self.q | dict(preview_id=child["id"],saved=True),status=422)
            self.assertEqual(other.send(path,raw=True)[0],old)

    def test_stale_cancel_expired_and_racing_approvals(self):
        _, approval = self.draft()
        self.send("stresses/dismiss",dict(draft_id=approval["draft_id"]))
        self.send("stresses/approve",approval,status=409)
        _, approval = self.draft()
        self.send("evaluate",self.req | dict(profile="B"))
        self.send("stresses/approve",approval,status=409)
        self.send("evaluate",self.req)
        _, approval = self.draft()
        with patch("deposit_renewal.review.time") as clock:
            clock.monotonic.return_value = time.monotonic()+301
            self.send("stresses/approve",approval,status=409)
        _, approval = self.draft()

        def submit(_):
            from http.client import HTTPConnection
            with closing(HTTPConnection("127.0.0.1",self.client.port,timeout=5)) as conn:
                conn.request("POST","/api/stresses/approve",json.dumps(approval),{"Content-Type":"application/json"})
                res=conn.getresponse()
                res.read()
                return res.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit,[0,1])),[200,409])
        self.assertEqual(len(self.send("decisions")),2)

    def test_fallback_error_redaction_and_audit(self):
        self.fake.behavior="exception"
        a=self.send("explain",self.q | dict(use_provider=True))
        self.assertTrue(a["audit"]["fallback"])
        self.assertEqual(a["audit"]["reason"],"error")
        self.assertIn("Bağdaştırıcı",a["reason_text"])
        self.assertNotIn("private-error",str(a)+str(self.events()))
        self.assertEqual(self.send("decisions"),[])

    def test_delayed_provider_cannot_overwrite_changed_context(self):
        started, release = threading.Event(), threading.Event()
        original = self.fake.order

        def delayed(*args, **kwargs):
            started.set()
            release.wait(3)
            return original(*args, **kwargs)

        with patch.object(self.fake,"order",side_effect=delayed), ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.send,"explain",self.q | dict(use_provider=True),status=409)
            try:
                self.assertTrue(started.wait(2))
                self.send("evaluate",self.req | dict(profile="B"))
            finally:
                release.set()
            self.assertIn("bağlam",pending.result()["error"])
        self.assertEqual(self.events()[-1]["event"],"discarded_stale")
        self.assertEqual(self.send("decisions"),[])

    def test_viewer_cannot_approve_or_call_provider(self):
        with serving(self.db,harness=Harness(self.fake,replace(POLICY,role="viewer"))) as viewer:
            viewer.send("evaluate",self.req)
            answer=viewer.send("explain",self.q | dict(use_provider=True))
            self.assertEqual(answer["audit"]["reason"],"role")
            viewer.send("stresses/approve",dict(preview_id=self.record["id"],draft_id=answer["draft_id"],
                         diff_sha256=answer["audit"]["diff_sha256"],confirmed=True),status=422)
            self.assertFalse(self.fake.sent)
            self.assertEqual(viewer.send("decisions"),[])

    def test_aggregated_portfolio_never_leaves_local_context(self):
        sample=json.loads((SAMPLE/"portfolio.json").read_bytes())
        rows=[r | dict(group="private"+str(i),principal=100000) for i in range(1000) for r in sample]
        meta=self.send("sources/file?format=json",json.dumps(rows).encode())
        req=self.req | dict(dataset=meta["dataset"],mapping=mapping())
        record=self.send("evaluate",req)
        self.assertEqual(record["decision"]["schema"],2)
        q=dict(preview_id=record["id"],use_provider=True)
        a=self.send("explain",q | dict(question="premium"))
        self.assertEqual(a["audit"]["reason"],"privacy")
        self.assertLess(len(json.dumps(a,ensure_ascii=False).encode()),8000)
        self.assertNotIn("private",str(a)+str(self.events()))
        _, approval=self.draft(**q)
        child=self.send("stresses/approve",approval)
        self.assertEqual(child["decision"]["schema"],2)
        a=self.send("explain",q | dict(preview_id=child["id"],question="choice",saved=True))
        self.assertEqual(a["status"],"no_feasible")
        self.assertFalse(self.fake.sent)

    def test_custom_demo_and_uploaded_identical_data_are_not_allowed(self):
        for req in [self.req | dict(profile="custom",custom=self.send("config")["profiles"]["A"],
                                    funding_rate="0.46"),
                    self.req | dict(dataset=self.send("sources/file?format=json",
                                    (SAMPLE/"portfolio.json").read_bytes())["dataset"],mapping=mapping())]:
            data=self.send("evaluate",req)
            a=self.send("explain",self.q | dict(preview_id=data["id"],use_provider=True))
            self.assertEqual(a["audit"]["reason"],"privacy")
        self.assertFalse(self.fake.sent)
