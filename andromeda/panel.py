"""Browser UI backend. Bind to IPv4 loopback only, with per-process CSRF key."""
import asyncio
import contextlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import agent, cline, cloud, bridge, work, delegation, hybrid
from .core import ROOT, STATE, Job, Blocked, config, exclusive, history
from .gateway import OLLAMA, inventory, inference
from .verify import check_reference, check_reviewed

PORT = 18769
ASSETS = ROOT / "ui"
ACTIONS = {"ask","code","draft","probe","reviewed","reference","cline-check","consult","work"}
STATIC = {"index.html":"text/html","style.css":"text/css","panel.js":"text/javascript","work.js":"text/javascript",
          "stars.js":"text/javascript","logo.svg":"image/svg+xml",
          "studio.html":"text/html","studio.css":"text/css","studio.js":"text/javascript"}


async def models():
    reg = config()
    info = {"connected":False, "loaded":[], "models":{}, "cline":cline.BIN.is_file()}
    for name in reg.active():
        info["models"][name] = {"name":reg.select(name).model, "valid":False}
    try:
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False) as client:
            tags, loaded = await inventory(client)
        for k, item in info["models"].items():
            item["valid"] = tags.get(item["name"])==reg.select(k).digest
        info.update(connected=True,loaded=loaded)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pass
    info["cloud"]=cloud.catalog()
    return info


async def release(name):
    with exclusive("writer"), exclusive("inference"):
        reg = config()
        async with httpx.AsyncClient(base_url=OLLAMA,trust_env=False,timeout=20) as client:
            tags, loaded = await inventory(client)
            if not loaded:
                return
            if loaded != [name] or not any(reg.select(k).model==name and
                    reg.select(k).digest==tags.get(name) for k in reg.active()):
                raise Blocked("GPU_BUSY")
            res=await client.post("/api/generate",json={"model":name,"keep_alive":0})
            res.raise_for_status()
            for _ in range(20):
                await asyncio.sleep(.25)
                if not (await inventory(client))[1]:
                    return
            raise Blocked("GPU_BUSY")


def messages(data):
    text=data.get("text","")
    if not isinstance(text,str) or not text.strip() or len(text)>6000:
        raise Blocked("TASK_LENGTH")
    result=[{"role":"user","content":text.strip()}]
    prev=data.get("previous",[])
    if not isinstance(prev,list):
        raise Blocked("BAD_INPUT")
    used=len(text)
    for pair in reversed(prev[-6:]):
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(s,str) for s in pair):
            raise Blocked("BAD_INPUT")
        used+=sum(map(len,pair))
        if used>5400:
            break
        result[:0]=[{"role":"user","content":pair[0]},{"role":"assistant","content":pair[1]}]
    return [{"role":"system","content":"Adın Andromeda. Kısa, doğru ve anlaşılır yanıt ver. Kullanıcı başka dil istemedikçe Türkçe yaz."}]+result


async def converse(job, data, result):
    name=data.get("profile","local")
    if name not in ("local","code"):
        raise Blocked("UNKNOWN_PROFILE")
    profile=config().select(name)
    body={"model":name,"messages":messages(data),"stream":True,"temperature":.4,
          "max_tokens":1450,"reasoning_effort":"none","stream_options":{"include_usage":True}}
    tokens=None
    result["usage"]={"limit":body["max_tokens"]}
    job.record("RUNNING")
    async with httpx.AsyncClient(base_url=OLLAMA,trust_env=False,timeout=90) as client, inference(client,profile,body,job.root) as response:
        if response.status_code!=200:
            raise Blocked("UPSTREAM_REJECTED")
        async for line in response.aiter_lines():
            if line=="data: [DONE]":
                break
            if not line.startswith("data: "):
                continue
            part=json.loads(line[6:])
            if part.get("usage"):
                tokens=part["usage"].get("total_tokens")
                result["usage"].update({k:part["usage"][k] for k in
                    ("prompt_tokens","completion_tokens","total_tokens") if type(part["usage"].get(k)) is int})
            for choice in part["choices"]:
                result["text"]+=choice.get("delta",{}).get("content") or ""
                if choice.get("finish_reason")=="length":
                    result["cut"]=True
        else:
            raise Blocked("STREAM_INCOMPLETE")
    if not result["text"].strip():
        raise Blocked("EMPTY_RESPONSE")
    job.record("TESTING")
    return job.record("DONE",tokens=tokens)


def cline_check():
    import app
    key=secrets.token_urlsafe(32)
    port=config().port
    receipts=[]
    with app.server(port,key,receipts):
        usage=cline.smoke(STATE,port,key)
    if receipts != [("code",200)]:
        raise Blocked("LOCAL_ROUTE_UNCONFIRMED")
    return usage


