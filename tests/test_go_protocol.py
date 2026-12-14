"""Wire fixtures, no paid calls. Exercise the same HTTP endpoints as the settings screen."""
import json
from pathlib import Path
import tempfile
import unittest

import httpx

from deposit_renewal import go_protocol as go
from deposit_renewal.providers import Connection, Failure, Reply, Settings, invoke, payload
from tests.support import serving
from tests.test_copilot import query, read
from tests.test_go_chat import response


def card(model, api, choices=None, **caps):
    tools = {} if choices is None else {"choice": choices}
    return dict(id=model, type="chat", capabilities=caps, api={
        api: dict(base_url="https://untrusted.invalid/v1", capabilities=dict(tools=tools))})


def native(*items, status="completed"):
    return httpx.Response(200, json=dict(object="response", error=None, status=status,
        output=list(items), usage=dict(input_tokens=7, output_tokens=4)))


def call(name="find_break_even", scenario="base"):
    return dict(type="function_call", name=name, arguments=json.dumps(dict(scenario=scenario)))


def message(text):
    return dict(type="message", content=[dict(type="output_text", text=text)])


class NativeGateway(unittest.TestCase):
    def setUp(self):
        self.headers = []
        self.posts = []
        self.items = [
            card("dynamic-model", go.RESPONSES, ["auto"], temperature=True),
            card("not-text", "embeddings"), card("not-tools", "systemone"),
            card("bad/path", go.GEMINI), card("demo-free", go.CHAT),
        ]
        self.answer = lambda: native(call())

        def handler(req):
            self.assertEqual(req.url.host, "opencode.ai")
            session = req.headers["x-opencode-session"]
            self.assertRegex(session, r"^ses_[a-f0-9]{32}$")
            self.assertRegex(req.headers["user-agent"], r"^DepositRenewalLab/\d+\.")
            self.headers.append(session)
            if req.method == "GET":
                self.assertNotIn("authorization", req.headers)
                self.assertNotIn("x-api-key", req.headers)
                self.assertEqual(str(req.url), go.ROOT + "/v1/models")
                return httpx.Response(200, json=dict(data=self.items))
            self.posts.append((req.url.path, json.loads(req.content)))
            return self.answer()

        def setup(app):
            app.state.copilot.transport = httpx.MockTransport(handler)

        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.client = self.enterContext(serving(Path(tmp)/"test.db", configure=setup))
        self.rid = self.client.send("evaluate", self.client.send("config")["demo"])["id"]
        self.reload()
        c = self.client.send("ai/configure", dict(provider="go", model="dynamic-model", key="fixture-only"))
        self.q = query(self.rid, "Başa baş faizi nedir?", c["handle"])

    def reload(self):
        result = self.client.send("ai/models", dict(provider="go", key="fixture-only"))
        self.assertEqual(result["models"], ["dynamic-model"])

    def test_thread_session_survives_model_discovery_and_is_not_handle(self):
        self.reload()
        self.assertEqual(self.headers[0], self.headers[1])
        for _ in range(2):
            events = read(self.client, self.q)
            self.assertNotIn("fallback", str(events))
            self.assertEqual(events[-2]["cross"]["rate"], "0.56")
        self.assertEqual(self.headers[-2:], ["ses_" + self.q["thread"]]*2)
        self.assertNotIn(self.q["handle"], str(self.headers))
        read(self.client, query(self.rid, self.q["text"], self.q["handle"]))
        self.assertNotEqual(self.headers[-1], self.headers[-2])
        path, body = self.posts[0]
        self.assertTrue(path.endswith("/openai/v1/responses"))
        self.assertEqual(body["tool_choice"], "auto")
        self.assertFalse(body["store"])
        self.assertEqual(body["tools"][0]["name"], "find_break_even")
        self.assertNotIn("fixture-only", str(body))
        self.assertNotIn("0.56", str(body))

    def test_atomic_refresh_and_messages_auto(self):
        self.items = [card("dynamic-model", go.MESSAGES, ["auto"])]
        self.reload()
        self.items.append(card("dynamic-model", go.CHAT))
        self.client.send("ai/models",dict(provider="go"),status=422)
        self.answer = lambda: httpx.Response(200,json=dict(type="message",stop_reason="tool_use",
            content=[dict(type="thinking",thinking="private"),dict(type="tool_use",
            name="find_break_even",input={"scenario":"base"})]))
        turn = read(self.client, self.q)
        self.assertNotIn("fallback",str(turn))
        self.assertNotIn("private",str(turn))
        path, body = self.posts[-1]
        self.assertTrue(path.endswith("/anthropic/v1/messages"))
        self.assertEqual(body["tool_choice"], {"type":"auto"})

    def test_probe_has_private_session_and_handles_null_error(self):
        responses = iter([native(message("READY")), native(call("compare_offers")),
                          native(message('{"status":"ready"}'))])
        self.answer = lambda: next(responses)
        r = self.client.send("ai/test",dict(handle=self.q["handle"]))
        self.assertEqual(r["results"],dict(chat="ok",tool="ok",schema="ok"))
        self.assertEqual(r["stats"]["tokens"],33)
        self.assertEqual(len(set(self.headers[-3:])),1)
        self.assertNotIn(self.q["handle"],str(self.headers))
        self.assertNotIn("tool_choice", self.posts[0][1])
        self.assertEqual(self.posts[2][1]["text"]["format"]["type"], "json_schema")

    def test_closed_on_wrong_native_outputs(self):
        base = read(self.client, dict(self.q,handle=""))[-2]
        for res, reason in [
            (native(message(""),message("99%"),call()), "mixed_output"),
            (native(call(),message("Here it is")), "mixed_output"),
            (native(call(),call()), "invalid"),
            (native(call(scenario="joint")), "mismatch"),
            (native(call(),status="incomplete"), "incomplete"),
            (native(message("fixture-only"),call()), "sensitive"),
            (response(), "go_protocol"),
            (native({**call(),"arguments":'{"scenario":"base","rate":99}'}), "bad_arguments"),
            (native({**call(),"arguments":'{"scenario":"base","scenario":"base"}'}), "bad_arguments"),
        ]:
            with self.subTest(reason=reason):
                self.answer = lambda: res
                turn = read(self.client,self.q)
                self.assertEqual(turn[1]["event"],"fallback")
                self.assertEqual(turn[1]["detail"] or turn[1]["reason"],reason)
                self.assertNotIn("fixture-only", str(turn))
                self.assertEqual(turn[-2],base)

    def test_fixed_bad_request_reasons_no_reflection_no_retry(self):
        for n,(msg,code) in enumerate([
                ("MissingSessionID","go_session"),('only "auto" is supported for tool_choice',"go_choice"),
                ("invalid protocol","go_protocol"),("response_format","go_schema"),("random","provider")],1):
            self.answer = lambda: httpx.Response(400,json={"error":msg+" fixture-only"})
            turn = read(self.client,self.q)
            self.assertEqual(turn[1]["reason"],code)
            self.assertNotIn("fixture-only",str(turn))
            self.assertEqual(len(self.posts),n)

    def test_session_error_ends_probe_without_second_charge(self):
        self.answer = lambda: httpx.Response(400,json={"error":"MissingSessionID fixture-only"})
        result=self.client.send("ai/test",dict(handle=self.q["handle"]))
        self.assertEqual(result["results"], {"chat":"go_session"})
        self.assertEqual(len(self.posts),1)
        self.assertNotIn("fixture-only",str(result))

    def test_unsupported_tools_rejected_before_charge(self):
        self.items = [card("dynamic-model",go.CHAT,["none"])]
        self.reload()
        turn = read(self.client,self.q)
        self.assertEqual(turn[1]["reason"],"go_tools")
        self.assertFalse(self.posts)
        self.assertEqual(turn[-1]["stats"]["used"],0)


