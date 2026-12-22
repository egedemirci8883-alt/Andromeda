"""Local parallel session coordinator for isolated Codex and Gemini worktrees.

Guarantees:
- Codex and Gemini can run concurrently in separate Git worktrees for the same run.
- At most one ACTIVE session per (run_id, agent) enforced atomically in SQLite.
- Disjoint file ownership enforced across all ACTIVE sessions in a run.
- Private/local-state files are blocked before launch, on commit, and on integration.
- Crashed or stalled sessions can be recovered via lease expiry without deleting
  or overwriting dirty worktree files.
- Optional post-run integration targets only the isolated integration branch and
  never merges into main/master/base branches or without passing tests.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import time
from typing import Callable

from .core import Blocked
from .worktree import (
    AGENTS,
    commit_worktree,
    ensure_safe_path,
    integrate_branch,
    prepare_worktrees,
    validate_ownership,
    validate_run_id,
)

ACTIVE = "ACTIVE"
DONE = "DONE"
FAILED = "FAILED"
ABORTED = "ABORTED"
CLOSED_STATES = frozenset({DONE, FAILED, ABORTED})


def _clean_files(files: list[str] | None) -> list[str]:
    if files is None:
        return []
    if not isinstance(files, list) or len(files) > 40:
        raise Blocked("BAD_INPUT")
    out: list[str] = []
    seen: set[str] = set()
    for raw in files:
        norm = ensure_safe_path(raw)
        key = norm.casefold()
        if key not in seen:
            seen.add(key)
            out.append(norm)
    return out


def _clean_text(value: str | None, limit: int = 300) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise Blocked("BAD_INPUT")
    return value.strip()


class SessionManager:
    """SQLite-backed local session registry coordinated with Git worktrees."""

    def __init__(self, state_root: str | Path):
        self.root = Path(state_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "sessions.db"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    task_id INTEGER NOT NULL,
                    branch TEXT NOT NULL,
                    worktree_path TEXT NOT NULL,
                    files_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    token TEXT NOT NULL,
                    lease_sec INTEGER NOT NULL,
                    started_at REAL NOT NULL,
                    heartbeat_at REAL NOT NULL,
                    ended_at REAL,
                    duration_ms INTEGER,
                    commit_sha TEXT,
                    reason TEXT,
                    proof TEXT,
                    tokens INTEGER
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_run_status ON sessions(run_id, status)"
            )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row, *, include_token: bool = False) -> dict:
        item = {
            "id": row["id"],
            "session_id": f"S{row['id']}",
            "run_id": row["run_id"],
            "agent": row["agent"],
            "task_id": row["task_id"],
            "branch": row["branch"],
            "worktree_path": row["worktree_path"],
            "files": json.loads(row["files_json"]),
            "status": row["status"],
            "lease_sec": row["lease_sec"],
            "started_at": row["started_at"],
            "heartbeat_at": row["heartbeat_at"],
            "ended_at": row["ended_at"],
            "duration_ms": row["duration_ms"],
            "commit_sha": row["commit_sha"],
            "reason": row["reason"],
            "proof": row["proof"],
            "tokens": row["tokens"],
        }
        if include_token:
            item["token"] = row["token"]
        return item

    def open_session(
        self,
        repo_path: str | Path,
        workspace_root: str | Path,
        run_id: str,
        agent: str,
        task_id: int,
        files: list[str],
        *,
        base_branch: str | None = None,
        lease_sec: int = 900,
        require_clean: bool = True,
        now: float | None = None,
    ) -> dict:
        validate_run_id(run_id)
        if agent not in AGENTS:
            raise Blocked("BAD_INPUT")
        if type(task_id) is not int or not (1 <= task_id <= 500):
            raise Blocked("BAD_INPUT")
        if type(lease_sec) is not int or not (10 <= lease_sec <= 7200):
            raise Blocked("BAD_INPUT")
        norm_files = _clean_files(files)
        ts = time.time() if now is None else float(now)

        # First validate concurrency & ownership constraints in SQLite before touching Git
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT * FROM sessions WHERE run_id = ? AND status = ?",
                (run_id, ACTIVE),
            ).fetchall()
            claims: dict[str, list[str]] = {"Codex": [], "Gemini": []}
            for r in rows:
                if r["agent"] == agent:
                    raise Blocked("AGENT_BUSY")
                claims[r["agent"]].extend(json.loads(r["files_json"]))
            claims[agent].extend(norm_files)
            validate_ownership(claims)

        # Prepare isolated worktree for this agent (and integration branch if needed)
        role = agent.lower()
        prep = prepare_worktrees(
            repo_path,
            workspace_root,
            run_id,
            base_branch=base_branch,
            roles=(role,),
            require_clean=require_clean,
        )
        wt = prep["worktrees"][role]
        token = secrets.token_urlsafe(18)

        # Re-check atomically inside BEGIN IMMEDIATE so concurrent openers cannot race
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT * FROM sessions WHERE run_id = ? AND status = ?",
                (run_id, ACTIVE),
            ).fetchall()
            claims = {"Codex": [], "Gemini": []}
            for r in rows:
                if r["agent"] == agent:
                    raise Blocked("AGENT_BUSY")
                claims[r["agent"]].extend(json.loads(r["files_json"]))
            claims[agent].extend(norm_files)
            validate_ownership(claims)

            cur = db.execute(
                """
                INSERT INTO sessions (
                    run_id, agent, task_id, branch, worktree_path, files_json,
                    status, token, lease_sec, started_at, heartbeat_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    agent,
                    task_id,
                    wt["branch"],
                    wt["path"],
                    json.dumps(norm_files, ensure_ascii=False),
                    ACTIVE,
                    token,
                    lease_sec,
                    ts,
                    ts,
                ),
            )
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_dict(row, include_token=True)

    def heartbeat(self, session_id: int, token: str, *, now: float | None = None) -> dict:
        if type(session_id) is not int or session_id < 1 or not isinstance(token, str) or not token:
            raise Blocked("BAD_INPUT")
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                raise Blocked("NOT_FOUND")
            if row["status"] != ACTIVE:
                raise Blocked("SESSION_CLOSED")
            if not secrets.compare_digest(row["token"], token):
                raise Blocked("BAD_TOKEN")
            db.execute("UPDATE sessions SET heartbeat_at = ? WHERE id = ?", (ts, session_id))
            updated = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            return self._row_to_dict(updated)

    def close_session(
        self,
        session_id: int,
        token: str,
        status: str,
        *,
        commit_message: str | None = None,
        proof: str | None = None,
        reason: str | None = None,
        tokens: int | None = None,
        now: float | None = None,
    ) -> dict:
        if type(session_id) is not int or session_id < 1 or not isinstance(token, str) or not token:
            raise Blocked("BAD_INPUT")
        if status not in CLOSED_STATES:
            raise Blocked("BAD_INPUT")
        if tokens is not None and (type(tokens) is not int or tokens < 0):
            raise Blocked("BAD_INPUT")
        clean_proof = _clean_text(proof, 500)
        clean_reason = _clean_text(reason, 200)
        ts = time.time() if now is None else float(now)

        # Read session first to validate token and optionally commit changes before closing
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise Blocked("NOT_FOUND")
        if row["status"] != ACTIVE:
            raise Blocked("SESSION_CLOSED")
        if not secrets.compare_digest(row["token"], token):
            raise Blocked("BAD_TOKEN")

        commit_sha: str | None = None
        if status == DONE and commit_message is not None:
            allowed = json.loads(row["files_json"])
            c_res = commit_worktree(
                row["worktree_path"],
                commit_message,
                allowed_files=allowed if allowed else None,
            )
            commit_sha = c_res.get("commit")

        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cur_row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not cur_row:
                raise Blocked("NOT_FOUND")
            if cur_row["status"] != ACTIVE:
                raise Blocked("SESSION_CLOSED")
            if not secrets.compare_digest(cur_row["token"], token):
                raise Blocked("BAD_TOKEN")
            duration_ms = max(0, int(round((ts - float(cur_row["started_at"])) * 1000)))
            db.execute(
                """
                UPDATE sessions
                SET status = ?, ended_at = ?, duration_ms = ?, commit_sha = ?, reason = ?, proof = ?, tokens = ?
                WHERE id = ?
                """,
                (status, ts, duration_ms, commit_sha, clean_reason or None, clean_proof or None, tokens, session_id),
            )
            final = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            return self._row_to_dict(final)

    def recover_stale(self, run_id: str | None = None, *, now: float | None = None) -> list[dict]:
        if run_id is not None:
            validate_run_id(run_id)
        ts = time.time() if now is None else float(now)
        recovered: list[dict] = []
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if run_id is not None:
                rows = db.execute(
                    "SELECT * FROM sessions WHERE run_id = ? AND status = ?",
                    (run_id, ACTIVE),
                ).fetchall()
            else:
                rows = db.execute("SELECT * FROM sessions WHERE status = ?", (ACTIVE,)).fetchall()
            for r in rows:
                if ts - float(r["heartbeat_at"]) > int(r["lease_sec"]):
                    duration_ms = max(0, int(round((ts - float(r["started_at"])) * 1000)))
                    db.execute(
                        """
                        UPDATE sessions
                        SET status = ?, ended_at = ?, duration_ms = ?, reason = ?
                        WHERE id = ?
                        """,
                        (ABORTED, ts, duration_ms, "LEASE_EXPIRED", r["id"]),
                    )
                    updated = db.execute("SELECT * FROM sessions WHERE id = ?", (r["id"],)).fetchone()
                    recovered.append(self._row_to_dict(updated))
        return recovered

    def list_sessions(self, run_id: str | None = None, *, status: str | None = None) -> list[dict]:
        if run_id is not None:
            validate_run_id(run_id)
        if status is not None and status not in (ACTIVE, *CLOSED_STATES):
            raise Blocked("BAD_INPUT")
        clauses: list[str] = []
        params: list[object] = []
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with closing(self._connect()) as db:
            rows = db.execute(f"SELECT * FROM sessions {where} ORDER BY id ASC", params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def run_parallel(
        self,
        repo_path: str | Path,
        workspace_root: str | Path,
        run_id: str,
        assignments: list[dict],
        *,
        base_branch: str | None = None,
        integrate: bool = False,
        test_cmd: list[str] | tuple[str, ...] | None = None,
        lease_sec: int = 900,
    ) -> dict:
        """Run isolated Codex/Gemini assignments concurrently in separate worktrees.

        Each assignment dict must contain:
        - agent: 'Codex' or 'Gemini' (unique per call)
        - task_id: int (1..500)
        - files: list[str] (disjoint, non-private relative paths)
        - worker: Callable[[dict], dict | None]
        - commit_message: optional str (default 'T<task_id> <agent>')
        """
        validate_run_id(run_id)
        if not isinstance(assignments, list) or not (1 <= len(assignments) <= len(AGENTS)):
            raise Blocked("BAD_INPUT")
        if integrate and (not isinstance(test_cmd, (list, tuple)) or not test_cmd):
            raise Blocked("TEST_REQUIRED")

        # Validate all assignments and file ownership upfront before creating any worktree or thread
        seen_agents: set[str] = set()
        claims: dict[str, list[str]] = {"Codex": [], "Gemini": []}
        normalized: list[dict] = []
        for item in assignments:
            if not isinstance(item, dict):
                raise Blocked("BAD_INPUT")
            agent = item.get("agent")
            task_id = item.get("task_id")
            worker = item.get("worker")
            if agent not in AGENTS or agent in seen_agents:
                raise Blocked("BAD_INPUT")
            if type(task_id) is not int or not (1 <= task_id <= 500):
                raise Blocked("BAD_INPUT")
            if not callable(worker):
                raise Blocked("BAD_INPUT")
            files = _clean_files(item.get("files", []))
            msg = item.get("commit_message")
            if msg is not None:
                msg = _clean_text(msg, 240)
                if not msg:
                    raise Blocked("BAD_INPUT")
            else:
                msg = f"T{task_id} {agent}"
            seen_agents.add(agent)
            claims[agent].extend(files)
            normalized.append(
                {
                    "agent": agent,
                    "task_id": task_id,
                    "files": files,
                    "worker": worker,
                    "commit_message": msg,
                }
            )
        validate_ownership(claims)

        # Prepare all needed worktrees upfront from main repo cleanly
        roles = tuple(item["agent"].lower() for item in normalized) + (("integration",) if integrate else ())
        prep = prepare_worktrees(
            repo_path,
            workspace_root,
            run_id,
            base_branch=base_branch,
            roles=roles,
            require_clean=True,
        )

        # Open SQLite session leases for all workers before starting parallel threads
        opened: list[tuple[dict, dict]] = []
        try:
            for item in normalized:
                sess = self.open_session(
                    repo_path,
                    workspace_root,
                    run_id,
                    item["agent"],
                    item["task_id"],
                    item["files"],
                    base_branch=base_branch,
                    lease_sec=lease_sec,
                    require_clean=True,
                )
                opened.append((item, sess))
        except Exception:
            for _, sess in opened:
                try:
                    self.close_session(sess["id"], sess["token"], ABORTED, reason="OPEN_ROLLBACK")
                except Blocked:
                    pass
            raise

        def _exec(pair: tuple[dict, dict]) -> dict:
            item, sess = pair
            ctx = {
                "id": sess["id"],
                "session_id": sess["session_id"],
                "run_id": run_id,
                "agent": sess["agent"],
                "task_id": sess["task_id"],
                "worktree_path": Path(sess["worktree_path"]),
                "branch": sess["branch"],
                "files": list(sess["files"]),
                "heartbeat": lambda: self.heartbeat(sess["id"], sess["token"]),
            }
            try:
                out = item["worker"](ctx) or {}
                if not isinstance(out, dict):
                    raise Blocked("BAD_WORKER_RESULT")
                proof = out.get("proof")
                tokens = out.get("tokens")
                return self.close_session(
                    sess["id"],
                    sess["token"],
                    DONE,
                    commit_message=item["commit_message"],
                    proof=proof,
                    tokens=tokens,
                )
            except Blocked as exc:
                return self.close_session(sess["id"], sess["token"], FAILED, reason=str(exc))
            except Exception as exc:
                return self.close_session(sess["id"], sess["token"], FAILED, reason=type(exc).__name__)

        with ThreadPoolExecutor(max_workers=len(opened)) as pool:
            results = list(pool.map(_exec, opened))

        integrations: list[dict] = []
        if integrate:
            integ_wt = prep["worktrees"]["integration"]["path"]
            for sess in results:
                if sess["status"] != DONE:
                    integrations.append(
                        {
                            "ok": False,
                            "status": "SKIPPED_SESSION_FAILED",
                            "merged": False,
                            "agent": sess["agent"],
                            "source_branch": sess["branch"],
                            "reason": sess["reason"],
                        }
                    )
                    continue
                res = integrate_branch(
                    integ_wt,
                    sess["branch"],
                    test_cmd,
                    allowed_files=sess["files"] if sess["files"] else None,
                    base_branch=base_branch or prep["base_ref"],
                )
                res["agent"] = sess["agent"]
                integrations.append(res)

        all_done = all(s["status"] == DONE for s in results)
        all_merged = all(i.get("ok") for i in integrations) if integrate else True
        return {
            "ok": all_done and all_merged,
            "run_id": run_id,
            "base_ref": prep["base_ref"],
            "sessions": results,
            "integrations": integrations,
        }
