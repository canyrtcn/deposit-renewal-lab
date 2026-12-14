"""Authenticated control plane. It owns a different origin from every workspace."""
import asyncio
import base64
from pathlib import Path
import os
import subprocess
import secrets
import tempfile
import threading
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from . import __version__
from .launcher import StudyJob
from .runtime import open_view, verified_service
from .server import STATIC
from .tables import Invalid, parse_json
from .workspace import FILES, MARGIN

ASSETS = {"desk.js":"text/javascript","desk.css":"text/css","":"text/html","center.css":"text/css","workspace.css":"text/css",
          "style.css":"text/css","center.js":"text/javascript","mark.svg":"image/svg+xml"}
MODES = {"workspace":"institution","institution":"institution","api":"api"}


def decode(text, bound):
    raw=base64.b64decode(text,validate=True)
    if not 0<len(raw)<=bound:
        raise Invalid("size")
    return raw


class Center:
    def __init__(self,control):
        self.control=control
        self.origin=None
        self.native=False
        self.secret=secrets.token_urlsafe(32)
        self.lock=threading.Lock()
        self.quit=threading.Event()
        self.last=time.monotonic()
        self.study=None
        self.view=None

    def status(self):
        c=self.control
        from .workspace import appearance
        g=c.gateway
        return dict(appearance=appearance(c.home),native_available=os.name=="nt",version=__version__,mode=self.view,service=c.mode,url=c.endpoint.url if c.endpoint else None,
                    active=g.active_model if g else "", restart=c.pending_restart,
                    research=self.study is not None)

    def command(self, action, payload):
        c=self.control
        if action=="appearance":
            from .workspace import appearance
            return appearance(c.home,payload)
        if action=="cancel":
            work=self.study
            if work:
                work.cancel()
            return {"ok":True}
        if not self.lock.acquire(blocking=False):
            return {"error":"busy"}
        try:
            if action=="native" and os.name=="nt":
                c.idle()
                self.native=True
                self.quit.set()
                return {"ok":True}
            if action=="status":
                return self.status()
            if action=="quick":
                from .quick import worksheet
                return worksheet(payload)
            if action=="catalog":
                return c.catalog()
            if action=="start":
                mode=payload["mode"]
                if mode not in MODES or c.endpoint:
                    raise Invalid("mode")
                opts={}
                if mode in ("institution","api"):
                    opts={key:payload.get(key,default) for key,default in
                          (("profile","A"),("source",""),("mapping",""),("port",0))}
                c.start(MODES[mode],control_origin=self.origin,
                        remember_selection=mode!="workspace",**opts)
                self.view=mode
                return self.status()
            if action in ("stop","quit"):
                c.stop()
                self.view=None
                if action=="quit":
                    self.quit.set()
                return self.status()
            if action=="diagnose":
                return c.diagnose()
            if action=="backup":
                return {"path":str(c.save_backup())}
            if action=="import":
                name=payload["name"]
                if name not in FILES[:3] or payload.get("confirmed") is not True:
                    raise Invalid("import")
                with tempfile.TemporaryDirectory(prefix="drl-settings-") as tmp:
                    path=Path(tmp)/name
                    path.write_bytes(decode(payload["data"],65536))
                    c.import_file(name,path)
                return c.catalog()
            if action=="check":
                plan=c.check()
                return (dict(version=plan.doc["version"],bytes=plan.space+MARGIN,sha256=plan.doc["sha256"])
                        if plan else {"version":None})
            if action=="install":
                if (not c.plan or payload.get("confirmed") is not True
                        or payload.get("sha256")!=c.plan.doc["sha256"]):
                    raise Invalid("confirm")
                return {"backup":str(c.install()),"restart":True}
            if action=="research":
                c.idle()
                self.study=StudyJob()
                try:
                    with tempfile.TemporaryDirectory(prefix="drl-research-") as tmp:
                        options={}
                        if payload:
                            options={k:payload[k] for k in ("code","through","as_of")}
                            for k in ("deposit","repo"):
                                path=Path(tmp)/(k+".csv")
                                path.write_bytes(decode(payload[k],1<<20))
                                options[k]=str(path)
                        return self.study.run(options)
                finally:
                    self.study=None
            raise Invalid("operation")
        finally:
            self.lock.release()

    def close(self):
        self.command("cancel",{})
        with self.lock:
            self.control.stop()


