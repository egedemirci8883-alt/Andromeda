"""Bounded, one-shot cloud delegation for Codex. Does not need the GUI."""
import asyncio
from contextlib import nullcontext
import hashlib
import json
import sqlite3
import secrets
import time
from . import bridge, work, hybrid, quality
from .core import Blocked, Job, STATE, exclusive, history

_active={}


def cache(db):
    db.execute("CREATE TABLE IF NOT EXISTS auto_tasks(digest TEXT PRIMARY KEY, ticket TEXT UNIQUE, id TEXT, created INTEGER)")
    db.execute("DELETE FROM auto_tasks WHERE created<?",(int(time.time())-86400,))


def enabled(db):
    db.execute("CREATE TABLE IF NOT EXISTS codex_control(id INTEGER PRIMARY KEY,accept INTEGER NOT NULL)")
    row=db.execute("SELECT accept FROM codex_control WHERE id=1").fetchone()
    return row is None or bool(row[0])


def status(root=STATE):
    with bridge.store(root) as db:
        return dict(version=hybrid.VERSION,accepting=enabled(db),tools=[*work.TOOLS,"cases","plan","component","check","batch","deepseek_free","antigravity"],
                    complexity=hybrid.LEVELS,max_output=1850,cache_hours=24)


def metrics(db):
    db.execute("CREATE TABLE IF NOT EXISTS hybrid_log(at INTEGER,model TEXT,outcome TEXT,ms INTEGER,tokens INTEGER)")
    db.execute("DELETE FROM hybrid_log WHERE at<?",(int(time.time())-86400,))


def record(root,model,outcome,started,tokens=None):
    try:
        with bridge.store(root) as db:
            metrics(db)
            db.execute("INSERT INTO hybrid_log VALUES (?,?,?,?,?)",
                       (int(time.time()),model,outcome,round((time.monotonic()-started)*1000),tokens))
    except (sqlite3.Error,OSError):
        pass  # A missing measurement must not trigger a second paid request.


def dashboard(root,changes):
    with bridge.store(root) as db:
        accepting=enabled(db)
        if changes:
            if set(changes)!={"accepting"} or type(changes["accepting"]) is not bool:
                raise Blocked("BAD_INPUT")
            accepting=changes["accepting"]
            db.execute("INSERT OR REPLACE INTO codex_control VALUES(1,?)",(accepting,))
        cache(db)
        metrics(db)
        totals=[dict(model=m,outcome=o,count=n,ms=round(ms),tokens=t) for m,o,n,ms,t in db.execute(
            "SELECT model,outcome,count(*),avg(ms),sum(tokens) FROM hybrid_log GROUP BY model,outcome")]
        ids=[r[0] for r in db.execute("SELECT id FROM auto_tasks ORDER BY created DESC LIMIT 20")]
    events=[e for e in history(root) if e["kind"].startswith("codex-") and e["at"]>=time.time()-86400]
    items=[]
    for ident in list(dict.fromkeys([e["id"] for e in events]+ids)):
        try:
            data=work.read(root,ident)
        except (Blocked,OSError,ValueError,KeyError):
            continue
        items.append({k:data[k] for k in ("id","title","model","at","tokens","issue")})
    current=next((e["status"] for e in events if e["id"] not in ids),None)
    if events and (events[0]["id"] in ids or time.time()-events[0]["at"]>60):
        current=None
    return dict(accepting=accepting,latest=current,metrics=totals,quality=quality.summary(root),
                items=sorted(items,key=lambda i:i["at"],reverse=True)[:20])


def brief(data,ticket,hit):
    files=data["files"]
    main=next(iter(files))
    answer=files[main]
    if "validation" in data:
        check=data["validation"]
        return dict(state="partial" if data["issue"] else "done",ticket=ticket,artifact=data["id"],
                    model=data["model"],cached=hit,tokens=0 if hit else data["tokens"],
                    passed=check["passed"],failed=check["failed"],fixed=check["fixed"],
                    requests=0 if hit else check["requests"],next="codex" if data["issue"] else "review")
    return {"state":"partial" if data["issue"] else "done","model":data["model"],
            "cached":hit,"ticket":ticket,"files":list(files),"artifact":data["id"],
            "preview":answer[:800],"more":len(answer)>800 or len(files)>1,"issue":data["issue"],
            "next":"codex" if data["issue"] else "review","tokens":0 if hit else data.get("tokens")}


