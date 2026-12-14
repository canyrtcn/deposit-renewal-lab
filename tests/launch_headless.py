"""Exercise real links and tabs over local Chrome's debugging API. No normal browser profile."""
import argparse
from contextlib import contextmanager
from http.client import HTTPConnection
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
FLAGS=getattr(subprocess,"CREATE_NO_WINDOW",0)


def wait(fn,seconds=20):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=fn()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError("Timeout: "+str(fn.__code__.co_firstlineno))


def listing(port):
    conn=HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        conn.request("GET","/json/list")
        return {t["id"]:t for t in json.loads(conn.getresponse().read()) if t["type"]=="page"}
    finally:
        conn.close()


class Tab:
    def __init__(self,port,info):
        import websocket
        link=info['webSocketDebuggerUrl']
        assert link.startswith(f"ws://127.0.0.1:{port}/")
        self.ws=websocket.create_connection(link,timeout=7,suppress_origin=True,http_no_proxy=["127.0.0.1"])

    def call(self,method,**params):
        self.ws.send(json.dumps(dict(id=1,method=method,params=params)))
        while True:
            msg=json.loads(self.ws.recv())
            if msg.get("id")==1:
                return msg["result"]

    def js(self,expr):
        result=self.call("Runtime.evaluate",expression=expr,returnByValue=True,userGesture=True,awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError("JS error: "+expr[:60])
        return result["result"].get("value")

    def click(self,id):
        self.js(f'document.getElementById("{id}").click()')

    def shot(self,path):
        time.sleep(1)
        path.write_bytes(base64.b64decode(self.call("Page.captureScreenshot",format="png")["data"]))

    def close(self):
        self.ws.close(timeout=1)


def new_tab(port,previous):
    added=wait(lambda:[t for k,t in listing(port).items() if k not in previous and t['url'].startswith('http://127.0.0.1:')])
    t=Tab(port,added[0])
    wait(lambda:t.js("!!location.port && document.readyState==='complete'"))
    return t


def devport(profile):
    f=profile/"DevToolsActivePort"
    wait(lambda:f.is_file() and f.stat().st_size>8)
    return int(f.read_text().splitlines()[0])


def shutdown(proc,tab):
    if tab:
        try:
            tab.ws.send(json.dumps(dict(id=2,method="Browser.close")))
            tab.close()
        except Exception:
            pass
    try: proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],creationflags=FLAGS,capture_output=True)
        proc.wait()
    time.sleep(.6)


def size(tab,width,height):
    tab.call("Emulation.setDeviceMetricsOverride",width=width,height=height,deviceScaleFactor=1,mobile=False)


def measure(tab,name,out):
    time.sleep(.45)
    metrics=tab.js(r"""[innerWidth,document.documentElement.scrollWidth-document.documentElement.clientWidth,
       document.documentElement.lang,document.documentElement.dataset.theme,
       !document.querySelector("#launch, #reopen, #flowChart") || /\bdemo\b/i.test(document.body.innerText)]""")
    print(name,*metrics,flush=True)
    assert metrics[1]==0 and not metrics[-1]
    canvas="rgb(243, 245, 242)" if metrics[3]=="light" else "rgb(16, 26, 25)"
    assert tab.js("getComputedStyle(document.body).backgroundColor")==canvas
    assert tab.js("getComputedStyle(document.documentElement).backgroundColor")==canvas
    tab.shot(out/(name+".png"))


def control(tab,lang,dark):
    tab.js(f"""(()=>{{let l=document.getElementById('lang');l.value='{lang}';l.dispatchEvent(new Event('change'));
      if(document.documentElement.dataset.theme!=='{('dark' if dark else 'light')}')document.getElementById('theme').click()}})()""")


def ready(page):
    wait(lambda:page.js('typeof current==="object"&&!!current&&!!document.querySelector("#flowChart svg")'))
    assert page.js('!location.hash&&!document.body.classList.contains("fullscreen")&&!!current.id')
    assert page.js("performance.getEntriesByType('navigation')[0].responseStatus") == 200
    return page.js("current.id")


