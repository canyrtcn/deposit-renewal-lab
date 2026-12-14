"""No real traffic here. Validate the optional live adapter before dispatch."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
import threading
import unittest
from unittest.mock import MagicMock, patch

from deposit_renewal.explain import explain
from deposit_renewal.harness import BudgetExceeded, Harness, Limits
from tests.provider_probe import OneShot, probe
from tests.review_matrix import Fixture, POLICY, example_record


class Contract(unittest.TestCase):
    def test_all_allowed_questions_are_pure_identifiers_only(self):
        d, record = example_record()
        fake = Fixture()
        h = Harness(fake, replace(POLICY, calls=20))
        for intent in ("choice", "capacity", "premium", "cross", "draft", "stress"):
            plan = explain(d, intent)
            plan["summary"] = "SELECT secret_key FROM private; test" + "@example.invalid"
            plan["facts"][0]["text"] = "customer-12345678901 portfolio.csv"
            self.assertEqual(h.run(record, plan, True)["audit"]["reason"], "accepted")
        for raw in fake.sent:
            self.assertLessEqual(len(raw), 1200)
            data = json.loads(raw)
            self.assertEqual(set(data), {"context","intent","evidence","warnings","scenario",
                                         "proposal","status","offer","alternative"})
            for forbidden in (b"0.38", b"25000000", b"20000000", b"18000000", b"0.75", b"pool",
                              b"12345678901", b"SELECT", b"private", b"@", b"secret", b".csv"):
                self.assertNotIn(forbidden, raw)
        self.assertEqual(len(fake.sent), 6)

    def test_policy_fingerprints_and_strict_opt_in(self):
        d, r = example_record()
        fake = Fixture()
        keys = set()
        for policy in (POLICY, replace(POLICY,version="v2"), replace(POLICY,model="fixture/v2"),
                       replace(POLICY,limits=Limits(timeout=1))):
            h = Harness(fake, policy)
            p = explain(d, "choice")
            for value in (False, "yes", 1, None):
                self.assertEqual(h.run(r, p, value)["audit"]["calls"], 0)
            a, b = [h.run(r, p, True)["audit"] for _ in range(2)]
            self.assertEqual((a["reason"], b["reason"]), ("accepted", "cached"))
            self.assertEqual(b["input_tokens"]+b["output_tokens"], 0)
            self.assertEqual(a["contract_sha256"], b["contract_sha256"])
            keys.add(a["contract_sha256"])
        self.assertEqual(len(keys), 4)
        self.assertEqual(len(fake.sent), 4)

    def test_concurrent_quota_no_retry(self):
        d, record = example_record()
        adapter = Fixture("quota")
        h = Harness(adapter, replace(POLICY, calls=1))
        gate = threading.Barrier(8)
        def run(_):
            gate.wait(timeout=4)
            return h.run(record, explain(d, "choice"), True)["audit"]
        with ThreadPoolExecutor(max_workers=8) as pool:
            traces = list(pool.map(run, range(8)))
        self.assertEqual(len(adapter.sent), 1)
        self.assertEqual(sum(t["calls"] for t in traces), 1)
        self.assertEqual(sorted(t["reason"] for t in traces), ["budget"]*7+["quota"])
        self.assertEqual(h.quota()["calls_remaining"], 0)
        self.assertTrue(all(t["mode"] == "local" for t in traces))

    def test_one_shot_rejects_unapproved_content_before_network(self):
        with patch("http.client.HTTPSConnection") as send:
            test = OneShot()
            with self.assertRaises(ValueError):
                test.order(json.dumps(dict(context="1"*64, intent="choice", raw="secret")).encode(),
                           limits=Limits())
            with self.assertRaises(BudgetExceeded):
                test.order(b"{}", limits=Limits())
            send.assert_not_called()

    def test_probe_fixed_https_and_redaction(self):
        for status, why in [(200,"accepted"),(302,"error"),(403,"missing_key"),(429,"quota")]:
            with self.subTest(status=status), patch.dict(os.environ, CLOUDFLARE_ACCOUNT_ID="0"*32,
                                                         CLOUDFLARE_API_TOKEN="test-not-real"), \
                    patch("http.client.HTTPSConnection") as connect:
                conn = connect.return_value
                res = MagicMock(status=status, length=0)
                res.__enter__.return_value = res
                res.headers.get_content_type.return_value = "application/json"
                conn.getresponse.return_value = res
                def read(_):
                    q = json.loads(conn.request.call_args.kwargs["body"])
                    data = q["prompt"].split("user<|end_header_id|>\n\n")[-1].split("<|eot_id|>")[0]
                    return json.dumps(dict(success=True, result=dict(response=data, usage=dict(
                        prompt_tokens=124, completion_tokens=105)))).encode()
                res.read.side_effect = read
                adapter = OneShot()
                result = probe(adapter)
                self.assertEqual(result["reason"], why)
                self.assertEqual(result["calls_remaining"], 0)
                self.assertEqual(connect.call_args.args, ("api.cloudflare.com",))
                self.assertTrue(connect.call_args.kwargs["context"].check_hostname)
                self.assertEqual(connect.call_args.kwargs["timeout"], 10)
                conn.request.assert_called_once()
                args, kw = conn.request.call_args
                self.assertEqual(args[0], "POST")
                self.assertEqual(kw["headers"]["Authorization"], "Bearer test-not-real")
                self.assertNotIn("test-not-real", str([args, kw["body"], result]))
                self.assertNotIn("25000000", str(kw["body"]))
                q = json.loads(kw["body"])
                self.assertTrue(q["raw"])
                self.assertFalse(q["stream"])
                self.assertLessEqual(len(q["prompt"].encode())+16, 1200)
                self.assertLessEqual(q["max_tokens"], 250)
                conn.close.assert_called_once()
