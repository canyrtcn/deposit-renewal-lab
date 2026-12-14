"""Loopback-only release acceptance and CLI contract checks."""
import asyncio
from base64 import b64encode
from http.client import HTTPConnection
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from deposit_renewal import __version__, bridges
from deposit_renewal.center import Center, control_app
from deposit_renewal.copilot import Chat
from deposit_renewal.launcher import Controller
from deposit_renewal.providers import Connection, Settings, Failure
from deposit_renewal.runtime import verified_service
from tests.support import Client, SAMPLE, serving
from tests.test_copilot import query, read


def peer(mode):
    def args(settings,folder):
        return [sys.executable,"-I","-B","-X","utf8",str(Path(__file__).with_name("bridge_peer.py")),mode],{}
    return patch.object(bridges,"command",args)


class CenterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.hub=Center(Controller(self.tmp/"A B İğdır",legacy=self.tmp/"missing"))
        self.addCleanup(self.hub.close)
        self.ep=self.enterContext(verified_service(control_app(self.hub)))

    def call(self,name,payload=None,status=200,**headers):
        c=HTTPConnection("127.0.0.1",self.ep.port,timeout=15)
        try:
            c.request("POST","/control/"+name,json.dumps(payload or {}),
                      {"Content-Type":"application/json","X-Control":self.hub.secret}|headers)
            r=c.getresponse()
            body=r.read()
            self.assertEqual(r.status,status,(name,body[:120]))
            self.assertNotIn(self.hub.secret.encode(),body)
            return json.loads(body)
        finally:
            c.close()

    def test_normal_and_headless_app_profiles_are_dedicated(self):
        from deposit_renewal.center import window_command
        install=self.tmp/"program files"
        chrome=install/"Google/Chrome/Application/chrome.exe"
        chrome.parent.mkdir(parents=True)
        chrome.touch()
        home=self.hub.control.home
        with patch.dict(os.environ, ProgramFiles=str(install)):
            for qa,folder in [(True,"qa-profile"),(False,"app-browser")]:
                cmd=window_command("http://127.0.0.1:12345/",home,qa)
                self.assertIn("--user-data-dir="+str((home/folder).resolve()),cmd)
                self.assertIn("--window-size=932,696",cmd)
                self.assertIn("--disable-extensions",cmd)
                self.assertEqual("--headless=new" in cmd,qa)
                self.assertEqual(any(x.startswith("--remote-debugging-port") for x in cmd),qa)
                self.assertFalse(any("clear" in x or "delete" in x for x in cmd if x.startswith("--")))

    def test_auth_origin_and_maintenance_separation(self):
        self.call("status",status=403,**{"X-Control":"bad"})
        self.call("start",status=403,Origin="https://invalid.example")
        self.call("status",status=403,Host="not-local.example")
        self.call("status",status=403,**{"Sec-Fetch-Site":"cross-site"})
        self.call("install",status=422)
        self.call("start",dict(mode="api",port=-1),status=422)
        self.call("start",dict(mode="external"),status=422)
        self.assertEqual(self.call("status")["version"],__version__)

    def test_isolated_controller_has_no_network_or_persistence(self):
        with patch("webbrowser.open_new_tab",side_effect=AssertionError),patch("deposit_renewal.updates.GitHub.get",side_effect=AssertionError):
            for retired in ("demo","assistant"):
                self.call("start",dict(mode=retired),422)
            self.hub.control.start("demo")
            c=Client(self.hub.control.endpoint.port)
            self.assertTrue(c.send("ai/status")["offline"])
            self.assertFalse(c.send("ai/status")["bridges"])
            c.send("ai/bridge",dict(provider="agy"),status=422)
            self.call("backup",status=422)
            self.call("check",status=422)
            self.assertFalse(self.call("stop")["url"])
            self.assertFalse(self.hub.control.db.exists())
            self.assertEqual(self.call("diagnose")["records"],0)

    def test_profiles_aliases_and_maintenance_backup(self):
        for name in ("profiles.json","mappings.json","sources.toml"):
            src="sources.example.toml" if name=="sources.toml" else name
            request={"name":name,"data":b64encode((SAMPLE/src).read_bytes()).decode()}
            self.call("import",request,422)
            self.call("import",dict(**request,confirmed=True))
        self.call("import",dict(name="../profile",data="AA==",confirmed=True),422)
        self.assertIn("treasury",self.call("catalog")["aliases"])
        self.call("start",dict(mode="institution",source="treasury",profile="Örnek v3",port="0"))
        c=Client(self.hub.control.endpoint.port)
        self.assertEqual(c.send("config")["selection"]["source"],"treasury")
        self.call("stop")
        before=(self.hub.control.home/"selection.json").read_bytes()
        self.call("start",dict(mode="workspace"))
        self.call("stop")
        self.assertEqual(before,(self.hub.control.home/"selection.json").read_bytes())
        copy=Path(self.call("backup")["path"])
        self.assertTrue((copy/"profiles.json").is_file())
        self.assertTrue(self.call("quit")["url"] is None)

    def test_cross_port_permission_limited_to_workspace_navigation(self):
        self.call("start",dict(mode="workspace"))
        endpoint=self.hub.control.endpoint
        connection=HTTPConnection("127.0.0.1",endpoint.port,timeout=5)
        self.addCleanup(connection.close)
        headers={"Sec-Fetch-Site":"same-site","Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document"}
        def send(path="/",method="GET",**extra):
            connection.request(method,path,headers=headers|extra)
            response=connection.getresponse()
            response.read()
            return response.status
        self.assertEqual(send(),200)
        self.assertEqual(send(Referer=self.ep.url+"/"),200)
        for change in ({"Sec-Fetch-Site":"cross-site"},{"Sec-Fetch-Dest":"iframe"},
                       {"Sec-Fetch-Mode":"cors"},{"Sec-Fetch-Dest":"empty"},
                       {"Origin":"https://example.invalid"},{"Referer":"http://127.0.0.1:1/"},
                       {"Host":"untrusted.invalid"}):
            self.assertEqual(send(**change),403)
        for path in ("/?test","/api/config","/api/ai/status","/api/decisions","/app.js"):
            self.assertEqual(send(path),403)
        self.assertEqual(send(method="POST"),403)
        self.assertEqual(send("/api/evaluate","POST"),403)
        self.assertEqual(send("/api/config",**{"Sec-Fetch-Site":"same-origin","Referer":self.ep.url+"/"}),403)

    def test_public_sample_compatibility(self):
        self.call("start",dict(mode="workspace"))
        client=Client(self.hub.control.endpoint.port)
        config=client.send("config")
        initial=config["initial_request"]
        self.assertEqual(initial["dataset"],"sample")
        self.assertIsInstance(config["sample"],list)
        old,new=[client.send("evaluate",data) for data in (config["demo"],initial)]
        self.assertEqual(new["source"]["kind"],"sample")
        self.assertEqual(new["decision"],old["decision"])
        self.assertNotEqual(new["id"],old["id"])

    def test_model_selection_reflects_active_handle_only(self):
        self.call("start",dict(mode="workspace"))
        c=Client(self.hub.control.endpoint.port)
        creds=c.send("ai/configure",dict(provider="ollama",model="test"))
        self.assertEqual(self.call("status")["active"],"ollama / test")
        c.send("ai/active",{"handle":""})
        self.assertFalse(self.call("status")["active"])
        c.send("ai/active",{"handle":creds["handle"]})
        c.send("ai/disconnect",dict(handle=creds["handle"]))
        self.assertFalse(self.call("status")["active"])

    def test_custom_study_inputs_remain_temporary(self):
        inputs={k:b64encode((SAMPLE/"study"/(k+".csv")).read_bytes()).decode() for k in ("deposit","repo")}
        raw=self.call("research",dict(**inputs,code="TP.TRYTAS.MT02",through="2026-12-04",as_of="2026-12-12T23:10:31+03:00"))
        self.assertEqual(raw["forecast"]["status"],"blocked_latest_only")
        self.assertFalse(self.hub.control.db.exists())


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.client=self.enterContext(serving(self.tmp/"db"))
        self.demo=self.client.send("config")["demo"]
        self.record=self.client.send("evaluate",self.demo)
        self.key=secrets.token_hex(27)
        self.enterContext(patch.object(bridges,"executable",return_value="/official/test"))

    def register(self,claude=False,limit=5):
        return self.client.send("ai/bridge",dict(provider="claude_cli" if claude else "agy",
                    model="qa" if claude else "acp-default",key=self.key if claude else "",
                    confirmed=True,calls=limit,timeout=3))

    def test_no_credentials_in_db_export_report_or_catalog(self):
        handle=self.register(True)
        with peer("claude"):
            events=read(self.client,query(self.record["id"],"Compare offers qa-question",handle["handle"]))
        self.assertEqual(events[-2]["tool"],"compare_offers")
        self.assertEqual(events[-1]["stats"]["tokens"],12)
        report=read(self.client,query(self.record["id"],"Generate report"))
        saved=self.client.send("decisions",dict(preview_id=self.record["id"],request=self.demo))
        exported=self.client.send("decisions/"+saved["id"]+"/export")
        raw=json.dumps([self.client.send("ai/status"),events,saved,exported,report])
        self.assertNotIn(self.key,raw)
        for path in self.tmp.iterdir():
            self.assertNotIn(self.key.encode(),path.read_bytes())
            self.assertNotIn(handle["handle"].encode(),path.read_bytes())
        self.assertIn("claude_cli/qa",self.client.send("studio/state",dict(preview_id=saved["id"],saved=True))["events"][1]["model"])

    def test_discovery_is_not_session_auth(self):
        with patch.object(bridges,"executable",return_value=None):
            self.assertFalse(self.client.send("ai/status")["bridges"]["agy"]["installed"])
            self.client.send("ai/bridge",dict(provider="agy",model="acp-default",confirmed=True),status=422)
        with patch("subprocess.Popen",side_effect=AssertionError):
            self.assertFalse(self.client.send("ai/status")["bridges"]["agy"]["verified"])
            self.register()
        for body in [dict(provider="claude_cli",model="a",confirmed=True),
                     dict(provider="agy",model="acp-default",key="key",confirmed=True),
                     dict(provider="agy",model="acp-default",confirmed=False),
                     dict(provider="agy",model="acp-default",confirmed=True,endpoint="any")]:
            self.client.send("ai/bridge",body,status=422)

    def test_cli_environment_and_fixed_language(self):
        q=Chat(**query(self.record["id"],"qa-question Compare offers 10000"))
        text=bridges.brief(q,"compare_offers","base")
        self.assertNotIn("10000",text)
        self.assertNotIn("qa-question",text)
        with patch.dict(os.environ,{"OPENAI_API_KEY":"hidden","ANTHROPIC_AUTH_TOKEN":"hidden","GEMINI_API_KEY":"hidden"}):
            for name in bridges.PROGRAMS:
                args,env=bridges.command(Settings(provider=name,model="a",key=self.key),str(self.tmp))
                self.assertNotIn("hidden",env.values())
                self.assertNotIn(self.key,args)
                if name=="agy":
                    self.assertIn("--sandbox",args)
                    self.assertIn("--include-default-customizations=false",args)
                    self.assertNotIn(self.key,env.values())
                else:
                    self.assertEqual(args[args.index("--tools")+1],"")
                    self.assertIn("--bare",args)
                    self.assertIn("--no-session-persistence",args)
                    self.assertIn("--strict-mcp-config",args)
                    self.assertEqual(env["ANTHROPIC_API_KEY"],self.key)

    def test_three_probe_results_and_quota(self):
        for mode in ("agy","invalid"):
            c=self.register(limit=3)
            with peer(mode):
                r=self.client.send("ai/test",dict(handle=c["handle"]))
                self.assertEqual(r["results"],dict(chat="ok",tool="ok",schema="ok" if mode=="agy" else "invalid"))
                self.assertEqual(r["stats"]["used"],3)
                events=read(self.client,query(self.record["id"],"Compare offers",c["handle"]))
                self.assertEqual(events[1]["reason"],"budget")
                self.assertEqual(events[-2]["tool"],"compare_offers")

    def test_probe_releases_busy_workdirs_without_repeating_requests(self):
        handle = self.register(limit=3)["handle"]
        original = tempfile.TemporaryDirectory.cleanup
        locked = set()

        def cleanup(directory):
            path = Path(directory.name)
            if path.name.startswith("drl-bridge-") and path not in locked:
                locked.add(path)
                raise PermissionError("temporary directory still busy")
            return original(directory)

        with peer("agy"), patch.object(tempfile.TemporaryDirectory, "cleanup", cleanup):
            r = self.client.send("ai/test", dict(handle=handle))
        self.assertEqual(r["results"], dict(chat="ok", tool="ok", schema="ok"))
        self.assertEqual(r["stats"]["used"], 3)
        self.assertEqual(len(locked), 3)
        self.assertFalse(any(p.exists() for p in locked))

    def test_denial_wrong_context_and_no_retries(self):
        for mode,reason in (("deny","denied"),("tool","denied"),("wrong","mismatch"),("stale","invalid"),("quota","quota")):
            with self.subTest(mode=mode),peer(mode):
                config=self.register()
                events=read(self.client,query(self.record["id"],"Compare offers",config["handle"]))
                self.assertEqual(events[1]["reason"],reason)
                self.assertEqual(events[-1]["stats"]["used"],1)
                self.assertEqual(events[-2]["base"],"0.38")

    def test_private_question_and_custom_profile_no_cli_process(self):
        config=self.register()
        with patch("deposit_renewal.bridges.command",side_effect=AssertionError):
            events=read(self.client,query(self.record["id"],"Compare offers email"+"@example.invalid",config["handle"]))
            self.assertEqual(events[0]["reason"],"sensitive")
            custom=self.demo|dict(profile="custom",custom=self.record["decision"]["inputs"]["profile"])
            r=self.client.send("evaluate",custom)
            events=read(self.client,query(r["id"],"Compare offers",config["handle"]))
            self.assertEqual(events[0]["reason"],"private")
            self.assertEqual(events[-1]["stats"]["used"],0)