def control_app(center):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host="127.0.0.1:"+str(request.scope["server"][1])
        h=request.headers
        if (h.get("host")!=host or h.get("origin") not in (None,"http://"+host)
                or h.get("sec-fetch-site") not in (None,"none","same-origin")):
            return JSONResponse({"error":"origin"},403)
        if request.method=="POST":
            key=h.get("x-control","")
            if (not key.isascii() or not secrets.compare_digest(key,center.secret)
                    or h.get("content-type")!="application/json"):
                return JSONResponse({"error":"expired"},403)
            size=h.get("content-length","")
            cap=3<<20 if request.url.path=="/control/research" else 96000
            if "transfer-encoding" in h or not size.isdecimal() or len(size)>8 or int(size)>cap:
                return JSONResponse({"error":"size"},413)
        res=await call_next(request)
        res.headers.update({"Content-Security-Policy":"default-src 'self'; object-src 'none'; "
                            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'; connect-src 'self'",
                            "Cache-Control":"no-store","Referrer-Policy":"no-referrer",
                            "X-Content-Type-Options":"nosniff"})
        return res

    @app.get("/api/health")
    def health():
        return {"status":"ok"}

    @app.get("/")
    @app.get("/{asset}")
    def file(asset: str=""):
        if asset=="license":
            return Response((STATIC.parents[1]/"NOTICE").read_bytes()+b"\n"+(STATIC.parents[1]/"LICENSE").read_bytes(),media_type="text/plain")
        if asset not in ASSETS:
            return Response(status_code=404)
        return Response((STATIC/(asset or "center.html")).read_bytes(),media_type=ASSETS[asset])

    @app.post("/control/{op}")
    async def operate(op: str,request: Request):
        center.origin=f'http://127.0.0.1:{request.scope["server"][1]}'
        center.last=time.monotonic()
        try:
            payload=parse_json(await request.body())
            if not isinstance(payload,dict):
                raise Invalid("body")
            if op=="start" and "port" in payload:
                p=payload["port"]
                if not str(p).isdecimal() or len(str(p))>5 or not 0<=int(p)<=65535:
                    raise Invalid("port")
                payload["port"]=int(p)
            return await asyncio.to_thread(center.command,op,payload)
        except Exception:
            return JSONResponse({"error":op},422)
        finally:
            center.last=time.monotonic()
    return app


def window_command(url, home, headless):
    """Windows app window, with the same launch URL in isolated headless QA."""
    for name in ("Google/Chrome/Application/chrome.exe","Microsoft/Edge/Application/msedge.exe"):
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            folder=os.environ.get(var)
            if not folder:
                continue
            exe=Path(folder)/name
            if not exe.is_absolute() or not exe.is_file():
                continue
            # Namespace this Chromium process. An existing personal Chrome process can
            # otherwise reuse the last app bounds, extensions and forced colors.
            profile = home / ("qa-profile" if headless else "app-browser")
            cmd=[str(exe),"--no-first-run","--no-default-browser-check",
                 "--user-data-dir="+str(profile.resolve()),"--window-size=932,696",
                 "--disable-sync","--disable-extensions","--disable-background-networking",
                 "--disable-default-apps","--disk-cache-size=4194304"]
            if headless:
                cmd+=["--headless=new","--remote-debugging-port=0","--no-proxy-server",
                      "--disable-component-update",
                      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
            return cmd+["--app="+url]
    return None


def run(control):
    """Windows uses a separate application window. Never fall through to a visible UI in QA."""
    center=Center(control)
    focus=control.home/"focus"
    qa=os.environ.get("DRL_HEADLESS")=="1"
    browser=None
    with verified_service(control_app(center)) as ep:
        def present():
            nonlocal browser
            if os.name=="nt":
                cmd=window_command(ep.url+"/#"+center.secret,control.home,qa)
                if cmd:
                    try:
                        browser=subprocess.Popen(cmd,creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        return True
                    except OSError:
                        if qa:
                            raise
            if qa:
                raise RuntimeError("Headless Chrome unavailable")
            return open_view(ep,fragment=center.secret)
        try:
            if not present():
                from .desktop import run as fallback
                return fallback(control)
            while not center.quit.wait(.5):
                if qa and browser.poll() is not None:
                    break
                if focus.exists():
                    focus.unlink(missing_ok=True)
                    if not qa:
                        present()
                if time.monotonic()-center.last>180 and not center.lock.locked():
                    break
        finally:
            center.close()
    if center.native and not qa:
        from .desktop import run as native
        native(control)
