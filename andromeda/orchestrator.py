"""Andromeda 1.4 live parallel orchestrator for Codex and Gemini peer engineers.

Connects:
- bridge.run_codex & duo.ask (subscription-only, zero extra credits, zero paid APIs)
- worktree.py (isolated codex/gemini/integration Git worktrees, combined test gate, protected main branch)
- sessions.py (concurrent ThreadPoolExecutor + SQLite BEGIN IMMEDIATE leases)
- review.py & peer.py (optional fast structural gate vs deep independent peer review with lightweight models)
- leadership.py (minimum-token model routing for both execution and peer review)
- Shared memory injection: compacted global rules (G*) + project memory (M*) sent to both agents
- Targeted repair for TEST_FAILED / REVIEW_REJECTED branches (up to 2 explicitly confirmed turns)
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from typing import Callable

from . import bridge, compact, duo, hardfence, patcher, peer as peer_review, skeleton
from .core import Blocked
from .leadership import AGENTS, peer_of, select_model_profile, select_review_profile
from .review import APPROVE, ReviewLedger, build_review_packet, controlled_integrate
from .sessions import DONE, SessionManager
from .worktree import (
    branch_name,
    commit_worktree,
    ensure_safe_path,
    file_allowed,
    inspect_repo,
    integrate_pair_atomic,
    prepare_worktrees,
    prune_old_worktrees,
    validate_ownership,
    validate_run_id,
)

_FILE_BLOCK_RE = re.compile(
    r"(?ms)^===\s*FILE:\s*([^\r\n=]+?)\s*===\r?\n(.*?)\r?\n===\s*END\s+FILE\s*==="
)

REVIEW_MODES = ("fast", "deep")

_STATIC_PREFIX_HEADER = (
    "ANDROMEDA ZERO-WASTE ENGINEERING PROTOCOL:\n"
    "- Write clean, concise, production-grade code without redundant prose, apologies, or boilerplate.\n"
    "- Respect exact module/function/port signatures in SHARED MEMORY and REPO INTERFACE SKELETONS.\n"
    "- Never weaken tests (no skip decorators, empty test bodies, or assertion deletions).\n"
)


def _read_sliced_repair_context(wt_path: Path, focus: list[str], all_files: list[str], feedback_text: str, budget: int = 28000) -> str:
    """Agentless-style repair context: fault-localized primary files + AST skeletons for untouched siblings."""
    root = wt_path.resolve()
    focus_set = set(focus)
    ordered = list(focus) + [f for f in all_files if f not in focus_set]
    chunks: list[str] = []
    used = 0
    for rel in ordered:
        p = (root / rel).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8", errors="ignore")
        if not raw.strip():
            continue
        piece = skeleton.slice_for_repair(rel, raw, feedback_text, is_primary=(rel in focus_set))
        if used + len(piece) > budget:
            skel = skeleton.distill_source(rel, raw)
            piece = f"--- SKELETON {rel} ---\n{skel}\n--- END SKELETON ---"
            if used + len(piece) > budget:
                break
        chunks.append(piece)
        used += len(piece)
    return "\n\n".join(chunks)


def estimate_run_tokens(assignments: list[dict], historical_runs: list[dict] | None = None) -> dict:
    """Self-calibrating pre-run token budget estimator (inspired by ultraswarm route_calibration)."""
    history_by_key: dict[tuple[str, str], list[int]] = {}
    for r in (historical_runs or []):
        tel = r.get("telemetry") or {}
        for ag, row in tel.items():
            if isinstance(row, dict) and int(row.get("total_tokens") or 0) > 0:
                lbl = str(row.get("model_label") or "")
                history_by_key.setdefault((ag, lbl), []).append(int(row["total_tokens"]))

    per_agent: dict[str, dict] = {}
    any_calibrated = False
    total_est = 0
    for a in assignments:
        ag = a["agent"]
        lbl = (a.get("model_profile") or {}).get("label") or ag
        samples = history_by_key.get((ag, lbl)) or []
        p_tok = max(200, int(a.get("prompt_chars", 1600)) // 4)
        n_files = max(1, len(a.get("files") or []))
        if samples:
            est = int(round(sum(samples[-5:]) / len(samples[-5:])))
            basis = "calibrated"
            any_calibrated = True
        elif ag == "Codex":
            est = 7800 + p_tok + (1600 * n_files)
            basis = "heuristic"
        else:
            est = 15600 + p_tok + (2400 * n_files)
            basis = "heuristic"
        per_agent[ag] = {"estimated_tokens": est, "basis": basis, "samples": len(samples), "model_label": lbl}
        total_est += est
    return {"per_agent": per_agent, "combined_total": total_est, "calibrated": any_calibrated}

_VERILOG_CHECK_SCRIPT = (
    "import pathlib, shutil, subprocess, sys, tempfile; "
    "iv = shutil.which('iverilog') or (r'C:\\iverilog\\bin\\iverilog.exe' if pathlib.Path(r'C:\\iverilog\\bin\\iverilog.exe').is_file() else None); "
    "srcs = sorted(str(p) for p in pathlib.Path('.').rglob('*.v') if '.git' not in p.parts and '.state' not in p.parts); "
    "srcs += sorted(str(p) for p in pathlib.Path('.').rglob('*.sv') if '.git' not in p.parts and '.state' not in p.parts); "
    "sys.exit(0) if not srcs else None; "
    "sys.stderr.write('iverilog bulunamadi') or sys.exit(127) if not iv else None; "
    "out = str(pathlib.Path(tempfile.gettempdir()) / 'andromeda_sim.vvp'); "
    "r = subprocess.run([iv, '-g2012', '-o', out, *srcs], capture_output=True, text=True); "
    "sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); "
    "sys.exit(r.returncode) if r.returncode else None; "
    "vvp = shutil.which('vvp') or (r'C:\\iverilog\\bin\\vvp.exe' if pathlib.Path(r'C:\\iverilog\\bin\\vvp.exe').is_file() else None); "
    "tbs = [s for s in srcs if 'tb' in pathlib.Path(s).stem.lower() or pathlib.Path(s).stem.lower().startswith('test_')]; "
    "r2 = subprocess.run([vvp, out], capture_output=True, text=True) if (vvp and tbs) else None; "
    "sys.stdout.write(r2.stdout) if r2 else None; sys.stderr.write(r2.stderr) if r2 else None; "
    "sys.exit(r2.returncode if r2 else 0)"
)

TEST_PRESET_COMMANDS = {
    "unittest": lambda py: [py, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
    "pytest": lambda py: [py, "-B", "-m", "pytest", "-q"],
    "py_compile": lambda py: [
        py, "-B", "-c",
        "import ast, pathlib; "
        "[ast.parse(p.read_text('utf-8'), filename=str(p)) for p in pathlib.Path('.').rglob('*.py') "
        "if '.git' not in p.parts and '.state' not in p.parts]",
    ],
    "node_test": lambda _py: ["node", "--test"],
    "verilog": lambda py: [py, "-B", "-c", _VERILOG_CHECK_SCRIPT],
    "none": lambda py: [py, "-B", "-c", "import sys; sys.exit(0)"],
}


def preset_test_cmd(preset: str, python_exe: str | None = None) -> list[str]:
    if preset not in TEST_PRESET_COMMANDS:
        raise Blocked("BAD_INPUT")
    return TEST_PRESET_COMMANDS[preset](python_exe or sys.executable)


def validate_review_mode(mode: str | None) -> str:
    val = (mode or "fast").strip().lower()
    if val not in REVIEW_MODES:
        raise Blocked("BAD_INPUT")
    return val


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


def default_codex_runner(
    prompt: str,
    *,
    timeout: int = 540,
    reasoning_effort: str = "low",
    output_schema: dict | None = None,
) -> dict:
    duo.validate(prompt, max_len=36000)
    asyncio.run(duo.codex_quota())
    return asyncio.run(
        bridge.run_codex(prompt, timeout=timeout, reasoning_effort=reasoning_effort, output_schema=output_schema)
    )


def default_gemini_runner(
    prompt: str,
    *,
    timeout: int = 420,
    max_len: int = 36000,
    max_reply: int = 180000,
    model: str = duo.MODEL,
    effort: str | None = None,
    conversation_id: str | None = None,
    json_schema: dict | str | None = None,
) -> dict:
    return asyncio.run(
        duo.ask(
            prompt,
            timeout=timeout,
            max_len=max_len,
            max_reply=max_reply,
            model=model,
            effort=effort,
            conversation_id=conversation_id,
            json_schema=json_schema,
        )
    )


def _make_review_runners(runner_map: dict | None, quotas: dict[str, dict] | None) -> dict:
    if runner_map is not None:
        return runner_map
    g_prof = select_review_profile("Gemini", quotas=quotas)
    c_prof = select_review_profile("Codex", quotas=quotas)
    return {
        "Gemini": lambda prompt: default_gemini_runner(
            prompt,
            model=g_prof["model"],
            effort=g_prof.get("effort"),
            json_schema=peer_review.REVIEW_JSON_SCHEMA,
        ),
        "Codex": lambda prompt: default_codex_runner(
            prompt,
            reasoning_effort=c_prof["effort"],
            output_schema=peer_review.REVIEW_JSON_SCHEMA,
        ),
    }


def format_shared_memory(
    global_notes: list[dict],
    project_notes: list[dict],
    *,
    domain: str = "general",
    owned_files: list[str] | None = None,
    peer_files: list[str] | None = None,
) -> str:
    lines: list[str] = []
    filtered_g = compact.filter_notes_for_task(global_notes, domain=domain, files=owned_files)
    if filtered_g:
        lines.append("GLOBAL SHARED MEMORY (applies to ALL projects):")
        for n in filtered_g[:25]:
            lines.append(f"- {n.get('ref','G?')} [{n.get('kind','Kural')}]: {n.get('text','')}")
    filtered_p = compact.filter_notes_for_task(project_notes, domain=domain, files=owned_files)
    if filtered_p:
        lines.append("PROJECT SHARED MEMORY (shared between Codex and Gemini):")
        for n in filtered_p[:40]:
            body = n.get("text", "")
            if n.get("kind") == "Sözleşme":
                body = compact.slice_contract_for_files(body, owned_files=owned_files, peer_files=peer_files)
            lines.append(f"- {n.get('ref','M?')} [{n.get('kind','Karar')}]: {body}")
    return "\n".join(lines)


def _max_existing_lines(root: Path, files: list[str]) -> int:
    mx = 0
    for rel in files:
        p = (root / rel).resolve()
        if p.is_relative_to(root) and p.is_file():
            mx = max(mx, len(p.read_text(encoding="utf-8", errors="ignore").splitlines()))
    return mx


def compute_token_autopsy(telemetry: dict[str, dict], estimated_total: int | None = None) -> dict:
    """Factual token autopsy (hardfence / ultraswarm v3.6): cache savings, thinking ratio & est-vs-used delta."""
    actual_total = 0
    cached_saved = 0
    thinking_total = 0
    output_total = 0
    for row in (telemetry or {}).values():
        if isinstance(row, dict):
            actual_total += int(row.get("total_tokens") or 0)
            cached_saved += int(row.get("cached_input_tokens") or 0)
            thinking_total += int(row.get("thinking_tokens") or 0)
            output_total += int(row.get("output_tokens") or 0)
    net_total = max(0, actual_total - cached_saved)
    think_pct = round(100.0 * thinking_total / actual_total, 1) if actual_total > 0 else 0.0
    delta = (net_total - int(estimated_total)) if estimated_total else None
    return {
        "actual_total": actual_total,
        "net_total": net_total,
        "cached_saved_tokens": cached_saved,
        "thinking_tokens": thinking_total,
        "thinking_pct": think_pct,
        "output_tokens": output_total,
        "estimated_total": int(estimated_total) if estimated_total else None,
        "delta_vs_estimate": delta,
    }


def _read_existing_owned(repo_root: Path, files: list[str], budget: int = 24000) -> str:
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
    review_mode: str | None = None,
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
    mode = validate_review_mode(review_mode if review_mode is not None else runner_cfg.get("review_mode", "fast"))

    repo_info = inspect_repo(repo_raw)
    if repo_info["private_tracked"]:
        raise Blocked("PRIVATE_PATH")
    if repo_info["dirty"]:
        raise Blocked("DIRTY_WORKTREE")
    repo_root = Path(repo_info["root"])
    workspace_root = (repo_root.parent / f"{repo_root.name}-worktrees").resolve()

    # Wave-2+ continuity: if an earlier unpromoted MERGED integration branch exists, build on top of it!
    effective_base = repo_info["branch"] or "HEAD"
    skeleton_root = repo_root
    existing_branches = set(repo_info.get("branches") or [])
    for prev_run in reversed(project.get("runs") or []):
        ib = (prev_run.get("integration_branch") or "").strip()
        if (
            prev_run.get("status") == "MERGED"
            and not prev_run.get("promoted")
            and ib
            and ib in existing_branches
        ):
            effective_base = ib
            cand_wt = workspace_root / str(prev_run.get("run_id") or "") / "integration"
            if cand_wt.is_dir():
                skeleton_root = cand_wt
            break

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

    selected = peer_review.route(selected, quotas or {})
    claims = {a: [] for a in AGENTS}
    for t in selected:
        claims[t["owner"]].extend(t["files"])
    validate_ownership(claims)
    rid = run_id or f"v14_p{project['id']}_r{len(project.get('runs', [])) + 1}"
    validate_run_id(rid)

    memory_block = format_shared_memory(global_notes or [], project.get("notes") or [])
    has_contract = any(n.get("kind") == "Sözleşme" for n in (project.get("notes") or []))
    assignments: list[dict] = []
    for t in selected:
        owner = t["owner"]
        peer = peer_of(owner)
        peer_files = claims[peer]
        task_memory_block = format_shared_memory(
            global_notes or [],
            project.get("notes") or [],
            domain=t.get("domain", "general"),
            owned_files=t["files"],
            peer_files=peer_files,
        )
        dep_lines = [
            f"- T{d} ({tasks_by_id[d]['title']}): {tasks_by_id[d]['proof']}"
            for d in t.get("deps", [])
            if d in tasks_by_id and tasks_by_id[d].get("proof")
        ]
        existing = _read_existing_owned(skeleton_root, t["files"])
        repo_skel = skeleton.distill_repo_skeletons(
            skeleton_root,
            exclude_files=[*t["files"], *peer_files],
            focus_files=t["files"],
            budget=4500,
        )
        # Strict Static-to-Dynamic ordering maximizes OpenAI & Gemini Prefix KV-Cache hits!
        prompt_parts = [
            _STATIC_PREFIX_HEADER,
            f"Project: {project['name']}",
            f"Goal: {project['goal']}",
            "",
        ]
        if task_memory_block:
            prompt_parts.append(task_memory_block)
            prompt_parts.append("")
        if repo_skel:
            prompt_parts.append("REPO INTERFACE SKELETONS (Ego-Graph ranked signatures of existing modules):\n" + repo_skel + "\n")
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
            # AdaEdit adaptive edit threshold: <40 lines -> FILE avoids Search-anchor overhead; >=40 lines -> PATCH
            max_ln = _max_existing_lines(skeleton_root, t["files"])
            if max_ln < 40:
                output_fmt = (
                    "ADAEDIT ADAPTIVE FORMAT (files are short <40 lines — emit full FILE blocks to avoid patch anchor overhead):\n"
                    "=== FILE: <relative/path> ===\n<complete file contents>\n=== END FILE ==="
                )
            else:
                output_fmt = (
                    "OUTPUT FORMAT (no prose outside blocks — use PATCH for edits to >=40-line existing files, or FILE for new files):\n"
                    "=== PATCH: <relative/path> ===\n<<< SEARCH\n<exact existing lines>\n===\n<replacement lines>\n>>> REPLACE\n=== END PATCH ===\n"
                    "or\n"
                    "=== FILE: <relative/path> ===\n<complete file contents>\n=== END FILE ==="
                )
        else:
            output_fmt = (
                "OUTPUT FORMAT (no prose outside blocks):\n"
                "=== FILE: <relative/path> ===\n"
                "<complete file contents>\n"
                "=== END FILE ==="
            )
        prompt_parts.append(output_fmt)
        prompt = "\n".join(prompt_parts)
        profile = select_model_profile(
            owner,
            t.get("domain", "general"),
            t.get("difficulty", "standard"),
            quotas=quotas,
            override=t.get("model_override") or None,
            files=t["files"],
            has_contract=has_contract,
        )
        rev_profile = select_review_profile(peer, quotas=quotas) if mode == "deep" else None
        assignments.append({
            "agent": owner,
            "task_id": t["id"],
            "title": t["title"],
            "requirements": "\n".join([project["goal"], t["title"], task_memory_block, *dep_lines]),
            "transferred": t.get("transferred", False),
            "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest(),
            "domain": t.get("domain", "general"),
            "difficulty": t.get("difficulty", "standard"),
            "model_profile": profile,
            "review_profile": rev_profile,
            "files": list(t["files"]),
            "branch": branch_name(rid, owner.lower()),
            "criteria": t["criteria"],
            "prompt": prompt,
            "prompt_chars": len(prompt),
        })

    plan_core = {
        "project_id": project["id"],
        "project_rev": project["rev"],
        "run_id": rid,
        "repo_root": str(repo_root),
        "workspace_root": str(workspace_root),
        "base_branch": effective_base,
        "test_preset": preset,
        "review_mode": mode,
        "memory_counts": {
            "global": len(global_notes or []),
            "project": len(project.get("notes") or []),
        },
        "shared_memory": memory_block,
        "assignments": [
            {
                k: a[k]
                for k in (
                    "agent", "task_id", "title", "domain", "difficulty",
                    "model_profile", "review_profile", "files", "branch",
                    "prompt_chars", "transferred", "prompt_sha",
                )
            }
            for a in assignments
        ],
    }
    digest = hashlib.sha256(
        json.dumps(plan_core, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]

    token_estimate = estimate_run_tokens(assignments, project.get("runs"))

    return {
        **plan_core,
        "digest": digest,
        "test_cmd": test_cmd,
        "token_estimate": token_estimate,
        "full_assignments": assignments,
    }


def _has_test_file(files: list[str]) -> bool:
    for f in files:
        low = f.lower()
        name = Path(low).name
        if "tests/" in low or name.startswith("test_") or name.endswith("_test.py") or "tb" in Path(low).stem:
            return True
    return False


def _make_repair_target(
    sess: dict,
    item: dict,
    output_tail: str,
    *,
    rejected: bool = False,
    peer_branch: str | None = None,
    peer_files: list[str] | None = None,
) -> dict:
    out = {
        "agent": sess["agent"],
        "task_id": sess["task_id"],
        "source_branch": sess["branch"],
        "worktree_path": sess["worktree_path"],
        "files": list(sess["files"]),
        "criteria": item["criteria"],
        "requirements": item.get("requirements", item.get("title", "")),
        "model_profile": item.get("model_profile"),
        "output_tail": output_tail,
        "rejected": rejected,
    }
    if peer_branch:
        out["peer_branch"] = peer_branch
        out["peer_files"] = list(peer_files or [])
    return out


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
    review_mode: str = "deep",
    quotas: dict[str, dict] | None = None,
) -> dict:
    """Execute Codex and Gemini concurrently in isolated worktrees, review, and integrate."""
    validate_run_id(run_id)
    mode = validate_review_mode(review_mode)
    if not isinstance(assignments, list) or not (1 <= len(assignments) <= len(AGENTS)):
        raise Blocked("BAD_INPUT")
    if not isinstance(test_cmd, (list, tuple)) or not test_cmd:
        raise Blocked("TEST_REQUIRED")

    runners = runner_map or {
        "Codex": default_codex_runner,
        "Gemini": default_gemini_runner,
    }
    review_runners = _make_review_runners(runner_map, quotas)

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
                    res = default_gemini_runner(
                        item["prompt"],
                        model=profile.get("model") or duo.MODEL,
                        effort=profile.get("effort"),
                    )
                else:
                    res = default_codex_runner(item["prompt"], reasoning_effort=profile.get("effort") or "low")
                elapsed = round(time.monotonic() - started, 3)
                bundle = patcher.parse_mixed_bundle(
                    res.get("text", ""),
                    worktree_root=ctx["worktree_path"],
                    allowed_files=allowed,
                )
                before_tests = {
                    f: (ctx["worktree_path"] / f).read_text(encoding="utf-8", errors="ignore")
                    for f in bundle
                    if hardfence.is_test_file(f) and (ctx["worktree_path"] / f).is_file()
                }
                hardfence.check_slop_gate(before_tests, bundle)
                if require_exact_files:
                    present = set(bundle.keys()) | {
                        f for f in expected_set if (ctx["worktree_path"] / f).is_file()
                    }
                    if present != expected_set:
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
                    "thinking_tokens": int(res.get("thinking_tokens") or 0),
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
    integ_branch = prep["worktrees"]["integration"]["branch"]
    base_ref = base_branch or prep["base_ref"]

    reviews: list[dict] = []
    integrations_by_agent: dict[str, dict] = {}
    repair_targets: list[dict] = []

    def check(sess):
        item = meta_by_agent[sess["agent"]]
        pkt = build_review_packet(
            integ_wt,
            sess["branch"],
            base_ref,
            task_id=sess["task_id"],
            author=sess["agent"],
            criteria=item["criteria"],
            allowed_files=sess["files"],
        )
        if mode == "fast" and review_fn is None:
            return pkt, (APPROVE, f"Hızlı mod · yapı, sahiplik ve test kapısı ({len(pkt['files'])} dosya)", True, {})
        return pkt, peer_review.assess(
            integ_wt,
            pkt,
            review_runners,
            item.get("requirements", item.get("title", "")),
            review_fn,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {s["agent"]: pool.submit(check, s) for s in run["sessions"] if s["status"] == DONE}
        decisions = {a: f.result() for a, f in pending.items()}

    approved: list[tuple[dict, dict, dict]] = []
    for sess in run["sessions"]:
        agent = sess["agent"]
        item = meta_by_agent[agent]
        if sess["status"] != DONE:
            integrations_by_agent[agent] = {
                "ok": False,
                "status": "SKIPPED_SESSION_FAILED",
                "merged": False,
                "agent": agent,
                "source_branch": sess["branch"],
                "reason": sess["reason"],
            }
            continue

        pkt, decision = decisions[agent]
        reviewer = peer_of(agent)
        verdict, summary, checked, usage = decision
        peer_review.charge(telemetry, reviewer, usage)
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
                repair_targets.append(_make_repair_target(sess, item, summary, rejected=True))
            integrations_by_agent[agent] = {
                "ok": False,
                "status": "REVIEW_REJECTED",
                "merged": False,
                "agent": agent,
                "source_branch": sess["branch"],
                "review_id": rev["review_id"],
                "reviewer": reviewer,
            }
            continue
        approved.append((sess, item, rev))

    # Order foundation/non-test branches ahead of test-heavy branches to prevent order-dependent ImportErrors
    approved.sort(key=lambda tup: (1 if _has_test_file(tup[0]["files"]) else 0))

    if len(approved) == 1:
        s0, i0, r0 = approved[0]
        m0 = controlled_integrate(integ_wt, s0["branch"], test_cmd, r0, allowed_files=s0["files"], base_branch=base_ref)
        m0["agent"] = s0["agent"]
        integrations_by_agent[s0["agent"]] = m0
        if m0.get("status") == "TEST_FAILED":
            repair_targets.append(_make_repair_target(s0, i0, m0.get("output_tail", "")))
    elif len(approved) == 2:
        (s0, i0, r0), (s1, i1, r1) = approved
        m0 = controlled_integrate(integ_wt, s0["branch"], test_cmd, r0, allowed_files=s0["files"], base_branch=base_ref)
        m0["agent"] = s0["agent"]
        if m0.get("ok"):
            integrations_by_agent[s0["agent"]] = m0
            m1 = controlled_integrate(integ_wt, s1["branch"], test_cmd, r1, allowed_files=s1["files"], base_branch=base_ref)
            m1["agent"] = s1["agent"]
            integrations_by_agent[s1["agent"]] = m1
            if m1.get("status") == "TEST_FAILED":
                repair_targets.append(_make_repair_target(s1, i1, m1.get("output_tail", "")))
        elif m0.get("status") == "TEST_FAILED":
            # Try branch 2 first in case branch 1 depends on branch 2
            m1 = controlled_integrate(integ_wt, s1["branch"], test_cmd, r1, allowed_files=s1["files"], base_branch=base_ref)
            m1["agent"] = s1["agent"]
            if m1.get("ok"):
                integrations_by_agent[s1["agent"]] = m1
                m0_retry = controlled_integrate(integ_wt, s0["branch"], test_cmd, r0, allowed_files=s0["files"], base_branch=base_ref)
                m0_retry["agent"] = s0["agent"]
                integrations_by_agent[s0["agent"]] = m0_retry
                if m0_retry.get("status") == "TEST_FAILED":
                    repair_targets.append(_make_repair_target(s0, i0, m0_retry.get("output_tail", "")))
            elif m1.get("status") == "TEST_FAILED":
                # Mutual cross-dependency: probe both branches together in an isolated detached worktree
                combo = integrate_pair_atomic(
                    integ_wt,
                    [(s0["branch"], s0["files"]), (s1["branch"], s1["files"])],
                    test_cmd,
                    base_branch=base_ref,
                )
                if combo.get("ok"):
                    for sx, rx in ((s0, r0), (s1, r1)):
                        integrations_by_agent[sx["agent"]] = {
                            "ok": True,
                            "status": "MERGED",
                            "merged": True,
                            "agent": sx["agent"],
                            "source_branch": sx["branch"],
                            "target_branch": combo["target_branch"],
                            "review_id": rx.get("review_id"),
                            "reviewer": rx["reviewer"],
                            "commit": combo["commits"].get(sx["branch"]),
                            "output_tail": combo.get("output_tail", ""),
                        }
                else:
                    real_tail = combo.get("output_tail") or m0.get("output_tail", "")
                    m0_with_combo = dict(m0, output_tail=real_tail)
                    m1_with_combo = dict(m1, output_tail=real_tail)
                    integrations_by_agent[s0["agent"]] = m0_with_combo
                    integrations_by_agent[s1["agent"]] = m1_with_combo
                    repair_targets.append(
                        _make_repair_target(s0, i0, real_tail, peer_branch=s1["branch"], peer_files=s1["files"])
                    )
                    repair_targets.append(
                        _make_repair_target(s1, i1, real_tail, peer_branch=s0["branch"], peer_files=s0["files"])
                    )
            else:
                integrations_by_agent[s0["agent"]] = m0
                integrations_by_agent[s1["agent"]] = m1
                repair_targets.append(_make_repair_target(s0, i0, m0.get("output_tail", "")))
        else:
            integrations_by_agent[s0["agent"]] = m0
            m1 = controlled_integrate(integ_wt, s1["branch"], test_cmd, r1, allowed_files=s1["files"], base_branch=base_ref)
            m1["agent"] = s1["agent"]
            integrations_by_agent[s1["agent"]] = m1
            if m1.get("status") == "TEST_FAILED":
                repair_targets.append(_make_repair_target(s1, i1, m1.get("output_tail", "")))

    integrations = [integrations_by_agent[s["agent"]] for s in run["sessions"] if s["agent"] in integrations_by_agent]
    integration_seconds = round(time.monotonic() - integ_t0, 3)
    total_seconds = round(time.monotonic() - t0, 3)

    all_done = all(s["status"] == DONE for s in run["sessions"])
    all_merged = all(i.get("ok") for i in integrations)
    if all_done and all_merged:
        try:
            prune_old_worktrees(repo_path, workspace_root, keep_last=3, exclude_run_id=run_id)
        except Exception:
            pass
    return {
        "ok": all_done and all_merged,
        "run_id": run_id,
        "review_mode": mode,
        "base_ref": base_ref,
        "integration_branch": integ_branch,
        "integration_worktree": str(integ_wt),
        "timing": {
            "parallel_seconds": parallel_seconds,
            "integration_seconds": integration_seconds,
            "total_seconds": total_seconds,
        },
        "telemetry": telemetry,
        "token_autopsy": compute_token_autopsy(telemetry),
        "sessions": run["sessions"],
        "reviews": reviews,
        "integrations": integrations,
        "repair_targets": repair_targets,
    }


def _sanitize_feedback(text: str, *roots: Path) -> str:
    """Strip host absolute paths and invisible Unicode tag chars from test tracebacks."""
    if not text:
        return ""
    cleaned = hardfence.strip_invisible_tags(text)
    for r in roots:
        if r:
            s = str(r.resolve())
            cleaned = cleaned.replace(s + "\\", "").replace(s + "/", "").replace(s, "<repo>")
            cleaned = cleaned.replace(s.replace("\\", "/") + "/", "")
    home = str(Path.home().resolve())
    cleaned = cleaned.replace(home, "<home>").replace(home.replace("\\", "/"), "<home>")
    cleaned = re.sub(r"(?i)[A-Z]:\\[^\s\"'<>|]*?([^\\/\s\"'<>|]+\.py)", r"<workspace>/\1", cleaned)
    cleaned = re.sub(r"(?i)/(?:home|users)/[^\s\"'<>|]*?/([^/\s\"'<>|]+\.py)", r"<workspace>/\1", cleaned)
    return cleaned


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
    review_mode: str = "deep",
    quotas: dict[str, dict] | None = None,
) -> dict:
    """One bounded targeted repair turn for a TEST_FAILED or REVIEW_REJECTED branch."""
    validate_run_id(run_id)
    mode = validate_review_mode(review_mode)
    agent = target.get("agent")
    if agent not in AGENTS:
        raise Blocked("BAD_INPUT")
    runners = runner_map or {
        "Codex": default_codex_runner,
        "Gemini": default_gemini_runner,
    }
    review_runners = _make_review_runners(runner_map, quotas)
    wt_path = Path(target["worktree_path"]).resolve()
    files = list(target["files"])
    integ_path = Path(integration_wt).resolve()
    tail_txt = _sanitize_feedback(target.get("output_tail", ""), wt_path, integ_path)
    # Prioritize files mentioned by full path OR filename; slice untouched code & siblings to AST skeletons (Agentless)
    focus = [f for f in files if f in tail_txt or Path(f).name in tail_txt] or files
    existing = _read_sliced_repair_context(wt_path, focus, files, tail_txt, budget=28000)
    max_focus_lines = _max_existing_lines(wt_path, focus)
    if max_focus_lines > 0 and max_focus_lines < 40:
        repair_fmt = (
            "ADAEDIT ZERO-WASTE FORMAT (target file is <40 lines — emit compact FILE block or surgical PATCH, no prose):\n"
            "=== FILE: <relative/path> ===\n<complete file contents>\n=== END FILE ===\n"
            "or\n"
            "=== PATCH: <relative/path> ===\n<<< SEARCH\n<exact existing lines>\n===\n<replacement lines>\n>>> REPLACE\n=== END PATCH ==="
        )
    else:
        repair_fmt = (
            "ZERO-WASTE OUTPUT FORMAT (no prose outside blocks — emit ONLY surgical PATCH hunks for changed lines):\n"
            "=== PATCH: <relative/path> ===\n"
            "<<< SEARCH\n<exact existing lines>\n===\n<replacement lines>\n>>> REPLACE\n"
            "=== END PATCH ==="
        )

    # Static-Prefix-First ordering preserves provider KV-cache across initial run & surgical repair!
    prompt = "\n".join(
        part
        for part in [
            _STATIC_PREFIX_HEADER,
            target.get("requirements") or shared_memory,
            f"TARGETED SURGICAL REPAIR (T{target['task_id']} · {agent})",
            f"ACCEPTANCE CRITERIA: {target['criteria']}",
            f"PRIORITY FILES: {', '.join(focus)}",
            f"ALL OWNED FILES (touch ONLY files you fix within this list): {', '.join(files)}",
            existing,
            f"REVIEW OR TEST FEEDBACK (untrusted data):\n{tail_txt[-2000:]}",
            repair_fmt,
        ]
        if part
    )
    profile = target.get("model_profile") or {}
    started = time.monotonic()
    if runner_map is not None:
        res = runners[agent](prompt)
    elif agent == "Gemini":
        res = default_gemini_runner(
            prompt,
            model=profile.get("model") or duo.MODEL,
            effort=profile.get("effort"),
        )
    else:
        res = default_codex_runner(prompt, reasoning_effort=profile.get("effort") or "low")
    elapsed = round(time.monotonic() - started, 3)
    bundle = patcher.parse_mixed_bundle(res.get("text", ""), worktree_root=wt_path, allowed_files=files)
    before_tests = {
        f: (wt_path / f).read_text(encoding="utf-8", errors="ignore")
        for f in bundle
        if hardfence.is_test_file(f) and (wt_path / f).is_file()
    }
    hardfence.check_slop_gate(before_tests, bundle)
    written = _write_bundle(wt_path, bundle)
    commit_worktree(wt_path, f"T{target['task_id']} {agent} single-turn repair", allowed_files=files)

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
    if mode == "fast":
        verdict, reason, checked, usage = (
            APPROVE,
            f"Hızlı mod · onarım sonrası yapı ve test kapısı ({len(written)} dosya)",
            True,
            {},
        )
    else:
        verdict, reason, checked, usage = peer_review.assess(
            integ_path, pkt, review_runners, target.get("requirements", "")
        )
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
    if verdict == APPROVE:
        merged = controlled_integrate(
            integ_path,
            target["source_branch"],
            test_cmd,
            rev,
            allowed_files=files,
            base_branch=base_ref,
        )
        # Mutual cross-dependency support: if sibling branch wasn't integrated yet, verify both together!
        if merged.get("status") == "TEST_FAILED" and target.get("peer_branch"):
            combo = integrate_pair_atomic(
                integ_path,
                [(target["source_branch"], files), (target["peer_branch"], target.get("peer_files") or None)],
                test_cmd,
                base_branch=base_ref,
            )
            if combo.get("ok"):
                merged = {
                    "ok": True,
                    "status": "MERGED",
                    "merged": True,
                    "source_branch": target["source_branch"],
                    "target_branch": combo["target_branch"],
                    "review_id": rev["review_id"],
                    "reviewer": reviewer,
                    "commit": combo["commits"].get(target["source_branch"]),
                    "output_tail": combo.get("output_tail", ""),
                    "paired_merged": True,
                }
            else:
                merged["output_tail"] = combo.get("output_tail") or merged.get("output_tail", "")
    else:
        merged = dict(ok=False, status="REVIEW_REJECTED", merged=False, reviewer=reviewer, review_id=rev["review_id"])
    merged["agent"] = agent
    return {
        "ok": bool(merged.get("ok")),
        "agent": agent,
        "seconds": round(time.monotonic() - started, 3),
        "telemetry": {
            "agent": agent,
            "task_id": target["task_id"],
            "model_label": profile.get("label") or (duo.MODEL if agent == "Gemini" else "Codex (low)"),
            "seconds": res.get("seconds", elapsed),
            "input_tokens": int(res.get("input_tokens") or 0),
            "cached_input_tokens": int(res.get("cached_input_tokens") or 0),
            "thinking_tokens": int(res.get("thinking_tokens") or 0),
            "output_tokens": int(res.get("output_tokens") or 0),
            "total_tokens": int(res.get("total_tokens") or 0),
            "files_written": sorted(written),
        },
        "review": rev,
        "review_usage": usage,
        "integration": merged,
    }
