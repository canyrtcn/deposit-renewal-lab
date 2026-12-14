"""Opt-in, one-shot contract probe. No connection from the application or test discovery."""
import argparse
from contextlib import closing
import http.client
import json
import os
import re
import ssl
import threading

from deposit_renewal.engine import evaluate
from deposit_renewal.examples import example
from deposit_renewal.explain import explain
from deposit_renewal.harness import (APPROVED, BudgetExceeded, Harness, MissingKey, Policy,
                                     QuotaExceeded, Reply, _claims)
from deposit_renewal.record import _canonical
from deposit_renewal.store import evidence
from deposit_renewal.tables import parse_json

MODEL = "meta/llama-3.2-3b-instruct"
POLICY = Policy(allow_synthetic=True, bounded=True, ready=True, calls=1,
                model=MODEL, version="workers-probe/1")


class OneShot:
    """Only the fixed 'choice' contract on the reviewed demo. No arbitrary input or URL."""
    def __init__(self):
        self.status = None
        self.attempted = False
        self._once = threading.Lock()

    def order(self, body, *, limits):
        if not self._once.acquire(blocking=False):
            raise BudgetExceeded
        obj = parse_json(body)
        if not isinstance(obj, dict) or not re.fullmatch("[a-f0-9]{64}", str(obj.get("context"))):
            raise ValueError
        expected = _claims(explain(evaluate(example()), "choice"))
        if body != _canonical(dict(expected, context=obj["context"])).encode():
            raise ValueError
        prompt = ("<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
                  "Return the supplied JSON object only. Keep all fields and values exactly. "
                  "Put base_choice first in evidence. No markdown or additional text."
                  "<|eot_id|><|start_header_id|>user<|end_header_id|>\n\n"
                  + body.decode("ascii") + "<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n")
        # Raw ASCII byte bound includes the template. Reserve special tokens too.
        if len(prompt.encode("ascii"))+16 > limits.input_tokens:
            raise BudgetExceeded
        account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        token = os.environ.get("CLOUDFLARE_API_TOKEN", "")
        if not (re.fullmatch("[a-fA-F0-9]{32}", account) and token
                and token.isascii() and token.isprintable() and token.strip() == token):
            raise MissingKey
        params = dict(prompt=prompt, raw=True, stream=False, temperature=0,
                      max_tokens=limits.output_tokens)
        with closing(http.client.HTTPSConnection("api.cloudflare.com", timeout=limits.timeout,
                                                 context=ssl.create_default_context())) as conn:
            self.attempted = True
            conn.request("POST", "/client/v4/accounts/"+account+"/ai/run/@cf/"+MODEL,
                         body=_canonical(params).encode(),
                         headers={"Authorization":"Bearer "+token, "Content-Type":"application/json",
                                  "Accept":"application/json", "Accept-Encoding":"identity"})
            with conn.getresponse() as response:
                self.status = response.status
                if response.status in (401, 403):
                    raise MissingKey
                if response.status == 429:
                    raise QuotaExceeded
                if response.status != 200 or response.headers.get_content_type() != "application/json":
                    raise ValueError
                raw = response.read(16385)
                if len(raw)>16384 or response.length:
                    raise ValueError
        parsed = parse_json(raw)
        if parsed.get("success") is not True:
            raise ValueError
        result = parsed["result"]
        usage = result.get("usage") or {}
        reply = result.get("response")
        return Reply(reply.encode() if isinstance(reply, str) else b"",
                     usage.get("prompt_tokens"), usage.get("completion_tokens"))


def probe(adapter):
    decision = evaluate(example())
    record = evidence(decision, {"kind":"demo","classification":"synthetic","version":"1"})
    if record["id"] != APPROVED:
        raise ValueError("Demo version not approved")
    answer = Harness(adapter, POLICY).run(record, explain(decision, "choice"), True)
    trace = answer["audit"]
    return {k: trace[k] for k in ("model","review_policy","schema","prompt","validation","mode","reason",
                                   "calls","calls_remaining","input_tokens","output_tokens","elapsed_ms",
                                   "contract_sha256") if k in trace}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    if not parser.parse_args().live:
        parser.error("No request sent. Explicit --live required.")
    adapter = OneShot()
    summary = probe(adapter)
    print(json.dumps(dict(summary, attempted=adapter.attempted, http_status=adapter.status)))
    if summary["reason"] != "accepted":
        raise SystemExit(1)
