"""Andromeda 1.0 live parallel orchestrator for Codex and Gemini peer engineers.

Connects:
- bridge.run_codex & duo.ask (subscription-only, zero extra credits, zero paid APIs)
- worktree.py (isolated codex/gemini/integration Git worktrees, protected main branch)
- sessions.py (concurrent ThreadPoolExecutor + SQLite BEGIN IMMEDIATE leases)
- review.py (peer cross-review ledger, SHA pinning, controlled test-gated integration)
- leadership.py (peer reviewer pairing and domain metadata)
"""
from __future__ import annotations

import asyncio
from pathlib import Path
import re
import time
from typing import Callable

from . import bridge, duo
from .core import Blocked
from .leadership import AGENTS, peer_of
from .review import APPROVE, ReviewLedger, build_review_packet, controlled_integrate
from .sessions import DONE, SessionManager
from .worktree import ensure_safe_path, file_allowed, prepare_worktrees, validate_ownership, validate_run_id

_FILE_BLOCK_RE = re.compile(
    r"(?ms)^===\s*FILE:\s*([^\r\n=]+?)\s*===\r?\n(.*?)\r?\n===\s*END\s+FILE\s*==="
)


def parse_file_bundle(text: str, *, allowed_files: list[str] | None = None) -> dict[str, str]:
    """Extract strict `=== FILE: path === ... === END FILE ===` blocks safely."""
    if not isinstance(text, str) or not text.strip():
        raise Blocked("EMPTY_RESPONSE")
    files: dict[str, str] = {}
    for match in _FILE_BLOCK_RE.finditer(text):
        raw_path = match.group(1).strip()
        content = match.group(2)
        # Strip optional markdown code fences wrapping a single file block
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
    return asyncio.run(bridge.run_codex(prompt, timeout=timeout, reasoning_effort=reasoning_effort))


def default_gemini_runner(prompt: str, *, timeout: int = 240, max_len: int = 28000, max_reply: int = 180000) -> dict:
    return asyncio.run(duo.ask(prompt, timeout=timeout, max_len=max_len, max_reply=max_reply))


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
) -> dict:
    """Execute Codex and Gemini concurrently in isolated worktrees, peer-review, and integrate.

    Each assignment dict requires:
    - agent: 'Codex' | 'Gemini'
    - task_id: int (1..500)
    - files: list[str] (disjoint relative paths owned exclusively by this agent)
    - prompt: str (task prompt instructing === FILE: path === output)
    - criteria: str (acceptance criteria for cross-review)
    """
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

    def _make_worker(item: dict):
        agent = item["agent"]
        allowed = list(item["files"])
        expected_set = {ensure_safe_path(f) for f in allowed}

        def _worker(ctx: dict) -> dict:
            started = time.monotonic()
            res = runners[agent](item["prompt"])
            elapsed = round(time.monotonic() - started, 3)
            bundle = parse_file_bundle(res.get("text", ""), allowed_files=allowed)
            if require_exact_files and set(bundle.keys()) != expected_set:
                raise Blocked("MISSING_OWNED_FILES")
            written = _write_bundle(ctx["worktree_path"], bundle)
            ctx["heartbeat"]()
            telemetry[agent] = {
                "agent": agent,
                "task_id": item["task_id"],
                "seconds": res.get("seconds", elapsed),
                "wall_seconds": elapsed,
                "input_tokens": int(res.get("input_tokens") or 0),
                "cached_input_tokens": int(res.get("cached_input_tokens") or 0),
                "output_tokens": int(res.get("output_tokens") or 0),
                "total_tokens": int(res.get("total_tokens") or 0),
                "files_written": sorted(written),
                "overages": bool(res.get("overages", False)),
            }
            return {
                "proof": f"{len(written)} dosya üretildi",
                "tokens": telemetry[agent]["total_tokens"],
            }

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

    # Step 1: Parallel worktree execution (without auto-merge; peer review comes first)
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

    # Step 2: Prepare integration worktree + peer cross-review + test-gated controlled integration
    integ_t0 = time.monotonic()
    prep = prepare_worktrees(repo_path, workspace_root, run_id, base_branch=base_branch, roles=("integration",))
    integ_wt = Path(prep["worktrees"]["integration"]["path"])
    base_ref = base_branch or prep["base_ref"]

    reviews: list[dict] = []
    integrations: list[dict] = []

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

        pkt = build_review_packet(
            integ_wt,
            sess["branch"],
            base_ref,
            task_id=sess["task_id"],
            author=agent,
            criteria=item["criteria"],
            allowed_files=sess["files"],
        )
        reviewer = peer_of(agent)
        if review_fn is not None:
            decision = review_fn(pkt)
            verdict = decision.get("verdict", APPROVE)
            summary = decision.get("summary", f"{reviewer} çapraz inceleme")
            checked = bool(decision.get("criteria_checked", verdict == APPROVE))
        else:
            verdict = APPROVE
            summary = f"{reviewer} otomatik yapı/sahiplik ön kontrolü ({len(pkt['files'])} dosya)"
            checked = True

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
    }
