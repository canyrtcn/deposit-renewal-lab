"""Driver contract tests. No enterprise credentials or services."""
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from deposit_renewal.connectors import ManagedReadOnlyAdapter, load_sources, read_source
from deposit_renewal.tables import Invalid

DAY=date(2026,12,14)
SAMPLE=Path(__file__).resolve().parents[1]/"examples"
SQL=load_sources(SAMPLE/"sources.example.toml")["warehouse"]


class Connection:
    """Real transient SQLite read-only session under a DB-API test shim."""
    def __init__(self,kind,fault=None):
        self.db=sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE renewals(as_of,amount)")
        self.db.execute("INSERT INTO renewals VALUES(?,?)",(DAY.isoformat(),100))
        self.db.commit()
        self.db.execute("PRAGMA query_only=ON")
        self.kind=kind
        self.fault=fault
        self.events=[]
        self.calls=[]
        self.fetched=False

    def cursor(self):
        parent=self

        class Cursor:
            def __init__(self):
                self.cur=parent.db.cursor()

            def execute(self,sql,params):
                parent.calls.append((sql,params))
                if parent.fault=="timeout":
                    raise TimeoutError("sensitive")
                self.cur.execute(sql.replace("%s","?").replace(":1","?"),(params[0].isoformat(),))
                self.description=self.cur.description

            def fetchmany(self,size):
                if parent.fault=="disconnect" and parent.fetched:
                    raise ConnectionError("sensitive")
                parent.fetched=True
                if parent.fault=="date":
                    return [("2026-12-13",1)]
                return self.cur.fetchmany(size)

            def close(self):
                parent.events.append("cursor.close")
                self.cur.close()
        return Cursor()

    def rollback(self):
        self.events.append("rollback")
        self.db.rollback()

    def close(self):
        self.events.append("connection.close")
        self.db.close()


class SQLContract(unittest.TestCase):
    def driver(self,kind,fault=None):
        self.db=Connection(kind,fault)
        def connect(*,dsn_env,timeout):
            self.assertEqual((dsn_env,timeout),("DRL_PG_DSN",5))
            return self.db
        def verify(db,timeout):
            return fault!="unverified" and timeout==5 and db.db.execute("PRAGMA query_only").fetchone()==(1,)
        return ManagedReadOnlyAdapter(connect,verify)

    def test_enterprise_binding_and_cleanup(self):
        for kind,ph in [("postgresql","%s"),("mssql","?"),("oracle",":1")]:
            driver=self.driver(kind)
            table=read_source(SQL|dict(kind=kind),DAY,{kind:driver})
            try:
                self.assertEqual(list(table.scan()),[(1,(Decimal(100),))])
                self.assertEqual(self.db.calls,[(f'SELECT * FROM "renewals" WHERE "as_of" = {ph}', (DAY,))])
                self.assertEqual(self.db.events,["cursor.close","rollback","connection.close"])
            finally:
                table.close()

    def test_write_rejected_in_cursor_and_backend(self):
        for kind in ("postgresql","mssql","oracle"):
            driver=self.driver(kind)
            with driver.open_readonly(dsn_env="DRL_PG_DSN",timeout=5) as cursor:
                for sql,args in [('UPDATE renewals SET amount=0',()),('DELETE FROM renewals',()),
                                 ('SELECT * FROM "renewals" WHERE "as_of" = ?',("2026-12-14",))]:
                    with self.assertRaises(Invalid):
                        cursor.execute(sql,args)
                self.assertFalse(self.db.calls)
                with self.assertRaises(sqlite3.OperationalError):
                    self.db.db.execute("UPDATE renewals SET amount=0")
                self.assertEqual(self.db.db.execute("SELECT amount FROM renewals").fetchone(),(100,))
            self.assertEqual(self.db.events[-2:],["rollback","connection.close"])

    def test_readonly_attestation_timeout_disconnect_bad_date(self):
        for fault in ("unverified","timeout","disconnect","date"):
            for kind in ("postgresql","mssql","oracle"):
                with self.subTest(kind=kind,fault=fault):
                    driver=self.driver(kind,fault)
                    with self.assertRaises(Invalid) as err:
                        read_source(SQL|dict(kind=kind),DAY,{kind:driver})
                    self.assertNotIn("sensitive",str(err.exception))
                    self.assertEqual(self.db.events[-2:],["rollback","connection.close"])
                    if fault=="unverified":
                        self.assertFalse(self.db.calls)

    def test_deadline_even_when_driver_returns_normally(self):
        driver=self.driver("postgresql")
        with patch("deposit_renewal.connectors.time.monotonic",side_effect=[0,1,6]):
            with self.assertRaisesRegex(Invalid,"süresi"):
                read_source(SQL,DAY,{"postgresql":driver})
        self.assertEqual(self.db.events[-2:],["rollback","connection.close"])


