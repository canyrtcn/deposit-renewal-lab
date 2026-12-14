"""No live API or token required. Exercise the actual HTTP boundary and EVDS wire parser."""
from datetime import date
from decimal import Decimal as D, localcontext
from importlib.util import find_spec
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

from deposit_renewal.engine import evaluate
from deposit_renewal.examples import example
from deposit_renewal.market import (CATALOG, FIELDS, annual_effective, comparison, instant, parse_csv)
from deposit_renewal.tables import Invalid

WEB=all(find_spec(m) for m in ("fastapi","ijson","pydantic","uvicorn"))
if WEB:
    from tests.support import serving
    from tests.review_matrix import Fixture,POLICY
    from deposit_renewal.harness import Harness

SAMPLES = Path(__file__).resolve().parents[1]/"examples"
CODE="TP.TRYTAS.MT02"
BROAD="TP.TRY.MT02"
RAW=(SAMPLES/"market.tr.csv").read_bytes()
POLICY_CSV=(SAMPLES/"policy.tr.csv").read_bytes()
NOW="2026-12-12T09:00+03:00"
DECISION=evaluate(example())


def change(**fields):
    lines=RAW.decode().splitlines()
    row=dict(zip(FIELDS,lines[1].split(";"))) | fields
    return (lines[0]+"\n"+";".join(row.values())+"\n").encode()


class PointInTime(unittest.TestCase):
    def setUp(self):
        self.archive=parse_csv(RAW,CODE)

    def test_clock_revision_and_future_release(self):
        for t, expected in [("2026-12-03T11:29:59Z",None),("2026-12-03T11:30Z",D("44.90")),
                            ("2026-12-10T11:29Z",D("44.90")),("2026-12-10T11:30Z",D("45.00")),
                            ("2026-12-11T06:59:59Z",D("45.00")),("2026-12-11T07:00Z",D("45.10"))]:
            point,status=self.archive.select(instant(t))
            self.assertEqual(point.value if point else None,expected)
            self.assertEqual(status,"active" if expected else "unpublished")
        # An old week's later correction cannot displace a more recent observation.
        extra=change(published_at="2026-12-12T08:00+03:00",revision="2",value="49").splitlines()[1]
        archive=parse_csv(RAW.rstrip()+b"\n"+extra+b"\n",CODE)
        self.assertEqual(archive.select(instant(NOW))[0].value,D("45.10"))

    def test_unknown_or_day_only_release_cannot_leak(self):
        day=parse_csv(change(published_at="2026-12-03"),CODE)
        self.assertEqual(day.select(instant("2026-12-03T23:59:59+03:00"))[1],"unpublished")
        self.assertEqual(day.select(instant("2026-12-04T00:00+03:00"))[1],"active")
        self.assertEqual(parse_csv(change(published_at=""),CODE).select(instant(NOW))[1],"unknown_release")
        for bad in ("2026-12-04", "2026-12-04T10:00", "2026-11-31T00:00Z", "2026-12-04T10:00+03:65"):
            with self.assertRaises(Invalid):
                instant(bad)

    def test_non_matching_code_name_scale_currency_type_frequency(self):
        for args in [dict(code=BROAD),dict(name=CATALOG[BROAD].name),dict(rate_type="simple"),
                     dict(unit="fraction"),dict(frequency="daily"),dict(currency="USD"),dict(value="0.45"),
                     dict(value="100.01"),dict(value="-2"),dict(value="NaN"),dict(value=""),dict(value="1,2.4"),
                     dict(vintage="assumed"),dict(observed_on="2026-12-04"),dict(revision="2"),
                     dict(revision="0"),dict(published_at="2026-12-03T09:00")]:
            with self.subTest(args=args),self.assertRaises(Invalid):
                parse_csv(change(**args),CODE)
        with self.assertRaises(Invalid):
            parse_csv(RAW,"TP.NOT.REAL")
        self.assertEqual(parse_csv(change(value="0,45%"),CODE).points[0].value,D(".45"))
        self.assertEqual(parse_csv(change(code=BROAD,name=CATALOG[BROAD].name),BROAD).code,BROAD)

    def test_duplicates_revision_gaps_and_backdating(self):
        for bad in [RAW+b"\n"+RAW.splitlines()[1], RAW.replace(b";2;45,10",b";3;45,10"),
                    RAW.replace(b"2026-12-11T10:00",b"2026-12-10T12:00"),
                    RAW.replace(b"2026-12-11T10:00",b"2026-12-10T14:30"),
                    RAW.replace(b"revision;",b"published_at;"), RAW.replace(b"code;",b"extra;code;")]:
            with self.assertRaises(Invalid):
                parse_csv(bad,CODE)

    def test_exact_basis_and_direction(self):
        with localcontext() as c:
            c.prec=60
            self.assertEqual(annual_effective(D("0"),32),0)
            self.assertEqual(annual_effective(D("0.38"),365),D("0.38"))
            self.assertEqual(annual_effective(D(".40"),32).quantize(D(".000001")),D(".481635"))
            effective=annual_effective(D(".38"),32)
            self.assertLess(abs((1+effective)**32-(1+D(".38")*32/365)**365),D("1e-51"))
            ctx=comparison(self.archive,CODE,NOW,DECISION)
            self.assertEqual((ctx["bp_display"],ctx["effective_display"]),("+22,57","45,3257"))
            self.assertAlmostEqual(D(ctx["spread_bp"]),(effective-D(".451"))*10000,places=45)
            expensive=parse_csv(RAW.replace(b"45,10",b"46,00"),CODE)
            self.assertEqual(comparison(expensive,CODE,NOW,DECISION)["bp_display"],"-67,43")
        for bad in [0,-1,False]:
            with self.assertRaises(Invalid):
                annual_effective(D(".38"),bad)

    def test_policy_and_overnight_are_context_only(self):
        archive=parse_csv(POLICY_CSV,"TCMB.REPO.1W")
        self.assertEqual([(str(p.day),p.value) for p in archive.points],
                         [("2026-01-23",D(37)),("2026-10-23",D(36))])
        self.assertEqual(archive.select(instant(NOW))[1],"latest_only")
        for code in ("TCMB.REPO.1W","BIST.TLREF","TP.APIFON4"):
            spec=CATALOG[code]
            data=change(code=code,name=spec.name,rate_type=spec.rate_type,frequency=spec.frequency,
                        observed_on="2026-12-10",published_at="2026-12-10T18:00+03:00")
            snap=parse_csv(data,code)
            ctx=comparison(snap,code,NOW,DECISION)
            self.assertEqual(ctx["status"],"context_only")
            self.assertNotIn("spread_bp",ctx)
        future=change(code="TCMB.REPO.1W",name=CATALOG["TCMB.REPO.1W"].name,
                      rate_type="simple",frequency="effective",observed_on="2026-12-12",
                      published_at="2026-12-11T14:00+03:00")
        self.assertEqual(parse_csv(future,"TCMB.REPO.1W").select(instant("2026-12-11T18:00Z"))[1],"unpublished")


