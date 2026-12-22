"""Local project ledger. No model, shell or external calls."""
from contextlib import closing
import json
import sqlite3
import time
from .core import Blocked
from .worktree import branch_name, ensure_safe_path, validate_ownership

STATES={"todo":["doing"],"doing":["review","todo"],"review":["done","doing"],"done":[]}
def ensure(ok,code="BAD_INPUT"):
    if not ok: raise Blocked(code)

def normalize_files(raw):
    if raw is None:
        return []
    ensure(isinstance(raw,list) and len(raw)<=40)
    out,seen=[],set()
    for item in raw:
        norm=ensure_safe_path(item)
        key=norm.casefold()
        if key not in seen:
            seen.add(key)
            out.append(norm)
    return out

def check_ownership(tasks):
    claims={"Codex":[],"Gemini":[]}
    for t in tasks:
        if t["state"]!="done":
            claims[t["owner"]].extend(t.get("files",[]))
    return validate_ownership(claims)

def value(data,key,limit,required=True):
    v=data.get(key,"")
    ensure(isinstance(v,str) and len(v)<=limit and "\0" not in v and (not required or v.strip()))
    return v.strip()

def transact(root,data):
    ensure(isinstance(data,dict))
    root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/"studio.db",timeout=4)) as db,db:
        db.execute("CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, rev INTEGER, body TEXT)")
        db.execute("BEGIN IMMEDIATE")
        op=data.get("op","read")
        pid=data.get("id")
        ensure(pid is None or type(pid) is int)
        if op=="create":
            p=dict(name=value(data,"name",75),goal=value(data,"goal",3500),tasks=[],notes=[],events=[])
            pid=db.execute("INSERT INTO projects(rev,body) VALUES(0,'{}')").lastrowid
            rev=0
            msg="Proje oluşturuldu"
        else:
            if pid is None and op=="read":
                pid=db.execute("SELECT max(id) FROM projects").fetchone()[0]
                if pid is None:return dict(projects=[],project=None)
            row=db.execute("SELECT rev,body FROM projects WHERE id=?",(pid,)).fetchone()
            ensure(row,"NOT_FOUND")
            rev,body=row
            p=json.loads(body)
            if op!="read":ensure(data.get("rev")==rev,"STALE")
        tasks=p["tasks"]
        mailbox=p.setdefault("messages",[])
        sessions=p.setdefault("sessions",[])
        def task(n):
            ensure(type(n) is int and 1<=n<=len(tasks))
            return tasks[n-1]
        def ready(t):
            return all(task(d)["state"]=="done" for d in t["deps"])
        if op=="task":
            owner=data.get("owner")
            deps=data.get("deps",[])
            weight=data.get("weight",1)
            files=normalize_files(data.get("files",[]))
            ensure(owner in ("Codex","Gemini") and type(weight) is int and 1<=weight<=10)
            ensure(isinstance(deps,list) and len(deps)<=30 and len(tasks)<500)
            for d in deps:task(d)
            ensure(len(set(deps))==len(deps))
            tasks.append(dict(id=len(tasks)+1,title=value(data,"title",170),owner=owner,
                criteria=value(data,"criteria",800),weight=weight,deps=deps,files=files,state="todo",proof=""))
            check_ownership(tasks)
            msg=f"T{len(tasks)} · {owner} görevi eklendi"
        elif op=="move":
            t=task(data.get("task"))
            state=data.get("state")
            ensure(state in STATES[t["state"]])
            ensure(ready(t),"DEPENDENCY")
            if state=="doing":
                ensure(not any(x["owner"]==t["owner"] and x["state"]=="doing" for x in tasks),"BUSY")
            if state=="done":t["proof"]=value(data,"proof",500)
            prev_state=t["state"]
            t["state"]=state
            if prev_state=="doing" and state in ("review","todo"):
                for s in sessions:
                    if s["task"]==t["id"] and s["state"]=="active":
                        s["state"]="review" if state=="review" else "paused"
                        s["ended_at"]=int(time.time())
            msg=f"T{t['id']} · {t['owner']} · "+dict(todo="Sıraya alındı",doing="Üzerinde çalışılıyor",
                review="İncelemeye alındı",done="Doğrulama kaydedildi")[state]
        elif op=="note":
            kind=data.get("kind")
            ensure(kind in ("Karar","Not","Sözleşme"))
            ident="M"+str(len(p["notes"])+1)
            p["notes"].append(dict(ref=ident,kind=kind,text=value(data,"text",1800),at=int(time.time())))
            msg=f"{ident} · {kind} eklendi"
        elif op=="message":
            from .wire import encode,decode
            sender=data.get("sender")
            ensure(sender in ("Codex","Gemini"))
            try:
                line=data.get("line")
                if line is None:
                    line=encode(data.get("task"),data.get("code"),data.get("refs",[]),data.get("body",""))
                packet=decode(line)
            except ValueError:
                raise Blocked("WIRE_INVALID") from None
            t=task(packet["task"])
            ensure(set(packet["refs"])<={n["ref"] for n in p["notes"]},"WIRE_REF")
            ensure(not any(m["sender"]==sender and m["line"]==line and not m["read"] for m in mailbox),"WIRE_DUP")
            recipient="Codex" if sender=="Gemini" else "Gemini"
            mailbox.append(dict(id=len(mailbox)+1,at=int(time.time()),sender=sender,recipient=recipient,
                                line=line,read=False,**packet))
            msg=f"{sender} → {recipient} · T{t['id']} · {packet['op']}"
        elif op=="ack":
            mid=data.get("message")
            ensure(type(mid) is int and 1<=mid<=len(mailbox))
            m=mailbox[mid-1]
            ensure(not m["read"])
            m["read"]=True
            msg=f"T{m['task']} · Mesaj okundu olarak işaretlendi"
        elif op=="assign":
            t=task(data.get("task"))
            ensure(t["state"]=="todo")
            t["owner"]="Gemini" if t["owner"]=="Codex" else "Codex"
            check_ownership(tasks)
            msg=f"T{t['id']} · {t['owner']} sorumluluğuna geçti"
        elif op=="files":
            t=task(data.get("task"))
            ensure(t["state"]!="done")
            t["files"]=normalize_files(data.get("files",[]))
            check_ownership(tasks)
            for s in sessions:
                if s["task"]==t["id"] and s["state"]=="active":
                    s["files"]=list(t["files"])
            msg=f"T{t['id']} · Dosya sahipliği güncellendi ({len(t['files'])})"
        elif op=="session_start":
            t=task(data.get("task"))
            ensure(t["state"] in ("todo","doing"))
            ensure(ready(t),"DEPENDENCY")
            ensure(not any(s["owner"]==t["owner"] and s["state"]=="active" for s in sessions),"BUSY")
            if t["state"]=="todo":
                ensure(not any(x["owner"]==t["owner"] and x["state"]=="doing" for x in tasks),"BUSY")
                t["state"]="doing"
            check_ownership(tasks)
            sid=len(sessions)+1
            ref=f"S{sid}"
            sessions.append(dict(
                id=sid,ref=ref,task=t["id"],owner=t["owner"],
                branch=branch_name(f"p{pid}",t["owner"].lower()),
                files=list(t.get("files",[])),state="active",
                started_at=int(time.time()),ended_at=None,note=""
            ))
            msg=f"{ref} · {t['owner']} paralel oturumu başladı · T{t['id']}"
        elif op=="session_end":
            sid=data.get("session")
            ensure(type(sid) is int and 1<=sid<=len(sessions))
            s=sessions[sid-1]
            ensure(s["state"]=="active","SESSION_CLOSED")
            outcome=data.get("outcome")
            ensure(outcome in ("review","paused","failed"))
            note=value(data,"note",240,required=False)
            s["state"]=outcome
            s["ended_at"]=int(time.time())
            s["note"]=note
            t=task(s["task"])
            if t["state"]=="doing":
                t["state"]="review" if outcome=="review" else "todo"
            label=dict(review="incelemeye alındı",paused="duraklatıldı",failed="hata ile kapandı")[outcome]
            msg=f"{s['ref']} · {s['owner']} oturumu {label} · T{t['id']}"
        else:ensure(op in ("create","read"))
        if op!="read":
            rev+=1
            p["events"].insert(0,dict(at=int(time.time()),text=msg))
            db.execute("UPDATE projects SET body=?,rev=? WHERE id=?",(json.dumps(p,ensure_ascii=False),rev,pid))
        projects=[dict(id=k,name=n) for k,n in db.execute("SELECT id,json_extract(body,'$.name') FROM projects ORDER BY id DESC")]
        for t in tasks:
            t.setdefault("files",[])
            t["blocked"]=not ready(t)
        claims=check_ownership(tasks)
        run_id=f"p{pid}"
        total=sum(t["weight"] for t in tasks)
        done=sum(t["weight"] for t in tasks if t["state"]=="done")
        p.update(
            id=pid,rev=rev,total=total,done=done,progress=100*done//total if total else 0,
            worktree=dict(
                run_id=run_id,
                branches=dict(
                    codex=branch_name(run_id,"codex"),
                    gemini=branch_name(run_id,"gemini"),
                    integration=branch_name(run_id,"integration"),
                ),
                claims=claims,
            ),
        )
        return dict(projects=projects,project=p)

