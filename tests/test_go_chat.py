"""Go contract and local pricing. All provider responses are controlled fixtures."""
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from deposit_renewal.copilot import Chat, intent
from deposit_renewal.go_check import MODELS
from deposit_renewal.providers import BASES
from tests.support import serving
from tests.test_copilot import query, read


def response(tool="find_break_even", scenario="base", text="", args=None):
    msg = {"content": text}
    if tool:
        msg["tool_calls"] = [{"function": dict(name=tool,
                               arguments=args or json.dumps(dict(scenario=scenario)))}]
    return httpx.Response(200, json=dict(choices=[dict(message=msg,
        finish_reason="tool_calls" if tool else "stop")], usage=dict(prompt_tokens=11, completion_tokens=7)))


def ok_response(req):
    body = json.loads(req.content)
    question = (body.get("messages") or body["input"])[0]["content"].split("Question: ")[-1]
    tool, scope = ("run_stress", "joint") if "18 milyon" in question else ("find_break_even", "base")
    if req.url.path.endswith("/responses"):
        return httpx.Response(200, json=dict(object="response", status="completed",
            output=[dict(type="function_call", name=tool, arguments=json.dumps({"scenario":scope}))],
            usage=dict(input_tokens=11,output_tokens=7)))
    return response(tool, scope)


class GoContract(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.sessions = []
        self.reply = ok_response

        def stub(req):
            path = "/responses" if json.loads(req.content)["model"] == "gpt-6-luna" else "/chat/completions"
            self.assertEqual(str(req.url), BASES["go"] + path)
            self.assertEqual(req.headers["authorization"], "Bearer fake-test-key")
            self.assertRegex(req.headers["x-opencode-session"],r"^ses_[0-9a-f]{32}$")
            self.sessions.append(req.headers["x-opencode-session"])
            self.sent.append(json.loads(req.content))
            return self.reply(req)

        def setup(app):
            app.state.copilot.transport = httpx.MockTransport(stub)
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.client = self.enterContext(serving(Path(folder)/"go.db", configure=setup))
        self.rid = self.client.send("evaluate", self.client.send("config")["demo"])["id"]
        self.handle = self.connect()

    def connect(self, **kw):
        return self.client.send("ai/configure", dict(provider="go", model=MODELS[0],
            key="fake-test-key", **kw))["handle"]

    def ask(self, text="Başabaş faizi nedir?"):
        return read(self.client, dict(query(self.rid, text, self.handle), scenario="joint"))

    def test_spellings_and_base_override(self):
        for q in ("Başabaş faizi nedir?", "Başa baş faizi nedir?", "Basa bas faizi nedir?",
                  "Başabaş ne demek?", "What is the break-even rate?"):
            with self.subTest(q=q):
                turn = self.ask(q)
                self.assertNotIn("fallback", [e["event"] for e in turn])
                self.assertEqual(turn[-2]["cross"]["rate"],"0.56")
                self.assertEqual([float(x) for x in turn[-2]["cross"]["shares"]],[0.8,0.9])
                self.assertEqual(turn[-2]["scenario"],"base")
                instruction = self.sent[-1]["messages"][0]["content"]
                self.assertNotIn("not definitions",instruction)
                self.assertIn("Scenario must be base",instruction)
                self.assertNotIn("0.56",instruction)
        self.assertEqual(intent(Chat(**query(self.rid, "Faiz nedir?")))[0],"")

    def test_rejected_answers_do_not_change_numbers(self):
        baseline=read(self.client,query(self.rid,"Başabaş faizi nedir?"))[-2]
        for detail,options in [
            ("text_only",dict(tool="",text="Faiz %99.")),("missing_tool",dict(tool="")),
            ("mixed_output",dict(text="Faiz %99.")),("unknown_tool",dict(tool="alien")),
            ("bad_arguments",dict(args='{"scenario":"base","rate":0.99}')),
            ("bad_arguments",dict(args='{"scenario":"base","scenario":"base"}')),
            ("mismatch",dict(scenario="severe")),("mismatch",dict(tool="compare_offers"))]:
            with self.subTest(detail=detail):
                self.reply=lambda req:response(**options)
                turn=self.ask()
                self.assertEqual(turn[1]["event"],"fallback")
                self.assertEqual(turn[1].get("detail") or turn[1]["reason"],detail)
                self.assertNotIn("99",json.dumps([turn[1]]))
                self.assertEqual(turn[-2],baseline)
        self.assertEqual(len(self.sent),8)
        self.assertEqual(self.client.send("decisions"),[])

    def test_fragmented_tool(self):
        series=[{"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"function":fn}]}}]}
                for fn in [dict(name="find_break_even",arguments='{"sce'),dict(arguments='nario":"base"}')]]
        series.append({"choices":[{"delta":{},"finish_reason":"tool_calls"}]})
        self.reply=lambda req:httpx.Response(200,headers={"Content-Type":"text/event-stream"},
            text="".join("data: "+json.dumps(x)+"\n\n" for x in series)+"data: [DONE]\n\n")
        self.assertEqual([e["event"] for e in self.ask()],["step","step","result","done"])

    def test_six_requests_fixed_inputs(self):
        self.ask("Teklifleri karşılaştır")
        self.sent.clear()
        answer=self.client.send("ai/go-check",dict(handle=self.handle))
        self.assertEqual([r["model"] for r in answer["rows"]],[m for m in MODELS for _ in range(2)])
        self.assertTrue(all(r["numeric"] and r["status"]=="ok" for r in answer["rows"]))
        self.assertEqual(answer["stats"]["used"],7)
        self.assertEqual(answer["stats"]["tokens"],7*18)
        self.assertEqual(answer["stats"]["model"],MODELS[0])
        self.assertEqual(len(self.sent),6)
        self.assertEqual(self.sessions[1::2], self.sessions[2::2])
        self.assertEqual(len(set(self.sessions[1:])),3)
        self.assertEqual(self.sent[0]["tool_choice"]["function"]["name"], "find_break_even")
        self.assertEqual(self.sent[2]["tool_choice"], "required")
        self.assertEqual(self.sent[4]["tool_choice"]["name"], "find_break_even")
        for forbidden in ("Teklifleri","fake-test-key",self.rid,"100000000","25000000","0.56"):
            self.assertNotIn(forbidden,json.dumps([self.sent,answer],ensure_ascii=False))

    def test_fallback_does_not_count_as_provider_pass(self):
        def prose(req):
            if req.url.path.endswith("/responses"):
                return httpx.Response(200, json=dict(object="response",status="completed",
                    output=[dict(type="message",content=[dict(type="output_text",text="Definition only")])]))
            return response(tool="",text="Definition only")
        self.reply=prose
        ans=self.client.send("ai/go-check",dict(handle=self.handle))
        self.assertEqual([r["status"] for r in ans["rows"]],["text_only"]*6)
        self.assertFalse(any(r["numeric"] for r in ans["rows"]))

    def test_budget_and_quota(self):
        self.client.send("ai/go-check",dict(handle=self.connect(calls=5)),status=422)
        self.assertFalse(self.sent)
        self.reply=lambda req:httpx.Response(429)
        ans=self.client.send("ai/go-check",dict(handle=self.connect(calls=6)))
        self.assertEqual([r["status"] for r in ans["rows"]],["quota"])
        self.assertEqual(len(self.sent),1)
