"""Reproduce English product views using the real offline workspace and synthetic data."""
import argparse
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import tempfile
import time

from tests.headless import chrome_path
from tests.chat_headless import drag
from tests.launch_headless import FLAGS, devport, new_tab, ready, shutdown, wait
from tests.support import ROOT, serving


def capture(dest):
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="qa-product-") as tmp, serving(Path(tmp)/"workspace.db") as client:
        profile=Path(tmp)/"chrome"
        process=subprocess.Popen([chrome_path(),"--headless=new","--hide-scrollbars","--no-first-run","--no-default-browser-check",
            "--remote-debugging-port=0","--disable-background-networking","--disable-component-update",
            "--disable-extensions","--disable-sync","--disable-default-apps","--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--user-data-dir="+str(profile),client.url+"/#launch=workspace&lang=en&theme=light"],creationflags=FLAGS)
        page=None
        try:
            page=new_tab(devport(profile),{})
            def size(width,height):
                page.call("Emulation.setDeviceMetricsOverride",width=width,height=height,deviceScaleFactor=1.25,mobile=False)
            size(1440,1140)
            initial=ready(page)
            wait(lambda:page.js("!!curveData?.cross"))
            assert page.js('root.lang==="en" && current.decision.results.protection_cost.startsWith("96438.")')
            def align():
                time.sleep(.4)
                bottom,chat=page.js('["analysisDesk","copilot"].map(k=>$(k).getBoundingClientRect().bottom)')
                drag(page,"hGrip",0,round(bottom-chat))
                page.js('window.scrollTo({top:0,behavior:"instant"})')
                size(1440,round(bottom)+7)
                time.sleep(.5)
                assert page.js('["analysisDesk","copilot"].every(k=>Math.abs($(k).getBoundingClientRect().bottom-innerHeight)<11)')
                print("bottom alignment",page.js('["analysisDesk","copilot"].map(k=>$(k).getBoundingClientRect().bottom-innerHeight)'),flush=True)
            def snap(name,selector=None):
                time.sleep(1)
                assert page.js("document.documentElement.scrollWidth===document.documentElement.clientWidth && root.lang==='en'")
                assert page.js("current.id") == initial
                rect=page.js("""(()=>{const el=document.querySelector("""+json.dumps(selector or "html")+""");
                  const r=el.getBoundingClientRect();
                  return [r.x,r.y,r.width,r.height,el.scrollWidth-el.clientWidth]})()""")
                print(name,rect,flush=True)
                assert rect[-1]<=1
                options={}
                if selector:
                    x,y,w,h,_=rect
                    assert x>=0 and y>=0 and page.js("innerWidth")>=x+w-1 and page.js("innerHeight")>=y+h-1
                    options["clip"]={"x":x,"y":y,"width":w,"height":h,"scale":1}
                capture=page.call("Page.captureScreenshot",format="png",**options)
                dest.joinpath(name+".png").write_bytes(b64decode(capture["data"]))
            page.js("""document.querySelector('[data-chart="cross"]').click()""")
            align()
            snap("workspace")
            size(1440,1140)
            page.js("""$("theme").value="dark";setAppearance(true);scenarioView("joint");
                    document.querySelector('[data-chart="heat"]').click()""")
            wait(lambda:page.js("!!document.querySelector('.labHeat')"))
            align()
            snap("stress")
            size(1440,1750)
            drag(page,"wGrip",-260,0)
            drag(page,"hGrip",0,640)
            page.js('window.scrollTo({top:0,behavior:"instant"})')
            page.js('void send("What if joint stress capacity is 18 million TRY?")')
            wait(lambda:page.js("!job"))
            assert page.js('thread.items.at(-1).result.rows.at(-1).gap==="2000000.00"')
            time.sleep(.5)
            dy=page.js('$("chatLog").scrollHeight-$("chatLog").clientHeight')
            if dy>0: drag(page,"hGrip",0,dy+20)
            page.js('window.scrollTo({top:0,behavior:"instant"})')
            assert page.js('$("chatLog").scrollHeight<=$("chatLog").clientHeight')
            widths=page.js("""Array.from($("chatLog").querySelectorAll(".labMeter svg")).map(e=>Array.from(e.children).reduce((a,b)=>a+b.getBoundingClientRect().width,0))""")
            assert len(widths)==3 and widths[0]>widths[1]>widths[2],widths
            assert abs(widths[1]/widths[0]-.6)<.005 and abs(widths[2]/widths[0]-.4)<.005
            print("Shared funding scale",widths,flush=True)
            snap("assistant","#copilot")
            size(1440,1660)
            page.js('$("theme").value="light";setAppearance(true);scenarioView("base");$("studioNav").click()')
            wait(lambda:page.js('!!$("labPreview")?.querySelector(".labLine")'))
            page.click("lab-tab-data")
            wait(lambda:page.js('!$("labSubmit").disabled'))
            page.click("labExample")
            wait(lambda:page.js('labState.history?.dates===30&&!$("labSubmit").disabled'))
            page.click("labSubmit")
            wait(lambda:page.js('!!$("labPreview").querySelector(".modelChart")'))
            assert page.js('labAnalysis.improved && labAnalysis.proposed.family==="logistic"')
            time.sleep(.6)
            for height in range(1660,2650,110):
                size(1440,height)
                time.sleep(.2)
                more=page.js("""Math.max($("studioDialog").scrollHeight-$("studioDialog").clientHeight,...Array.from($("studioDialog").querySelectorAll("*"))
                  .filter(n=>n.clientHeight && ["auto","scroll"].includes(getComputedStyle(n).overflowY))
                  .map(n=>n.scrollHeight-n.clientHeight),0)""")
                if more<=1:break
            print("Studio overflow",more,flush=True)
            assert more<=1
            snap("calibration","#studioDialog")
        finally:
            shutdown(process,page)
    print("Synthetic English product views verified, source decision unchanged, local sessions closed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path,required=True)
    capture(parser.parse_args().keep)
