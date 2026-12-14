"""Visual and functional acceptance for the local worksheet and connector controls."""
import argparse
import json
import re
from pathlib import Path
import httpx
from tests.headless import configure
from tests.workspace_headless import run,provider


def setup(app):
    def remote(request):
        assert re.fullmatch("ses_[a-f0-9]{32}",request.headers["x-opencode-session"])
        if request.method=="GET":
            assert request.url.path=="/inference/go/v1/models" and not request.headers.get("authorization")
            return httpx.Response(200,json={"data":[{"id":"sandbox-chat","api":{"responses":{}}},
                                                   {"id":"sandbox-model"}]})
        body=json.loads(request.content)
        if body["model"]=="sandbox-chat":
            assert request.url.path=="/inference/go/openai/v1/responses"
            if "tools" in body:
                assert body["tool_choice"]=="auto"
                return httpx.Response(400,json={"error":"unsupported tool_choice private-marker"})
            text='{"status":"ready"}' if "text" in body else "READY"
            return httpx.Response(200,json={"object":"response","status":"completed","error":None,
                "output":[{"type":"message","content":[{"type":"output_text","text":text}]}]})
        return provider(request)
    configure(app,"desk-check.js")
    app.state.copilot.transport=httpx.MockTransport(remote)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path)
    run(parser.parse_args().keep, (("quick",1300,980),("quick-tr",390,844),
        ("power",1240,960),("power-tr",390,844),("coefficients",1440,980),
        ("catalog-tr",390,844),("catalog",1366,1000),("impact-tr",1380,970)),setup)
