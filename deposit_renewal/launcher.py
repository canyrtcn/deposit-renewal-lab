"""Native controller. Only the UI layer can request updates or open a window."""
from contextlib import ExitStack
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading

from . import __version__
from .mapping import PROFILES
from .runtime import verified_service
from .server import create_app, DEFAULT_DB
from .tables import Invalid
from .updates import Updater, FLAGS, target
from .workspace import (DB, backup, import_settings, inspect_db, migrate_legacy,
                        settings, sources, verify_copy, write_json)

ROOT = Path(__file__).resolve().parents[1]


class Controller:
    """Serialize commands on the control worker. Stop and drain before backup or install."""
    def __init__(self, home, db=None, legacy=DEFAULT_DB):
        self.home, self.legacy = home, legacy
        home.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.db = db or home / DB
        self.endpoint = self.mode = self.plan = None
        self.stack = ExitStack()
        self.pending_restart = False
        self.gateway = None

    def idle(self):
        if self.endpoint or self.pending_restart:
            raise Invalid("Hizmeti durdurun veya etkinleştirmek için yeniden başlatın.")

    def catalog(self):
        return dict(profiles=[*PROFILES, *(v["name"] for v in settings(self.home,"profiles.json"))],
                    aliases=[k for k,v in sources(self.home).items() if v["kind"] in ("rest","sqlite")],
                    mappings=[v["name"] for v in settings(self.home,"mappings.json")],
                    last=settings(self.home,"selection.json"))

    def prepare(self):
        if self.db == self.home / DB:
            migrate_legacy(self.home, self.legacy)

    def start(self, mode, profile="A", source="", mapping="", port=0, *,
              control_origin=None, remember_selection=True):
        self.idle()
        if mode not in {"demo","institution","api"}:
            raise Invalid("Çalışma modu geçersiz.")
        with ExitStack() as resources:
            if mode == "demo":
                tmp = resources.enter_context(tempfile.TemporaryDirectory(prefix="drl-"))
                app = create_app(Path(tmp)/DB,offline=True)
            else:
                options = self.catalog()
                if (profile not in options["profiles"] or source and source not in options["aliases"]
                        or mapping and mapping not in options["mappings"]):
                    raise Invalid("Profil, kaynak veya eşleme bulunamadı.")
                self.prepare()
                choice = dict(profile=profile,source=source,mapping=mapping)
                app = create_app(self.db,self.home/"sources.toml" if source else None,
                                 workspace=self.home,selection=choice)
            app.state.control_origin=control_origin
            endpoint = resources.enter_context(verified_service(app,port))
            if mode != "demo" and remember_selection:
                write_json(self.home/"selection.json",choice)
            self.stack = resources.pop_all()
        self.endpoint, self.mode, self.gateway = endpoint, mode, app.state.copilot
        return endpoint

    def stop(self):
        self.stack.close()
        self.endpoint = self.mode = self.gateway = None

    def import_file(self, name, path):
        self.idle()
        import_settings(self.home,name,path)

    def save_backup(self):
        self.idle()
        self.prepare()
        return backup(self.home,self.db)

    def diagnose(self):
        count = inspect_db(self.db)[0] if self.db.exists() else 0
        optional = {pkg:find_spec(pkg) is not None for pkg in
                    ("cryptography","numpy","openpyxl","pyarrow","defusedxml")}
        return dict(version=__version__,platform=target(),python=sys.version.split()[0],
                    sqlite=sqlite3.sqlite_version,records=count,
                    free_mib=shutil.disk_usage(self.home).free//2**20,modules=optional)

    def check(self):
        self.idle()
        self.plan = None
        source = self.legacy if self.db == self.home/DB and not self.db.exists() and self.legacy.is_file() else self.db
        self.plan = Updater(self.home,source).check()
        return self.plan

    def install(self):
        self.idle()
        if self.plan is None:
            raise Invalid("Önce sürümü denetleyin.")
        self.prepare()
        plan, self.plan = self.plan, None
        saved = Updater(self.home,self.db).install(plan)
        self.pending_restart = True
        return saved


class StudyJob:
    """Run research outside the UI process. Only this child can be cancelled."""
    def __init__(self):
        self.cancelled = threading.Event()
        self.process = None

    def cancel(self):
        self.cancelled.set()
        process = self.process
        if process and process.poll() is None:
            process.terminate()

    def run(self, options):
        if not find_spec("numpy"):
            raise Invalid("Araştırma için NumPy gerekiyor.")
        command = [sys.executable,"-I","-B","-X","utf8",str(ROOT/"start.py"),"--study"]
        with subprocess.Popen(command,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,creationflags=FLAGS) as proc:
            self.process = proc
            if self.cancelled.is_set():
                self.cancel()
            try:
                out, _ = proc.communicate(json.dumps(options).encode(),timeout=180)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise Invalid("Araştırma süre sınırını aştı.") from None
            finally:
                self.process = None
            if self.cancelled.is_set():
                raise Invalid("Araştırma iptal edildi.")
            if proc.returncode:
                raise Invalid("Seri, tarih ve yayım arşivlerini denetleyin.")
            return json.loads(out)


def study_worker():
    from . import study
    options = json.load(sys.stdin)
    if not options:
        report = study.public_sample()
    else:
        y = study.load_csv(Path(options["deposit"]),options["code"])
        x = study.load_csv(Path(options["repo"]),study.POLICY)
        report = study.run(y,x,options["through"],options["as_of"],retrospective=True)
    json.dump(report,sys.stdout,allow_nan=False)


def self_test(home, expected):
    """Same packaged imports and listener as a normal launch, no display or live data."""
    from .center import Center, control_app
    from http.client import HTTPConnection
    if __version__!=expected:
        raise RuntimeError("Yapı sürümü uyumsuz.")
    verify_copy(home)
    app = create_app(home/DB,offline=True)
    with verified_service(app) as ep:
        conn = HTTPConnection("127.0.0.1",ep.port,timeout=5)
        try:
            for url in ("/","/host.js","/api/config","/studio.js","/bridges.js","/api/ai/tools"):
                conn.request("GET",url)
                res = conn.getresponse()
                if res.status != 200 or not res.read():
                    raise RuntimeError("Arayüz doğrulanamadı.")
        finally:
            conn.close()
    center=Center(Controller(home))
    with verified_service(control_app(center)) as ep:
        conn=HTTPConnection("127.0.0.1",ep.port,timeout=5)
        try:
            for path in ("/","/center.js","/center.css"):
                conn.request("GET",path)
                response=conn.getresponse()
                if response.status!=200 or not response.read():
                    raise RuntimeError("Control assets unavailable")
            for action in ("status","start","stop"):
                conn.request("POST","/control/"+action,'{"mode":"workspace"}' if action=="start" else "{}",
                             {"X-Control":center.secret,"Content-Type":"application/json"})
                response=conn.getresponse()
                if response.status!=200 or not response.read():
                    raise RuntimeError("Control lifecycle failed")
        finally:
            conn.close()
            center.control.stop()
