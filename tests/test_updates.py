"""Signed next-version fixtures, a loopback-only release server and private stores."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import stat
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.request import Request
import zipfile

if not all(find_spec(p) for p in ("fastapi","ijson","uvicorn","cryptography")):
    raise unittest.SkipTest("desktop dependencies")

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from deposit_renewal import __version__, updates as u
from deposit_renewal.launcher import Controller
from deposit_renewal.tables import Invalid
from deposit_renewal.workspace import DB, fingerprint, verify_copy
from release_tools.build import files_for, sign_build, TARGETS
from tests.support import Client, SAMPLE
from tests.test_desktop import save

NEXT=__version__.rsplit(".",1)[0]+"."+str(u.version(__version__)[2]+1)


@contextmanager
def mock_github(data):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            route=self.path.removeprefix("/repos/"+u.REPO+"/releases/")
            data.hits.append((route,self.headers["Accept"],self.headers.get("Authorization")))
            body={"assets/1":data.raw,"assets/2":data.zip,"latest":u.canonical(data.latest)}.get(route)
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1",0),Handler) as server:
        worker=threading.Thread(target=server.serve_forever,args=(.02,))
        worker.start()
        try:
            api=u.GitHub()
            api._base=f"http://127.0.0.1:{server.server_port}/repos/{u.REPO}/releases/"
            yield api
        finally:
            server.shutdown()
            worker.join()


def asset(name,id,content):
    return dict(name=name,id=id,state="uploaded",size=len(content),digest="sha256:"+sha256(content).hexdigest())


class Releases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=Ed25519PrivateKey.generate()
        cls.pub=cls.key.public_key().public_bytes_raw()
        cls.os_id=u.target()
        files=files_for(cls.os_id,cls.pub,b"test shim")
        init=next(n for n in files if n.endswith("deposit_renewal/__init__.py"))
        files[init]=files[init].replace(__version__.encode(),NEXT.encode())
        with tempfile.TemporaryDirectory() as tmp:
            path,doc=sign_build(Path(tmp),cls.os_id,files,cls.key,NEXT)
            cls.package=path.read_bytes()
            cls.manifest=path.with_suffix(".json").read_bytes()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)/"Sürüm testi"
        self.home.mkdir()
        self.raw,self.zip=self.manifest,self.package
        self.latest=dict(tag_name="v"+NEXT,draft=False,prerelease=False,
                         assets=[asset("lab-"+self.os_id+".json",1,self.raw),
                                 asset("lab-"+self.os_id+".zip",2,self.zip)])
        self.hits=[]
        self.api=self.enterContext(mock_github(self))
        self.up=u.Updater(self.home,self.home/DB,public=self.pub,client=self.api)

    def populate(self):
        c=Controller(self.home,legacy=self.home/"absent")
        try:
            for name,example in (("profiles.json","profiles.json"),("mappings.json","mappings.json"),
                                 ("sources.toml","sources.example.toml")):
                c.import_file(name,SAMPLE/example)
            save(Client(c.start("api","Örnek v3","finance","Portföy TR").port))
        finally:
            c.stop()
        return fingerprint(self.home)

    def test_signed_check_opt_in_copy_health_and_tamper(self):
        old=self.populate()
        self.assertEqual(self.hits,[])
        plan=self.up.check()
        self.assertEqual([x[0] for x in self.hits],["latest","assets/1"])
        self.assertGreater(plan.space,len(self.package))
        snapshot=self.up.install(plan)
        self.assertEqual(self.hits[-1],("assets/2","application/octet-stream",None))
        self.assertEqual(self.up.marker.read_text(),NEXT)
        self.assertEqual(fingerprint(snapshot),old)
        self.assertEqual(fingerprint(self.home),old)
        self.assertEqual(verify_copy(snapshot),1)
        root=self.up.resolve(NEXT)
        (root/"start.py").write_bytes(b"# changed")
        with self.assertRaises(Invalid):
            self.up.resolve(NEXT)
        self.assertEqual(fingerprint(self.home),old)

    def test_draft_preview_downgrade_tag_and_platform(self):
        original=self.latest.copy()
        for change in (dict(draft=True),dict(prerelease=True),dict(tag_name="v0.1.0"),
                       dict(tag_name="v"+NEXT+"-beta"),dict(tag_name="v99.0.0"),dict(assets=[])):
            self.latest=original | change
            with self.subTest(change=change),self.assertRaises(Invalid):
                self.up.check()
        self.latest=original | dict(tag_name="v"+__version__)
        self.assertIsNone(self.up.check())
        self.assertFalse(any(x[0]=="assets/2" for x in self.hits))

    def test_signed_wrong_os_repo_and_path(self):
        for changes in (dict(target="other"),dict(repo="another/project"),dict(files={"../a":"0"*64})):
            doc=json.loads(self.raw)["release"] | changes
            raw=u.canonical(dict(release=doc,signature=self.key.sign(u.canonical(doc)).hex()))
            with self.assertRaises(Invalid):
                u.verify(raw,self.pub,self.os_id)

    def test_api_sha_missing_or_inconsistent(self):
        for value in (None,"sha256:"+"0"*64):
            self.latest["assets"][1]["digest"]=value
            with self.assertRaises(Invalid):
                self.up.check()

    def test_forged_manifest_even_with_matching_api_digest(self):
        doc=json.loads(self.raw)
        doc["release"]["notes"]="changed"
        self.raw=u.canonical(doc)
        self.latest["assets"][0]=asset("lab-"+self.os_id+".json",1,self.raw)
        with self.assertRaisesRegex(Invalid,"imzası"):
            self.up.check()

    def test_low_disk_before_and_after_confirmation(self):
        plan=self.up.check()
        with patch.object(shutil,"disk_usage",return_value=SimpleNamespace(free=1)):
            for action in (self.up.check,lambda:self.up.install(plan)):
                with self.assertRaisesRegex(Invalid,"boş alan"):
                    action()
        self.assertNotIn("assets/2",[x[0] for x in self.hits])

    def test_backup_growth_requires_new_check(self):
        plan=self.up.check()
        self.populate()
        with self.assertRaisesRegex(Invalid,"boyutu"):
            self.up.install(plan)
        self.assertNotIn("assets/2",[x[0] for x in self.hits])

    def test_truncation_and_corrupt_asset(self):
        plan=self.up.check()
        for body in (self.zip[:-10],b"x"+self.zip[1:]):
            self.zip=body
            with self.assertRaises(Invalid):
                self.up.install(plan)
            self.assertFalse(self.up.marker.exists())
            self.assertEqual(list((self.home/"versions").iterdir()),[])

    def test_failed_migration_leaves_original_untouched(self):
        old=self.populate()
        def corrupt(root,data,ver):
            (data/"selection.json").write_bytes(b"{}")
        with patch.object(u,"probe",side_effect=corrupt),self.assertRaisesRegex(Invalid,"Göç"):
            self.up.install(self.up.check())
        self.assertEqual(old,fingerprint(self.home))
        self.assertFalse(self.up.marker.exists())

    def test_failed_installed_probe_keeps_prior_marker_and_backup(self):
        old=self.populate()
        self.up.marker.write_text(__version__,encoding="ascii")
        def fail_after_switch(root,data,ver):
            if (self.home/"versions"/NEXT).exists():
                self.assertEqual(self.up.marker.read_text(),__version__)
                raise Invalid("health")
        with patch.object(u,"probe",side_effect=fail_after_switch),self.assertRaisesRegex(Invalid,"health"):
            self.up.install(self.up.check())
        self.assertEqual(old,fingerprint(self.home))
        self.assertEqual(old,fingerprint(next((self.home/"backups").iterdir())))
        self.assertEqual(self.up.marker.read_text(),__version__)
        self.assertEqual(list((self.home/"versions").iterdir()),[])

    def test_marker_write_failure_is_retryable(self):
        before=self.populate()
        self.up.marker.write_text(__version__,encoding="ascii")
        original=u.atomic
        def fail_marker(path,data):
            if path==self.up.marker:
                raise OSError("marker busy")
            return original(path,data)
        with patch.object(u,"atomic",side_effect=fail_marker),patch.object(u,"probe"),self.assertRaisesRegex(OSError,"marker busy"):
            self.up.install(self.up.check())
        self.assertEqual(self.up.marker.read_text(),__version__)
        self.assertEqual(before,fingerprint(self.home))
        self.assertFalse((self.home/"versions"/NEXT).exists())

    def test_redirect_allowlist_drops_authorization(self):
        request=Request(u.API+"assets/2",headers={"Authorization":"dummy"})
        redirect=u.Redirects()
        def location(dest):
            return redirect.redirect_request(request,None,302,None,{},dest)
        for url in ("http://objects.githubusercontent.com/x","https://other.example/asset",
                    "https://user" + "@release-assets.githubusercontent.com/a","https://127.0.0.1/x"):
            with self.assertRaises(Invalid):
                location(url)
        self.assertFalse(location("https://release-assets.githubusercontent.com/file").has_header("Authorization"))

    def test_zip_paths_symlinks_and_expansion(self):
        for name in ("../test","/test","C:/test","a\\b","NUL.txt","x./path","a:stream"):
            with self.assertRaises(Invalid):
                u.safe_name(name)
        path=self.home/"test.zip"
        for mode,size in ((stat.S_IFLNK,20),(stat.S_IFREG,1)):
            with zipfile.ZipFile(path,"w") as z:
                info=zipfile.ZipInfo("link")
                info.external_attr=mode<<16
                z.writestr(info,b"test")
            with self.assertRaises(Invalid):
                u.extract(path,self.home/"unsafe",dict(files={"link":sha256(b"test").hexdigest()},unpacked=size))

    def test_platform_tree_and_no_personal_files(self):
        for target in TARGETS:
            files=files_for(target,self.pub,b"test shim")
            self.assertFalse(any(any(bad in name for bad in (".local","sqlite3",".dpapi","__pycache__",
                                                               "sources.local","session.lock")) for name in files))
            if target.startswith("macos"):
                import plistlib
                base="Deposit Renewal Lab.app/Contents/"
                name=plistlib.loads(files[base+"Info.plist"])["CFBundleExecutable"]
                self.assertTrue(files[base+"MacOS/"+name].startswith(b"#!/bin/sh\n"))
            elif target.startswith("linux"):
                self.assertIn(b"Terminal=false",files["menu.desktop"])
                self.assertNotIn(b"\r",files["run.sh"])
