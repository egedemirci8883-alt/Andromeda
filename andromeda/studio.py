"""Local project ledger for Andromeda 1.0. No model, shell, or external calls."""
from contextlib import closing
import json
import sqlite3
import time

from .core import Blocked
from .leadership import (
    DOMAIN_LABELS,
    domain_board,
    select_leader,
    select_model_profile,
    validate_benchmark,
    validate_difficulty,
    validate_domain,
    validate_model_override,
    validate_outcome,
)
from .worktree import branch_name, ensure_safe_path, validate_ownership

STATES = {"todo": ["doing"], "doing": ["review", "todo"], "review": ["done", "doing"], "done": [], "cancelled": []}
TEST_PRESETS = ("unittest", "pytest", "py_compile", "node_test", "verilog", "none")
REVIEW_MODES = ("fast", "deep")


def ensure(ok, code="BAD_INPUT"):
    if not ok:
        raise Blocked(code)


def value(data, key, limit, required=True):
    v = data.get(key, "")
    ensure(isinstance(v, str) and len(v) <= limit and "\0" not in v and (not required or v.strip()))
    return v.strip()


def normalize_files(raw):
    if raw is None:
        return []
    ensure(isinstance(raw, list) and len(raw) <= 40)
    out, seen = [], set()
    for item in raw:
        norm = ensure_safe_path(item)
        key = norm.casefold()
        if key not in seen:
            seen.add(key)
            out.append(norm)
    return out


def check_ownership(tasks):
    claims = {"Codex": [], "Gemini": []}
    for t in tasks:
        if t["state"] not in ("done", "cancelled"):
            claims[t["owner"]].extend(t.get("files", []))
    return validate_ownership(claims)


def _check_task_acyclic(tasks):
    n = len(tasks)
    vis = [0] * n

    def dfs(i):
        vis[i] = 1
        for d in tasks[i].get("deps", []):
            j = d - 1
            if vis[j] == 1:
                raise Blocked("BAD_INPUT")
            if vis[j] == 0:
                dfs(j)
        vis[i] = 2

    for i in range(n):
        if vis[i] == 0:
            dfs(i)


def _clean_quotas(raw):
    if not isinstance(raw, dict):
        return None
    out = {}
    for agent in ("Codex", "Gemini", "Antigravity3P"):
        q = raw.get(agent)
        if isinstance(q, dict):
            item = {}
            for k in ("window", "weekly"):
                v = q.get(k)
                if type(v) in (int, float) and not isinstance(v, bool) and 0 <= v <= 100:
                    item[k] = v
            if item:
                out[agent] = item
    return out or None


