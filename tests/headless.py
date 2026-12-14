"""Optional DOM checks using only headless Chrome and a throwaway loopback app."""
import argparse
from base64 import b64decode
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from fastapi import Request, Response
from deposit_renewal.harness import Harness
from tests.launch_headless import FLAGS, devport, new_tab, shutdown, size, wait
from tests.review_matrix import Fixture, POLICY
from tests.support import ROOT, serving


def configure(app, script="dom-check.js"):
    # Only the temporary test app serves the local DOM probe.
    @app.middleware("http")
    async def test_assets(request: Request, call_next):
        # Windows Chrome enforces a minimum top-level window width. Measure the
        # exact requested layout viewport in a same-origin frame instead.
        if request.url.path == "/viewport":
            w, h = (int(request.query_params[k]) for k in ("w", "h"))
            return Response(f'<!doctype html><body style="margin:0"><iframe src="/" '
                            f'width="{w}" height="{h}" style="border:0;display:block"></iframe>',
                            media_type="text/html")
        if request.url.path == "/dom-check.js":
            return Response(Path(__file__).with_name(script).read_bytes(),
                            media_type="text/javascript")
        if request.url.path == "/test-market.csv":
            return Response((ROOT/"examples"/"market.tr.csv").read_bytes(),media_type="text/csv")
        res = await call_next(request)
        if request.url.path == "/" and res.status_code == 200:
            raw = b"".join([piece async for piece in res.body_iterator])
            raw = raw.replace(b"</head>", b'<script src="/dom-check.js" defer></script></head>')
            headers = dict(res.headers)
            headers.pop("content-length", None)
            headers["content-security-policy"] = headers["content-security-policy"].replace(
                "frame-ancestors 'none'", "frame-ancestors 'self'")
            return Response(raw, headers=headers)
        return res


def chrome_path():
    paths = [os.environ.get("CHROME"), shutil.which("google-chrome"), shutil.which("chrome"),
             str(Path(os.environ.get("ProgramFiles",""))/"Google/Chrome/Application/chrome.exe"),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next(p for p in paths if p and Path(p).is_file())


def check(client, folder, width, height, keep):
    profile = folder / ("chrome-" + str(width))
    screen = folder / f"screen-{width}.png"
    command = [chrome_path(), "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
               "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
               "--disable-component-update", "--disable-extensions", "--disable-gpu", "--disable-default-apps",
               "--disable-breakpad", "--no-proxy-server", "--disk-cache-size=1048576",
               "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--force-device-scale-factor=1",
               "--remote-debugging-port=0", f"--window-size={width},{height}",
               client.url + f"/viewport?w={width}&h={height}"]
    # Wait for the DOM probe itself. Virtual time can stall around pending HTTP
    # operations and does not establish that the application finished rendering.
    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=FLAGS)
    tab = None
    try:
        tab = new_tab(devport(profile), {})
        size(tab, width, height)
        raw = wait(lambda: tab.js("document.getElementById('qa-result')?.textContent"), seconds=55)
        result = json.loads(raw)
        screen.write_bytes(b64decode(tab.call("Page.captureScreenshot", format="png")["data"]))
    finally:
        shutdown(proc, tab)
    assert screen.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    print(width, result, "screenshot", screen.stat().st_size, "bytes", flush=True)
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
        with (keep / screen.name).open("xb") as out:
            out.write(screen.read_bytes())
    assert result.get("ok"), result
    assert result["width"] == width and result["overflow"] == 0
    assert result["columns"] == (2 if width > 1030 else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        folder = Path(tmp)
        fake = Fixture("disconnect")
        for w,h in [(1440,1050), (390,844), (1070,900)]:
            harness = Harness(fake,POLICY) if w == 1440 else None
            with serving(folder / f"scratch-{w}.db", configure=configure, harness=harness) as client:
                check(client, folder, w, h, args.keep)
        assert len(fake.sent)==1
        from deposit_renewal.server import create_app
        from deposit_renewal.runtime import verified_service
        from deposit_renewal.workspace import DB, import_settings, settings
        from tests.support import Client, SAMPLE
        work=folder/"workspace"
        work.mkdir()
        import_settings(work,"profiles.json",SAMPLE/"profiles.json")
        import_settings(work,"sources.toml",SAMPLE/"sources.example.toml")
        selection=dict(profile="Örnek v3",source="treasury",mapping="")
        app=create_app(work/DB,work/"sources.toml",workspace=work,selection=selection)
        configure(app,"desktop-check.js")
        with verified_service(app) as endpoint:
            check(Client(endpoint.port),folder,1180,860,args.keep)
        assert settings(work,"mappings.json")[0]["name"]=="Test TR"
        app=create_app(folder/"offline.db",offline=True)
        configure(app,"desktop-check.js")
        with verified_service(app) as endpoint:
            check(Client(endpoint.port),folder,420,860,args.keep)
        print("1 explicit simulated disconnect, 4 local configurations, live provider calls=0")
        time.sleep(.5)  # allow Chrome's profile handles to close on Windows
    print("Test server stopped, temporary profiles and database removed")