class Paging(unittest.TestCase):
    def setUp(self):
        self.paths=[]
        self.fault=None
        self.rows=json.loads((SAMPLE/"portfolio.json").read_bytes())
        owner=self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_GET(self):
                u=urlsplit(self.path)
                query=parse_qs(u.query)
                owner.paths.append((u.path,query))
                n=2 if "cursor" in query else 1
                start=2 if n==2 else 0
                batch=[dict(row_id=i+1,**r) for i,r in enumerate(owner.rows)][start:start+2]
                result=dict(as_of=DAY.isoformat(),snapshot="snapA",rows=batch,total=3,
                            next_cursor="C2" if n==1 else None)
                if n==1 and owner.fault=="url":
                    result["next_cursor"]="https://example.org/redirect"
                if n==2:
                    if owner.fault=="snapshot":
                        result["snapshot"]="snapB"
                    if owner.fault=="date":
                        result["as_of"]="2026-12-15"
                    if owner.fault=="count":
                        result["total"]=4
                    if owner.fault=="duplicate":
                        batch[0]["row_id"]=2
                    if owner.fault=="order":
                        batch[0]["row_id"]=0
                    if owner.fault=="schema":
                        batch[0]["extra"]="x"
                    if owner.fault=="partial":
                        batch.clear()
                    if owner.fault=="loop":
                        result["next_cursor"]="C2"
                    if owner.fault=="disconnect":
                        self.close_connection=True
                        return
                data=json.dumps(result).encode()
                self.send_response(302 if n==2 and owner.fault=="redirect" else 200)
                self.send_header("Content-Type","application/json")
                if n==2 and owner.fault=="short":
                    self.send_header("Content-Length",str(len(data)+5))
                self.end_headers()
                self.wfile.write(data)
        srv=HTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=srv.serve_forever,args=(.02,))
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(thread.join,5)
        self.addCleanup(srv.shutdown)
        self.enterContext(patch.dict(os.environ,DRL_PAGED=f"http://127.0.0.1:{srv.server_port}/feed"))
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file=folder/"sources.toml"
        self.file.write_text('[sources.feed]\nkind="rest"\nurl_env="DRL_PAGED"\npage_key="row_id"\n')
        self.config=load_sources(self.file)["feed"]

    def test_two_pages_fixed_path_snapshot_and_values(self):
        t=read_source(self.config,DAY,{})
        try:
            self.assertEqual(t.count,3)
            self.assertEqual(len(t.snapshot_sha256),64)
            self.assertNotIn("row_id",t.columns)
            self.assertEqual([r[t.columns.index("offer")] for _,r in t.scan()],["s1","s2","s3"])
            self.assertEqual(self.paths,[("/feed",dict(as_of=[DAY.isoformat()],limit=["512"])),
                ("/feed",dict(as_of=[DAY.isoformat()],limit=["512"],snapshot=["snapA"],cursor=["C2"]))])
        finally:
            t.close()

    def test_incomplete_or_changed_pages_are_atomic(self):
        for fault in ("url","order","duplicate","schema","snapshot","count","partial","loop",
                      "redirect","short","disconnect","date"):
            self.fault=fault
            self.paths.clear()
            with self.subTest(fault=fault),self.assertRaises(Invalid):
                read_source(self.config,DAY,{})
            self.assertEqual(len(self.paths),1 if fault=="url" else 2)

    def test_api_exposes_no_partial_snapshot(self):
        try:
            from tests.support import serving,mapping
        except ImportError:
            self.skipTest("web extra")
        with serving(self.file.parent/"qa.db",self.file) as client:
            q=dict(as_of=str(DAY),alias="feed")
            self.fault="disconnect"
            self.assertNotIn("dataset",client.send("sources/read",q,status=422))
            self.fault=None
            meta=client.send("sources/read",q)
            req=client.send("config")["demo"]|dict(dataset=meta["dataset"],mapping=mapping())
            rec=client.send("evaluate",req)
            self.assertIn("snapshot_sha256",rec["source"])
            self.assertNotIn("snapA",str(rec))
            self.assertEqual(rec["decision"],json.loads((SAMPLE/"decision-a.json").read_bytes()))
