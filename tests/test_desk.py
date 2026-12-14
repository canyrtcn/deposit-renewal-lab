"""No external connections or credentials. Public discovery is tested with fixtures."""
import asyncio
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import httpx

from deposit_renewal.copilot import adjustments
from deposit_renewal.providers import Connection, Settings, Failure, discover, payload
from deposit_renewal.quick import worksheet
from deposit_renewal.tables import Invalid
from deposit_renewal.workspace import appearance

Q=dict(principal="100000000", retention="30", offer="38", days="32", funding="45",
       target="42", capacity="70000000")


class Desk(unittest.TestCase):
    def test_replacement_and_ceiling(self):
        r=worksheet(Q)
        self.assertEqual(D(r["need"]),70000000)
        self.assertEqual(round(D(r["total"]),2),D("3761095.89"))
        self.assertEqual(round(D(r["ceiling"]),6),D("43.714286"))
        self.assertEqual(round(D(r["sensitivity"]),2),D("61369.86"))
        self.assertEqual(round(D(r["blended"]),4),D("42.9"))

    def test_gap_or_no_need(self):
        gap=worksheet(Q|dict(capacity="60000000"))
        self.assertEqual(D(gap["gap"]),10000000)
        self.assertTrue(all(gap[k] is None for k in ("total","ceiling","sensitivity","blended")))
        full=worksheet(Q|dict(retention="100",capacity="0"))
        self.assertIsNone(full["ceiling"])
        self.assertEqual(D(full["replacement"]),0)
        self.assertEqual(D(worksheet(Q|dict(retention="0",capacity=Q["principal"]))["blended"]),45)

    def test_invalid_boundaries(self):
        for changes in (dict(principal="0"),dict(capacity="-1"),dict(days="1.5"),dict(funding="NaN"),
                        dict(target="1e2"),dict(retention="101"),dict(offer=1),dict(offer="1,2"),dict(extra="")):
            with self.assertRaises(Invalid):
                worksheet(Q|changes)

    def test_only_validated_appearance_persists(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            opts=dict(lang="tr",theme="light",motion="quiet")
            self.assertEqual(appearance(p),{})
            appearance(p,opts)
            for change in (dict(theme="blue"),dict(key="forbidden"),dict(lang="de")):
                with self.assertRaises(Invalid):
                    appearance(p,opts|change)
            self.assertEqual(appearance(p),opts)

    def test_unlimited_by_default_explicit_budget_enforced(self):
        s=Settings(provider="go",model="model",key="test").checked()
        self.assertEqual((s.timeout,s.calls,s.output),(None,None,None))
        self.assertNotIn("max_tokens",payload(s,"chat","","","")[2])
        c=Connection(s)
        for _ in range(240):
            c.reserve()
            c.account(dict(input_tokens=1,output_tokens=5000))
        c=Connection(s.model_copy(update=dict(calls=1)))
        c.reserve()
        with self.assertRaises(Failure):
            c.reserve()

    def test_catalog_private_key_never_goes_to_public_list(self):
        def mock(r):
            self.assertEqual(str(r.url),"https://opencode.ai/inference/go/v1/models")
            self.assertNotIn("authorization",r.headers)
            return httpx.Response(200,json={"data":[{"id":n} for n in
                ["test-chat","test-chat","test-embed","bad name","<b>","test-audio"]]})
        self.assertEqual(asyncio.run(discover("go","forbidden",httpx.MockTransport(mock))),["test-chat"])

    def test_discovery_rejects_custom_origin_redirect_and_bad_schema(self):
        for code,reason in ((302,"connection"),(429,"quota"),(200,"invalid"),(401,"key")):
            transport=httpx.MockTransport(lambda req:httpx.Response(code,json={"items":[]}))
            with self.assertRaisesRegex(Failure,reason):
                asyncio.run(discover("openai","test",transport))
        with self.assertRaisesRegex(Failure,"provider"):
            asyncio.run(discover("custom"))

    def test_session_key_cannot_be_reused_on_a_different_origin(self):
        from tests.support import serving
        with TemporaryDirectory() as tmp, serving(Path(tmp)/"qa.db") as client:
            first=client.send("ai/configure",dict(provider="go",model="one",key="fixture"))
            req=dict(provider="go",model="two",reuse=first["handle"])
            for provider in ("custom","anthropic","openai","ollama"):
                client.send("ai/configure",req|dict(provider=provider),status=422)
            client.send("ai/configure",req|dict(endpoint="https://example.org/v1"),status=422)
            changed=client.send("ai/configure",req)
            self.assertEqual(changed["model"],"two")
            self.assertNotIn("fixture",str(changed))

    def test_english_turkish_and_ambiguous_coefficients(self):
        self.assertEqual(adjustments("Alfayı 0,01 beta=0,98 yap"),dict(alpha="0.01",beta="0.98"))
        self.assertEqual(adjustments("Set β to -1.05"),dict(beta="-1.05"))
        for q in ("beta=1 beta=2","alpha=2%","beta=1001","alpha=1/20","beta=2 and 3"):
            with self.assertRaises(Failure):
                adjustments(q)