@unittest.skipUnless(WEB,"web extra")
class MarketAPI(unittest.TestCase):
    def setUp(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fake=Fixture()
        self.send=self.enterContext(serving(folder/"decisions.db",harness=Harness(self.fake,POLICY))).send
        self.demo=self.send("config")["demo"]
        self.base=self.send("evaluate",self.demo)
        self.upload=self.send("market/file?code="+CODE,RAW)
        self.m=dict(code=CODE,dataset=self.upload["dataset"],as_of=NOW)
        self.query=dict(code=CODE,start="2026-11-27",end="2026-12-04",ledger=self.upload["dataset"])

    def test_record_export_history_ai_and_immutable_core(self):
        req=self.demo|dict(market=self.m)
        data=self.send("evaluate",req)
        self.assertEqual(data["decision"],self.base["decision"])
        self.assertNotEqual(data["id"],self.base["id"])
        market=data["source"]["market"]
        self.assertEqual(market["revision"],2)
        self.assertNotEqual(market["raw_id"],market["normalized_id"])
        self.assertEqual(market["normalized_sha256"],self.upload["normalized_sha256"])
        self.send("decisions",dict(request=req,preview_id=self.base["id"]),status=409)
        saved=self.send("decisions",dict(request=req,preview_id=data["id"]))
        self.assertEqual(self.send("decisions/"+data["id"]+"/export"),saved)
        q=dict(preview_id=data["id"],saved=True,question="premium",use_provider=True)
        answer=self.send("explain",q)
        self.assertEqual(answer["audit"]["reason"],"privacy")
        self.assertFalse(self.fake.sent)
        self.assertIn("market_basis",answer["audit"]["warnings"])
        self.assertIn("revizyon 2",answer["facts"][-1]["text"])
        self.assertIn("+22,57 bp",answer["facts"][-1]["text"])
        draft=self.send("explain",q|dict(question="draft"))
        child=self.send("stresses/approve",dict(preview_id=data["id"],draft_id=draft["draft_id"],
                      diff_sha256=draft["audit"]["diff_sha256"],confirmed=True))
        self.assertEqual(child["source"]["market"],market)
        self.assertEqual(self.send("decisions/"+data["id"]),saved)

    def test_empty_old_future_and_no_offer(self):
        for params,reason in [(dict(dataset="0"*32),"missing"),(dict(as_of="2026-11-29T14:00Z"),"unpublished")]:
            result=self.send("evaluate",self.demo|dict(market=self.m|params))
            ctx=result["source"]["market"]
            self.assertEqual(ctx["status"],reason)
            self.assertEqual(result["decision"],self.base["decision"])
            self.assertFalse(set(ctx)&{"value_percent","observed_on","annual_effective","spread_bp"})
        old=self.send("market/file?code="+CODE,change())
        r=self.send("evaluate",self.demo|dict(market=self.m|dict(dataset=old["dataset"])))
        self.assertEqual(r["decision"],self.base["decision"])
        self.assertEqual(r["source"]["market"]["status"],"stale")
        for extra,reason in [(dict(profile="B2"),"no_offer"),(dict(end="2027-01-14"),"term_mismatch"),
                             (dict(end="2027-03-15"),"term_mismatch")]:
            r=self.send("evaluate",self.demo|dict(market=self.m)|extra)
            self.assertEqual(r["source"]["market"]["status"],reason)
            self.assertNotIn("spread_bp",r["source"]["market"])
        for changes in (dict(code=BROAD),dict(as_of="2100-01-01T11:00Z"),dict(as_of="2026-12-12")):
            self.send("evaluate",self.demo|dict(market=self.m|changes),status=422)
        self.send("evaluate",self.demo|dict(market=self.m,start="2026-12-01"),status=422)

    def test_evds_no_secret_no_unknown_fields_or_key_in_body(self):
        with patch.dict(os.environ,EVDS_API_KEY=""),patch("deposit_renewal.evds._get") as sent:
            self.send("market/evds?key=forbidden",self.query,status=422)
            err=self.send("market/evds",self.query,status=422)
            self.assertIn("EVDS_API_KEY",err["error"])
            for bad in (dict(key="forbidden"),dict(url="https://example.org"),dict(code="BIST.TLREF"),
                        dict(code=BROAD),dict(start="2024-12-03"),dict(ledger="0"*32)):
                self.send("market/evds",self.query|bad,status=422)
            sent.assert_not_called()
        again = self.send("evaluate",self.demo)
        for item in (again, self.base):
            self.assertGreaterEqual(item["audit"].pop("elapsed_ms"), 0)
        self.assertEqual(again, self.base)

    def test_expired_snapshot_cannot_save_over_preview(self):
        req=self.demo|dict(market=self.m)
        before=self.send("evaluate",req)
        for _ in range(4):
            self.send("market/file?code="+CODE,RAW)
        after=self.send("evaluate",req)
        self.assertEqual(before["decision"],after["decision"])
        self.assertEqual(after["source"]["market"]["status"],"missing")
        self.send("decisions",dict(request=req,preview_id=before["id"]),status=409)
        self.assertEqual(self.send("decisions"),[])

    def test_file_limits_and_publication_before_cutoff(self):
        import io
        route="market/file?code="+CODE
        self.send(route+"&code="+CODE, RAW,status=422)
        self.send(route,io.BytesIO(b"a"*1048577),status=413)
        self.send(route,RAW.replace(b"compound",b"simple"),status=422)
        self.send(route,RAW.replace(b"percent",b"fraction"),status=422)
        no_clock=self.send(route,change(published_at="2026-12-03"))
        m=self.m|dict(dataset=no_clock["dataset"],as_of="2026-12-03T17:00+03:00")
        first=self.send("evaluate",self.demo|dict(market=m))
        self.assertNotIn("spread_bp",first["source"]["market"])
        m["as_of"]="2026-12-04T00:00+03:00"
        second=self.send("evaluate",self.demo|dict(market=m))
        self.assertTrue(second["source"]["market"]["active"])
        answer=self.send("explain",dict(question="choice",preview_id=second["id"]))
        self.assertIn("Yayım saati bilinmediğinden",answer["facts"][-1]["text"])

    def test_evds_http_header_and_two_points(self):
        requests=[]
        secret=secrets.token_hex(14)
        fault=[None]
        class MockEVDS(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_GET(self):
                requests.append((self.path,self.headers.get("Key")==secret))
                if "serieList" in self.path:
                    value=[dict(SERIE_CODE=CODE,SERIE_NAME=CATALOG[CODE].name)]
                    if fault[0]=="name":
                        value[0]["SERIE_NAME"]=CATALOG[BROAD].name
                    if fault[0]=="type":
                        value[0]["RATE_TYPE"]="simple"
                else:
                    rows=[{"Tarih":"27-11-2026","TP_TRYTAS_MT02":"44.90","UNIXTIME":{"$numberLong":"0"}},
                          {"Tarih":"04-12-2026","TP_TRYTAS_MT02":"45.10"}]
                    if fault[0]=="code":
                        rows[0]["TP_TRY_MT02"]="44.90"
                    if fault[0]=="value":
                        rows[0]["TP_TRYTAS_MT02"]="0.449"
                    if fault[0]=="day":
                        rows[0]["Tarih"]="26-11-2026"
                    if fault[0]=="null":
                        rows[0]["TP_TRYTAS_MT02"]=None
                    value=dict(items=rows,totalCount=3 if fault[0]=="count" else 2)
                self.send_response(302 if fault[0]=="redirect" else 200)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(json.dumps(value).encode())
        with HTTPServer(("127.0.0.1",0),MockEVDS) as srv:
            t=threading.Thread(target=srv.serve_forever,args=(.02,))
            t.start()
            def transport(host,*,context,timeout):
                assert host=="evds3.tcmb.gov.tr" and context.check_hostname and timeout==8
                return http.client.HTTPConnection("127.0.0.1",srv.server_port,timeout=5)
            try:
                with patch.dict(os.environ,EVDS_API_KEY=secret),patch("http.client.HTTPSConnection",transport):
                    live=self.send("market/evds",self.query)
                    self.assertEqual(live["normalized_sha256"],self.upload["normalized_sha256"])
                    self.assertNotEqual(live["raw_sha256"],self.upload["raw_sha256"])
                    for cutoff,rev,price in [("2026-12-05T10:00Z",1,"44.9"),(NOW,2,"45.1")]:
                        m=self.m|dict(as_of=cutoff)
                        one=self.send("evaluate",self.demo|dict(market=m))
                        req=self.demo|dict(market=m|dict(dataset=live["dataset"]))
                        two=self.send("evaluate",req)
                        self.assertEqual(one["decision"],two["decision"])
                        a,b=one["source"]["market"],two["source"]["market"]
                        for field in ("normalized_id","observed_on","published_at","revision","fraction","spread_bp"):
                            self.assertEqual(a[field],b[field])
                        self.assertEqual((b["revision"],b["value_percent"]),(rev,price))
                        saved=self.send("decisions",dict(request=req,preview_id=two["id"]))
                        self.assertNotIn(secret,str(saved))
                    earlier=self.m|dict(dataset=live["dataset"],as_of="2026-12-10T12:00Z")
                    old=self.send("evaluate",self.demo|dict(market=earlier))
                    ctx=old["source"]["market"]
                    self.assertEqual((ctx["value_percent"],ctx["point_origin"]),("45","csv_ledger"))
                    answer=self.send("explain",dict(question="choice",preview_id=old["id"]))
                    self.assertIn("Eski sürüm ve yayım bilgisi CSV",answer["facts"][-1]["text"])
                    only=self.send("market/evds",self.query|dict(ledger=None))
                    m=self.m|dict(dataset=only["dataset"])
                    self.assertEqual(self.send("evaluate",self.demo|dict(market=m))["source"]["market"]["status"],"latest_only")
                    for failure in ("name","type","code","value","day","null","count","redirect"):
                        fault[0]=failure
                        self.assertNotIn(secret,str(self.send("market/evds",self.query,status=422)))
            finally:
                srv.shutdown()
                t.join()
        self.assertTrue(all(yes and secret not in path for path,yes in requests))
        self.assertIn("series="+CODE+"&startDate=27-11-2026&endDate=04-12-2026&type=json",requests[1][0])
