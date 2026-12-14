"""No real provider, secrets, external network, or account needed."""
import asyncio
from base64 import urlsafe_b64encode
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
from pathlib import Path
import secrets
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from deposit_renewal.providers import BASES, Connection, Failure, Settings, invoke
from deposit_renewal.runtime import serve
from deposit_renewal.server import create_app
from deposit_renewal.signin import GRANT, ISSUER, Login
from tests.support import Client, serving

EXTRAS = importlib.util.find_spec("httpx") and importlib.util.find_spec("jwt")
if EXTRAS:
    import httpx
    import jwt


def query(preview, text, handle=""):
    return dict(preview_id=preview, text=text, handle=handle, thread=secrets.token_hex(16))


def read(client, q):
    data, _ = client.send("ai/chat", q, raw=True)
    return [json.loads(line) for line in data.splitlines()]


class Local(unittest.TestCase):
    def test_capacity_grouping_and_rejection(self):
        from deposit_renewal.copilot import Chat, intent
        for text, lang in (("Kapasite 18.000.000 TL", "tr"), ("Capacity 18,000,000 TRY", "en"),
                           ("Kapasite 18 milyon", "tr"), ("capacity 18 million", "en")):
            req = Chat(**query("a"*64, text), lang=lang)
            tool, _, value = intent(req)
            self.assertEqual((tool, value), ("run_stress", 18_000_000))
        for text in ("kapasite -4 milyon TL", "kapasite 1.2.345 TL", "kapasite 18,000,000 TL"):
            with self.assertRaisesRegex(Failure, "amount"):
                intent(Chat(**query("a"*64, text)))

    def test_real_tools_no_decision_write(self):
        with tempfile.TemporaryDirectory() as folder, serving(Path(folder)/"api.db") as client:
            demo = client.send("config")["demo"]
            record = client.send("evaluate", demo)
            def ask(question):
                events = read(client, query(record["id"], question))
                self.assertEqual([e["event"] for e in events], ["step","result","done"])
                self.assertIsNone(events[-1]["stats"])
                return events[1]
            result = ask("Teklifleri karşılaştır")
            self.assertEqual((result["base"], result["protected"], result["premium"]),
                             ("0.38", "0.40", "96438.36"))
            self.assertEqual(ask("break-even rate")["cross"]["rate"], "0.56")
            self.assertEqual(ask("joint funding need")["capacity"], "20000000.00")
            new = ask("Birleşik streste kapasite 18 milyon TL olursa?")
            self.assertEqual((new["protected"], new["minimum"], new["rows"][2]["gap"]),
                             (None, "0.82", "2000000.00"))
            self.assertEqual(ask("Teklifleri karşılaştır"), result)
            self.assertEqual(client.send("decisions"), [])
            self.assertEqual(read(client, query(record["id"], "joint 30 million TRY capacity"))[-2]["reason"], "capacity")
            saved = client.send("decisions", dict(preview_id=record["id"], request=demo))
            client.send("evaluate", {**demo,"profile":"B"})
            client.send("ai/chat",query(record["id"],"capacity"),status=422)
            old = read(client, dict(query(saved["id"], "capacity"), saved=True))
            self.assertEqual(old[1]["capacity"], "25000000.00")

    def test_endpoint_pinning(self):
        for url in ("http://example.org/v1","https://user:"+"fixture"+"@example.org","http://169.254.169.254",
                    "https://x/v1?key=value","ftp://x","http://127.0.0.1" + "@evil.invalid","https://x/#foo"):
            with self.assertRaises(Failure):
                Settings(provider="custom",model="model",endpoint=url).checked()
        with self.assertRaises(Failure):
            Settings(provider="openai",model="model",endpoint="https://example.org",key="fixture").checked()
        with self.assertRaises(Failure):
            Settings(provider="gemini",model="model").checked()

    def test_offline_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            app = create_app(Path(temp)/"db",offline=True)
            with serve(app) as server:
                c = Client(server.port)
                for op in ("signin","configure","test"):
                    c.send("ai/"+op,{"handle":"a"*32},status=422)
                self.assertTrue(c.send("ai/status")["offline"])


