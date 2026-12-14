"""Dashboard controls in a disposable Chrome instance and mock provider."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import time

import httpx

from tests.headless import chrome_path
from tests.launch_headless import devport, new_tab, wait, size, shutdown, FLAGS, ready
from tests.support import ROOT, serving
import json
from tests.chat_headless import check
from tests.test_go_chat import response
from deposit_renewal.go_check import MODELS


def run(dest):
    dest.mkdir(exist_ok=True,parents=True)
    calls=[]
    def stub(req):
        if req.method=="GET":
            return httpx.Response(200,json={"data":[{"id":name} for name in MODELS]})
        fn=json.loads(req.content)["tools"][0]["function"]
        calls.append(fn["name"])
        return response(fn["name"],fn["parameters"]["properties"]["scenario"]["enum"][0])
    failures=[]
    def setup(app):
        from fastapi.responses import JSONResponse
        @app.middleware("http")
        async def transient_failure(request,call_next):
            if request.url.path=="/api/evaluate" and failures:
                failures.append("evaluate")
                if len(failures)==2:
                    return JSONResponse({"error":"network"},status_code=503)
            return await call_next(request)

        app.state.copilot.transport=httpx.MockTransport(stub)
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="qa-assistant-") as tmp,serving(Path(tmp)/"qa.db",configure=setup) as client:
        profile=Path(tmp)/"chrome"
        proc=subprocess.Popen([chrome_path(),"--headless=new","--no-first-run","--no-default-browser-check",
          "--remote-debugging-port=0","--disable-background-networking","--disable-component-update",
          "--disable-extensions","--no-proxy-server","--disable-sync","--disable-default-apps",
          "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
          "--user-data-dir="+str(profile),client.url+"/#launch=workspace&lang=tr&theme=light"],
          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=FLAGS)
        page=None
        try:
            page=new_tab(devport(profile),{})
            size(page,1650,1290)
            original=ready(page)
            wait(lambda:page.js("!!curveData?.cross"))
            def ask(text):
                page.js("void send("+json.dumps(text)+")")
                wait(lambda:page.js("!job"))
                info=page.js("(()=>{const v=thread.items.at(-1);return [v.error,v.note,v.fallback,v.steps]})()")
                assert not info[0] and info[1] and not info[2],(text,info)
                check(page)
                print(text, info[3], flush=True)

            x,y=page.js("""(()=>{const p=$("analysisDesk").querySelector(".plotSurface");
              p.scrollIntoView({block:"center",behavior:"instant"});const r=p.getBoundingClientRect();
              return [r.x+r.width/2,r.y+65]})()""")
            page.call("Input.dispatchMouseEvent",type="mouseMoved",x=x,y=y)
            text=page.js('$("analysisDesk").querySelector(".labRead").innerText')
            assert "39" in text and "≈" in text and "3.502.465,75" in text,text
            assert page.js('current.id')==original
            print("Hover",text.replace("\n"," "),flush=True)
            page.shot(dest/"continuous-hover-tr.png")
            page.click("aiSettings")
            wait(lambda:page.js('!!statusAI'))
            page.js('$("backend").value="go";$("backend").onchange(new Event("change"))')
            wait(lambda:page.js('$("remoteModels").options.length===3'))
            page.js('$("aiKey").value="fixture-only";$("useAI").click()')
            wait(lambda:page.js('!!connections.get("go")'))
            page.js('$("preferences").close()')
            ask("Vadesi dolan tutarımız 200 milyon lira, yenilinen miktar 120 milyon lira, ikame fon 80 milyon lira. %35 teklif de ne kadar oluyor, %38 de ne kadar oluyor %40 da ne kadar oluyor")
            assert calls==["preview_scenario"],calls
            assert page.js('current.decision.results.protected_choice.selected===null&&$("trialView").innerText.includes("6.838.356,16")')
            page.js('window.scrollTo(0,0);document.querySelector(".source").append(" · Kontrollü sağlayıcı testi")')
            assert page.js('!$("chatLog").innerText.includes("NaN")')
            page.shot(dest/"scenario-tr.png")
            page.js('document.querySelector(".trialCalc").open=true')
            page.shot(dest/"scenario-costs-tr.png")
            page.js('$("aiSource").value="";$("aiSource").onchange()')
            ask("geri al")
            assert page.js("current.id")==original
            ask("Kurum B, valör 15.12.2026, vade 45 gün, ikame faizi %42, birleşik stres kapasitesi 15 milyon, ağır stres ikame faizi %52")
            assert page.js('active==="base"&&$("profile").value==="B"&&+$("r-severe").value===52&&+$("c-joint").value===15000000')
            page.js('$("trialView").querySelector("button").click()')
            wait(lambda:page.js('current.id')==original)
            page.js("""$("r-severe").value="51";$("c-joint").value="17000000";
                     $("r-severe").dispatchEvent(new Event("input",{bubbles:true}));$("controls").requestSubmit()""")
            wait(lambda:page.js('!!current&&requestData.stresses.severe.funding_rate==="0.51"&&+requestData.stresses.joint.available===17000000'))
            print("Manual joint capacity and severe rate repriced",flush=True)
            page.js("reset()")
            wait(lambda:page.js('current?.id')==original)
            ask("Örnek piyasa serisini bağla")
            assert page.js('!!current.source.market')
            ask("geri al")
            size(page,390,844)
            ask("Switch to English")
            ask("Dark theme")
            ask("Principal 200 million, renewed 120 million, replacement funding 80 million, offers 35%, 38%, 40%")
            assert page.js('root.lang==="en"&&$("trialView").innerText.includes("6,838,356.16")')
            page.js('$("trialView").scrollIntoView({block:"start",behavior:"instant"})')
            page.shot(dest/"scenario-mobile-en.png")
            ask("undo")
            assert page.js("current.id")==original
            assert page.js('!JSON.stringify(localStorage).includes("fixture-only")')
            # A new source must never be calculated with the previous chat amounts.
            ask("Principal 200 million, renewed 120 million, replacement funding 80 million, offers 35%, 38%, 40%")
            page.click("connect")
            page.js("""document.querySelector('[data-kind="paste"]').click();
                      $("pasteExample").click();$("inspect").click()""")
            wait(lambda:page.js('!$("mapping").hidden'))
            page.js('$("dataOk").click();$("apply").click()')
            wait(lambda:page.js('!$("importDialog").open'))
            assert page.js('current.source.kind==="json"&&!requestData.worksheet&&$("trialView").hidden')
            assert page.js('current.decision.results.base.total==="100000000"')
            check(page)
            print("New JSON source correctly replaced 200m trial with 100m input",flush=True)
            page.js('window.scrollTo(0,0)')
            page.shot(dest/"after-import.png")
            page.js('void send("Is severe stress mandatory?")')
            wait(lambda:page.js("!job"))
            assert page.js('thread.items.at(-1).result?.required===false&&!requestData.worksheet')
            page.js('void send("Set joint stress capacity to 18 million")')
            wait(lambda:page.js("!job"))
            assert page.js('current.source.origin_kind==="json"&&+requestData.stresses.joint.available===18000000')
            check(page)
            print("Informational stress question read-only, explicit command applied",flush=True)
            # Lose only the browser's first local verification response. A retry
            # must reuse the pending preview and must never repeat a model call.
            failures.append("armed")
            page.js('void send("Set joint stress capacity to 17 million")')
            wait(lambda:page.js("!job"))
            assert page.js('+requestData.stresses.joint.available===18000000')
            page.js("""Array.from($("chatLog").querySelectorAll("button")).find(b=>b.innerText==="Retry preview").click()""")
            wait(lambda:page.js("!job && +requestData.stresses.joint.available===17000000"))
            assert len(failures)==3 and page.js('!thread.items.at(-1).retry')
            print("Retry reapplies one verified local preview after transient loss",flush=True)
            assert page.js("""(()=>{
              const rows=[{rate:".35",offer:{rate:".35"},need:20},{rate:".38",offer:{rate:".38"}}];
              const n=capacityChart({id:"base",capacity:10,outcomes:rows});
              fundingBars(n,{capacity:10,rows});
              return !/NaN|undefined/.test(n.outerHTML)&&n.querySelectorAll("rect").length===4&&n.innerText.includes("—");
            })()""")
            print("Missing need shown as unknown, remaining funding widths valid",flush=True)
            print("Desktop and mobile overflow=0. Tool preview, undo, market, stress, EN/TR and theme OK",flush=True)
        finally:
            shutdown(proc,page)
    print("Temporary server, browser, profile and database closed",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path,required=True)
    run(parser.parse_args().keep)