class Timeouts(unittest.IsolatedAsyncioTestCase):
    async def test_workdir_errors_do_not_expose_system_details(self):
        c = Connection(Settings(provider="agy", model="qa", timeout=3))
        with patch.object(tempfile, "TemporaryDirectory", side_effect=OSError("sensitive")):
            with self.assertRaisesRegex(Failure, "^cli_access$"):
                async for _ in bridges.invoke_cli(c, "chat", ""):
                    self.fail("A failed session must not return a reply")
        self.assertEqual(c.used, 0)

    async def test_cleanup_error_preserves_cancellation_and_primary_failure(self):
        original = tempfile.TemporaryDirectory.cleanup

        def refused(directory):
            original(directory)
            raise OSError("private detail")

        with patch.object(tempfile.TemporaryDirectory, "cleanup", refused):
            with self.assertRaisesRegex(Failure, "^cli_access$"):
                async with bridges.session_directory():
                    pass
            with self.assertRaisesRegex(Failure, "^quota$"):
                async with bridges.session_directory():
                    raise Failure("quota")
            with self.assertRaises(asyncio.CancelledError):
                async with bridges.session_directory():
                    raise asyncio.CancelledError()

    async def test_capability_refusal_sent(self):
        for method in ["session/request_permission","fs/read_text_file","terminal/create"]:
            m=dict(jsonrpc="2.0",id=31,method=method,params={})
            p=SimpleNamespace(stdin=BytesIO(),stdout=BytesIO(json.dumps(m).encode()+b"\n"))
            with self.assertRaisesRegex(Failure,"denied"):
                await bridges.acp(p,"scratch","probe")
            refusal=json.loads(p.stdin.getvalue().splitlines()[-1])
            self.assertEqual(refusal["id"],31)
            if method.startswith("session"):
                self.assertEqual(refusal["result"]["outcome"]["outcome"],"cancelled")
            else:
                self.assertEqual(refusal["error"]["code"],-32601)

    async def test_timeout_and_cancellation_cleanup(self):
        async def run(c):
            async for _ in bridges.invoke_cli(c,"chat",""):
                pass
        with peer("hang"):
            c=Connection(Settings(provider="agy",model="qa",timeout=1))
            with self.assertRaisesRegex(Failure,"timeout"):
                await run(c)
            self.assertEqual(c.used,1)
            task=asyncio.create_task(run(c))
            await asyncio.sleep(.12)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(c.used,2)
