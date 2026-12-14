"""Opt-in CLI adapters. Only host-generated, synthetic tasks cross this boundary."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Literal

from pydantic import Field

from .providers import Connection, Failure, Reply, SCENARIOS, Settings, TOOLS
from .tables import Invalid, parse_json

PROGRAMS={"agy":"agy","claude_cli":"claude"}
FLAGS=getattr(subprocess,"CREATE_NO_WINDOW",0)
BOUND=65536
TOPICS={"liquidity":r"liquidity|likidite","renewal":r"renewal|yenileme",
        "interest":r"interest|faiz","deposit":r"deposit|mevduat",
        "forecast error":r"mae|rmse|tahmin","funding":r"funding|fonlama|ikame",
        "stress test":r"stress|stres","capacity":r"capacity|kapasite"}


class BridgeRequest(Settings):
    provider: Literal["agy","claude_cli"]
    confirmed: bool
    calls: int | None=Field(default=None,ge=1,le=12)

    def connection(self):
        if not self.confirmed or self.endpoint or self.price_in or self.price_out:
            raise Failure("denied")
        if self.provider=="agy":
            if self.key.get_secret_value() or self.model!="acp-default":
                raise Failure("settings")
        elif not re.fullmatch(r"[!-~]{1,2048}",self.key.get_secret_value()):
            raise Failure("key")
        secret=self.key.get_secret_value()
        if secret and (secret==self.model or len(secret)>=8 and secret in self.model):
            raise Failure("key")
        if not executable(self.provider):
            raise Failure("cli_missing")
        return Connection(Settings.model_validate(self.model_dump(exclude={"confirmed"})))


def executable(provider):
    name=PROGRAMS[provider]
    if os.name=="nt":
        target=(Path.home()/"AppData/Local/agy/bin/agy.exe" if provider=="agy"
                else Path.home()/".local" / "bin" / "claude.exe")
        name+=".exe"
        if target.is_file():
            return str(target)
    located=shutil.which(name)
    if located:
        path=Path(located)
        if path.is_absolute() and path.parent.resolve()!=Path.cwd() and path.name.lower()==name:
            return str(path)
    return None


def inventory():
    # No invocation, auth discovery, subscription claim or outbound request.
    return {k:{"installed":bool(executable(k)),"verified":False} for k in PROGRAMS}


def command(settings,folder):
    binary=executable(settings.provider)
    if not binary:
        raise Failure("cli_missing")
    env={k:v for k,v in os.environ.items() if k.upper() in
         ("PATH","SYSTEMROOT","WINDIR","HOME","USERPROFILE","LOCALAPPDATA","APPDATA",
          "LANG","SYSTEMDRIVE","HOMEDRIVE","HOMEPATH","XDG_RUNTIME_DIR")}
    env.update(TEMP=folder,TMP=folder,TMPDIR=folder,NO_COLOR="1")
    if settings.provider=="agy":
        args=["acp","--stdio","--sandbox","--include-default-customizations=false",
              "--disable-telemetry","--log-file",str(Path(folder)/"session.log")]
    else:
        env.update(ANTHROPIC_API_KEY=settings.key.get_secret_value(),DISABLE_AUTOUPDATER="1",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",CLAUDE_CONFIG_DIR=folder)
        args=["--print","--bare","--tools","","--permission-mode","dontAsk","--disable-slash-commands",
              "--strict-mcp-config","--no-session-persistence","--max-turns","1",
              "--model",settings.model,"--output-format","json"]
    return [binary,*args],env


def brief(question,expected,scenario):
    """No raw user prompt, amount, past messages, local path or record values."""
    if expected:
        return ("Choose the best local operation for this synthetic request: "+TOOLS[expected]+
                " Return only a JSON object with keys tool and scenario. Scenario: "+scenario+
                ". Allowed operations: "+", ".join(TOOLS))
    topic=next((label for label,regex in TOPICS.items() if re.search(regex,question.text,re.I)),None)
    if not topic:
        raise Failure("cli_topic")
    return ("Explain "+topic+" in "+question.lang+" in one short plain sentence. "
            "No numbers, financial advice, file access or tools.")


def response(raw,task):
    if not isinstance(raw,str) or not raw.strip():
        raise Failure("invalid")
    raw=raw.strip()
    if task=="tool" or (task=="answer" and raw.startswith("{")):
        data=parse_json(raw.encode())
        if (not isinstance(data,dict) or set(data)!={"tool","scenario"}
                or data["tool"] not in TOOLS or data["scenario"] not in SCENARIOS):
            raise Failure("invalid")
        return Reply(tool=data["tool"],args=json.dumps({"scenario":data["scenario"]}),done=True)
    return Reply(text=raw,done=True)


async def send(proc,obj):
    payload=json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode()+b"\n"
    proc.stdin.write(payload)
    proc.stdin.flush()


async def receive(proc):
    line=await asyncio.to_thread(proc.stdout.readline,BOUND+1)
    if not line:
        raise Failure("cli_access")
    if len(line)>BOUND:
        raise Failure("limit")
    msg=parse_json(line)
    if not isinstance(msg,dict):
        raise Failure("invalid")
    return msg


async def acp(proc,folder,query):
    """ACP v1. No client file system, terminal, MCP server, editor or login methods."""
    sid=None
    chunks=[]
    async def call(seq,method,params):
        await send(proc,dict(jsonrpc="2.0",id=seq,method=method,params=params))
        for _ in range(160):
            msg=await receive(proc)
            if msg.get("jsonrpc")!="2.0":
                raise Failure("invalid")
            if "method" in msg:
                method_name=msg["method"]
                if "id" in msg:
                    refusal=(dict(result={"outcome":{"outcome":"cancelled"}})
                             if method_name=="session/request_permission" else
                             dict(error={"code":-32601,"message":"Capability unavailable"}))
                    await send(proc,dict(jsonrpc="2.0",id=msg["id"],**refusal))
                    raise Failure("denied")
                if method_name!="session/update":
                    continue
                p=msg["params"]
                if seq!=3 or p["sessionId"]!=sid:
                    raise Failure("invalid")
                update=p["update"]
                kind=update["sessionUpdate"]
                if kind in ("tool_call","tool_call_update","plan"):
                    raise Failure("denied")
                if kind=="agent_message_chunk":
                    part=update["content"]
                    if part["type"]!="text" or not isinstance(part["text"],str):
                        raise Failure("invalid")
                    chunks.append(part["text"])
                    if sum(map(len,chunks))>16384:
                        raise Failure("limit")
                continue
            if type(msg.get("id")) is not int or msg.get("id")!=seq:
                raise Failure("invalid")
            if "error" in msg:
                raise Failure("quota" if msg["error"].get("code")==429 else "cli_access")
            return msg["result"]
        raise Failure("limit")

    info=await call(1,"initialize",dict(protocolVersion=1,clientCapabilities={}))
    if type(info["protocolVersion"]) is not int or info["protocolVersion"]!=1:
        raise Failure("invalid")
    session=await call(2,"session/new",dict(cwd=folder,mcpServers=[]))
    sid=session["sessionId"]
    if not isinstance(sid,str) or not 0<len(sid)<=256:
        raise Failure("invalid")
    final=await call(3,"session/prompt",dict(sessionId=sid,prompt=[dict(type="text",text=query)]))
    if final["stopReason"]!="end_turn":
        raise Failure("invalid")
    return "".join(chunks),{}


async def claude(proc,query):
    proc.stdin.write(query.encode("utf8"))
    proc.stdin.close()
    msg=await receive(proc)
    if await asyncio.to_thread(proc.wait) or msg.get("is_error"):
        raise Failure("quota" if msg.get("api_error_status")==429 else "cli_access")
    if msg.get("type")!="result" or msg.get("subtype")!="success" or msg.get("num_turns")!=1:
        raise Failure("invalid")
    return msg["result"],msg.get("usage",{})


@asynccontextmanager
async def session_directory():
    """Windows may hold the child working directory briefly after process exit."""
    try:
        directory = tempfile.TemporaryDirectory(prefix="drl-bridge-")
    except OSError:
        raise Failure("cli_access") from None
    completed = False
    try:
        yield directory.name
        completed = True
    finally:
        # Only retry filesystem cleanup. Never repeat a billed model request.
        delays = (0, .025, .075, .2, .4)
        for attempt, delay in enumerate(delays, start=1):
            if delay:
                await asyncio.sleep(delay)
            try:
                await asyncio.to_thread(directory.cleanup)
                break
            except OSError as exc:
                transient = isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (32, 145)
                if not transient or attempt == len(delays):
                    # Preserve the primary failure, including quota and cancellation.
                    if not completed:
                        break
                    raise Failure("cli_access") from None


async def invoke_cli(conn,task,text):
    settings=conn.settings
    query={"chat":"Reply with only READY.",
           "tool":'Return only {"tool":"compare_offers","scenario":"base"}.',
           "schema":'Return only {"status":"ready"}.'}.get(task,text)
    async with session_directory() as folder:
        try:
            cmd,env=command(settings,folder)
            conn.reserve()
            with subprocess.Popen(cmd,cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,creationflags=FLAGS,shell=False) as proc:
                try:
                    async with asyncio.timeout(settings.timeout):
                        if settings.provider=="agy":
                            raw,usage=await acp(proc,folder,query)
                        else:
                            raw,usage=await claude(proc,query)
                        reply=response(raw,task)
                        if settings.output and len(raw)>settings.output*8:
                            raise Failure("limit")
                        conn.account(usage)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        await asyncio.to_thread(proc.wait)
        except TimeoutError:
            raise Failure("timeout") from None
        except OSError:
            raise Failure("cli_access") from None
        except (Invalid,TypeError,ValueError,KeyError,AttributeError):
            raise Failure("invalid") from None
    yield reply
