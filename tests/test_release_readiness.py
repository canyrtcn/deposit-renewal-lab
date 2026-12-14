"""Release regression probes. Use only ephemeral data and controlled model packets."""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import json
import os
import tempfile
import unittest

import httpx

from deposit_renewal import market, market_link
from deposit_renewal.commands import parse_action
from deposit_renewal.engine import evaluate
from deposit_renewal.examples import example
from deposit_renewal.providers import Failure, Reply
from deposit_renewal.workspace import backup
from tests.support import SAMPLE, mapping, serving
from tests.test_copilot import query, read
from tests.test_go_chat import response


class AssistantRelease(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.reply = response("generate_report")
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def stub(req):
            self.requests.append(json.loads(req.content))
            return self.reply

        def setup(app):
            self.gateway = app.state.copilot
            self.gateway.transport = httpx.MockTransport(stub)

        self.c = self.enterContext(serving(self.home / "test.db", configure=setup))
        self.req = self.c.send("config")["initial_request"]
        self.record = self.c.send("evaluate", self.req)

    def ask(self, text, handle="", lang="tr"):
        return read(self.c, dict(query(self.record["id"], text, handle), workspace=self.req, lang=lang))

    def change(self, text, lang="tr"):
        event = self.ask(text, lang=lang)[-2]
        self.assertEqual(event["event"], "dashboard", event)
        self.req = event["request"]
        self.record = self.c.send("evaluate", self.req)
        self.assertEqual(event["preview"], self.record["id"])
        return self.record["decision"]["results"]["base"]["outcomes"]

    def test_status_and_negative_requests_never_mutate(self):
        for text in ("Ağır stres zorunlu mu?", "Is severe stress mandatory?"):
            result = self.ask(text)[-2]
            self.assertEqual((result["tool"], result["scenario"], result["required"]),
                             ("check_constraints","severe",False))
        for text in ("İkame faizini 50 baz puan artırma", "İkame faizini %46 yapma",
                     "İkame faizi 50 baz puan", "İkame faizi %43, kurum C olsun"):
            self.assertEqual(self.ask(text)[-2]["event"], "error",text)
        self.assertEqual(self.c.send("decisions"), [])

    def test_market_actions_need_explicit_download(self):
        for s in ("Download report", "Piyasa serisi nasıl indirilir?", "TCMB bağlantısı var mı?"):
            self.assertNotEqual((parse_action(s) or (None,))[0], "fetch_market")

    def test_outflow_is_not_an_offer(self):
        for s in ("Anapara 100 milyon %40 çıktı","Anapara 100 milyon, çıkış oranı %40",
                  "Principal 100 million, 40% withdrawal"):
            rows = self.change(s)
            self.assertEqual([r["share"] for r in rows], ["0.6"]*3)
            self.assertEqual([r["offer"]["rate"] for r in rows], ["0.35","0.38","0.4"])
        self.assertEqual(self.ask("Anapara 100 milyon, yenilenen 80 milyon, çıkış %40")[-2]["reason"], "balance")

    def test_scoped_stress_tool_does_not_default_to_base(self):
        h=self.c.send("ai/configure",dict(provider="go",model="test-model",key="fixture-private"))["handle"]
        for scenario, question in (("joint","Set joint capacity to 18 million"),("severe","Ağır stres ikame faizi %48 olsun")):
            self.reply=response("preview_scenario",scenario)
            turn=self.ask(question,h)
            self.assertFalse(any(e["event"]=="fallback" for e in turn))
            self.assertEqual(turn[-2]["view"],scenario)
            fn=self.requests[-1]["tools"][0]["function"]
            self.assertEqual(fn["parameters"]["properties"]["scenario"]["enum"],[scenario])
        self.reply=response("preview_scenario","base")
        turn=self.ask("Set joint capacity to 18 million",h)
        self.assertTrue(any(e["event"]=="fallback" for e in turn))
        self.assertEqual(turn[-2]["view"],"joint")

    def test_evds_auth_failure_excludes_body(self):
        with patch.dict(os.environ, {"EVDS_API_KEY":"fixture-auth"}),patch("deposit_renewal.evds.http.client.HTTPSConnection") as conn:
            res=conn.return_value.getresponse.return_value.__enter__.return_value
            for code in (401,403):
                res.status=code
                result=self.ask("EVDS TP.TRYTAS.MT02 indir")
                self.assertEqual(result[-2]["reason"],"evds_auth")
                self.assertNotIn("fixture-auth",str(result))
            res.read.assert_not_called()

    def test_currency_separators(self):
        for lang, raw in [("tr","1.000"),("en","1,000"),("tr","1.000,00"),("en","1,000.00")]:
            self.change("Anapara "+raw+" TL",lang)
            self.assertEqual(self.req["worksheet"]["principal"],"1000")
        for lang, raw in [("tr","1,000"),("en","1.000")]:
            self.assertEqual(self.ask("Anapara "+raw+" TL",lang=lang)[-2]["reason"],"amount")

    def test_suffix_percent_is_bound_to_the_right_field(self):
        rows=self.change("Principal 200 million, 60% renewal, offers 35%, 38%, 40%, joint 55%","en")
        self.assertEqual([r["share"] for r in rows],["0.6"]*3)
        self.assertEqual([r["retained"]["joint"] for r in self.req["worksheet"]["offers"]],["110000000"]*3)
        rows=self.change("Change offer 35% to 36%","en")
        self.assertEqual([r["offer"]["rate"] for r in rows],["0.36","0.38","0.4"])
        self.assertIn("base.share_100",parse_action("S100 yenileme %65")[1])
        with self.assertRaisesRegex(Failure,"series"):
            parse_action("TCMB kur tablosu")

    def test_routed_queries_and_followups_do_not_send_literals(self):
        h=self.c.send("ai/configure",dict(provider="go",model="local-test",key="fixture-private"))["handle"]
        self.reply=response("run_stress","joint")
        turn=self.ask("Birleşik stres kapasitesi 18 milyon TL olursa?",h)
        self.assertEqual(turn[-2]["tool"], "run_stress")
        self.assertEqual(turn[-2]["rows"][-1]["gap"],"2000000.00")
        self.assertNotIn("18 milyon",str(self.requests))
        self.assertNotIn("18 milyon",str(self.gateway.recent))
        size=len(self.requests)
        self.ask("Müşteri no 123456",h)
        self.assertEqual(len(self.requests),size)

    def test_digit_routing_and_no_final_model_packet(self):
        h=self.c.send("ai/configure",dict(provider="go",model="local-test",key="fixture-private"))["handle"]
        self.reply=response("find_break_even","base")
        self.ask("break-even for 450m TRY at 39.5%",h,"en")
        self.assertNotIn("450m",str(self.requests))
        self.assertNotIn("39.5",str(self.requests))
        async def truncated(*args):
            yield "incomplete"
        with patch.object(self.gateway,"call",truncated):
            events=self.ask("What is the break-even rate?",h,"en")
            self.assertTrue(any(e["event"]=="fallback" for e in events))
            self.assertEqual(events[-2]["tool"],"find_break_even")

    def test_education_cache_is_bounded(self):
        h=self.c.send("ai/configure",dict(provider="go",model="local-test",key="fixture-private"))["handle"]
        async def answer(*args):
            yield Reply(text="Liquidity means being able to meet payments.",done=True)
        with patch.object(self.gateway,"call",answer):
            for _ in range(21):
                self.assertEqual(self.ask("What is liquidity?",h,"en")[-2]["event"],"text")
        self.assertEqual(len(self.gateway.recent),20)

    def test_rejected_model_stream_never_exposes_early_text(self):
        h=self.c.send("ai/configure",dict(provider="go",model="local-test",key="fixture-private"))["handle"]
        body=[{"delta":{"content":"Early sentence."}},{"delta":{"content":" 30%."},"finish_reason":"stop"}]
        stream="".join("data: "+json.dumps({"choices":[v]})+"\n\n" for v in body)
        self.reply=httpx.Response(200,content=stream,headers={"Content-Type":"text/event-stream"})
        turn=self.ask("What is liquidity?",h)
        self.assertTrue(any(e["event"]=="stream" for e in turn))
        self.assertNotIn("Early sentence",str(turn))
        self.assertFalse(self.gateway.recent)

    def test_rate_order_carries_retention_and_stress(self):
        def by_rate():
            v = self.record["decision"]["results"]
            return [{r["offer"]["rate"]:r["share"] for r in s["outcomes"]} for s in [v["base"], *v["stresses"]]]
        before = by_rate()
        self.change("Teklifleri %40 %38 %35 yap")
        self.assertEqual(before, by_rate())
        self.assertEqual(self.ask("Teklifler %41 %42 %43")[-2]["reason"],"shares")

    def test_offer_ten_does_not_displace_two(self):
        self.change("Yenileme %80, teklifler "+" ".join("%"+str(i) for i in range(30,41)))
        rows=self.change("S2 yenileme %82")
        self.assertEqual([(r["offer"]["id"],r["offer"]["rate"]) for r in rows if r["share"]=="0.82"],[("s2","0.31")])
        self.change("İkame faizi %44")
        self.assertEqual(self.req["worksheet"]["offers"][9]["rate"],"0.39")

    def test_worksheet_bound_to_issuer_and_dataset(self):
        self.change("Yenileme %80")
        sheet = self.req["worksheet"]
        self.assertNotIn(sheet["proof"], str(self.record))
        for field, bad in (("actor","go/forged"),("principal","100000001"),("parent","a"*64),("proof","f"*64)):
            body=deepcopy(self.req)
            body["worksheet"][field]=bad
            self.c.send("evaluate",body,status=422)
        meta=self.c.send("sources/file?format=json",(SAMPLE/"portfolio.json").read_bytes())
        other=dict(self.req,dataset=meta["dataset"],mapping=mapping())
        self.c.send("evaluate",other,status=422)
        other.pop("worksheet")
        self.req=other
        self.record=self.c.send("evaluate",other)
        self.change("Mevduat faizi %38")
        self.assertEqual(self.record["source"]["group_count"],1)
        self.assertEqual(self.record["source"]["row_count"],3)

    def test_approved_model_drops_prior_worksheet_estimates(self):
        self.change("İkame faizi %44")
        ref=dict(preview_id=self.record["id"],saved=False)
        spec=self.c.send("studio/state",ref)["spec"]
        spec["funding"]="0.43"
        draft=self.c.send("studio/manual",dict(**ref,revision=0,spec=spec))
        approved=self.c.send("studio/action",dict(**ref,revision=0,draft=draft["draft"],action="approve",confirmed=True))
        row=self.c.send("decisions/"+approved["decision"])
        self.assertNotIn("full_funding_estimates",row["source"])
        self.assertEqual(row["decision"]["inputs"]["base"]["funding_rate"],"0.43")

    def test_unrequested_tool_is_never_run(self):
        h=self.c.send("ai/configure",dict(provider="go",model="local-test",key="fixture-private"))["handle"]
        turn=self.ask("What is liquidity?",h)
        self.assertNotIn("tools",self.requests[0])
        self.assertFalse(any(e["event"] in ("result","dashboard") for e in turn))
        self.assertIn("mismatch",[v.get("reason") for v in turn])

    def test_key_never_becomes_model_or_explanation(self):
        secret="fixture-private"
        cfg=dict(provider="go",key=secret)
        r=self.c.send("ai/configure",dict(cfg,model=secret),status=422)
        self.assertNotIn(secret,str(r))
        h=self.c.send("ai/configure",dict(cfg,model="test-model"))["handle"]
        self.c.send("ai/go-check",dict(handle=h,models=[secret]),status=422)
        self.ask("What is "+secret+"?",h)
        self.assertEqual(self.requests, [])
        self.reply=response("",text="Hello "+secret+".")
        turn=self.ask("What is liquidity?",h)
        self.assertNotIn(secret,str(turn))
        self.assertFalse(self.gateway.recent)

    @unittest.skipUnless(os.name=="nt","Windows account encryption")
    def test_busy_key_and_backup_exclusion(self):
        c=self.c.send("ai/configure",dict(provider="go",key="fixture-private",model="test-model",remember=True))
        self.gateway.get(c["handle"]).busy=True
        self.c.send("ai/forget-key",dict(provider="go"),status=422)
        self.c.send("ai/disconnect",dict(handle=c["handle"]),status=422)
        self.assertEqual(self.gateway.vault.inventory(),["go"])
        saved=backup(self.home,self.home/"test.db")
        for p in saved.rglob("*"):
            self.assertNotEqual(p.suffix,".dpapi")
            if p.is_file():
                self.assertNotIn(b"fixture-private",p.read_bytes())


class MarketAndTransport(unittest.TestCase):
    def test_cutoff_has_microsecond_resolution(self):
        day=date(2026,1,2)
        p=market.Point(day,"",None,None,Decimal("45.1"),"a"*64)
        arc=market.Archive("TP.TRY.MT02","evds","latest_only","b"*64,
                           "2026-01-02T12:00:00.990000+03:00",(p,))
        d=evaluate(example())
        before=market.comparison(arc,arc.code,"2026-01-02T12:00:00.010000+03:00",d)
        at=market.comparison(arc,arc.code,arc.acquired_utc,d)
        self.assertNotIn("live_context",before)
        self.assertEqual(at["live_context"]["percent"],"45.1")
        self.assertFalse(at["active"])
        from dataclasses import replace
        later=replace(p,day=date(2026,1,3),value=Decimal("49"))
        future=replace(arc,points=(p,later))
        ctx=market.comparison(future,arc.code,arc.acquired_utc,d)
        self.assertEqual(ctx["live_context"]["percent"],"45.1")
        self.assertFalse(ctx["active"])

    def test_repo_lending_column_is_stable(self):
        with patch("deposit_renewal.market_link.http.client.HTTPSConnection") as conn:
            res=conn.return_value.getresponse.return_value.__enter__.return_value
            res.status,res.length=200,0
            res.headers.get_content_type.return_value="text/html"
            for middle in ("&nbsp;", "-", "32.00"):
                res.read.return_value=f"<tr><td>30.11.2026</td><td>{middle}</td><td>42,00</td></tr>".encode()
                self.assertEqual(market_link.repo().points[0].value,Decimal("42"))

    def test_invalid_newer_row_does_not_expose_older_repo_rate(self):
        with patch("deposit_renewal.market_link.http.client.HTTPSConnection") as conn:
            res=conn.return_value.getresponse.return_value.__enter__.return_value
            res.status,res.length=200,0
            res.headers.get_content_type.return_value="text/html"
            res.read.return_value=b"<tr><td>30.11.2026</td><td>-</td><td>42.00</td></tr><tr><td>10.12.2026</td><td>missing</td></tr>"
            with self.assertRaises(Failure):
                market_link.repo()
            conn.return_value.close.assert_called_once()

    def test_multi_choice_and_late_content_rejected(self):
        with self.assertRaises(Failure):
            Reply().accept({"choices":[{"message":{}},{"message":{}}]})
        r=Reply()
        r.accept({"choices":[{"finish_reason":"stop"}]})
        r.accept({"choices":[],"usage":{"completion_tokens":2}})
        with self.assertRaises(Failure):
            r.accept({"choices":[{"delta":{"content":"late"}}]})


class DistributionBoundary(unittest.TestCase):
    def test_illustrations_and_foreign_archives_stay_out_of_distribution(self):
        from release_tools.build import compact_markdown
        from release_tools.privacy import check
        for link in (b"docs/assets/workspace.png",b"assets/desk-v2.png",b"../docs/assets/plot_1.png"):
            self.assertEqual(compact_markdown(b"![x]("+link+b")\r\n").strip(),b"")
        for n,raw in (("data.tar.gz",b"fixture"),("nested.zip",b"fixture"),("readme.md",b"PK\x03\x04")):
            with self.assertRaises(ValueError):
                check(n,raw)

    def test_distribution_rejects_extra_archives_and_loose_notes(self):
        from deposit_renewal import __version__
        from release_tools.privacy import distribution_folder, TARGETS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            release=root/__version__
            (release/"portable").mkdir(parents=True)
            (release/"SHA256SUMS").touch()
            for target in TARGETS:
                for ext in ("zip","json"):
                    (release/f"lab-{target}.{ext}").touch()
            self.assertEqual(distribution_folder(root),release)
            self.assertEqual(distribution_folder(release),release)
            for note in (root/"old",release/"extra.ZIP",release/"copy.tar.gz",release/"notes.txt"):
                note.touch()
                with self.assertRaises(ValueError):
                    distribution_folder(root)
                note.unlink()
            archive=release/f"lab-{TARGETS[0]}.zip"
            archive.rename(archive.with_suffix(".ZIP"))
            with self.assertRaises(ValueError):
                distribution_folder(root)

    def test_delivery_hashes_cover_archive_and_signed_manifest(self):
        from release_tools.build import checksum_bytes, CHECKSUMS
        from release_tools.verify import check_sums
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for ext in ("zip","json"):
                (root/f"lab-unit.{ext}").write_bytes(b"original")
            (root/CHECKSUMS).write_bytes(checksum_bytes(root,["unit"]))
            check_sums(root,["unit"])
            for ext in ("zip","json"):
                item=root/f"lab-unit.{ext}"
                item.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    check_sums(root,["unit"])
                item.write_bytes(b"original")

    def test_archive_verification_checks_full_paths_and_digests(self):
        import zipfile
        from hashlib import sha256
        from deposit_renewal import __version__
        from deposit_renewal.updates import MAC_ROOT
        from release_tools.verify import read_verified_zip

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"sample.zip"
            def build(rows):
                with zipfile.ZipFile(path, "w") as z:
                    for name, content in rows:
                        z.writestr(name, content)
                return dict(version=__version__, size=path.stat().st_size,
                            sha256=sha256(path.read_bytes()).hexdigest(),
                            unpacked=sum(len(data) for _, data in rows),
                            files={k:sha256(v).hexdigest() for k,v in rows})

            name = MAC_ROOT+"deposit_renewal/release.pub"
            expected = {name:b"public"}
            doc = build(expected.items())
            self.assertEqual(read_verified_zip(path, doc, expected), expected)
            for key, change in (("sha256","0"*64), ("unpacked",0), ("size",1),
                                ("files",{name:"0"*64}), ("version","invalid")):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    read_verified_zip(path, {**doc, key:change}, expected)
            with self.assertRaises(ValueError):
                read_verified_zip(path, doc, {name:b"another key"})
            doc = build([("deposit_renewal/release.pub", b"public")])
            with self.assertRaisesRegex(ValueError, "path"):
                read_verified_zip(path, doc, expected)
            for alt in (name, name.upper()):
                rows = [(name,b"public"), (alt,b"shadow")]
                if alt == name:
                    with self.assertWarns(UserWarning):
                        doc = build(rows)
                else:
                    doc = build(rows)
                with self.assertRaisesRegex(ValueError, "Duplicate"):
                    read_verified_zip(path, doc, dict(rows))

    def test_zip_launcher_must_match_the_portable_build(self):
        import zipfile
        from hashlib import sha256
        from deposit_renewal import __version__
        from release_tools.verify import read_verified_zip
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"windows.zip"
            name = "DepositRenewalLab.exe"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(name, b"other")
            doc = dict(version=__version__, size=path.stat().st_size, unpacked=5,
                       sha256=sha256(path.read_bytes()).hexdigest(),
                       files={name:sha256(b"other").hexdigest()})
            with self.assertRaisesRegex(ValueError, "portable launcher"):
                read_verified_zip(path, doc, {name:b"build"})

    def test_allowlist_and_private_markers(self):
        from release_tools.build import check_public,runtime_names
        from deposit_renewal.vault import Vault
        self.assertNotIn("docs/private.md",runtime_names())
        for suffix in ("DPAPI", "SQLite3", "PEM", "Key", "ENV", "dB", "Sqlite"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                check_public("data/file." + suffix, b"")
        for content in (b"C:"+b"\\Users"+"\\sample\\file".encode(),b"/home"+b"/test/folder", b"sk-"+b"x"*40,
                        b"-----BEGIN "+b"PRIVATE KEY-----"):
            with self.assertRaises(ValueError):
                check_public("note.md",content)
        with self.assertRaises(Failure):
            Vault.validate("prefix-fixture-private","fixture-private")

    def test_portable_rejects_unknown_files_and_stale_data(self):
        from release_tools.verify import verify_portable
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp).resolve()
            (tree/"start.py").write_bytes(b"ok")
            files={"start.py":b"ok"}
            verify_portable(tree,files)
            with self.assertRaises(ValueError):
                verify_portable(tree,{"start.py":b"old"})
            (tree/"data.db").write_bytes(b"private")
            with self.assertRaises(ValueError):
                verify_portable(tree,files)