def transact(root, data):
    ensure(isinstance(data, dict))
    root.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / "studio.db", timeout=4)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, rev INTEGER, body TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS global_notes("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, text TEXT NOT NULL, at INTEGER NOT NULL)"
        )
        db.execute("BEGIN IMMEDIATE")
        op = data.get("op", "read")
        pid = data.get("id")
        ensure(pid is None or type(pid) is int)
        quotas = _clean_quotas(data.get("quotas"))

        if op == "global_note":
            kind = data.get("kind")
            ensure(kind in ("Karar", "Kural", "Sözleşme"))
            txt = value(data, "text", 1800)
            cnt = db.execute("SELECT count(*) FROM global_notes").fetchone()[0]
            ensure(cnt < 100)
            db.execute("INSERT INTO global_notes(kind,text,at) VALUES(?,?,?)", (kind, txt, int(time.time())))
            op = "read"
        elif op == "global_note_delete":
            gid = data.get("note_id")
            ensure(type(gid) is int and gid >= 1)
            cur = db.execute("DELETE FROM global_notes WHERE id=?", (gid,))
            ensure(cur.rowcount == 1, "NOT_FOUND")
            op = "read"

        def load_global_notes():
            return [
                dict(id=gid, ref=f"G{gid}", kind=k, text=t, at=at)
                for gid, k, t, at in db.execute("SELECT id,kind,text,at FROM global_notes ORDER BY id ASC")
            ]

        if op == "create":
            p = dict(
                name=value(data, "name", 75),
                goal=value(data, "goal", 3500),
                archived=False,
                runner=dict(repo_path="", test_preset="unittest"),
                tasks=[],
                notes=[],
                runs=[],
                events=[],
            )
            pid = db.execute("INSERT INTO projects(rev,body) VALUES(0,'{}')").lastrowid
            rev = 0
            msg = "Proje oluşturuldu"
        else:
            if pid is None and op == "read":
                row_id = db.execute(
                    "SELECT id FROM projects WHERE coalesce(json_extract(body,'$.archived'),0)=0 ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if row_id is None:
                    row_id = db.execute("SELECT max(id) FROM projects").fetchone()
                pid = row_id[0] if row_id else None
                if pid is None:
                    return dict(projects=[], project=None, global_notes=load_global_notes())
            row = db.execute("SELECT rev,body FROM projects WHERE id=?", (pid,)).fetchone()
            ensure(row, "NOT_FOUND")
            rev, body = row
            p = json.loads(body)
            if op != "read":
                ensure(data.get("rev") == rev, "STALE")

        p.setdefault("archived", False)
        p.setdefault("runner", dict(repo_path="", test_preset="unittest"))
        tasks = p["tasks"]
        mailbox = p.setdefault("messages", [])
        sessions = p.setdefault("sessions", [])
        benchmarks = p.setdefault("benchmarks", [])
        outcomes = p.setdefault("outcomes", [])
        reviews = p.setdefault("reviews", [])
        runs = p.setdefault("runs", [])

        def task(n):
            ensure(type(n) is int and 1 <= n <= len(tasks))
            return tasks[n - 1]

        def ready(t):
            return all(task(d)["state"] == "done" for d in t["deps"])

        if op == "task":
            domain = validate_domain(data.get("domain", "general"))
            difficulty = validate_difficulty(data.get("difficulty", "standard"))
            owner = data.get("owner")
            if owner in (None, "auto"):
                pick = select_leader(
                    domain,
                    outcomes=outcomes,
                    benchmarks=benchmarks,
                    quotas=quotas,
                    recent_leaders=[t["owner"] for t in tasks[-6:]],
                    busy_agents={s["owner"] for s in sessions if s["state"] == "active"},
                )
                owner = pick["leader"] or "Codex"
            model_override = validate_model_override(owner, data.get("model_override"))
            deps = data.get("deps", [])
            weight = data.get("weight", 1)
            files = normalize_files(data.get("files", []))
            ensure(owner in ("Codex", "Gemini") and type(weight) is int and 1 <= weight <= 10)
            ensure(isinstance(deps, list) and len(deps) <= 30 and len(tasks) < 500)
            for d in deps:
                task(d)
            ensure(len(set(deps)) == len(deps))
            tasks.append(
                dict(
                    id=len(tasks) + 1,
                    title=value(data, "title", 170),
                    owner=owner,
                    domain=domain,
                    difficulty=difficulty,
                    model_override=model_override,
                    criteria=value(data, "criteria", 800),
                    weight=weight,
                    deps=deps,
                    files=files,
                    state="todo",
                    proof="",
                    rework=0,
                    approved_by="",
                )
            )
            check_ownership(tasks)
            msg = f"T{len(tasks)} · {owner} ({DOMAIN_LABELS[domain]}) görevi eklendi"

        elif op == "edit_task":
            t = task(data.get("task"))
            ensure(t["state"] == "todo")
            if "title" in data:
                t["title"] = value(data, "title", 170)
            if "criteria" in data:
                t["criteria"] = value(data, "criteria", 800)
            if "domain" in data:
                t["domain"] = validate_domain(data.get("domain"))
            if "difficulty" in data:
                t["difficulty"] = validate_difficulty(data.get("difficulty"))
            if "model_override" in data:
                t["model_override"] = validate_model_override(t["owner"], data.get("model_override"))
            if "weight" in data:
                w = data.get("weight")
                ensure(type(w) is int and 1 <= w <= 10)
                t["weight"] = w
            if "deps" in data:
                deps = data.get("deps")
                ensure(isinstance(deps, list) and len(deps) <= 30)
                for d in deps:
                    ensure(d != t["id"])
                    dt = task(d)
                    ensure(dt["state"] != "cancelled")
                ensure(len(set(deps)) == len(deps))
                t["deps"] = list(deps)
                _check_task_acyclic(tasks)
            msg = f"T{t['id']} · Görev güncellendi"

        elif op == "cancel_task":
            t = task(data.get("task"))
            ensure(t["state"] == "todo")
            ensure(
                not any(t["id"] in x.get("deps", []) and x["state"] != "cancelled" for x in tasks),
                "DEPENDENCY",
            )
            t["state"] = "cancelled"
            msg = f"T{t['id']} · Görev iptal edildi"

        elif op == "archive":
            flag = data.get("archived")
            ensure(type(flag) is bool)
            p["archived"] = flag
            msg = "Proje arşivlendi" if flag else "Proje arşivden çıkarıldı"

        elif op == "move":
            t = task(data.get("task"))
            state = data.get("state")
            ensure(state in STATES[t["state"]])
            ensure(ready(t), "DEPENDENCY")
            if state == "doing":
                ensure(not any(x["owner"] == t["owner"] and x["state"] == "doing" for x in tasks), "BUSY")
            if state == "done":
                if data.get("require_review") is True:
                    ensure(bool(t.get("approved_by")), "REVIEW_REQUIRED")
                t["proof"] = value(data, "proof", 500)
            prev_state = t["state"]
            if prev_state == "review" and state == "doing":
                t["rework"] = t.get("rework", 0) + 1
                t["approved_by"] = ""
            t["state"] = state
            if prev_state == "doing" and state in ("review", "todo"):
                for s in sessions:
                    if s["task"] == t["id"] and s["state"] == "active":
                        s["state"] = "review" if state == "review" else "paused"
                        s["ended_at"] = int(time.time())
            if state == "done" and len(outcomes) < 1000 and not t.pop("measured_run", None):
                entry = validate_outcome(
                    dict(
                        domain=t.get("domain", "general"),
                        agent=t["owner"],
                        passed=True,
                        first_try_ok=(t.get("rework", 0) == 0),
                        duration_s=data.get("duration_s"),
                        task=t["id"],
                    )
                )
                outcomes.append({**entry, "id": len(outcomes) + 1, "at": int(time.time())})
            msg = f"T{t['id']} · {t['owner']} · " + dict(
                todo="Sıraya alındı",
                doing="Üzerinde çalışılıyor",
                review="İncelemeye alındı",
                done="Doğrulama kaydedildi",
            )[state]

        elif op == "note":
            kind = data.get("kind")
            ensure(kind in ("Karar", "Not", "Sözleşme"))
            max_id = max((int(n["ref"][1:]) for n in p["notes"] if n.get("ref", "").startswith("M") and n["ref"][1:].isdigit()), default=0)
            ident = "M" + str(max_id + 1)
            p["notes"].append(dict(ref=ident, kind=kind, text=value(data, "text", 1800), at=int(time.time())))
            msg = f"{ident} · {kind} eklendi"

        elif op == "edit_note":
            ref = value(data, "ref", 12)
            target = next((n for n in p["notes"] if n["ref"] == ref), None)
            ensure(target is not None, "NOT_FOUND")
            if "kind" in data:
                kind = data.get("kind")
                ensure(kind in ("Karar", "Not", "Sözleşme"))
                target["kind"] = kind
            target["text"] = value(data, "text", 1800)
            target["at"] = int(time.time())
            msg = f"{ref} · Ortak hafıza kaydı güncellendi"

        elif op == "delete_note":
            ref = value(data, "ref", 12)
            before = len(p["notes"])
            p["notes"] = [n for n in p["notes"] if n["ref"] != ref]
            ensure(len(p["notes"]) < before, "NOT_FOUND")
            msg = f"{ref} · Ortak hafıza kaydı silindi"

        elif op == "message":
            from .wire import decode, encode

            sender = data.get("sender")
            ensure(sender in ("Codex", "Gemini"))
            try:
                line = data.get("line")
                if line is None:
                    line = encode(data.get("task"), data.get("code"), data.get("refs", []), data.get("body", ""))
                packet = decode(line)
            except ValueError:
                raise Blocked("WIRE_INVALID") from None
            t = task(packet["task"])
            ensure(set(packet["refs"]) <= {n["ref"] for n in p["notes"]}, "WIRE_REF")
            ensure(not any(m["sender"] == sender and m["line"] == line and not m["read"] for m in mailbox), "WIRE_DUP")
            recipient = "Codex" if sender == "Gemini" else "Gemini"
            mailbox.append(
                dict(
                    id=len(mailbox) + 1,
                    at=int(time.time()),
                    sender=sender,
                    recipient=recipient,
                    line=line,
                    read=False,
                    **packet,
                )
            )
            msg = f"{sender} → {recipient} · T{t['id']} · {packet['op']}"

        elif op == "ack":
            mid = data.get("message")
            ensure(type(mid) is int and 1 <= mid <= len(mailbox))
            m = mailbox[mid - 1]
            ensure(not m["read"])
            m["read"] = True
            msg = f"T{m['task']} · Mesaj okundu olarak işaretlendi"

        elif op == "assign":
            t = task(data.get("task"))
            ensure(t["state"] == "todo")
            t["owner"] = "Gemini" if t["owner"] == "Codex" else "Codex"
            t["model_override"] = ""
            check_ownership(tasks)
            msg = f"T{t['id']} · {t['owner']} sorumluluğuna geçti"

        elif op == "files":
            t = task(data.get("task"))
            ensure(t["state"] != "done")
            t["files"] = normalize_files(data.get("files", []))
            check_ownership(tasks)
            for s in sessions:
                if s["task"] == t["id"] and s["state"] == "active":
                    s["files"] = list(t["files"])
            msg = f"T{t['id']} · Dosya sahipliği güncellendi ({len(t['files'])})"

        elif op == "session_start":
            t = task(data.get("task"))
            ensure(t["state"] in ("todo", "doing"))
            ensure(ready(t), "DEPENDENCY")
            ensure(not any(s["owner"] == t["owner"] and s["state"] == "active" for s in sessions), "BUSY")
            if t["state"] == "todo":
                ensure(not any(x["owner"] == t["owner"] and x["state"] == "doing" for x in tasks), "BUSY")
                t["state"] = "doing"
            check_ownership(tasks)
            sid = len(sessions) + 1
            ref = f"S{sid}"
            sessions.append(
                dict(
                    id=sid,
                    ref=ref,
                    task=t["id"],
                    owner=t["owner"],
                    branch=branch_name(f"p{pid}", t["owner"].lower()),
                    files=list(t.get("files", [])),
                    state="active",
                    started_at=int(time.time()),
                    ended_at=None,
                    note="",
                )
            )
            msg = f"{ref} · {t['owner']} paralel oturumu başladı · T{t['id']}"

        elif op == "session_end":
            sid = data.get("session")
            ensure(type(sid) is int and 1 <= sid <= len(sessions))
            s = sessions[sid - 1]
            ensure(s["state"] == "active", "SESSION_CLOSED")
            outcome = data.get("outcome")
            ensure(outcome in ("review", "paused", "failed"))
            note = value(data, "note", 240, required=False)
            s["state"] = outcome
            s["ended_at"] = int(time.time())
            s["note"] = note
            t = task(s["task"])
            if t["state"] == "doing":
                t["state"] = "review" if outcome == "review" else "todo"
            label = dict(review="incelemeye alındı", paused="duraklatıldı", failed="hata ile kapandı")[outcome]
            msg = f"{s['ref']} · {s['owner']} oturumu {label} · T{t['id']}"

        elif op == "benchmark":
            entry = validate_benchmark(data)
            ensure(len(benchmarks) < 100)
            benchmarks.append({**entry, "id": len(benchmarks) + 1, "at": int(time.time())})
            msg = f"{DOMAIN_LABELS[entry['domain']]} · Yayımlanan ölçüt eklendi ({entry['source']})"

        elif op == "outcome":
            entry = validate_outcome(
                dict(
                    domain=data.get("domain", "general"),
                    agent=data.get("agent"),
                    passed=data.get("passed"),
                    first_try_ok=data.get("first_try_ok"),
                    duration_s=data.get("duration_s"),
                    task=data.get("task"),
                )
            )
            if entry["task"] is not None:
                task(entry["task"])
            ensure(len(outcomes) < 1000)
            outcomes.append({**entry, "id": len(outcomes) + 1, "at": int(time.time())})
            msg = f"{DOMAIN_LABELS[entry['domain']]} · {entry['agent']} yerel sonuç kaydedildi"

        elif op == "review":
            t = task(data.get("task"))
            ensure(t["state"] == "review")
            reviewer = data.get("reviewer")
            ensure(reviewer in ("Codex", "Gemini"))
            ensure(reviewer != t["owner"], "SELF_REVIEW_FORBIDDEN")
            verdict = data.get("verdict")
            ensure(verdict in ("APPROVE", "CHANGES_REQUESTED"))
            criteria_checked = data.get("criteria_checked", False)
            ensure(type(criteria_checked) is bool)
            if verdict == "APPROVE":
                ensure(criteria_checked, "CRITERIA_UNCHECKED")
            summary = value(data, "summary", 400)
            commit = value(data, "commit", 40, required=False)
            rid = len(reviews) + 1
            ref = f"R{rid}"
            reviews.append(
                dict(
                    id=rid,
                    ref=ref,
                    task=t["id"],
                    author=t["owner"],
                    reviewer=reviewer,
                    verdict=verdict,
                    criteria_checked=criteria_checked,
                    summary=summary,
                    commit=commit,
                    at=int(time.time()),
                )
            )
            if verdict == "APPROVE":
                t["approved_by"] = reviewer
                msg = f"{ref} · {reviewer} çapraz onayı · T{t['id']}"
            else:
                t["approved_by"] = ""
                t["rework"] = t.get("rework", 0) + 1
                t["state"] = "doing"
                msg = f"{ref} · {reviewer} düzeltme istedi · T{t['id']}"

        elif op == "configure_run":
            repo_path = value(data, "repo_path", 400, required=False)
            preset = data.get("test_preset", "unittest")
            mode = data.get("review_mode", p.get("runner", {}).get("review_mode", "fast"))
            ensure(preset in TEST_PRESETS and mode in REVIEW_MODES)
            p["runner"] = dict(repo_path=repo_path, test_preset=preset, review_mode=mode)
            msg = f"Çalıştırma alanı güncellendi ({preset} · {mode})"

        elif op == "record_promote":
            branch = value(data, "branch", 120)
            commit = value(data, "commit", 40, required=False)
            target_br = value(data, "target_branch", 60, required=False) or "main"
            for r in runs:
                if r.get("integration_branch") == branch:
                    r["promoted"] = True
                    r["promoted_commit"] = commit
            msg = f"{branch} → {target_br} aktarıldı" + (f" ({commit})" if commit else "")

        elif op == "record_run":
            rec = data.get("run")
            ensure(isinstance(rec, dict))
            run_id = value(rec, "run_id", 40)
            status = rec.get("status", "")
            ensure(status in ("MERGED", "PARTIAL", "TEST_FAILED", "FAILED"))
            tel = rec.get("telemetry") if isinstance(rec.get("telemetry"), dict) else {}
            clean_tel = {}
            for ag in ("Codex", "Gemini"):
                t_ag = tel.get(ag)
                if isinstance(t_ag, dict):
                    clean_tel[ag] = {
                        "task_id": t_ag.get("task_id"),
                        "review_tokens": int(t_ag.get("review_tokens") or 0),
                        "input_tokens": int(t_ag.get("input_tokens") or 0),
                        "cached_input_tokens": int(t_ag.get("cached_input_tokens") or 0),
                        "thinking_tokens": int(t_ag.get("thinking_tokens") or 0),
                        "output_tokens": int(t_ag.get("output_tokens") or 0),
                        "total_tokens": int(t_ag.get("total_tokens") or 0),
                        "seconds": float(t_ag.get("seconds") or 0.0),
                        "model_label": str(t_ag.get("model_label") or ""),
                        "files": list(t_ag.get("files_written") or []),
                    }
            runs.append(
                dict(
                    id=len(runs) + 1,
                    run_id=run_id,
                    at=int(time.time()),
                    status=status,
                    total_seconds=float(rec.get("total_seconds") or 0.0),
                    parallel_seconds=float(rec.get("parallel_seconds") or 0.0),
                    telemetry=clean_tel,
                    token_autopsy=rec.get("token_autopsy") if isinstance(rec.get("token_autopsy"), dict) else None,
                    integrations=rec.get("integrations", []),
                    quota_before=rec.get("quota_before"),
                    quota_after=rec.get("quota_after"),
                    repaired=bool(rec.get("repaired", False)),
                    review_mode=rec.get("review_mode") if rec.get("review_mode") in REVIEW_MODES else "fast",
                    integration_branch=str(rec.get("integration_branch") or ""),
                    promoted=False,
                )
            )
            # Move executed tasks that are still todo/doing into review (never auto-done!)
            for ag,ag_info in clean_tel.items():
                tid = ag_info.get("task_id")
                if type(tid) is int and 1 <= tid <= len(tasks):
                    tk = tasks[tid - 1]
                    if ag != tk["owner"]:
                        tk.update(owner=ag,model_override="",approved_by="")
                    result=next((i for i in rec.get("integrations",[]) if i.get("agent")==ag),{})
                    # Only completed test gates count. A provider outage is not a quality failure.
                    if result.get("status") in ("MERGED","TEST_FAILED") and len(outcomes)<1000:
                        passed=result.get("status")=="MERGED" and result.get("ok") is True
                        entry=validate_outcome(dict(domain=tk.get("domain","general"),agent=ag,
                            task=tid,passed=passed,first_try_ok=passed and not rec.get("repaired")
                            and not tk.get("rework"),duration_s=ag_info["seconds"]))
                        outcomes.append(dict(entry,id=len(outcomes)+1,at=int(time.time()),run=run_id))
                        tk["measured_run"]=run_id
                        if not passed:
                            tk["rework"]=tk.get("rework",0)+1
                    if tk["state"] in ("todo", "doing"):
                        tk["state"] = "review"
            msg = f"Canlı koşu kaydedildi · {run_id} ({status})"
        else:
            ensure(op in ("create", "read"))

        if op != "read":
            rev += 1
            p["events"].insert(0, dict(at=int(time.time()), text=msg))
            db.execute("UPDATE projects SET body=?,rev=? WHERE id=?", (json.dumps(p, ensure_ascii=False), rev, pid))

        projects = [
            dict(id=k, name=n, archived=bool(arch))
            for k, n, arch in db.execute(
                "SELECT id, json_extract(body,'$.name'), coalesce(json_extract(body,'$.archived'),0) "
                "FROM projects ORDER BY id DESC"
            )
        ]
        has_contract = any(n.get("kind") == "Sözleşme" for n in p.get("notes", []))
        for t in tasks:
            t.setdefault("files", [])
            t.setdefault("domain", "general")
            t.setdefault("difficulty", "standard")
            t.setdefault("model_override", "")
            t.setdefault("rework", 0)
            t.setdefault("approved_by", "")
            t["blocked"] = False if t["state"] == "cancelled" else (not ready(t))
            t["model_profile"] = select_model_profile(
                t["owner"],
                t["domain"],
                t["difficulty"],
                quotas=quotas,
                override=t["model_override"] or None,
                files=t.get("files"),
                has_contract=has_contract,
            )

        claims = check_ownership(tasks)
        run_id = f"p{pid}"
        active_tasks = [t for t in tasks if t["state"] != "cancelled"]
        total = sum(t["weight"] for t in active_tasks)
        done = sum(t["weight"] for t in active_tasks if t["state"] == "done")
        leadership = domain_board(
            outcomes=outcomes,
            benchmarks=benchmarks,
            quotas=quotas,
            recent_leaders=[t["owner"] for t in tasks[-6:]],
            busy_agents={s["owner"] for s in sessions if s["state"] == "active"},
        )
        passed_outcomes = [o for o in outcomes if o.get("passed") is True]
        first_try_outcomes = [o for o in passed_outcomes if o.get("first_try_ok") is True]
        codex_total_tok = sum((r.get("telemetry", {}).get("Codex") or {}).get("total_tokens", 0) for r in runs)
        codex_cached_tok = sum((r.get("telemetry", {}).get("Codex") or {}).get("cached_input_tokens", 0) for r in runs)
        codex_out_tok = sum((r.get("telemetry", {}).get("Codex") or {}).get("output_tokens", 0) for r in runs)
        gemini_total_tok = sum((r.get("telemetry", {}).get("Gemini") or {}).get("total_tokens", 0) for r in runs)
        gemini_cached_tok = sum((r.get("telemetry", {}).get("Gemini") or {}).get("cached_input_tokens", 0) for r in runs)
        gemini_think_tok = sum((r.get("telemetry", {}).get("Gemini") or {}).get("thinking_tokens", 0) for r in runs)
        gemini_out_tok = sum((r.get("telemetry", {}).get("Gemini") or {}).get("output_tokens", 0) for r in runs)
        metrics = dict(
            verified_tasks=sum(1 for t in active_tasks if t["state"] == "done"),
            total_tasks=len(active_tasks),
            outcomes=len(outcomes),
            first_try_rate=round(len(first_try_outcomes) / len(outcomes), 4) if outcomes else None,
            rework_total=sum(t.get("rework", 0) for t in tasks),
            active_sessions=sum(1 for s in sessions if s["state"] == "active"),
            total_sessions=len(sessions),
            reviews_approved=sum(1 for r in reviews if r["verdict"] == "APPROVE"),
            reviews_changes=sum(1 for r in reviews if r["verdict"] == "CHANGES_REQUESTED"),
            live_runs=len(runs),
            tokens=dict(
                codex_total=codex_total_tok,
                codex_net=max(0, codex_total_tok - codex_cached_tok),
                codex_output=codex_out_tok,
                gemini_total=gemini_total_tok,
                gemini_cached=gemini_cached_tok,
                gemini_thinking=gemini_think_tok,
                gemini_output=gemini_out_tok,
                cached_saved_total=codex_cached_tok + gemini_cached_tok,
                combined_total=codex_total_tok + gemini_total_tok,
            ),
        )
        p.update(
            id=pid,
            rev=rev,
            total=total,
            done=done,
            progress=100 * done // total if total else 0,
            worktree=dict(
                run_id=run_id,
                branches=dict(
                    codex=branch_name(run_id, "codex"),
                    gemini=branch_name(run_id, "gemini"),
                    integration=branch_name(run_id, "integration"),
                ),
                claims=claims,
            ),
            leadership=leadership,
            metrics=metrics,
        )
        return dict(projects=projects, project=p, global_notes=load_global_notes())
