"""Run the new workspace against temporary data. Provider I/O is simulated."""
import argparse
import asyncio
from base64 import b64decode
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import httpx

from tests.headless import chrome_path, configure
from tests.launch_headless import FLAGS, devport, new_tab, shutdown, size, wait
from tests.support import ROOT, serving


class SlowStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'data: {"choices":[{"delta":{"content":"One sentence."}}]}\n\n'
        await asyncio.sleep(4)
        yield b'data: {"choices":[{"delta":{"content":" Never shown."},"finish_reason":"stop"}]}\n\n'


def provider(request):
    p = json.loads(request.content)
    if p["messages"][0]["content"].endswith("slow example"):
        return httpx.Response(200,headers={"Content-Type":"text/event-stream"},stream=SlowStream())
    answer = {"content": "READY"}
    if "tools" in p:
        answer = {"tool_calls": [{"function": {"name": "compare_offers", "arguments": '{"scenario":"base"}'}}]}
    if "response_format" in p:
        answer = {"content": '{"status":"ready"}'}
    return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": answer}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 2}})


def setup(app):
    configure(app, "workspace-check.js")
    app.state.copilot.transport = httpx.MockTransport(provider)


def run(out, cases=None, setup_app=setup, server=serving):
    screens=cases or (("dark",1440,1010),("light",1366,960),("mobile",390,844),
                      ("chat",1280,960),("mobile-chat",390,844),("settings",1190,940))
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        p = Path(tmp)
        with server(p / "qa.db", configure=setup_app) as client:
            for mode, w, h in screens:
                profile = p / mode
                screen = p / (mode + ".png")
                # Wait for the DOM probe over CDP. Virtual time can fast-forward polling
                # loops ahead of local HTTP/SSE responses or stall on pending fetches.
                proc = subprocess.Popen([chrome_path(), "--headless=new", "--force-prefers-reduced-motion",
                    f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                    "--disable-background-networking", "--no-proxy-server", "--disable-sync", "--disable-gpu",
                    "--disable-extensions", "--disable-component-update", "--disable-default-apps",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--force-device-scale-factor=1",
                    "--disk-cache-size=1048576", "--remote-debugging-port=0", f"--window-size={w},{h}",
                    client.url+f"/viewport?w={w}&h={h}&mode={mode}"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=FLAGS)
                tab = None
                try:
                    tab = new_tab(devport(profile), {})
                    size(tab, w, h)
                    raw = wait(lambda: tab.js("document.getElementById('qa-result')?.textContent"), seconds=55)
                    data = json.loads(raw)
                    screen.write_bytes(b64decode(tab.call("Page.captureScreenshot", format="png")["data"]))
                finally:
                    shutdown(proc, tab)
                print(data, flush=True)
                assert data.get("ok") and data["width"] == w, data
                assert screen.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
                if out:
                    out.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(screen, out / screen.name)
        time.sleep(.5)
    print(len(screens),"screenshots,", "local UI" if cases else "simulated provider checks and tool choice,",
          "live providers=0, temporary profiles and server closed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path)
    run(parser.parse_args().keep)
