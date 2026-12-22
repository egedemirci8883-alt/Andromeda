"""Explicit, one-way subscription handoff. No API keys, retries or alternate routes."""
import asyncio,hashlib,json,os,re,subprocess,tempfile
from pathlib import Path
from .core import Blocked,STATE
from . import bridge,hybrid,work

AGY=STATE/"agy.exe"
if not AGY.is_file():
    AGY=STATE.parent.parent/"Andromeda"/".state"/"agy.exe"
PIN="21c225dd4ffa6f7981768bc51deb5cb16dfb9a99487077776e4c52a67a0b5274ddc849c3e2fa99400a620a5122fed90e446c48ec9ec84004c42c6722668424f2"
MODEL="gemini-4-neon-medium"
CLEAN="PATH USERPROFILE SYSTEMROOT TEMP TMP WINDIR APPDATA LOCALAPPDATA COMSPEC SYSTEMDRIVE PATHEXT HOMEDRIVE HOMEPATH PROGRAMDATA".split()

def environment():
    return {k:v for k,v in os.environ.items() if k.upper() in CLEAN}

def checked():
    if not AGY.is_file() or AGY.is_symlink():
        raise Blocked("AGY_INSTALL")
    with AGY.open("rb") as stream:
        if hashlib.file_digest(stream,"sha512").hexdigest()!=PIN:
            raise Blocked("AGY_INSTALL")

def arguments(text):
    settings=dict(useG1Credits=False,modelProvider="",toolPermission="strict",
                  permissions={"deny":["command(*)","write_file(*)","read_url(*)"]})
    return ["--settings",json.dumps(settings,separators=(",",":")),"--model",MODEL,
            "--disable-slash-commands","--output-format","json","-p",
            "Return only the requested text. No tools, files, agents or commands.\n"+text]

async def invoke(args,timeout):
    with tempfile.TemporaryDirectory(prefix="andromeda-agy-",ignore_cleanup_errors=True) as folder:
        proc=await asyncio.create_subprocess_exec(str(AGY),*args,env=environment(),cwd=folder,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            out,_=await asyncio.wait_for(proc.communicate(),timeout)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode:raise Blocked("AGY_FAILED")
        try:data=json.loads(out)
        except ValueError:raise Blocked("AGY_FAILED") from None
        if not isinstance(data,dict) or data.get("status")!="SUCCESS":
            raise Blocked("AGY_FAILED")
        return data

def remaining(data):
    values={}
    for key,value in re.findall(r"(?m)^Gemini Models\t(Weekly|Five Hour) Limit Remaining\t([0-9]{1,3})%(?:\t|$)",str(data.get("response",""))):
        values[key]=int(value)
    if len(values)!=2 or not all(5<=v<=100 for v in values.values()):
        raise Blocked("AGY_QUOTA")
    return dict(weekly=values["Weekly"],window=values["Five Hour"])

async def availability():
    await asyncio.to_thread(checked)
    return remaining(await invoke(["usage","--json"],25))

def validate(text):
    if not isinstance(text,str) or not 1<=len(text.strip())<=8500 or "\0" in text:
        raise Blocked("BAD_INPUT")
    if hybrid.SENSITIVE.search(text) or work.PRIVATE.search(text):
        raise Blocked("SECRET_DETECTED")

async def ask(text,root=STATE):
    from .delegation import enabled
    validate(text)
    with bridge.store(root) as db:
        if not enabled(db):raise Blocked("CODEX_PAUSED")
    quota=await availability()
    data=await invoke(arguments(text),175)
    answer=data.get("response")
    if not isinstance(answer,str) or not answer.strip() or len(answer)>60000:
        raise Blocked("AGY_FAILED")
    usage=data.get("usage") or {}
    counts={k:v for k,v in usage.items() if type(v) is int}
    return dict(model=MODEL,quota=quota,usage=counts,reply=answer,overages=False)

def codex_remaining(r):
    credits=r.get("credits") or {}
    if (r.get("planType") not in ("plus","pro") or credits.get("hasCredits") is not False
        or credits.get("unlimited") is not False or credits.get("balance") not in ("0","0.00")
        or r.get("rateLimitReachedType") or r.get("spendControlReached")):
        raise Blocked("CODEX_BUDGET")
    vals=[(r.get(key) or {}).get("usedPercent") for key in ("primary","secondary")]
    if any(type(v) is not int or not 0<=v<=90 for v in vals):
        raise Blocked("CODEX_BUDGET")
    return dict(window=100-vals[0],weekly=100-vals[1])

async def codex_quota():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dst:
        proc=await asyncio.create_subprocess_exec(str(bridge.binary()),"app-server",env=environment(),cwd=dst,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,limit=4000000,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            async with asyncio.timeout(20):
                for i,(key,args) in enumerate([("initialize",dict(clientInfo=dict(name="andromeda",version=hybrid.VERSION))),
                                               ("account/rateLimits/read",{})]):
                    proc.stdin.write((json.dumps(dict(method=key,id=i,params=args))+"\n").encode())
                    await proc.stdin.drain()
                    while True:
                        line=await proc.stdout.readline()
                        if not line:raise Blocked("CODEX_BUDGET")
                        data=json.loads(line)
                        if data.get("id")==i:break
                return codex_remaining((data.get("result") or {}).get("rateLimits") or {})
        finally:
            proc.stdin.close()
            if proc.returncode is None:proc.terminate()
            await proc.wait()

