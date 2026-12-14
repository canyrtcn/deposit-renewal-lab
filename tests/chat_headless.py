"""Exercise genuine pointer capture in a disposable Chrome instance and mock provider."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import time

import httpx

from tests.headless import chrome_path
from tests.launch_headless import devport, new_tab, wait, size, shutdown, FLAGS, ready
from tests.support import ROOT, serving
from tests.test_go_chat import ok_response, response
from deposit_renewal.go_check import MODELS


def drag(page, name, dx, dy):
    page.js(f'document.getElementById("{name}").scrollIntoView({{block:"center",behavior:"instant"}})')
    time.sleep(.15)
    x,y=page.js(f"""(()=>{{let r=document.getElementById("{name}").getBoundingClientRect();
                    return [r.x+r.width/2,r.y+r.height/2]}})()""")
    def dispatch(what, x, y, pressed):
        page.call("Input.dispatchMouseEvent",type=what, x=x,y=y,button="left",buttons=pressed,clickCount=1)
    dispatch("mousePressed",x,y,1)
    for n in range(1,6):
        dispatch("mouseMoved",x+dx*n/5,y+dy*n/5,1)
    dispatch("mouseReleased",x+dx,y+dy,0)
    time.sleep(.15)


def check(page):
    overflow=page.js("""Math.max(...[document.documentElement,$("copilot"),$("analysisDesk"),$("chatLog"),$("report"),$("rail"),$("preferences")].filter(n=>n.clientWidth).map(n=>n.scrollWidth-n.clientWidth))""")
    assert overflow==0,overflow
    return page.js('[$("copilot").offsetWidth,$("chatLog").offsetHeight]')


def run(dest):
    dest.mkdir(exist_ok=True,parents=True)
    calls=[]
    def stub(req):
        if req.method=="GET":
            return httpx.Response(200,json={"data":[{"id":name} for name in MODELS]})
        calls.append(True)
        if len(calls)==8:
            return response(tool="", text="untrusted rate 99%")
        return ok_response(req)
    def setup(app):
        app.state.copilot.transport=httpx.MockTransport(stub)
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="qa-chat-") as tmp,serving(Path(tmp)/"qa.db",configure=setup) as client:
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
            page.click("aiSettings")
            wait(lambda:page.js('!!statusAI'))
            page.js('$("backend").value="go";$("backend").onchange(new Event("change"))')
            wait(lambda:page.js('$("remoteModels").options.length===3'))
            assert page.js('!/(muse|deepseek|flash)/i.test($("goExplain").innerText)')
            page.js('document.querySelectorAll("#otherModels input").forEach(i=>i.click())')
            page.js('$("aiKey").value="fixture-only";$("testGo").click()')
            wait(lambda:page.js('!!connections.get("go")?.checks'))
            assert page.js('$("goRows").innerText.includes("6/6")')
            assert len(calls)==6
            check(page)
            page.js('$("goRows").scrollIntoView({block:"end"})')
            page.js("""(()=>{const label=document.createElement("strong");label.textContent="QA · Simülasyon / Mock provider";
                   document.querySelector("#preferences .modalhead").append(label)})()""")
            page.shot(dest/"go-simulated.png")
            page.js('$("preferences").close();send("Başa baş faizi nedir?")')
            wait(lambda:page.js("!job"))
            assert page.js('thread.items.at(-1).result.cross.rate==="0.56"&&!thread.items.at(-1).fallback')
            w,h=check(page)
            drag(page,"wGrip",-165,0)
            w2,h2=check(page)
            assert abs(w2-w-165)<2,(w,w2)
            drag(page,"hGrip",0,198)
            w3,h3=check(page)
            assert abs(h3-h2-198)<2,(h2,h3)
            drag(page,"bothGrip",-54,49)
            w4,h4=check(page)
            assert abs(w4-w3-54)<2 and abs(h4-h3-49)<2,(w3,h3,w4,h4)
            print("Pointer widths",w,w2,w4,"heights",h,h3,h4,"overflow=0",flush=True)
            page.js('window.scrollTo(0,0);$("chatLog").scrollTop=0;document.querySelector(".source").append(" · Kontrollü sağlayıcı testi")')
            page.shot(dest/"chat-expanded-tr.png")
            page.js('document.querySelector(".crossSteps").open=true')
            check(page)
            page.shot(dest/"chat-math-tr.png")
            page.js('send("Başabaş faizi nedir?")')
            wait(lambda:page.js("!job"))
            assert page.js('thread.items.at(-1).detail==="text_only"&&thread.items.at(-1).result.cross.rate==="0.56"')
            assert page.js('!$("chatLog").innerText.includes("99%") && $("chatLog").innerText.includes("araç çağırmak")')
            assert page.js('!JSON.stringify(localStorage).includes("fixture-only")')
            page.js('document.querySelectorAll(".source")[1].append(" · Kontrollü sağlayıcı testi")')
            page.shot(dest/"chat-fallback-tr.png")
            page.click("expandChat")
            assert page.js('$("wGrip").offsetWidth===0')
            page.click("expandChat")
            assert check(page)==[w4,h4]
            page.call("Page.reload")
            time.sleep(1)
            assert ready(page)==original
            assert check(page)==[w4,h4]
            page.js('$("wGrip").dispatchEvent(new KeyboardEvent("keydown",{key:"End"}))')
            check(page)
            page.js('$("wGrip").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}));$("hGrip").dispatchEvent(new MouseEvent("dblclick"))')
            assert check(page)[0]==w
            size(page,390,844)
            page.js('$("language").value="en";$("theme").value="dark";$("theme").dispatchEvent(new Event("change"));send("What is the break-even rate?")')
            wait(lambda:page.js("!job"))
            assert page.js('$("wGrip").offsetWidth===0')
            before=check(page)[1]
            drag(page,"hGrip",0,100)
            assert abs(check(page)[1]-before-100)<2
            page.js('$("copilot").scrollIntoView({block:"start",behavior:"instant"})')
            page.shot(dest/"chat-mobile-en.png")
            print("Mobile vertical drag +100, fullscreen, reset, reload, local answer, simulated Go 6/6 and fallback OK. Live calls=0",flush=True)
        finally:
            shutdown(proc,page)
    print("Temporary server, browser, profile and database closed",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path,required=True)
    run(parser.parse_args().keep)