class Wire(unittest.IsolatedAsyncioTestCase):
    def test_routes_before_refresh(self):
        for name, api, mode in (
            ("muse-spark-1.3-contributor",go.RESPONSES,"auto"),
            ("gpt-6-luna",go.RESPONSES,"tool"), ("gpt-5.6-luna",go.RESPONSES,"tool"),
            ("grok-4.7",go.RESPONSES,"tool"), ("glm-5.3",go.CHAT,"auto"),
            ("kimi-k3",go.CHAT,"required"), ("deepseek-v4-pro",go.CHAT,"tool"),
            ("minimax-m3",go.MESSAGES,"auto"), ("claude-haiku-5-5",go.MESSAGES,"tool"),
            ("qwen4-max",go.MESSAGES,"tool"), ("gemini-4-argon",go.GEMINI,"tool")):
            spec = go.fallback(name)
            self.assertEqual((spec.api, spec.choice), (api, mode))
            s = Settings(provider="go", key="fixture", model=name, output=512).checked()
            url, hdr, body = payload(s,"tool","","ses_"+"b"*32,"fixture")
            self.assertEqual(hdr["x-opencode-session"],"ses_"+"b"*32)
            self.assertEqual(url,go.ROOT+go.PATHS[api].format(model=name))
            self.assertEqual(len(body["tools"]),1)
            self.assertNotIn("fixture", str(body))
            if api==go.MESSAGES:
                self.assertEqual(hdr["x-api-key"],"fixture")
                self.assertNotIn("Authorization",hdr)
                self.assertEqual(body["tool_choice"]["type"],mode)
            if mode=="auto" and api!=go.MESSAGES:
                self.assertEqual(body["tool_choice"],"auto")
        self.assertEqual(go.route(card("new",go.RESPONSES)).choice, "auto")
        self.assertIsNone(go.route(card("new","unknown")))

    async def collect(self, model, data):
        c = Connection(Settings(provider="go", model=model,key="fixture").checked())
        stream = invoke(c,"tool","","","fixture",httpx.MockTransport(lambda _:data))
        return [part async for part in stream][-1]

    async def test_gemini_args_usage_and_parallel_rejection(self):
        part = dict(functionCall=dict(name="compare_offers",args={"scenario":"base"}))
        candidate = dict(content=dict(parts=[part]),finishReason="STOP")
        res = dict(candidates=[candidate],usageMetadata=dict(promptTokenCount=10,candidatesTokenCount=8,
                                                            thoughtsTokenCount=3))
        reply = await self.collect("gemini-4-argon", httpx.Response(200,json=res))
        self.assertEqual(reply.tool,"compare_offers")
        self.assertEqual(reply.usage["output_tokens"],11)
        candidate["content"]["parts"].append(part)
        with self.assertRaises(Failure):
            await self.collect("gemini-4-argon",httpx.Response(200,json=res))

    async def test_reasoning_channels_and_visible_think_tag(self):
        from deposit_renewal.copilot import tool_selection
        for text in ("", "<think>99%</think>", "approved"):
            data = response("compare_offers",text=text).json()
            data["choices"][0]["message"]["reasoning_content"] = "hidden"
            reply = await self.collect("glm-5.3",httpx.Response(200,json=data))
            self.assertNotIn("hidden", reply.text)
            if text:
                with self.assertRaises(Failure):
                    tool_selection(reply,"compare_offers","base",None)
            else:
                self.assertEqual(tool_selection(reply,"compare_offers","base",None),("compare_offers","base"))

    async def test_arguments_are_objects_in_native_blocks(self):
        args = '{"scenario":"base"}'
        for name, data in [
            ("minimax-m3", dict(type="message",stop_reason="tool_use",
                content=[dict(type="tool_use",name="compare_offers",input=args)])),
            ("gemini-4-argon",dict(candidates=[dict(finishReason="STOP",content=dict(parts=[
                dict(functionCall=dict(name="compare_offers",args=args))]))]))]:
            with self.assertRaises(Failure):
                await self.collect(name,httpx.Response(200,json=data))

    async def test_visible_text_done_cannot_disappear_from_final_call(self):
        from deposit_renewal.copilot import tool_selection, routing_detail
        events=[dict(type="response.output_text.done",text="Rate 99%"),
                dict(type="response.completed",response=dict(status="completed",
                    output=[call("compare_offers")]))]
        reply=await self.collect("gpt-6-luna",httpx.Response(200,headers={"Content-Type":"text/event-stream"},
                    text="".join("data: "+json.dumps(e)+"\n\n" for e in events)))
        self.assertEqual(routing_detail(reply),"mixed_output")
        with self.assertRaises(Failure):
            tool_selection(reply,"compare_offers","base",None)

    async def test_null_status_is_only_optional_for_reasoning(self):
        model = "muse-spark-1.3-contributor"
        reply = await self.collect(model,native(dict(type="reasoning",status=None),call()))
        self.assertEqual(reply.tool,"find_break_even")
        with self.assertRaises(Failure):
            await self.collect(model,native({**call(),"status":None}))

    async def test_signature_metadata_is_not_a_tool_or_text(self):
        fn = dict(name="compare_offers",args={"scenario":"base"})
        parts = [{"thoughtSignature":"opaque"},{"thought":True},{"functionCall":fn}]
        data = dict(candidates=[dict(finishReason="STOP",content=dict(parts=parts))])
        reply = await self.collect("gemini-4-argon",httpx.Response(200,json=data))
        self.assertEqual((reply.text,reply.tool),("","compare_offers"))
        del fn["args"]
        with self.assertRaisesRegex(Failure,"invalid"):
            await self.collect("gemini-4-argon",httpx.Response(200,json=data))

    def test_partial_input_must_not_overwrite_complete_input(self):
        fragment = dict(type="content_block_delta",delta=dict(partial_json='{"scenario":"base"}'))
        for args in (None, {}, {"scenario":"base"}):
            reply = Reply(protocol=go.MESSAGES)
            reply.accept(dict(type="content_block_start",content_block=dict(
                type="tool_use",name="compare_offers",input=args)))
            if args:
                with self.assertRaisesRegex(Failure,"invalid"):
                    reply.accept(fragment)
            else:
                reply.accept(fragment)
            self.assertEqual(json.loads(reply.args),{"scenario":"base"})

    def test_responses_tool_is_taken_once_from_final_summary(self):
        reply = Reply(protocol=go.RESPONSES)
        for event in ("response.output_item.added", "response.output_item.done"):
            reply.accept(dict(type=event,item=call()))
            self.assertFalse(reply.tool)
        reply.accept(dict(type="response.completed",response=dict(status="completed",output=[call()])))
        self.assertEqual(reply.tool,"find_break_even")
        with self.assertRaises(Failure):
            reply.accept(dict(type="response.completed",response=dict(status="completed",output=[call()])))

    async def test_sse_reasoning_and_native_messages(self):
        for model, events in [
            ("minimax-m3",[
                dict(type="message_start",message=dict(usage={"input_tokens":5})),
                dict(type="content_block_start",content_block={"type":"thinking"}),
                dict(type="content_block_delta",delta={"type":"thinking_delta","thinking":"hidden"}),
                dict(type="content_block_start",content_block=dict(type="tool_use",name="compare_offers",input={})),
                dict(type="content_block_delta",delta={"partial_json":'{"scenario":"base"}'}),
                dict(type="message_delta",delta={"stop_reason":"tool_use"},usage={"output_tokens":6}),
                dict(type="message_stop")]),
            ("gpt-6-luna", [dict(type="response.completed",response=dict(output=[dict(type="reasoning"),
                call("compare_offers")],status="completed",usage=dict(input_tokens=5,output_tokens=6)))])]:
            reply = await self.collect(model, httpx.Response(200,headers={"Content-Type":"text/event-stream"},
                text="".join("data: "+json.dumps(e)+"\n\n" for e in events)))
            self.assertEqual((reply.text,reply.tool,json.loads(reply.args)),("","compare_offers",dict(scenario="base")))
