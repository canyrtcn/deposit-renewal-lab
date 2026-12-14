"""No visible windows or real user directories."""
from decimal import Decimal
from importlib.util import find_spec
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

if not all(find_spec(p) for p in ("fastapi","ijson","uvicorn")):
    raise unittest.SkipTest("web dependencies")

from deposit_renewal.desktop import write_report
from deposit_renewal.launcher import Controller, StudyJob
from deposit_renewal.mapping import number
from deposit_renewal.market import instant
from deposit_renewal.runtime import open_view
from deposit_renewal.tables import Invalid
from deposit_renewal.workspace import (DB, data_home, fingerprint, inspect_db,
                                      settings, single_instance, verify_copy)
from tests.support import Client, SAMPLE, mapping


def save(client):
    req=client.send("config")["demo"]
    val=client.send("evaluate",req)
    return client.send("decisions",dict(request=req,preview_id=val["id"]))


class Launch(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"Türkçe boşluk İğdır"
        self.home=self.root/"Kullanıcı verisi"
        self.legacy=self.root/".local"/DB
        self.c=Controller(self.home,legacy=self.legacy)
        self.addCleanup(self.c.stop)

    def test_zero_network_temp_service_and_proof(self):
        with patch("deposit_renewal.updates.GitHub.get",side_effect=AssertionError), \
             patch("deposit_renewal.evds.fetch",side_effect=AssertionError), \
             patch("webbrowser.open_new_tab",side_effect=AssertionError):
            ep=self.c.start("demo")
            client=Client(ep.port)
            self.assertTrue(client.send("config")["offline"])
            self.assertNotIn("x-proof",client.send("health",raw=True)[1])
            client.send("market/evds",{},status=403)
            client.send("mappings",{},status=403)
            client.send("update",status=404)
            save(client)
            self.c.stop()
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1",ep.port),timeout=.3).close()
            client=Client(self.c.start("demo").port)
            self.assertEqual(client.send("decisions"),[])
            self.assertFalse(self.c.db.exists())

    def test_registered_source_profiles_and_browser_port_independence(self):
        self.c.import_file("profiles.json",SAMPLE/"profiles.json")
        self.c.import_file("mappings.json",SAMPLE/"mappings.json")
        self.c.import_file("sources.toml",SAMPLE/"sources.example.toml")
        with self.assertRaises(Invalid):
            self.c.import_file("profiles.json",SAMPLE/"profiles.json")
        with self.assertRaises(Invalid):
            self.c.start("institution",source="warehouse")
        client=Client(self.c.start("institution","Örnek v3","treasury","Portföy TR").port)
        cfg=client.send("config")
        self.assertEqual(cfg["demo"]["custom"]["institution"],"Örnek")
        self.assertEqual([s["alias"] for s in cfg["sources"]],["treasury"])
        self.assertEqual(cfg["selection"]["mapping"],"Portföy TR")
        key=save(client)["id"]
        item=dict(name="Yeni",**mapping())
        client.send("mappings",item)
        client.send("mappings",item,status=422)
        client.send("mappings",{"sql":"not a setting"},status=422)
        for f in (self.c.check,self.c.install,self.c.save_backup):
            with self.assertRaises(Invalid):
                f()
        self.c.stop()
        self.assertEqual(self.c.catalog()["last"]["profile"],"Örnek v3")
        api=Client(self.c.start("api","B2").port)
        self.assertEqual(api.send("config")["demo"]["profile"],"B2")
        self.assertEqual(api.send("config")["mappings"][-1],item)
        self.assertEqual(api.send("decisions/"+key)["id"],key)
        self.c.stop()
        snapshot=self.c.save_backup()
        self.assertEqual(verify_copy(snapshot),1)
        self.assertEqual(fingerprint(snapshot),fingerprint(self.home))
        self.assertNotIn("treasury",json.dumps(self.c.diagnose()))

    def test_invalid_config_preserves_original(self):
        self.c.import_file("sources.toml",SAMPLE/"sources.example.toml")
        bad=self.root/"bad.toml"
        bad.write_text('[sources.x]\nkind="rest"\ntoken="test"',encoding="utf8")
        with self.assertRaises(Invalid):
            self.c.import_file("sources.toml",bad)
        self.assertIn("finance",self.c.catalog()["aliases"])
        with self.assertRaises(Invalid):
            self.c.import_file("../other",bad)
        self.assertEqual(settings(self.home,"mappings.json"),[])

    def test_legacy_copy_only_once_and_custom_db(self):
        other=Controller(self.root/"old",db=self.legacy)
        try:
            key=save(Client(other.start("api").port))["id"]
        finally:
            other.stop()
        before=self.legacy.read_bytes()
        client=Client(self.c.start("api","B").port)
        self.assertEqual(client.send("decisions/"+key)["id"],key)
        save(client)
        self.c.stop()
        self.c.prepare()
        self.assertEqual(inspect_db(self.c.db)[0],2)
        self.assertEqual(before,self.legacy.read_bytes())

    def test_invalid_legacy_no_partial_copy(self):
        self.legacy.parent.mkdir()
        self.legacy.write_bytes(b"bad database")
        import sqlite3
        with self.assertRaises(sqlite3.DatabaseError):
            self.c.prepare()
        self.assertFalse(self.c.db.exists())

    def test_check_does_not_migrate_or_write_user_data(self):
        self.legacy.parent.mkdir()
        self.legacy.write_bytes(b"old")
        with patch("deposit_renewal.launcher.Updater") as updater:
            updater.return_value.check.return_value=None
            self.assertIsNone(self.c.check())
            updater.assert_called_once_with(self.home,self.legacy)
        self.assertFalse(self.c.db.exists())
        self.assertEqual(self.legacy.read_bytes(),b"old")

    def test_window_policy_and_port_collision(self):
        ep=self.c.start("demo")
        with patch("webbrowser.open_new_tab",return_value=True) as tab:
            self.assertTrue(open_view(ep))
            tab.assert_called_once_with(ep.url)
        def fake(url,*,allow,popups,privileged_bridge):
            self.assertTrue(allow(url+"/api/config"))
            for other in ("https://example.org",url+"@example.org",url+".evil",url+"2/",
                          "file:///tmp/test","javascript:void(0)",url+"/\\evil"):
                self.assertFalse(allow(other))
            self.assertFalse(popups or privileged_bridge)
            return "embedded"
        self.assertEqual(open_view(ep,fake),"embedded")
        with self.assertRaises(OSError):
            Controller(self.root/"second").start("demo",port=ep.port)
        self.assertEqual(Client(ep.port).send("health")["status"],"ok")

    def test_lock_and_focus(self):
        with single_instance(self.home) as first:
            self.assertTrue(first)
            with single_instance(self.home) as second:
                self.assertFalse(second)
            self.assertTrue((self.home/"focus").exists())
        with single_instance(self.home) as again:
            self.assertTrue(again)

    def test_home_platforms(self):
        with patch.dict("os.environ",{"LOCALAPPDATA":str(self.root),"XDG_DATA_HOME":str(self.home)}):
            with patch("sys.platform","win32"):
                self.assertEqual(data_home(),self.root/"DepositRenewalLab")
            with patch("sys.platform","linux"):
                self.assertEqual(data_home(),self.home/"deposit-renewal-lab")
            with patch("sys.platform","darwin"):
                self.assertEqual(data_home(),Path.home()/"Library/Application Support/DepositRenewalLab")

    def test_locale_utf8_bom_line_endings_and_offsets(self):
        self.assertEqual(number("1.234,56","tr"),Decimal("1234.56"))
        self.assertEqual(instant("2026-12-11T21:30Z"),instant("2026-12-12T00:30+03:00"))
        with self.assertRaises(Invalid):
            instant("2026-12-11T21:30")
        client=Client(self.c.start("api").port)
        text=(SAMPLE/"portfolio.tr.csv").read_text(encoding="utf-8-sig")
        ids=[]
        for sep,enc in (("\n","utf8"),("\r\n","utf-8-sig")):
            body=text.replace("\n",sep).encode(enc)
            meta=client.send("sources/file?format=csv&delimiter=%3B",body)
            req=client.send("config")["demo"] | dict(dataset=meta["dataset"],mapping=mapping(True))
            ids.append(client.send("evaluate",req)["decision"]["decision_sha256"])
        self.assertEqual(ids[0],ids[1])

    @unittest.skipUnless(find_spec("numpy"),"research extra")
    def test_separate_study_save_and_cancel(self):
        result=StudyJob().run({})
        self.assertEqual(result["forecast"]["status"],"blocked_latest_only")
        path=self.root/"Çalışma raporu.json"
        write_report(path,result)
        with self.assertRaises(FileExistsError):
            write_report(path,result)
        self.assertEqual(json.loads(path.read_bytes()),result)
        job=StudyJob()
        job.cancel()
        with self.assertRaisesRegex(Invalid,"iptal"):
            job.run({})
        self.assertFalse(self.c.db.exists())
