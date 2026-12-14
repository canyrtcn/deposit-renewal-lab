"""Offline Markdown and SVG layout checks. Requires the ui-test extras and Chrome."""
import argparse
from base64 import b64decode
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
from threading import Thread

from markdown_it import MarkdownIt
from release_tools.build import BADGES, DIAGRAMS, PRODUCT_SHOTS
from tests.headless import chrome_path
from tests.launch_headless import FLAGS, ROOT, devport, new_tab, shutdown, wait

STYLE = """
body{font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;
  margin:auto;padding:32px;max-width:912px;overflow-wrap:anywhere;color:var(--ink);
  --ink:#1f2328;--line:#d1d9e0;--muted:#f6f8fa;--link:#0969da;--warning:#9a6700}
body[data-dark]{background:#0d1117;--ink:#f0f6fc;--line:#3d444d;--muted:#151b23;--link:#4493f8;--warning:#d29922}
p,pre,table,blockquote,ul,ol{margin:0 0 16px}a{color:var(--link)}
h1,h2,h3{font-weight:600;line-height:1.25;margin:24px 0 16px}
h1,h2{border-bottom:1px solid var(--line);padding-bottom:.3em}
h1{font-size:2em}h2{font-size:1.5em}
img{max-width:100%;height:auto}pre,table{display:block;overflow-x:auto}
pre,code{background:var(--muted);border-radius:6px}code{font-size:85%;padding:.2em .4em}
pre{padding:16px}pre code{padding:0}td,th{padding:6px 13px;border:1px solid var(--line)}
table{border-collapse:collapse}tr:nth-child(even){background:var(--muted)}
blockquote{border-left:4px solid var(--warning);padding:8px 16px}
blockquote p{margin:0}.alert{display:block;font-weight:600;color:var(--warning);padding-bottom:12px}
summary{cursor:pointer}@media(max-width:640px){body{padding:16px}}
"""
MEASURE = """(async()=>{
  await document.fonts.ready;
  const svg=document.querySelector("svg"), box=svg.viewBox.baseVal;
  const labels=Array.from(svg.querySelectorAll("text"),e=>[e.textContent,e.getBBox(),+e.dataset.end]);
  const issues=[];
  for (let i=0;i<labels.length;i++){
    const [name,b,limit]=labels[i];
    if(b.x<0 || b.y<0 || b.x+b.width>Math.min(limit,box.width)+0.5 || b.y+b.height>box.height)
      issues.push(['clip',name,b.x+b.width,limit]);
    for (const [other,v] of labels.slice(i+1)){
      if (Math.min(v.x+v.width,b.x+b.width)-Math.max(v.x,b.x)>1 &&
          Math.min(v.y+v.height,b.y+b.height)-Math.max(v.y,b.y)>1)
        issues.push(['overlap',name,other]);
    }
  }
  return [labels.length,issues];
})()"""


@contextmanager
def pages():
    content={}
    md=MarkdownIt("commonmark",{"html":True}).enable("table")
    for lang,name in (("en","README.md"),("tr","README.tr.md")):
        body=md.render((ROOT/name).read_text("utf8"))
        body=body.replace('[!WARNING]\n','<span class="alert">⚠ Warning</span>')
        content["/"+lang]=("text/html",('<!doctype html><meta charset="utf-8"><style>'+STYLE+
                           '</style><body>'+body+'</body>').encode())
    for img in (ROOT/"docs/assets").iterdir():
        if img.suffix in {".png",".svg"}:
            mime="image/svg+xml" if img.suffix==".svg" else "image/png"
            content["/docs/assets/"+img.name]=(mime,img.read_bytes())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in content:
                self.send_error(404)
                return
            mime,raw=content[self.path]
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; img-src 'self'")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self,*args):
            pass

    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield "http://127.0.0.1:"+str(server.server_port)
        finally:
            server.shutdown()
            worker.join()


def exercise(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qa-docs-",dir=ROOT) as tmp,pages() as origin:
        proc=subprocess.Popen([chrome_path(),"--headless=new","--no-first-run","--no-default-browser-check",
            "--remote-debugging-port=0","--disable-background-networking","--disable-component-update",
            "--disable-extensions","--disable-sync","--disable-default-apps","--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1","--user-data-dir="+tmp,origin+"/en"],
            creationflags=FLAGS,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        tab=None
        try:
            tab=new_tab(devport(Path(tmp)),{})
            def visit(path,w,h):
                tab.call("Emulation.setDeviceMetricsOverride",width=w,height=h,deviceScaleFactor=1,mobile=False)
                tab.call("Page.navigate",url=origin+path)
                wait(lambda:tab.js("document.readyState==='complete'&&location.pathname==="+json.dumps(path)))
            problems=[]
            for f in sorted((ROOT/"docs/assets").glob("*.svg")):
                visit("/docs/assets/"+f.name,1200,780)
                count,bad=tab.js(MEASURE)
                print(f.name,count,"labels",bad or "clear")
                if not count or bad:
                    problems.append(f.name)
                width,height=tab.js('(()=>{const b=document.querySelector("svg").getBoundingClientRect();return [b.width,b.height]})()')
                img=tab.call("Page.captureScreenshot",format="png",captureBeyondViewport=True,
                             clip=dict(x=0,y=0,width=width,height=height,scale=2 if width<300 else .8))
                (folder/(f.stem+".png")).write_bytes(b64decode(img["data"]))
            expected_images=len(PRODUCT_SHOTS)+len(BADGES)+len(DIAGRAMS)//2
            for lang in ("en","tr"):
                for dark,w in ((False,1040),(True,1040),(False,375),(True,320)):
                    visit("/"+lang,w,880)
                    tab.js("document.querySelectorAll('details').forEach(e=>e.open=true);"+
                           "document.body.toggleAttribute('data-dark',"+json.dumps(dark)+")")
                    wait(lambda:tab.js("Array.from(document.images).every(i=>i.complete)"))
                    result=tab.js("""[document.images.length,document.documentElement.scrollWidth-document.documentElement.clientWidth,
                          Array.from(document.images).filter(i=>!i.naturalWidth||i.width>innerWidth).length]""")
                    print(lang,w,"dark" if dark else "light","images overflow broken",result)
                    if result!=[expected_images,0,0]:
                        problems.append([lang,w,result])
                    suffix="-dark" if dark else "-light"
                    tab.shot(folder/(lang+suffix+("-mobile" if w<700 else "")+".png"))
                    if tab.js("document.querySelectorAll('blockquote .alert').length") != 1:
                        problems.append([lang,"warning"])
                    if tab.js("Array.from(document.links).some(a=>a.href.includes('/releases/tag/'))") is not True:
                        problems.append([lang,"release"])
            if problems:
                raise AssertionError(problems)
        finally:
            shutdown(proc,tab)
    print("Docs server, headless browser and temporary profile closed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path,required=True)
    exercise(parser.parse_args().keep)
