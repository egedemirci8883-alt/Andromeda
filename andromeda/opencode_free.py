"""Anonymous OpenCode CLI only. Never load user credentials or use a paid fallback."""
import asyncio,json,os,shutil,subprocess,tempfile
from pathlib import Path
import httpx
from .core import Blocked

ID="deepseek-v4.1-flash-free"
MODEL="opencode/"+ID
TITLE="DeepSeek V4.1 Flash 1214 Free"

def price(record):
    cost=record.get("cost") if isinstance(record,dict) else None
    if (not isinstance(cost,dict) or record.get("id")!=ID or record.get("name")!=TITLE
        or not {"input","output"}<=cost.keys()
        or not all(type(v) in (float,int) and v==0 for v in cost.values())):
        raise Blocked("FREE_PRICE")

async def check():
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=12,follow_redirects=False) as c:
            r=await c.get("https://models.dev/api.json")
            r.raise_for_status()
            price(r.json()["opencode"]["models"][ID])
    except (httpx.HTTPError,KeyError,TypeError,ValueError):
        raise Blocked("FREE_PRICE") from None

def settings(folder):
    env={k:v for k,v in os.environ.items() if k.upper() in
         {"SYSTEMROOT","WINDIR","COMSPEC","PATHEXT","PATH","SYSTEMDRIVE","PROCESSOR_ARCHITECTURE","NUMBER_OF_PROCESSORS"}}
    env.update({k:str(folder/k) for k in ("LOCALAPPDATA","APPDATA","XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME","XDG_STATE_HOME")})
    env.update(HOME=str(folder),USERPROFILE=str(folder),TMP=str(folder),TEMP=str(folder),
               OPENCODE_DISABLE_AUTOUPDATE="1",OPENCODE_DISABLE_CLAUDE_CODE="1",
               OPENCODE_DISABLE_PROJECT_CONFIG="1",OPENCODE_DISABLE_DEFAULT_PLUGINS="1",
               OPENCODE_CONFIG_CONTENT=json.dumps(dict(model=MODEL,small_model=MODEL,enabled_providers=["opencode"],
                    permission="deny",share="disabled",snapshot=False,autoupdate=False,
                    provider={"opencode":{"whitelist":[ID]}})))
    return env

async def run(args,prompt,folder):
    exe=shutil.which("opencode.exe")
    if not exe:raise Blocked("FREE_CLIENT")
    proc=await asyncio.create_subprocess_exec(exe,*args,"--standalone",cwd=folder,env=settings(folder),
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        out,err=await proc.communicate(prompt.encode())
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if b"FreeUsageLimit" in out+err or b"free usage limit" in (out+err).lower():raise Blocked("FREE_LIMIT")
    if proc.returncode:raise Blocked("FREE_CLIENT")
    return out.decode("utf-8")

async def complete(prompt):
    await check()
    try:
        async with asyncio.timeout(80):
            with tempfile.TemporaryDirectory(prefix="andromeda-free-",ignore_cleanup_errors=True) as tmp:
                folder=Path(tmp)
                models=await run(["models"],"",folder)
                if MODEL not in models.splitlines():raise Blocked("FREE_PRICE")
                return parse(await run(["run","--model",MODEL,"--format","json","--archived"],prompt,folder))
    except (TimeoutError,OSError,UnicodeError):
        raise Blocked("FREE_CLIENT") from None


def parse(raw):
    parts=[]
    for line in raw.splitlines():
        if not line.strip():continue
        try:
            event=json.loads(line)
        except ValueError:
            raise Blocked("FREE_CLIENT") from None
        if not isinstance(event,dict):raise Blocked("FREE_CLIENT")
        kind=event.get("type")
        part=event.get("part") or {}
        if kind in ("error","tool_use","tool") or not isinstance(part,dict):
            raise Blocked("FREE_CLIENT")
        if kind=="text":
            text=part.get("text") or event.get("text")
            if isinstance(text,str):parts.append(text)
    text="".join(parts).strip()
    if not text:raise Blocked("FREE_CLIENT")
    return text,None,"stop"