def exercise(port,tab,out):
    wait(lambda:tab.js('!!document.getElementById("launch")&&!document.getElementById("launch").hidden'))
    assert tab.js('document.documentElement.lang==="en"&&document.querySelectorAll("#steps li").length===3')
    # Verify startup *before* any viewport emulation.
    outer=tab.js("[outerWidth,outerHeight,innerWidth,innerHeight]")
    print("Unmodified startup dimensions",outer,flush=True)
    assert outer[:2]==[932,696] and outer[2]>outer[3]
    measure(tab,"native-size",out)
    for language in ["tr","en"]:
        control(tab,language,language=="tr")
        tab.js("saving")
        overflow=tab.js("document.documentElement.scrollHeight-innerHeight")
        print(f"Startup {language} vertical overflow={overflow}px",flush=True)
        assert overflow==0
        if language=="tr":
            measure(tab,"native-tr-dark",out)
    size(tab,1040,700)
    measure(tab,"exe-start",out)
    tab.call("Page.reload",ignoreCache=True)
    time.sleep(.75)
    wait(lambda:tab.js('!!document.getElementById("launch")&&!document.getElementById("launch").hidden'))
    service_ports=set()
    for i,(lang,dark,width) in enumerate([("en",False,1440),("tr",True,390),("tr",False,1280),("en",True,390)]):
        size(tab,390 if width==390 else 1040,844 if width==390 else 700)
        control(tab,lang,dark)
        if i in (1,3):measure(tab,"host-"+str(i),out)
        seen=listing(port)
        key="launch" if i==0 else "reopen"
        tab.click(key)
        page=new_tab(port,seen)
        try:
            size(page,width,900)
            rid=ready(page)
            origin=page.js("location.origin")
            assert origin!=tab.js("location.origin")
            service_ports.add(int(origin.rsplit(":",1)[1]))
            assert page.js('document.documentElement.lang')==lang
            assert page.js('document.documentElement.dataset.theme')==("dark" if dark else "light")
            assert page.js('document.getElementById("premium").innerText.includes("96")')
            name="exe-"+lang+("-dark" if dark else "-light")
            measure(page,name,out)
            if i==0:
                for next_theme in ("dark","light"):
                    # The in-app theme must win even if the host prefers the opposite.
                    page.call("Emulation.setEmulatedMedia",features=[dict(
                        name="prefers-color-scheme",value="light" if next_theme=="dark" else "dark")])
                    page.click("prefs")
                    page.js("""(async()=>{
                        const t=document.getElementById("theme");
                        t.value='%s';
                        t.dispatchEvent(new Event("change",{bubbles:true}));
                        await themeQueue;
                        document.getElementById("preferences").close()
                    })()""" % next_theme)
                    assert page.js("(async()=> (await api('appearance')).theme)()")==next_theme
                    page.call("Page.reload")
                    wait(lambda:page.js("document.readyState==='complete' && !!document.querySelector('#flowChart svg') && document.documentElement.dataset.theme==='%s'" % next_theme))
                    assert ready(page)==rid
                    measure(page,"reload-"+next_theme,out)
                print("Settings light -> dark -> light, server preference, reload and stable decision OK",flush=True)
            page.click("howOpen")
            assert page.js('document.querySelector("#howDialog").open && document.querySelectorAll("#howDialog .link").length===5')
            if i in (0,1):measure(page,name+"-help",out)
            page.js('document.getElementById("howDialog").close()')
            page.click("chatNav")
            wait(lambda:page.js('document.activeElement.id==="prompt"'))
            page.click("askOffers")
            assert page.js('document.getElementById("prompt").value.length>0')
            page.click("sendChat")
            wait(lambda:page.js("!job&&thread.items.length>0"))
            assert page.js('thread.items.at(-1).result?.tool')=="compare_offers"
            assert page.js('current.id')==rid and page.js('!document.body.classList.contains("fullscreen")')
            page.js('document.getElementById("copilot").scrollIntoView({block:"center"})')
            if i in (0,3):measure(page,name+"-assistant",out)
            print(f"{key} -> different port HTTP 200, integrated compare_offers {lang}, decision unchanged",flush=True)
        finally:
            page.close()
    assert len(service_ports)==1
    tab.click("stop")
    wait(lambda:tab.js('!busy&&!statusData.service'))
    tab.click("go-institution")
    seen=listing(port)
    tab.click("launch")
    page=new_tab(port,seen)
    try:
        ready(page)
        service_ports.add(int(page.js("location.port")))
        print("institution -> workspace OK",flush=True)
    finally:
        page.close()
    tab.click("quit")
    return service_ports


def main():
    import socket
    parser=argparse.ArgumentParser()
    parser.add_argument("exe",type=Path)
    parser.add_argument("--keep",type=Path,required=True)
    opts=parser.parse_args()
    opts.keep.mkdir(parents=True,exist_ok=True)
    exe=opts.exe.resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="qa-window-") as tmp:
        home=Path(tmp)/"DepositRenewalLab"
        env=dict(os.environ,LOCALAPPDATA=tmp,DRL_HEADLESS="1")
        proc=subprocess.Popen([str(exe)],env=env,cwd=tmp,creationflags=FLAGS)
        tab=None
        try:
            port=devport(home/"qa-profile")
            tab=new_tab(port,{})
            cp=int(tab.js("location.port"))
            assert tab.js("performance.getEntriesByType('navigation')[0].responseStatus")==200
            assert tab.js('document.querySelector("#native")!==null || typeof statusData==="object"')
            wait(lambda:tab.js('!!document.getElementById("native")'))
            print("Windows control 200, classic launcher offered")
            ports=exercise(port,tab,opts.keep)
            assert proc.wait(timeout=15)==0
        finally:
            if tab:
                try:
                    if proc.poll() is None:tab.click("quit")
                except Exception:pass
                shutdown(proc,tab)
            elif proc.poll() is None:
                subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],creationflags=FLAGS,capture_output=True)
                proc.wait()
                time.sleep(1)
        for n in [cp,port,*ports]:
            with socket.socket() as c:
                c.settimeout(.3)
                assert c.connect_ex(("127.0.0.1",n))!=0
    print("Executable exit 0, control, workspace and debugging ports closed, test data removed")


if __name__=="__main__":
    main()