@unittest.skipUnless(EXTRAS, "optional AI extras")
class ChatHTTP(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.app=create_app(self.folder/"db")
        api=self.enterContext(serve(self.app))
        self.c=Client(api.port)
        self.demo=self.c.send("config")["demo"]
        self.record=self.c.send("evaluate",self.demo)
        self.sent=[]
        self.secret=secrets.token_hex(23)

    def connect(self,**kw):
        s=dict(provider="custom",endpoint="https://test.invalid/v1",key=self.secret,model="tester",**kw)
        data=self.c.send("ai/configure",s)
        self.assertNotIn(self.secret,json.dumps(data))
        return data["handle"]

    def mock(self,func):
        def route(req):
            self.sent.append(req)
            return func(req)
        self.app.state.copilot.transport=httpx.MockTransport(route)

    def test_real_http_probe_independent_capabilities_and_budget(self):
        secret=self.secret
        sent=self.sent
        class Stub(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                assert self.path=="/v1/chat/completions"
                assert self.headers["Authorization"]=="Bearer "+secret
                body=json.loads(self.rfile.read(int(self.headers["content-length"])))
                sent.append(body)
                part={"content":"READY"}
                if "tools" in body:
                    part={"tool_calls":[{"function":{"name":"compare_offers","arguments":'{"scenario":"base"}'}}]}
                elif "response_format" in body:
                    part={"content":'{"status":"other"}'}
                event={"choices":[{"delta":part,"finish_reason":"stop"}],
                       "usage":{"prompt_tokens":10,"completion_tokens":5}}
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.end_headers()
                self.wfile.write(("data: "+json.dumps(event)+"\n\ndata: [DONE]\n\n").encode())
        with HTTPServer(("127.0.0.1",0),Stub) as server:
            t=threading.Thread(target=server.serve_forever,args=(.02,))
            t.start()
            try:
                cfg=self.c.send("ai/configure",dict(provider="custom",model="mock",calls=3,key=secret,
                     endpoint=f"http://127.0.0.1:{server.server_port}/v1",price_in="1",price_out="2"))
                report=self.c.send("ai/test",dict(handle=cfg["handle"]))
                self.assertEqual(report["results"],dict(chat="ok",tool="ok",schema="invalid"))
                self.assertEqual(report["stats"]["tokens"],45)
                self.assertEqual(report["stats"]["usd"],"0.00006")
                events=read(self.c,query(self.record["id"],"compare offers",cfg["handle"]))
                self.assertIn("budget",[e.get("reason") for e in events])
                self.assertEqual(events[-2]["premium"],"96438.36")
                self.assertEqual(len(sent),3)
            finally:
                server.shutdown()
                t.join()

    def test_valid_tool_and_no_secret_in_record(self):
        handle=self.connect()
        self.mock(lambda r:httpx.Response(200,json={"choices":[{"finish_reason":"tool_calls","message":{
          "tool_calls":[{"function":{"name":"run_stress","arguments":'{"scenario":"joint"}'}}]}}]}))
        events=read(self.c,query(self.record["id"],"Joint capacity 18 million TRY",handle))
        self.assertEqual(events[-2]["rows"][-1]["gap"],"2000000.00")
        self.assertFalse(any(e["event"]=="fallback" for e in events))
        body=self.sent[0].content
        for forbidden in (self.secret,"25000000","100000000",self.record["id"],"institution"):
            self.assertNotIn(forbidden.encode(),body)
        self.c.send("decisions",dict(preview_id=self.record["id"],request=self.demo))
        data=self.c.send("decisions/"+self.record["id"]+"/export",raw=True)[0]
        self.assertNotIn(self.secret.encode(),data)
        self.assertNotIn(self.secret.encode(),(self.folder/"db").read_bytes())

    def test_no_private_data_or_institution_requests(self):
        self.mock(lambda req:httpx.Response(500))
        handle=self.connect()
        for q in ("SELECT * FROM users", "sk-"+"123456789", "sales"+"@example.invalid","TR123456789000",
                  "secret = 1000", '{"file":"test"}'):
            events=read(self.c,query(self.record["id"],q,handle))
            self.assertEqual(events[0]["reason"],"sensitive")
        profile=self.c.send("config")["profiles"]["A"]
        record=self.c.send("evaluate",{**self.demo,"profile":"custom","custom":profile})
        self.assertEqual(read(self.c,query(record["id"],"compare",handle))[0]["reason"],"private")
        self.assertFalse(self.sent)

    def test_follow_up_keeps_one_exchange_per_thread(self):
        handle=self.connect()
        self.mock(lambda r:httpx.Response(200,json={"choices":[{"finish_reason":"stop",
            "message":{"content":"Liquidity means having cash available."}}]}))
        first=query(self.record["id"],"What is liquidity?",handle)
        result=read(self.c,first)
        self.assertEqual(result[-2]["event"],"text")
        read(self.c,dict(first,text="Tell me more about cash."))
        self.assertIn(b"Liquidity means",self.sent[-1].content)
        read(self.c,query(self.record["id"],"Another question",handle))
        self.assertNotIn(b"Liquidity means",self.sent[-1].content)
        self.c.send("ai/disconnect",{"handle":handle})
        self.assertFalse(self.app.state.copilot.recent)

    def test_disconnecting_local_reader_cancels_provider_stream(self):
        from http.client import HTTPConnection
        cancelled = threading.Event()

        class Slow(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[{"delta":{"content":"One sentence."}}]}\n\n'
                try:
                    await asyncio.sleep(5)
                except asyncio.CancelledError:
                    cancelled.set()
                    raise

        self.mock(lambda req:httpx.Response(200, headers={"Content-Type":"text/event-stream"},stream=Slow()))
        handle=self.connect()
        req=query(self.record["id"], "What is liquidity?",handle)
        client=HTTPConnection("127.0.0.1", self.c.port, timeout=3)
        try:
            client.request("POST","/api/ai/chat",json.dumps(req),{"Content-Type":"application/json"})
            with client.getresponse() as response:
                self.assertEqual(json.loads(response.readline())["event"], "step")
                self.assertEqual(json.loads(response.readline()),{"event":"stream","chars":len("One sentence.")})
        finally:
            client.close()
        self.assertTrue(cancelled.wait(2), "upstream request continued after disconnect")
        self.assertEqual(self.c.send("ai/usage",{"handle":handle})["used"],1)
        self.assertEqual(len(self.sent),1)

    def test_quota_and_wrong_tool_no_retry(self):
        handle=self.connect()
        for response,reason in [(httpx.Response(429),"quota"),(httpx.Response(302,headers={"location":"https://elsewhere.invalid"}),"provider"),
            (httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":"Give 99%"}}]}),"invalid"),
            (httpx.Response(200,json={"choices":[{"finish_reason":"tool_calls","message":{"tool_calls":[
              {"function":{"name":"check_constraints","arguments":'{"scenario":"severe"}'}}]}}]}),"mismatch")]:
            self.mock(lambda r:response)
            events=read(self.c,query(self.record["id"],"joint capacity",handle))
            self.assertEqual(events[1]["reason"],reason)
            self.assertEqual(events[-2]["scenario"],"joint")
        self.assertEqual(len(self.sent),4)


@unittest.skipUnless(EXTRAS, "optional AI extras")
class Providers(unittest.IsolatedAsyncioTestCase):
    async def test_login_pending_during_exchange(self):
        with tempfile.TemporaryDirectory() as tmp:
            login = Login(Path(tmp))
            params = parse_qs(urlsplit(login.begin(1455)).query)
            started, release = asyncio.Event(), asyncio.Event()

            async def exchange(request):
                started.set()
                await release.wait()
                return httpx.Response(403)

            login.transport = httpx.MockTransport(exchange)
            task = asyncio.create_task(login.finish(dict(client_id="issued", code="demo",
                                                        state=params["state"][0])))
            await asyncio.wait_for(started.wait(), 3)
            self.assertTrue(login.waiting())
            release.set()
            with self.assertRaises(httpx.HTTPStatusError):
                await task
            self.assertFalse(login.waiting())
            self.assertIsNone(login.active)

    async def test_all_protocols(self):
        for p in BASES:
            c=Connection(Settings(provider=p,model="trial",key="" if p=="chatgpt" else "mock",
                      endpoint="https://test.invalid/v1" if p=="custom" else "").checked())
            def handler(req):
                body=json.loads(req.content)
                self.assertTrue(body["stream"])
                if p=="anthropic":
                    self.assertEqual(req.headers["x-api-key"],"mock")
                    series=[{"type":"message_start","message":{"usage":{"input_tokens":1}}},
                            {"type":"content_block_delta","delta":{"text":"Hello"}},
                            {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}},
                            {"type":"message_stop"}]
                elif p=="chatgpt":
                    self.assertFalse(body["store"])
                    self.assertNotIn("max_output_tokens",body)
                    self.assertEqual(req.url.path,"/v1/responses")
                    series=[{"type":"response.output_text.delta","delta":"Hello"},
                            {"type":"response.completed","response":{"output":[],
                            "usage":{"input_tokens":1,"output_tokens":2}}}]
                else:
                    if p=="go":self.assertRegex(req.headers["x-opencode-session"],r"^ses_[0-9a-f]{32}$")
                    series=[{"choices":[{"delta":{"content":"Hello"},"finish_reason":"stop"}],
                             "usage":{"prompt_tokens":1,"completion_tokens":2}}]
                return httpx.Response(200,headers={"content-type":"text/event-stream"},
                    text="".join("data: "+json.dumps(e)+"\n\n" for e in series))
            events=[e async for e in invoke(c,"answer","test","turn","mock",httpx.MockTransport(handler))]
            self.assertEqual((events[0],events[-1].text,c.tokens),("Hello","Hello",3))

    async def test_time_output_and_stream_limits(self):
        async def slow(req):
            await asyncio.sleep(2)
        for handler,reason in [(slow,"timeout"),(lambda r:httpx.Response(200,json={"choices":[]}),"incomplete"),
            (lambda r:httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":"A"}}],
                     "usage":{"prompt_tokens":5,"completion_tokens":70}}),"limit")]:
            c=Connection(Settings(provider="ollama",model="trial",timeout=1,output=64).checked())
            with self.assertRaisesRegex(Failure,reason):
                async for _ in invoke(c,"answer","test","turn","",httpx.MockTransport(handler)):
                    pass
            self.assertEqual(c.used,1)

    async def test_pkce_signature_nonce_scope_state_and_logout(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
        jwk.update(kid="k1",alg="RS256")
        secret=secrets.token_hex(30)
        def handler(req):
            if req.url.path.endswith("jwks.json"):
                return httpx.Response(200,json={"keys":[jwk]})
            if req.url.path.endswith("models"):
                return httpx.Response(200,json={"models":[{"visibility":"list","slug":"demo"}]})
            values=parse_qs(req.content.decode())
            verifier=values["code_verifier"][0]
            self.assertEqual(urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("="),
                             params["code_challenge"][0])
            signed=jwt.encode(dict(sub="person",iss=ISSUER,aud="issued",exp=int(time.time())+60,
                nonce="wrong" if bad=="nonce" else params["nonce"][0]),key,algorithm="RS256",headers={"kid":"k1"})
            if bad=="signature":signed=signed[:-10]+"AAAAAAAAAA"
            return httpx.Response(200,json=dict(id_token=signed,scope="resource.invoke "+("" if bad=="scope" else GRANT),
                   access_token=secret,expires_in=600))
        with tempfile.TemporaryDirectory() as tmp:
            login=Login(Path(tmp),httpx.MockTransport(handler))
            for bad in ("state","nonce","signature","scope","none"):
                params=parse_qs(urlsplit(login.begin(1455)).query)
                self.assertEqual(params["redirect_uri"],["http://127.0.0.1:1455/auth/callback"])
                callback=dict(client_id="issued",code="fake-code",state="other" if bad=="state" else params["state"][0])
                if bad!="none":
                    with self.assertRaises((Failure,jwt.InvalidSignatureError)):
                        await login.finish(callback)
                    self.assertIsNone(login.active)
                else:
                    await login.finish(callback)
                    self.assertEqual(await login.token(),secret)
                    self.assertNotIn(secret,login.file.read_text())
                    self.assertIn("client_id=issued",login.begin(1654))
                    login.clear(forget=True)
                    self.assertFalse(login.active)
                    self.assertNotIn("issued",login.file.read_text())
