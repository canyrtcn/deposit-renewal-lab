"""Deterministic stdio peer. No external CLI, account, filesystem or network."""
import json
import sys
import time


def reply(**message):
    print(json.dumps(message),flush=True)


def answer(prompt):
    if "READY" in prompt:
        return "READY"
    if "status" in prompt:
        return '{"status":"bad"}' if mode=="invalid" else '{"status":"ready"}'
    if "liquidity" in prompt:
        return "Liquidity is the ability to meet obligations."
    if "Scenario:" in prompt:
        assert "real-token" not in prompt and "qa-question" not in prompt
    name="run_stress" if mode=="wrong" else "compare_offers"
    return json.dumps({"tool":name,"scenario":"base"})


if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="hang":
        time.sleep(20)
    elif mode=="claude":
        reply(type="result",subtype="success",num_turns=1,is_error=False,result=answer(sys.stdin.read()),
              usage={"input_tokens":10,"output_tokens":2})
    else:
        for counter,method in enumerate(("initialize","session/new","session/prompt"),1):
            m=json.loads(sys.stdin.readline())
            assert m["id"]==counter and m["method"]==method
            params=m["params"]
            if counter==1:
                assert params==dict(protocolVersion=1,clientCapabilities={})
                if mode=="quota":
                    reply(jsonrpc="2.0",id=1,error={"code":429})
                    break
                result=dict(protocolVersion=1)
            elif counter==2:
                assert params["mcpServers"]==[] and "drl-bridge-" in params["cwd"]
                result=dict(sessionId="fixture")
            else:
                assert params["sessionId"]=="fixture"
                if mode=="deny":
                    reply(jsonrpc="2.0",id=16,method="session/request_permission",params={})
                    break
                msg=answer(params["prompt"][0]["text"])
                for part in [msg[:3],msg[3:]]:
                    reply(jsonrpc="2.0",method="session/update",params={
                        "sessionId":"stale" if mode=="stale" else "fixture",
                        "update":{"sessionUpdate":"tool_call" if mode=="tool" else "agent_message_chunk",
                                  "content":{"type":"text","text":part}}})
                result=dict(stopReason="end_turn")
            reply(jsonrpc="2.0",id=counter,result=result)
