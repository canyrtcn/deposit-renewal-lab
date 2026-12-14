"""Run the new workspace against temporary data. Provider I/O is simulated."""
import argparse
import asyncio
from html import unescape
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import httpx

from tests.headless import chrome_path, configure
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
                screen = p / (mode + ".png")
                process = subprocess.run([chrome_path(), "--headless=new", "--force-prefers-reduced-motion",
                    f"--user-data-dir={p / mode}", "--no-first-run", "--no-default-browser-check",
                    "--disable-background-networking", "--no-proxy-server", "--disable-sync", "--disable-gpu",
                    "--disable-extensions", "--disable-component-update", "--disable-default-apps",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--force-device-scale-factor=1",
                    "--disk-cache-size=1048576", f"--window-size={w},{h}", "--virtual-time-budget=16000",
                    "--dump-dom", f"--screenshot={screen}", client.url+f"/viewport?w={w}&h={h}&mode={mode}"],
                    capture_output=True, timeout=50, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                result = re.search(r'<output id="qa-result" hidden="">(.*?)</output>', process.stdout.decode("utf8","replace"),re.S)
                assert result, process.stderr[-300:]
                data = json.loads(unescape(result[1]))
                print(data, flush=True)
                assert process.returncode == 0 and data.get("ok") and data["width"] == w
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