def draft_files(root, ident):
    if not isinstance(ident,str) or not re.fullmatch("[0-9a-f]{32}",ident):
        raise Blocked("NOT_FOUND")
    f=root/"proposals"/ident/"files.json"
    if not f.is_file() or not f.resolve().is_relative_to((root/"proposals").resolve()) or f.stat().st_size>300000:
        raise Blocked("NOT_FOUND")
    value=json.loads(f.read_bytes())
    if set(value) not in ({"src/ozet.py","tests/test_ozet.py"},{"solution.py","test_solution.py"}) or not all(
            isinstance(v,str) for v in value.values()):
        raise Blocked("NOT_FOUND")
    return value


class Panel:
    def __init__(self,root=STATE,port=PORT):
        self.root=root
        self.origin=f"http://127.0.0.1:{port}"
        self.key=secrets.token_urlsafe(32)
        self.last_seen=time.monotonic()
        self.task=None
        self.result={}
        self.started=0

    def busy(self):
        return self.task is not None and not self.task.done()

    async def run(self,kind,data):
        job=None
        try:
            with exclusive("writer",self.root):
                name=data.get("profile")
                remote=name in cloud.CLOUD
                job=Job(kind+"-"+name if remote else kind,self.root)
                if kind=="work":
                    event=await work.run(job,data["plan"],self.result)
                elif kind=="consult":
                    event=await bridge.consult(job,data["text"],self.result)
                elif remote and kind=="code":
                    event=await agent.propose(job,cloud.DraftClient(name,self.result),data["text"],attempts=1)
                elif remote and kind=="ask":
                    job.record("RUNNING")
                    text,tokens,finish=await cloud.complete(name,messages(data),progress=self.result)
                    self.result.update(text=text,cut=finish=="length")
                    job.record("TESTING")
                    event=job.record("DONE",tokens=tokens,http=200)
                elif kind in {"reference","reviewed"}:
                    action=check_reference if kind=="reference" else check_reviewed
                    event=await asyncio.to_thread(action,job)
                elif kind=="ask":
                    async with asyncio.timeout(min(job.remaining,180)):
                        event=await converse(job,data,self.result)
                elif kind=="cline-check":
                    job.record("RUNNING")
                    usage=await asyncio.to_thread(cline_check)
                    job.record("TESTING")
                    event=job.record("DONE",http=200,tokens=sum(usage.get(k,0) for k in ("inputTokens","outputTokens")))
                else:
                    local=agent.Local(job)
                    async with local.client, asyncio.timeout(job.remaining):
                        if kind=="probe":
                            event=await agent.probe(job,local)
                        else:
                            event=await agent.propose(job,local,data["text"] if kind=="code" else None)
                            self.result["usage"]=local.last_usage
                self.result.update(event)
        except (asyncio.CancelledError,Exception) as exc:
            status="CANCELLED" if isinstance(exc,asyncio.CancelledError) else "BLOCKED" if isinstance(exc,Blocked) else "FAILED"
            reason=str(exc) if isinstance(exc,Blocked) else "UPSTREAM_ERROR" if isinstance(exc,httpx.HTTPError) else type(exc).__name__
            self.result.update(status=status,reason=reason)
            if job and job.status in {"NEW","RUNNING","TESTING"}:
                with contextlib.suppress(Exception):
                    self.result.update(job.record(status,reason=reason))
        finally:
            self.last_seen=time.monotonic()
            self.result["done"]=True

    async def api(self,op,data):
        self.last_seen=time.monotonic()
        if op=="studio":
            from .studio import transact
            return await asyncio.to_thread(transact,self.root,data)
        if op=="preview":
            plan=work.route(data)
            return {"plan":plan,"digest":agent.fingerprint(plan)}
        if op=="codex":
            return delegation.dashboard(self.root,data)
        if op=="duo-quota":
            from . import duo
            res=await asyncio.gather(duo.availability(),duo.codex_quota(),return_exceptions=True)
            out={"google":None,"codex":None,"errors":{},"model":duo.MODEL}
            for key,val in zip(("google","codex"),res):
                if isinstance(val,Blocked):
                    out["errors"][key]=str(val)
                elif isinstance(val,Exception):
                    out["errors"][key]="DUO_CHECK"
                else:
                    out[key]=val
            if out["google"] is None and out["codex"] is None:
                raise Blocked(out["errors"].get("google") or out["errors"].get("codex") or "DUO_CHECK")
            return out
        if op=="mcp-check":
            from .codex_link import check
            try:
                return await check()
            except (OSError,TimeoutError,ValueError,KeyError,IndexError):
                raise Blocked("MCP_CHECK_FAILED") from None
        if op=="decisions":
            return {"text":(ROOT/"KARARLAR.txt").read_text(encoding="utf-8-sig")}
        if op=="artifacts":
            return {"list":work.recent(self.root)}
        if op=="artifact":
            return work.read(self.root,data.get("id"))
        if op=="inbox":
            try:
                installed=bridge.binary().is_file()
            except Blocked:
                installed=False
            return {"tasks":bridge.inbox(self.root),"codex":installed}
        if op=="publish":
            if data.get("approved") is not True:
                raise Blocked("CONSENT_REQUIRED")
            bridge.publish(data.get("id"),data.get("reply"),self.root)
            return {"ok":True}
        if op=="info":
            return {**await models(),"busy":self.busy(),"history":history(self.root)}
        if op=="file":
            return {"files":draft_files(self.root,data.get("id"))}
        if op=="release":
            if self.busy():
                raise Blocked("BUSY")
            await release(data.get("model"))
            return {"ok":True}
        if op=="run":
            if self.busy():
                raise Blocked("BUSY")
            kind=data.get("kind")
            if not isinstance(kind,str) or kind not in ACTIONS:
                raise Blocked("BAD_INPUT")
            if kind=="consult" and (data.get("confirm")!="codex" or data.get("profile")!="local"):
                raise Blocked("CONSENT_REQUIRED")
            if kind in ("ask","code","consult"):
                messages(data)
            name=data.get("profile","local")
            if kind=="work":
                plan=work.route(data)
                if plan["owner"]=="codex":
                    raise Blocked("CODEX_REQUIRED")
                if (name!=plan["model"] or data.get("digest")!=agent.fingerprint(plan)
                        or data.get("confirm_critic")!=plan["critic"]):
                    raise Blocked("CONSENT_REQUIRED")
                if plan["critic"] and not cloud.catalog()[plan["critic"]]["configured"]:
                    raise Blocked("NVIDIA_KEY")
                data={"profile":name,"plan":plan,"confirm":data.get("confirm")}
            if name in ("deepfree","agy") and (kind!="work" or data.get("confirm")!=name):
                raise Blocked("CONSENT_REQUIRED")
            if not isinstance(name,str) or name not in ("local","code","deepfree","agy",*cloud.CLOUD):
                raise Blocked("UNKNOWN_PROFILE")
            if name in cloud.CLOUD:
                if kind not in {"ask","code","work"} or data.get("confirm") != name:
                    raise Blocked("CONSENT_REQUIRED")
                if not cloud.catalog()[name]["configured"]:
                    raise Blocked("NVIDIA_KEY")
            self.started=time.monotonic()
            self.result=dict(ticket=secrets.token_hex(16),kind=kind,status="RUNNING",text="",done=False)
            self.task=asyncio.create_task(self.run(kind,data))
            return {"ticket":self.result["ticket"]}
        if op in ("poll","cancel") and self.result and data.get("ticket")==self.result["ticket"]:
            if op=="cancel" and self.busy() and self.result["kind"] in {"ask","draft","code","probe","consult","work"}:
                self.task.cancel()
            return {**self.result,"seconds":round(time.monotonic()-self.started,1)}
        raise Blocked("NOT_FOUND")

    async def handle(self,req):
        if req.headers.get("host")!=self.origin[7:]:
            return Response(status_code=403)
        path=req.path_params["path"] or "index.html"
        if req.method=="GET" and path in STATIC:
            raw=(ASSETS/path).read_bytes()
            if path in ("index.html","studio.html"):
                raw=raw.replace(b"__SESSION__",self.key.encode())
                self.last_seen=time.monotonic()
            return Response(raw,media_type=STATIC[path],headers={
                "Content-Security-Policy":"default-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                "Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})
        if req.method=="GET" and path=="ready":
            return JSONResponse({"app":"andromeda-panel","version":hybrid.VERSION})
        if (req.method!="POST" or not path.startswith("api/") or req.headers.get("origin")!=self.origin
                or not hmac.compare_digest(req.headers.get("x-panel","").encode(),self.key.encode())):
            return Response(status_code=403)
        try:
            buf=bytearray()
            async for part in req.stream():
                buf.extend(part)
                if len(buf)>120000:
                    raise Blocked("TASK_LENGTH")
            data=json.loads(buf)
            if not isinstance(data,dict):
                raise Blocked("BAD_INPUT")
            out=await self.api(path[4:],data)
            return JSONResponse(out,headers={"Cache-Control":"no-store"})
        except Blocked as exc:
            return JSONResponse({"error":str(exc)},status_code=409)
        except (ValueError,TypeError,KeyError,httpx.HTTPError,OSError):
            return JSONResponse({"error":"UNAVAILABLE"},status_code=400)

    def app(self):
        return Starlette(routes=[Route("/{path:path}",self.handle,methods=["GET","POST"])])