def reply(ticket,root=STATE,filename="",offset=0,limit=4000):
    with bridge.store(root) as db:
        cache(db)
        row=db.execute("SELECT id FROM auto_tasks WHERE ticket=?",(ticket,)).fetchone()
    if not row:
        return bridge.collect(ticket,root)
    data=work.read(root,row[0])
    if filename:
        if filename not in data["files"] or offset<0 or not 1<=limit<=12000:
            raise Blocked("BAD_INPUT")
        value=data["files"][filename]
        end=offset+limit
        return {"file":filename,"text":value[offset:end],"next":end if end<len(value) else None}
    return {"state":"partial" if data["issue"] else "done","files":data["files"],"issue":data["issue"]}


def prepare(text,tool="auto",source="",complexity="auto"):
    if not all(isinstance(s,str) for s in (text,tool,source)) or len(text)>2800 or len(source)>40000:
        raise Blocked("BAD_INPUT")
    plan=work.route(dict(text=text,tool=tool,source=source,complexity=complexity),strict=True)
    if plan["owner"]=="andromeda":
        plan["limit"]=min(1850 if plan["complexity"]=="routine" else 900,plan["limit"])
    return plan


async def delegate(text,tool="auto",source="",root=STATE,indicator=nullcontext,complexity="auto"):
    plan=prepare(text,tool,source,complexity)
    return await submit(plan,root,indicator)


async def submit(plan,root=STATE,indicator=nullcontext):
    started=time.monotonic()
    if plan["owner"]=="codex":
        record(root,"codex","kept",started)
        return {"state":"handoff","next":"codex","reason":plan["reason"]}
    try:
        result=await dispatch(plan,root,indicator)
    except Blocked as exc:
        if str(exc)=="CODEX_PAUSED":
            raise
        record(root,plan["model"],"failed",started)
        return {"state":"handoff","next":"codex","reason":str(exc),"model":plan["model"]}
    outcome=("shared" if result.get("shared") else "cache" if result["cached"]
             else "failed" if result.get("issue") or result["state"]=="partial" else "done")
    record(root,plan["model"],outcome,started,0 if result.get("shared") else result["tokens"])
    return result


async def dispatch(plan,root,indicator):
    digest=hashlib.sha256(json.dumps([hybrid.VERSION,plan],sort_keys=True).encode()).hexdigest()
    key=(asyncio.get_running_loop(),root,digest)
    if key in _active:
        return dict(await asyncio.shield(_active[key]),shared=True,tokens=0)
    task=asyncio.create_task(_process(plan,digest,root,indicator))
    _active[key]=task
    try:
        return await task
    finally:
        _active.pop(key,None)


def lookup(root,digest):
    with bridge.store(root) as db:
        if not enabled(db):
            raise Blocked("CODEX_PAUSED")
        cache(db)
        row=db.execute("SELECT ticket,id FROM auto_tasks WHERE digest=?",(digest,)).fetchone()
        if row:
            try:
                return brief(work.read(root,row[1]),row[0],True)
            except (Blocked,ValueError,KeyError,OSError):
                db.execute("DELETE FROM auto_tasks WHERE digest=?",(digest,))


async def _process(plan,digest,root,indicator):
    hit=lookup(root,digest)
    if hit:
        with indicator():
            return hit
    with exclusive("writer",root),indicator():
        hit=lookup(root,digest)
        if hit:
            return hit
        job=Job("codex-"+plan["model"],root,limit=48)
        result={}
        try:
            async with asyncio.timeout(job.remaining):
                await work.run(job,plan,result)
        except (Exception,asyncio.CancelledError) as exc:
            reason=str(exc) if isinstance(exc,Blocked) else "TIMEOUT" if isinstance(exc,TimeoutError) else type(exc).__name__
            if job.status in {"NEW","RUNNING","TESTING"}:
                job.record("CANCELLED" if isinstance(exc,asyncio.CancelledError) else "BLOCKED",reason=reason)
            if isinstance(exc,asyncio.CancelledError):
                raise
            raise Blocked(reason) from None
        ticket=secrets.token_urlsafe(24)
        with bridge.store(root) as db:
            cache(db)
            db.execute("INSERT INTO auto_tasks VALUES(?,?,?,?)",(digest,ticket,job.id,int(time.time())))
        return brief(result["artifact"],ticket,False)
