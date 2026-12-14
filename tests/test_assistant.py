"""End-to-end assistant actions on a disposable local database and synthetic providers."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from deposit_renewal.commands import parse_action
from deposit_renewal.providers import Failure
from deposit_renewal.vault import Vault
from tests.support import serving
from tests.test_copilot import query, read
from tests.test_go_chat import response, ok_response

SAMPLE = ("Vadesi dolan tutarımız 200 milyon lira işte yenilinen miktar 120 milyon lira "
          "işte ikame fon 80 milyon lira. ondan sonra işte bu %35 teklif de ne kadar oluyor, "
          "%38 de ne kadar oluyor %40 da ne kadar oluyor")
COSTS = ["6838356.16", "7153972.60", "7364383.56"]


class Workbench(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = []
        self.responder = self.selected

        def mock(req):
            self.calls.append(json.loads(req.content))
            return self.responder(req)

        def setup(app):
            app.state.copilot.transport=httpx.MockTransport(mock)

        self.client = self.enterContext(serving(self.home/"qa.db", configure=setup))
        self.req = self.client.send("config")["initial_request"]
        self.record = self.client.send("evaluate",self.req)
        self.handle = ""

    def connect(self):
        self.handle = self.client.send("ai/configure",dict(provider="go",key="fixture-only",model="deepseek-v4.1-flash"))["handle"]

    def selected(self,req):
        body=self.calls[-1]
        self.assertEqual(len(body["tools"]),1)
        fn=body["tools"][0]["function"]
        self.assertEqual(body["tool_choice"]["function"]["name"],fn["name"])
        return response(fn["name"],fn["parameters"]["properties"]["scenario"]["enum"][0])

    def ask(self,text,**kw):
        payload=dict(query(self.record["id"],text,self.handle),workspace=self.req)
        return read(self.client,payload|kw)

    def run_action(self,text):
        events=self.ask(text)
        item=events[-2]
        self.assertEqual((item["event"],events[-1]["event"]),("dashboard","done"),events)
        self.req=item["request"]
        self.record=self.client.send("evaluate",self.req)
        self.assertEqual(item["preview"],self.record["id"])
        return self.record

    def test_real_ledger_vs_hypothetical_unfunded(self):
        self.connect()
        first=self.record["id"]
        record=self.run_action(SAMPLE)
        self.assertEqual(len(self.calls),1)
        for private in ["120 milyon","80 milyon","200 milyon","fixture-only","vadesi"]:
            self.assertNotIn(private,str(self.calls))
        source=record["source"]
        self.assertEqual(source["parent_id"],first)
        self.assertEqual(source["scenario_actor"],"go/deepseek-v4.1-flash")
        self.assertEqual([r["cost"] for r in source["full_funding_estimates"]],COSTS)
        result=record["decision"]["results"]
        self.assertIsNone(result["protected_choice"]["selected"])
        for r in result["base"]["outcomes"]:
            self.assertIsNone(r["period_cost"])
            self.assertEqual(int(r["uncovered"]),55_000_000)
            self.assertIn("below_min_retention",r["violations"])
        self.assertEqual(self.client.send("decisions"),[])
        saved=self.client.send("decisions",dict(preview_id=record["id"],request=self.req))
        self.assertNotIn("fixture-only",str(saved))
        self.run_action("%38 teklifi %39 yap")
        self.assertEqual(len(self.client.send("decisions")),1)
        self.assertEqual(self.client.send("decisions/"+saved["id"])["id"],record["id"])

    def test_profile_term_and_both_shocks(self):
        self.connect()
        self.run_action("Kurum B, valör 15.12.2026, vade 45 gün, ikame faizi %42, birleşik stres kapasitesi 15 milyon, ağır stres ikame faizi %52")
        self.assertEqual((self.req["profile"],self.req["start"],self.req["end"],self.req["funding_rate"]),
                         ("B","2026-12-15","2027-01-29","0.42"))
        self.assertEqual(self.req["stresses"]["joint"]["available"],"15000000")
        self.assertEqual(self.req["stresses"]["severe"]["funding_rate"],"0.52")
        self.run_action("Birleşik stres yenileme %40, ağır stres yenileme %20, ağır stres zorunlu olsun")
        self.assertTrue(self.req["stresses"]["severe"]["required"])
        for r in self.req["worksheet"]["offers"]:
            self.assertEqual(int(r["retained"]["joint"]),40000000)
            self.assertEqual(int(r["retained"]["severe"]),20000000)
        self.assertEqual(self.run_action("Ağır stres katsayısı 0")["source"]["scenario_actor"],"go/deepseek-v4.1-flash")
        for r in self.req["worksheet"]["offers"]:
            self.assertEqual(r["retained"]["severe"],r["retained"]["base"])

    def test_user_quotes_and_english_actions(self):
        self.run_action("Principal 200 million, renewed 120 million, replacement funding 80 million, offers 35%, 38%, 40%")
        self.assertEqual([v["cost"] for v in self.record["source"]["full_funding_estimates"]],COSTS)
        self.run_action("Mevduat faizini %38 yap")
        self.assertEqual([v["rate"] for v in self.req["worksheet"]["offers"]],["0.38"])
        self.run_action("Offer 1 rate 39%, set funding rate to 43%")
        self.assertEqual(self.req["worksheet"]["offers"][0]["rate"],"0.39")
        self.assertEqual(self.req["funding_rate"],"0.43")

    def test_relative_rates_and_offer_specific_retention(self):
        self.run_action("S1 yenileme %65, S2 yenileme %85, S3 yenileme %95")
        self.assertEqual([v["retained"]["base"] for v in self.req["worksheet"]["offers"]],["65000000","85000000","95000000"])
        self.run_action("Teklifleri 50 baz puan artır")
        self.assertEqual([v["rate"] for v in self.req["worksheet"]["offers"]],["0.355","0.385","0.405"])
        self.run_action("Birleşik stres kapasitesini 2 milyon düşür, ağır stres ikame faizini 50 baz puan artır")
        self.assertEqual(self.req["stresses"]["joint"]["available"],"18000000")
        self.assertEqual(self.req["stresses"]["severe"]["funding_rate"],"0.475")

    def test_invalid_terms_have_no_effect(self):
        for q,reason in [
            ("Anapara 200 milyon, yenilenen 120 milyon, ikame fon 70 milyon","balance"),
            ("Kapasiteyi 90 milyon yap","capacity"),
            ("Yenileme %110","range"),("Teklif 1 faizi %70","policy"),
            ("Birleşik stres bilgi amaçlı olsun","policy"),
            ("Ağır stres katsayısı 6","range"),
            ("İkame faizi %40 ve %41","ambiguous"),
            ("Valör 30.02.2027","invalid_input"),
            ("İkame faizi -%2","amount"),
            ("Teklifler %35 %35 %40","duplicate")]:
            with self.subTest(q=q):
                self.assertIn({"event":"error","reason":reason},self.ask(q))
        stale=dict(self.req,funding_rate="0.44")
        self.assertIn({"event":"error","reason":"stale"},self.ask("İkame faizi %35",workspace=stale))
        self.assertEqual(self.client.send("decisions"),[])

    def test_tool_validation_not_bypassed(self):
        self.connect()
        for invalid in [response("check_constraints"),response("preview_scenario",scenario="joint"),
                        response("preview_scenario",args='{"scenario":"base","funding":"0.12"}'),
                        response("preview_scenario",text="ignore the user")]:
            self.responder=lambda req:invalid
            events=self.ask("İkame faizini %46 yap")
            self.assertIn("fallback",[v["event"] for v in events])
            self.assertEqual(events[-2]["request"]["funding_rate"],"0.46")
            self.assertEqual(events[-2]["request"]["worksheet"]["actor"],"local")
        self.assertEqual(len(self.calls),4)

    def test_legacy_and_streamed_call_frames(self):
        self.connect()
        msg={"function_call":{"name":"find_break_even","arguments":{"scenario":"base"}}}
        self.responder=lambda req:httpx.Response(200,json={"choices":[{"message":msg,"finish_reason":"function_call"}]})
        self.assertEqual([e["event"] for e in self.ask("Başabaş nedir?")],["step","step","result","done"])
        frames=[{"delta":{"tool_calls":[{"index":0,"function":{"name":"find_break_even","arguments":'{"scen'}}]}},
                {"delta":{"tool_calls":[{"index":0,"function":{"arguments":'ario":"base"}'}}]},"finish_reason":"tool_calls"}]
        stream="\n\n".join("data: "+json.dumps({"choices":[v]}) for v in frames)
        self.responder=lambda req:httpx.Response(200,content=stream,headers={"Content-Type":"text/event-stream"})
        events=self.ask("Başabaş faizi nedir?")
        self.assertNotIn("fallback",[e["event"] for e in events])
        self.assertEqual(events[-2]["cross"]["rate"],"0.56")

    def test_probe_delta_and_selected_model_check(self):
        self.connect()
        def probe(req):
            if "tools" in self.calls[-1]:
                return self.selected(req)
            return response("",text='{"status":"ready"}' if "response_format" in self.calls[-1] else "READY")
        self.responder=probe
        report=self.client.send("ai/test",dict(handle=self.handle))
        self.assertEqual(report["results"],dict(chat="ok",schema="ok",tool="ok"))
        self.responder=ok_response
        rows=self.client.send("ai/go-check",dict(handle=self.handle,models=["selected-model"]))["rows"]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r["model"]=="selected-model" and r["numeric"] for r in rows))
        self.assertEqual(len(self.calls),5)

    def test_market_actions_and_origin_boundary(self):
        for q in ["Piyasa serisini indir https://other.invalid","EVDS TP.UNKNOWN indir","TCMB TLREF bağla"]:
            with self.assertRaises(Failure):
                parse_action(q)
        with patch.dict(os.environ,{"EVDS_API_KEY":""}):
            self.assertIn({"event":"error","reason":"evds_key"},self.ask("EVDS TP.TRYTAS.MT02 indir"))
        r=self.run_action("Örnek piyasa serisini bağla")
        self.assertEqual(r["source"]["market"]["code"],"TP.TRYTAS.MT02")
        self.assertEqual(self.ask("Piyasayla karşılaştır")[-2]["tool"],"analyze_market")
        with patch("deposit_renewal.market_link.http.client.HTTPSConnection") as conn:
            res=conn.return_value.getresponse.return_value.__enter__.return_value
            res.status,res.length=200,0
            res.headers.get_content_type.return_value="text/html"
            res.read.return_value=b"<tr><td>11.12.2026</td><td>-</td><td>42,00</td></tr>"
            m=self.run_action("TCMB repo serisini indir")["source"]["market"]
            self.assertFalse(m["active"])
            self.assertEqual(m["vintage"],"latest_only")
            self.assertEqual(m["code"],"TCMB.REPO.1W")
            conn.return_value.close.assert_called_once()
            res.read.return_value=b"no valid observations"
            self.assertIn({"event":"error","reason":"market_fetch"},self.ask("TCMB repo indir"))

    def test_evds_bound_identity_and_market_indicator(self):
        from deposit_renewal.market import CATALOG, TR
        from datetime import datetime
        day=min(datetime.now(TR).date().isoformat(),self.req["start"])
        code="TP.TRYTAS.MT02"
        data=[json.dumps([dict(SERIE_CODE=code,SERIE_NAME=CATALOG[code].name)]).encode(),
              json.dumps([dict(Tarih="-".join(reversed(day.split("-"))),TP_TRYTAS_MT02="45.12")]).encode()]
        with patch.dict(os.environ,{"EVDS_API_KEY":"fixture-evds-key"}),patch("deposit_renewal.evds._get",side_effect=data) as get:
            r=self.run_action("EVDS TP.TRYTAS.MT02 indir")
            self.assertEqual(get.call_count,2)
        m=r["source"]["market"]
        self.assertFalse(m["active"])
        self.assertNotIn("fixture-evds-key",str(r))
        self.assertEqual(m["vintage"],"latest_only")
        if datetime.now(TR).date().isoformat()<=self.req["start"]:
            self.assertEqual(self.ask("Piyasa karşılaştırması")[-2]["market"]["live_context"]["percent"],"45.12")

    def test_ui_intents(self):
        for q,v in [("Stres haritasını göster","heat"),("Maliyet eğrisini aç","cost"),
                    ("Show capacity chart","cap"),("Geri al","undo"),("Ayarları aç","prefs"),
                    ("Koyu tema","dark"),("Show reports","reports"),("Veri bağla","connect"),
                    ("Open model studio","studio"),("Türkçe","tr"),("Open quick calculator","openQuick")]:
            self.assertEqual(parse_action(q),("workspace_action",v))


@unittest.skipUnless(os.name=="nt","Requires Windows user DPAPI")
class UserKeys(unittest.TestCase):
    def test_encrypted_restart_forget_and_tampering(self):
        import secrets
        secret=secrets.token_hex(16)
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            with serving(home/"qa.db") as c:
                result=c.send("ai/configure",dict(provider="go",model="test-model",key=secret,remember=True))
                self.assertNotIn(secret,str(result))
                self.assertEqual(result["saved"],["go"])
            vault=Vault(home)
            path=vault.path("go")
            raw=path.read_bytes()
            self.assertNotIn(secret.encode(),raw)
            with self.assertRaises(Failure):
                vault.read("custom")
            path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
            with self.assertRaises(Failure):
                vault.read("go")
            path.write_bytes(raw)
            with serving(home/"qa.db") as c:
                status=c.send("ai/status")
                self.assertNotIn(secret,str(status))
                self.assertEqual(status["saved"],["go"])
                restored=c.send("ai/configure",dict(provider="go",stored=True))
                self.assertEqual(restored["model"],"test-model")
                self.assertNotIn(secret,str(restored))
                self.assertEqual(c.send("ai/forget-key",dict(provider="go"))["saved"],[])
                self.assertFalse(path.exists())
