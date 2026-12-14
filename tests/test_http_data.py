"""End-to-end tests over actual HTTP. All inputs are synthetic and temporary."""
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from http.client import HTTPConnection
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import sqlite3
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

if any(not find_spec(p) for p in ("fastapi", "uvicorn", "pydantic", "ijson")):
    raise unittest.SkipTest("requires the web extra")

from deposit_renewal.connectors import load_sources, read_source
from deposit_renewal.mapping import demo_request, number
from deposit_renewal.store import Snapshots
from deposit_renewal.tables import Invalid, read_file
from tests.support import COLUMNS, SAMPLE, mapping, serving
from deposit_renewal.runtime import serve
from deposit_renewal.server import create_app

REFERENCE = json.loads((SAMPLE / "decision-a.json").read_bytes())
DATA = (SAMPLE / "portfolio.json").read_bytes()
ROWS = json.loads(DATA)
AS_OF = "2026-12-14"


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        cls.db = folder / "history.db"
        cls.source = folder / "in.db"
        with closing(sqlite3.connect(cls.source)) as db, db:
            db.execute("CREATE TABLE renewals(as_of," + ",".join(f'"{k}"' for k in COLUMNS) + ")")
            db.executemany("INSERT INTO renewals VALUES(?,?,?,?,?,?,?,?)",
                           [(day, *(r[k] for k in COLUMNS)) for day in (AS_OF,"2026-12-15") for r in ROWS])
        config = folder / "sources.toml"
        config.write_text((SAMPLE / "sources.example.toml").read_text(encoding="utf8") +
                          '\n[sources.test]\nkind = "rest"\nurl_env = "DRL_TEST_API"\n', encoding="utf8")
        cls.client = cls.enterClassContext(serving(cls.db, config))

    def send(self, *args, **kwargs):
        return self.client.send(*args, **kwargs)

    def test_host_lifecycle_and_port_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp)/"own.db")
            with self.assertRaisesRegex(RuntimeError, "shell closed"):
                with serve(app) as ep:
                    self.assertEqual(ep.url, f"http://127.0.0.1:{ep.port}")
                    with self.assertRaises(OSError), serve(app, port=ep.port):
                        self.fail("attached to an occupied listener")
                    with closing(HTTPConnection("127.0.0.1", ep.port, timeout=2)) as conn:
                        conn.request("GET", "/api/health")
                        self.assertEqual(json.load(conn.getresponse())["status"], "ok")
                    raise RuntimeError("shell closed")
            self.assertFalse(ep._thread.is_alive())
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1", ep.port), timeout=.15).close()

    def test_econometric_output_rejected_as_decision_input(self):
        demo = self.send("config")["demo"]
        self.send("evaluate", demo | {"pass_through": "0.68"}, status=422)
        self.assertEqual(self.send("evaluate", demo)["decision"], REFERENCE)

    def dataset(self, rows):
        meta = self.send("sources/file?format=json", json.dumps(rows).encode())
        return demo_request() | dict(dataset=meta["dataset"], mapping=mapping())

    def same(self, meta, tr=False):
        self.assertEqual(meta["source"]["row_count"], 3)
        req = demo_request() | dict(dataset=meta["dataset"], mapping=mapping(tr))
        data = self.send("evaluate", req)
        self.assertEqual(data["decision"], REFERENCE)
        self.assertEqual(data["source"]["group_count"], 1)
        return data

    def test_health_profiles_and_stresses(self):
        self.assertEqual(self.send("health")["status"], "ok")
        req = self.send("config")["demo"]
        for profile, base, protected in [("A","s2","s3"),("B","s3",None),("B2",None,None)]:
            r = self.send("evaluate", req | dict(profile=profile))["decision"]["results"]
            self.assertEqual((r["base_choice"]["selected"], r["protected_choice"]["selected"]), (base, protected))
        req["stresses"]["severe"]["required"] = True
        r = self.send("evaluate", req)["decision"]["results"]
        self.assertIsNone(r["protected_choice"]["selected"])
        self.send("evaluate", req | {"rate_locked": False}, status=422)

    def test_offline_assets_and_local_only_flow(self):
        connect = socket.socket.connect
        outside = []

        def local_only(sock, address):
            if address[0] != "127.0.0.1":
                outside.append(address)
                raise OSError("offline")
            return connect(sock, address)

        with patch.object(socket.socket, "connect", local_only):
            for asset in ("/", "/style.css", "/host.js", "/audit.js", "/app.js", "/review.js", "/market.js", "/mark.svg"):
                with closing(HTTPConnection("127.0.0.1", self.client.port, timeout=5)) as conn:
                    conn.request("GET", asset)
                    res = conn.getresponse()
                    self.assertEqual(res.status, 200)
                    for policy in ("frame-ancestors 'none'", "connect-src 'self'", "default-src 'self'"):
                        self.assertIn(policy, res.headers["Content-Security-Policy"])
                    source = res.read().replace(b"http://www.w3.org/2000/svg", b"")
                    self.assertNotIn(b"://", source)
            self.assertEqual(self.send("evaluate", self.send("config")["demo"])["decision"], REFERENCE)
            self.same(self.send("sources/file?format=json", DATA))
        self.assertEqual(outside, [])

    def test_csv_json_numeric_locale_and_wrapper(self):
        csv = (SAMPLE / "portfolio.tr.csv").read_bytes()
        self.same(self.send("sources/file?format=csv&delimiter=%3B", io.BytesIO(csv)), tr=True)
        for payload in (DATA, b'\xef\xbb\xbf{"rows":'+DATA+b'}'):
            meta = self.send("sources/file?format=json", payload)
            self.same(meta)
            self.assertEqual(meta["source"]["content_sha256"], sha256(payload).hexdigest())

    @unittest.skipUnless(find_spec("openpyxl") and find_spec("defusedxml"), "excel extra")
    def test_excel_numeric_and_formula_rejection(self):
        import openpyxl
        book = openpyxl.Workbook()
        try:
            sheet = book.active
            sheet.append(COLUMNS)
            for row in ROWS:
                sheet.append([row[k] for k in COLUMNS])
            for formula in (False, True):
                if formula:
                    sheet["B2"] = "=1+1"
                buf = io.BytesIO()
                book.save(buf)
                meta = self.send("sources/file?format=xlsx", buf.getvalue(), status=422 if formula else 200)
                if formula:
                    self.assertIn("formül", meta["error"])
                else:
                    self.same(meta)
        finally:
            book.close()

    @unittest.skipUnless(find_spec("pyarrow"), "parquet extra")
    def test_parquet_batches_decimal_and_nested_rejection(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        for nested in (False, True):
            rows = [row | {"rate": [row["rate"]] if nested else Decimal(str(row["rate"]))} for row in ROWS]
            buf = io.BytesIO()
            pq.write_table(pa.Table.from_pylist(rows), buf, row_group_size=1)
            meta = self.send("sources/file?format=parquet", buf.getvalue(), status=422 if nested else 200)
            if nested:
                self.assertIn("Parquet", meta["error"])
            else:
                self.same(meta)

    def test_unknown_columns_must_be_explicit(self):
        req = self.dataset([{**row,"X":1} for row in ROWS])
        self.send("evaluate", req, status=422)
        req["mapping"]["ignored"] = ["X"]
        self.assertEqual(self.send("evaluate", req)["decision"], REFERENCE)
        req["mapping"]["columns"]["principal"] = "group"
        self.send("evaluate", req, status=422)

    def test_custom_mapping_profile_no_stress(self):
        req = self.dataset([{"Havuz":"a","TL":"4.567,89","Kod":"a1","Oran":"%38","Pay":"0,77"}])
        req.update(stresses={}, profile="custom", custom=self.send("config")["profiles"]["A"],
                   mapping=dict(locale="tr", columns=dict(zip(COLUMNS, ["Havuz","TL","Kod","Oran","Pay"])),
                                units={"rate":"percent", "retention":"fraction"}))
        result = self.send("evaluate", req)["decision"]["results"]["base"]
        self.assertEqual(result["outcomes"][0]["retained"], "3517.2753")
        self.assertEqual(result["total"], "4567.89")
        req["mapping"]["units"]["rate"]="fraction"
        self.send("evaluate", req, status=422)

    def test_invalid_sources(self):
        for kind, bad in [("json", b'[]'), ("json", b'[{"a":1,"a":2}]'), ("json",b'[{"a":true}]'),
                          ("json",b'[{"a":1},{"b":2}]'), ("json",b'{"rows":[{"a":1}],"x":0}'),
                          ("json",b'[{"a":1}'), ("json",b'[{"token":"secret"}]'),
                          ("csv",b'x,X\n1,2'), ("csv",b'x,y\n1'), ("csv",b'\xff'),
                          ("xlsx",b'bad'), ("parquet",b'bad'), ("xls",b'bad')]:
            with self.subTest(kind=kind, bad=bad):
                result = self.send("sources/file?format="+kind, bad, status=422)
                self.assertNotIn("secret", str(result))

    def test_bounded_stream_rejection_without_partial_rows(self):
        with patch("deposit_renewal.tables.MAX_ROWS", 2):
            self.send("sources/file?format=json", DATA, status=422)
        with patch("deposit_renewal.server.MAX_BYTES", 128):
            self.send("sources/file?format=json", io.BytesIO(DATA), status=413)
        self.send("sources/file?format=csv", b","*9000, status=422)
        self.send("sources/file?format=csv&format=json", DATA, status=422)
        self.same(self.send("sources/file?format=json", DATA))

    def test_invalid_connection_config_rejected_at_startup(self):
        template = (SAMPLE/"sources.example.toml").read_text(encoding="utf8")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"sources.toml"
            for bad in (template.replace('relation = "renewals"', 'relation = "invalid name"'),
                        template.replace("DRL_SQLITE_PATH","./data.db"), template+'\npassword = "X"\n'):
                path.write_text(bad, encoding="utf8")
                with self.assertRaises(Invalid):
                    load_sources(path)

    def test_invalid_pairs_and_units(self):
        for rows in [ROWS+ROWS, ROWS+[ROWS[0] | dict(group="extra")],
                     [ROWS[0], ROWS[1] | dict(principal=1)],
                     [ROWS[0], ROWS[0] | dict(group="b",rate=0.4)]]:
            self.send("evaluate", self.dataset(rows), status=422)
        for key, bad in (("rate","35%"), ("retention",1.1), ("retention",None),
                         ("principal","1,23"), ("principal","1.001"), ("group","  ")):
            req = self.dataset([ROWS[0] | {key:bad}])
            self.assertIn("satırı 1", self.send("evaluate", req, status=422)["error"])
        for raw in ("100.00000000000000000000000000000000000000000000000001","-1","NaN","1.2,34"):
            with self.assertRaises(Invalid):
                number(raw, "en", "percent")

    def test_aggregate_unordered_exact_weight_no_rounding(self):
        groups = [(i, 1 if i % 2 else 2, "0.123456789123" if i % 2 else "0.9") for i in range(101)]
        rows = [row | dict(group=i, principal=p, retention=r) for row in ROWS for i,p,r in groups]
        req = self.dataset(rows)
        d = self.send("evaluate", req)["decision"]
        self.assertEqual(d["schema"], 2)
        self.assertEqual(d["results"]["base"]["total"], "152")
        expected = sum(Decimal(p)*Decimal(r) for _,p,r in groups)
        self.assertEqual(Decimal(d["results"]["base"]["outcomes"][0]["retained"]), expected)
        self.assertEqual(len(d["inputs"]["base"]["totals"]), 3)
        self.assertEqual(d["inputs"]["base"]["assumptions"], [])
        req["mapping"]["units"]["retention"] = "percent"
        self.assertIn("basamak", self.send("evaluate", req, status=422)["error"])
        self.send("evaluate", self.dataset(rows+[rows[0]]), status=422)
        self.send("evaluate", self.dataset(rows[:-1]), status=422)

    def test_sqlite_date_filter_immutable_source(self):
        before = sha256(self.source.read_bytes()).digest()
        with patch.dict(os.environ, DRL_SQLITE_PATH=str(self.source)):
            query = dict(alias="treasury", as_of=AS_OF)
            data = self.same(self.send("sources/read", query))
            self.assertNotIn(str(self.source.name), json.dumps(data))
            self.send("sources/read", query | dict(as_of="2026-01-01"), status=422)
            self.send("sources/read", query | dict(as_of=AS_OF+" OR 1=1"), status=422)
        self.assertEqual(sha256(self.source.read_bytes()).digest(), before)

    def test_loopback_rest_and_redirect_refusal(self):
        paths = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                paths.append(self.path)
                self.send_response(302 if self.path.startswith("/move") else 200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Location", "/other")
                self.end_headers()
                self.wfile.write(DATA)

        with HTTPServer(("127.0.0.1",0), Handler) as http:
            thread = threading.Thread(target=http.serve_forever, args=(.02,))
            thread.start()
            try:
                url = f"http://127.0.0.1:{http.server_port}"
                with patch.dict(os.environ, DRL_TEST_API=url+"/rows"):
                    data = self.same(self.send("sources/read", dict(alias="test", as_of=AS_OF)))
                    self.assertNotIn(url, json.dumps(data))
                with patch.dict(os.environ, DRL_TEST_API=url+"/move", DRL_REST_URL=url):
                    for alias in ("test", "finance"):
                        self.send("sources/read", dict(alias=alias, as_of=AS_OF), status=422)
                self.assertEqual(paths, ["/rows?as_of="+AS_OF, "/move?as_of="+AS_OF])
            finally:
                http.shutdown()
                thread.join()

    def test_local_only_schema_and_size(self):
        for headers in [{"Origin":"https://example.org"}, {"Host":"external"}, {"Sec-Fetch-Site":"cross-site"}]:
            self.send("health", headers=headers, status=403)
        self.send("evaluate", b"{}", status=415)
        self.send("evaluate", dict(key="x"*65536), status=413)
        self.send("evaluate", b'{"x":1,"x":1}', headers={"Content-Type":"application/json"}, status=422)
        for args in (dict(alias="undefined"),dict(alias="warehouse"),dict(alias="test",sql="select 1"),
                     dict(alias="test",url="http://example.org"),dict(alias="test",password="never-store")):
            result = self.send("sources/read", args | dict(as_of=AS_OF), status=422)
            self.assertNotIn("never-store", str(result))
        self.send("decisions?limit=31",status=422)
        self.send("decisions?offset=-1",status=422)
        self.send("decisions/missing", status=404)

    def test_sqlite_save_restart_export_tamper_and_pagination(self):
        req = self.dataset(ROWS)
        data = self.send("evaluate", req)
        payload = dict(request=req, preview_id=data["id"])
        self.send("decisions", payload | {"request":req | dict(profile="B")}, status=409)
        saved = self.send("decisions", payload)
        self.assertEqual(saved, self.send("decisions", payload))
        self.assertNotIn(req["dataset"], str(saved))
        for profile in ("A","B"):
            q = demo_request() | dict(profile=profile)
            self.send("decisions", dict(request=q, preview_id=self.send("evaluate", q)["id"]))
        pages = [self.send(f"decisions?limit=1&offset={i}")[0]["id"] for i in range(3)]
        self.assertEqual(len(set(pages)), 3)
        key = "decisions/" + saved["id"]
        with serving(self.db) as second:
            raw, headers = second.send(key+"/export",raw=True)
            self.assertEqual(json.loads(raw), saved)
            self.assertIn("attachment", headers["Content-Disposition"])
            self.assertEqual(headers["Cache-Control"], "no-store")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE decisions SET payload='{}' WHERE id=?", (saved["id"],))
        self.assertIn("bütünlüğü", self.send(key, status=422)["error"])

    def test_expiry_eviction_and_unknown_session(self):
        snapshots = Snapshots(ttl=0)
        key = snapshots.put(read_file(DATA, "json"),"json")["dataset"]
        snapshots.sweep()
        with self.assertRaises(Invalid):
            snapshots.get(key)
        req = self.dataset(ROWS)
        self.dataset(ROWS)
        self.dataset(ROWS)
        self.send("evaluate", req, status=422)

    def test_driver_protocol_bound_values_and_secret_redaction(self):
        calls = []

        class Driver:
            description = [("as_of",), ("amount",)]

            @contextmanager
            def open_readonly(self, **opts):
                calls.append(opts)
                self.done = False
                yield self

            def execute(self, sql, params):
                calls.append((sql,params))

            def fetchmany(self, size):
                if self.done:
                    return []
                self.done = True
                return [(date.fromisoformat(AS_OF), 1)]

        cfg = load_sources(SAMPLE / "sources.example.toml")["warehouse"]
        day = date.fromisoformat(AS_OF)
        for kind, placeholder in (("postgresql","%s"),("oracle",":1"),("mssql","?")):
            data = read_source(cfg | dict(kind=kind), day, {kind:Driver()})
            data.close()
            self.assertEqual(calls[-1], (f'SELECT * FROM "renewals" WHERE "as_of" = {placeholder}', (day,)))
            self.assertEqual(calls[-2], dict(dsn_env="DRL_PG_DSN", timeout=5))
        with patch.dict(os.environ, DRL_REST_URL="https://user:" + "fixture" + "@localhost/"):
            res = self.send("sources/read", dict(alias="finance", as_of=AS_OF), status=422)
            self.assertNotIn("never-store", str(res))
