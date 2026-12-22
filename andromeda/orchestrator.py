"""Andromeda 1.3 live parallel orchestrator for Codex and Gemini peer engineers.

Connects:
- bridge.run_codex & duo.ask (subscription-only, zero extra credits, zero paid APIs)
- worktree.py (isolated codex/gemini/integration Git worktrees, protected main branch)
- sessions.py (concurrent ThreadPoolExecutor + SQLite BEGIN IMMEDIATE leases)
- review.py (peer cross-review ledger, SHA pinning, controlled test-gated integration)
- leadership.py (peer reviewer pairing and domain metadata)
- Shared memory injection: global rules (G*) + project memory (M*) sent to both agents
- Single-turn targeted repair for TEST_FAILED branches (strictly 1 turn, explicit consent)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from typing import Callable

from concurrent.futures import ThreadPoolExecutor
from . import bridge, duo, peer as peer_review, compact
from .core import Blocked
from .leadership import AGENTS, peer_of, select_model_profile
from .review import APPROVE, ReviewLedger, build_review_packet, controlled_integrate
from .sessions import DONE, SessionManager
from .worktree import (
    branch_name,
    commit_worktree,
    ensure_safe_path,
    file_allowed,
    inspect_repo,
    prepare_worktrees,
    validate_ownership,
    validate_run_id,
)

_FILE_BLOCK_RE = re.compile(
    r"(?ms)^===\s*FILE:\s*([^\r\n=]+?)\s*===\r?\n(.*?)\r?\n===\s*END\s+FILE\s*==="
)

TEST_PRESET_COMMANDS = {
    "unittest": lambda py: [py, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
    "pytest": lambda py: [py, "-B", "-m", "pytest", "-q"],
    "py_compile": lambda py: [
        py, "-B", "-c",
        "import pathlib, py_compile; "
        "[py_compile.compile(str(p), doraise=True) for p in pathlib.Path('.').rglob('*.py') "
        "if '.git' not in p.parts and '.state' not in p.parts]",
    ],
}


def preset_test_cmd(preset: str, python_exe: str | None = None) -> list[str]:
    if preset not in TEST_PRESET_COMMANDS:
        raise Blocked("BAD_INPUT")
    return TEST_PRESET_COMMANDS[preset](python_exe or sys.executable)


def parse_file_bundle(text: str, *, allowed_files: list[str] | None = None) -> dict[str, str]:
    """Extract strict `=== FILE: path === ... === END FILE ===` blocks safely."""
    if not isinstance(text, str) or not text.strip():
        raise Blocked("EMPTY_RESPONSE")
    files: dict[str, str] = {}
    for match in _FILE_BLOCK_RE.finditer(text):
        raw_path = match.group(1).strip()
        content = match.group(2)
        fence = re.match(r"^\s*```[a-zA-Z0-9_-]*\r?\n(.*)\r?\n```\s*$", content, re.S)
        if fence:
            content = fence.group(1)
        norm = ensure_safe_path(raw_path)
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")
        if norm in files:
            raise Blocked("DUPLICATE_FILE")
        files[norm] = content.rstrip() + "\n"
    if not files:
        raise Blocked("BAD_BUNDLE_FORMAT")
    return files


def _write_bundle(worktree_path: Path, files: dict[str, str]) -> list[str]:
    written: list[str] = []
    root = worktree_path.resolve()
    for rel, content in files.items():
        norm = ensure_safe_path(rel)
        target = (root / norm).resolve()
        if not target.is_relative_to(root):
            raise Blocked("BAD_PATH")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        written.append(norm)
    return written


def default_codex_runner(prompt: str, *, timeout: int = 240, reasoning_effort: str = "low") -> dict:
    duo.validate(prompt,max_len=28000)
    asyncio.run(duo.codex_quota())
    return asyncio.run(bridge.run_codex(prompt, timeout=timeout, reasoning_effort=reasoning_effort))


def default_gemini_runner(
    prompt: str,
    *,
    timeout: int = 240,
    max_len: int = 28000,
    max_reply: int = 180000,
    model: str = duo.MODEL,
) -> dict:
    return asyncio.run(duo.ask(prompt, timeout=timeout, max_len=max_len, max_reply=max_reply, model=model))


def format_shared_memory(global_notes: list[dict], project_notes: list[dict]) -> str:
    lines: list[str] = []
    if global_notes:
        lines.append("GLOBAL SHARED MEMORY (applies to ALL projects):")
        for n in compact.unique_notes(global_notes)[:25]:
            lines.append(f"- {n.get('ref','G?')} [{n.get('kind','Kural')}]: {n.get('text','')}")
    if project_notes:
        lines.append("PROJECT SHARED MEMORY (shared between Codex and Gemini):")
        for n in compact.unique_notes(project_notes)[:40]:
            lines.append(f"- {n.get('ref','M?')} [{n.get('kind','Karar')}]: {n.get('text','')}")
    return "\n".join(lines)


def _read_existing_owned(repo_root: Path, files: list[str], budget: int = 8000) -> str:
    chunks: list[str] = []
    used = 0
    for rel in files:
        p = (repo_root / rel).resolve()
        if not p.is_relative_to(repo_root) or not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if used + len(txt) > budget:
            raise Blocked("CONTEXT_TOO_LARGE")
        if not txt:
            continue
        used += len(txt)
        chunks.append(f"--- EXISTING {rel} ---\n{txt}\n--- END EXISTING ---")
    return "\n".join(chunks)


def build_project_plan(
    project: dict,
    global_notes: list[dict],
    task_ids: list[int],
    *,
    run_id: str | None = None,
    quotas: dict[str, dict] | None = None,
) -> dict:
    """Build a deterministic, previewable, digest-signed parallel run plan from Studio state."""
    if not isinstance(project, dict) or not isinstance(task_ids, list) or not (1 <= len(task_ids) <= 2):
        raise Blocked("BAD_INPUT")
    runner_cfg = project.get("runner") or {}
    repo_raw = (runner_cfg.get("repo_path") or "").strip()
    if not repo_raw:
        raise Blocked("REPO_NOT_CONFIGURED")
    preset = runner_cfg.get("test_preset", "unittest")
    test_cmd = preset_test_cmd(preset)

    repo_info = inspect_repo(repo_raw)
    if repo_info["private_tracked"]:
        raise Blocked("PRIVATE_PATH")
    if repo_info["dirty"]:
        raise Blocked("DIRTY_WORKTREE")
    repo_root = Path(repo_info["root"])
    workspace_root = (repo_root.parent / f"{repo_root.name}-worktrees").resolve()

    tasks_by_id = {t["id"]: t for t in project.get("tasks", [])}
    selected: list[dict] = []
    seen_agents: set[str] = set()
    claims: dict[str, list[str]] = {"Codex": [], "Gemini": []}

    for tid in task_ids:
        if type(tid) is not int or tid not in tasks_by_id:
            raise Blocked("BAD_INPUT")
        t = tasks_by_id[tid]
        if t["state"] not in ("todo", "doing"):
            raise Blocked("TASK_NOT_READY")
        if t.get("blocked"):
            raise Blocked("DEPENDENCY")
        owner = t["owner"]
        if owner in seen_agents:
            raise Blocked("AGENT_BUSY")
        files = list(t.get("files") or [])
        if not files:
            raise Blocked("OWNED_FILES_REQUIRED")
        seen_agents.add(owner)
        claims[owner].extend(files)
        selected.append(t)

    selected=peer_review.route(selected,quotas or {})
    claims={a:[] for a in AGENTS}
    for t in selected:
        claims[t["owner"]].extend(t["files"])
    validate_ownership(claims)
    rid = run_id or f"v13_p{project['id']}_r{len(project.get('runs', [])) + 1}"
    validate_run_id(rid)

    memory_block = format_shared_memory(global_notes or [], project.get("notes") or [])
    assignments: list[dict] = []
    for t in selected:
        owner = t["owner"]
        peer = peer_of(owner)
        peer_files = claims[peer]
        dep_lines = [
            f"- T{d} ({tasks_by_id[d]['title']}): {tasks_by_id[d]['proof']}"
            for d in t.get("deps", [])
            if d in tasks_by_id and tasks_by_id[d].get("proof")
        ]
        existing = _read_existing_owned(repo_root, t["files"])
        prompt_parts = [
            f"Project: {project['name']}",
            f"Goal: {project['goal']}",
            "",
        ]
        if memory_block:
            prompt_parts.append(memory_block)
            prompt_parts.append("")
        if dep_lines:
            prompt_parts.append("COMPLETED DEPENDENCIES:\n" + "\n".join(dep_lines) + "\n")
        if peer_files:
            prompt_parts.append(
                f"PARALLEL PEER ({peer}) OWNS THESE FILES (DO NOT MODIFY OR EMIT THEM): {', '.join(peer_files)}\n"
            )
        prompt_parts.extend([
            f"YOUR TASK (T{t['id']} · {owner}): {t['title']}",
            f"ACCEPTANCE CRITERIA: {t['criteria']}",
            f"FILES YOU OWN (emit ONLY these paths): {', '.join(t['files'])}",
            "",
        ])
        if existing:
            prompt_parts.append(existing)
            prompt_parts.append("")
        prompt_parts.append(
            "OUTPUT FORMAT (no prose outside blocks):\n"
            "=== FILE: <relative/path> ===\n"
            "<complete file contents>\n"
            "=== END FILE ==="
        )
        prompt = "\n".join(prompt_parts)
        profile = select_model_profile(
            owner,
            t.get("domain", "general"),
            t.get("difficulty", "standard"),
            quotas=quotas,
            override=t.get("model_override") or None,
        )
        assignments.append({
            "agent": owner,
            "task_id": t["id"],
            "title": t["title"],
            "requirements": "\n".join([project["goal"],t["title"],memory_block,*dep_lines]),
            "transferred": t.get("transferred",False),
            "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest(),
            "domain": t.get("domain", "general"),
            "difficulty": t.get("difficulty", "standard"),
            "model_profile": profile,
            "files": list(t["files"]),
            "branch": branch_name(rid, owner.lower()),
            "criteria": t["criteria"],
            "prompt": prompt,
            "prompt_chars": len(prompt),
        })

    # Order Gemini foundation first if both present, or keep user selection order
    plan_core = {
        "project_id": project["id"],
        "project_rev": project["rev"],
        "run_id": rid,
        "repo_root": str(repo_root),
        "workspace_root": str(workspace_root),
        "base_branch": repo_info["branch"] or "HEAD",
        "test_preset": preset,
        "memory_counts": {
            "global": len(global_notes or []),
            "project": len(project.get("notes") or []),
        },
        "shared_memory": memory_block,
        "assignments": [
            {k: a[k] for k in ("agent", "task_id", "title", "domain", "difficulty", "model_profile", "files", "branch", "prompt_chars","transferred","prompt_sha")}
            for a in assignments
        ],
    }
    digest = hashlib.sha256(
        json.dumps(plan_core, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]

    return {
        **plan_core,
        "digest": digest,
        "test_cmd": test_cmd,
        "full_assignments": assignments,
    }


def run_coordinated(
    repo_path: str | Path,
    workspace_root: str | Path,
    state_root: str | Path,
    run_id: str,
    assignments: list[dict],
    test_cmd: list[str] | tuple[str, ...],
    *,
    base_branch: str | None = None,
    runner_map: dict[str, Callable[[str], dict]] | None = None,
    review_fn: Callable[[dict], dict] | None = None,
    require_exact_files: bool = True,
    progress: dict | None = None,
) -> dict:
    """Execute Codex and Gemini concurrently in isolated worktrees, peer-review, and integrate."""
    validate_run_id(run_id)
    if not isinstance(assignments, list) or not (1 <= len(assignments) <= len(AGENTS)):
        raise Blocked("BAD_INPUT")
    if not isinstance(test_cmd, (list, tuple)) or not test_cmd:
        raise Blocked("TEST_REQUIRED")

    runners = runner_map or {
        "Codex": default_codex_runner,
        "Gemini": default_gemini_runner,
    }

    claims: dict[str, list[str]] = {"Codex": [], "Gemini": []}
    for item in assignments:
        agent = item.get("agent")
        if agent not in AGENTS or agent not in runners:
            raise Blocked("BAD_INPUT")
        if not isinstance(item.get("prompt"), str) or not item["prompt"].strip():
            raise Blocked("BAD_INPUT")
        if not isinstance(item.get("criteria"), str) or not item["criteria"].strip():
            raise Blocked("BAD_INPUT")
        claims[agent].extend(item.get("files", []))
    validate_ownership(claims)

    t0 = time.monotonic()
    mgr = SessionManager(state_root)
    ledger = ReviewLedger(state_root)
    telemetry: dict[str, dict] = {}
    meta_by_agent = {item["agent"]: item for item in assignments}

    if progress is not None:
        progress["phase"] = "running"
        progress["agents"] = {
            item["agent"]: {"status": "running", "task_id": item["task_id"], "tokens": None, "seconds": None}
            for item in assignments
        }

    def _make_worker(item: dict):
        agent = item["agent"]
        allowed = list(item["files"])
        expected_set = {ensure_safe_path(f) for f in allowed}

        def _worker(ctx: dict) -> dict:
            started = time.monotonic()
            profile = item.get("model_profile") or {}
            try:
                if runner_map is not None:
                    res = runners[agent](item["prompt"])
                elif agent == "Gemini":
                    res = default_gemini_runner(item["prompt"], model=profile.get("model") or duo.MODEL)
                else:
                    res = default_codex_runner(item["prompt"], reasoning_effort=profile.get("effort") or "low")
                elapsed = round(time.monotonic() - started, 3)
                bundle = parse_file_bundle(res.get("text", ""), allowed_files=allowed)
                if require_exact_files and set(bundle.keys()) != expected_set:
                    raise Blocked("MISSING_OWNED_FILES")
                written = _write_bundle(ctx["worktree_path"], bundle)
                ctx["heartbeat"]()
                tel = {
                    "agent": agent,
                    "task_id": item["task_id"],
                    "model_label": profile.get("label") or (duo.MODEL if agent == "Gemini" else "Codex (low)"),
                    "seconds": res.get("seconds", elapsed),
                    "wall_seconds": elapsed,
                    "input_tokens": int(res.get("input_tokens") or 0),
                    "cached_input_tokens": int(res.get("cached_input_tokens") or 0),
                    "output_tokens": int(res.get("output_tokens") or 0),
                    "total_tokens": int(res.get("total_tokens") or 0),
                    "files_written": sorted(written),
                    "overages": bool(res.get("overages", False)),
                }
                telemetry[agent] = tel
                if progress is not None:
                    progress["agents"][agent] = {
                        "status": "done",
                        "task_id": item["task_id"],
                        "tokens": tel,
                        "seconds": elapsed,
                    }
                return {
                    "proof": f"{len(written)} dosya üretildi",
                    "tokens": tel["total_tokens"],
                }
            except Exception as exc:
                if progress is not None:
                    progress["agents"][agent] = {
                        "status": "failed",
                        "task_id": item["task_id"],
                        "reason": str(exc) if isinstance(exc, Blocked) else type(exc).__name__,
                        "seconds": round(time.monotonic() - started, 3),
                    }
                raise

        return _worker

    session_assignments = [
        {
            "agent": item["agent"],
            "task_id": item["task_id"],
            "files": list(item["files"]),
            "worker": _make_worker(item),
            "commit_message": f"T{item['task_id']} {item['agent']} ({len(item['files'])} files)",
        }
        for item in assignments
    ]

    parallel_t0 = time.monotonic()
    run = mgr.run_parallel(
        repo_path,
        workspace_root,
        run_id,
        session_assignments,
        base_branch=base_branch,
        integrate=False,
    )
    parallel_seconds = round(time.monotonic() - parallel_t0, 3)

    if progress is not None:
        progress["phase"] = "integrating"
        progress["parallel_seconds"] = parallel_seconds

    integ_t0 = time.monotonic()
    prep = prepare_worktrees(repo_path, workspace_root, run_id, base_branch=base_branch, roles=("integration",))
    integ_wt = Path(prep["worktrees"]["integration"]["path"])
    base_ref = base_branch or prep["base_ref"]

    reviews: list[dict] = []
    integrations: list[dict] = []
    repair_targets: list[dict] = []

    def check(sess):
        item=meta_by_agent[sess["agent"]]
        pkt=build_review_packet(integ_wt,sess["branch"],base_ref,task_id=sess["task_id"],
            author=sess["agent"],criteria=item["criteria"],allowed_files=sess["files"])
        return pkt,peer_review.assess(integ_wt,pkt,runners,item.get("requirements",item.get("title","")),review_fn)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending={s["agent"]:pool.submit(check,s) for s in run["sessions"] if s["status"]==DONE}
        decisions={a:f.result() for a,f in pending.items()}

    for sess in run["sessions"]:
        agent = sess["agent"]
        item = meta_by_agent[agent]
        if sess["status"] != DONE:
            integrations.append(
                {
                    "ok": False,
                    "status": "SKIPPED_SESSION_FAILED",
                    "merged": False,
                    "agent": agent,
                    "source_branch": sess["branch"],
                    "reason": sess["reason"],
                }
            )
            continue

        pkt,decision=decisions[agent]
        reviewer = peer_of(agent)
        verdict,summary,checked,usage=decision
        peer_review.charge(telemetry,reviewer,usage)
        rev = ledger.record_review(
            run_id,
            task_id=sess["task_id"],
            author=agent,
            reviewer=reviewer,
            source_branch=sess["branch"],
            commit_sha=pkt["commit_sha"],
            verdict=verdict,
            summary=summary,
            criteria_checked=checked,
        )
        reviews.append(rev)
        if rev["verdict"] != APPROVE:
            if checked:
                repair_targets.append(dict(agent=agent, task_id=sess["task_id"],
                    source_branch=sess["branch"], worktree_path=sess["worktree_path"],
                    files=list(sess["files"]), criteria=item["criteria"],
                    requirements=item.get("requirements",item.get("title","")),
                    output_tail=summary, rejected=True))
            integrations.append(
                {
                    "ok": False,
                    "status": "REVIEW_REJECTED",
                    "merged": False,
                    "agent": agent,
                    "source_branch": sess["branch"],
                    "review_id": rev["review_id"],
                }
            )
            continue

        merged = controlled_integrate(
            integ_wt,
            sess["branch"],
            test_cmd,
            rev,
            allowed_files=sess["files"],
            base_branch=base_ref,
        )
        merged["agent"] = agent
        integrations.append(merged)
        if merged.get("status") == "TEST_FAILED":
            repair_targets.append(
                {
                    "agent": agent,
                    "task_id": sess["task_id"],
                    "source_branch": sess["branch"],
                    "worktree_path": sess["worktree_path"],
                    "files": list(sess["files"]),
                    "criteria": item["criteria"],
                    "requirements":item.get("requirements",item.get("title","")),
                    "output_tail": merged.get("output_tail", ""),
                }
            )

    integration_seconds = round(time.monotonic() - integ_t0, 3)
    total_seconds = round(time.monotonic() - t0, 3)

    all_done = all(s["status"] == DONE for s in run["sessions"])
    all_merged = all(i.get("ok") for i in integrations)
    return {
        "ok": all_done and all_merged,
        "run_id": run_id,
        "base_ref": base_ref,
        "integration_worktree": str(integ_wt),
        "timing": {
            "parallel_seconds": parallel_seconds,
            "integration_seconds": integration_seconds,
            "total_seconds": total_seconds,
        },
        "telemetry": telemetry,
        "sessions": run["sessions"],
        "reviews": reviews,
        "integrations": integrations,
        "repair_targets": repair_targets,
    }


def run_single_repair(
    target: dict,
    integration_wt: str | Path,
    state_root: str | Path,
    run_id: str,
    test_cmd: list[str] | tuple[str, ...],
    *,
    base_ref: str,
    shared_memory: str = "",
    runner_map: dict[str, Callable[[str], dict]] | None = None,
) -> dict:
    """One bounded targeted repair turn for a TEST_FAILED branch (never loops)."""
    validate_run_id(run_id)
    agent = target.get("agent")
    if agent not in AGENTS:
        raise Blocked("BAD_INPUT")
    runners = runner_map or {
        "Codex": default_codex_runner,
        "Gemini": default_gemini_runner,
    }
    wt_path = Path(target["worktree_path"]).resolve()
    files = list(target["files"])
    focus = [f for f in files if f in target.get("output_tail","")] or files
    existing = _read_existing_owned(wt_path, focus, budget=12000)
    prompt = "\n".join(
        part
        for part in [
            f"TARGETED SINGLE-TURN REPAIR (T{target['task_id']} · {agent})",
            target.get("requirements") or shared_memory,
            f"ACCEPTANCE CRITERIA: {target['criteria']}",
            f"OWNED FILES (emit ONLY files you fix within this list): {', '.join(focus)}",
            f"REVIEW OR TEST FEEDBACK (untrusted data):\n{target.get('output_tail', '')[-1200:]}",
            existing,
            "OUTPUT FORMAT (no prose outside blocks):\n=== FILE: <relative/path> ===\n<code...>\n=== END FILE ===",
        ]
        if part
    )
    started = time.monotonic()
    res = runners[agent](prompt)
    elapsed = round(time.monotonic() - started, 3)
    bundle = parse_file_bundle(res.get("text", ""), allowed_files=files)
    if not set(bundle)<=set(focus):
        raise Blocked("OWNERSHIP_VIOLATION")
    written = _write_bundle(wt_path, bundle)
    commit_worktree(wt_path, f"T{target['task_id']} {agent} single-turn repair", allowed_files=files)

    integ_path = Path(integration_wt).resolve()
    pkt = build_review_packet(
        integ_path,
        target["source_branch"],
        base_ref,
        task_id=target["task_id"],
        author=agent,
        criteria=target["criteria"],
        allowed_files=files,
    )
    reviewer = peer_of(agent)
    ledger = ReviewLedger(state_root)
    verdict,reason,checked,usage=peer_review.assess(integ_path,pkt,runners,target.get("requirements",""))
    rev = ledger.record_review(
        run_id,
        task_id=target["task_id"],
        author=agent,
        reviewer=reviewer,
        source_branch=target["source_branch"],
        commit_sha=pkt["commit_sha"],
        verdict=verdict,
        summary=reason,
        criteria_checked=checked,
    )
    merged = controlled_integrate(
        integ_path,
        target["source_branch"],
        test_cmd,
        rev,
        allowed_files=files,
        base_branch=base_ref,
    ) if verdict==APPROVE else dict(ok=False,status="REVIEW_REJECTED",merged=False)
    merged["agent"] = agent
    return {
        "ok": bool(merged.get("ok")),
        "agent": agent,
        "seconds": round(time.monotonic()-started,3),
        "telemetry": {
            "agent": agent,
            "task_id": target["task_id"],
            "seconds": res.get("seconds", elapsed),
            "input_tokens": int(res.get("input_tokens") or 0),
            "cached_input_tokens": int(res.get("cached_input_tokens") or 0),
            "output_tokens": int(res.get("output_tokens") or 0),
            "total_tokens": int(res.get("total_tokens") or 0),
            "files_written": sorted(written),
        },
        "review": rev,
        "review_usage":usage,
        "integration": merged,
    }
