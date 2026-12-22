"""Cross-review ledger and controlled integration gate (Andromeda 0.9.5).

Connects wire protocol (0.9.1), isolated Git worktrees (0.9.2), parallel
sessions (0.9.3), and peer leadership/reviewer pairing (0.9.4):
- Self-review is strictly forbidden (reviewer must be peer_of(author)).
- Approvals require criteria_checked=True and are pinned to an exact commit SHA.
- Any new commit on source_branch invalidates prior approvals (STALE_REVIEW).
- Controlled integration never targets main/master/base branches and enforces:
  peer APPROVE + fresh commit match + file ownership + private-path guard +
  conflict stop + passing test command before committing to integration branch.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import re
import sqlite3
import time

from .core import Blocked
from .leadership import AGENTS, peer_of
from .wire import encode as wire_encode
from .worktree import (
    _ensure_exact_repo_root,
    _git,
    ensure_safe_path,
    file_allowed,
    integrate_branch,
    validate_run_id,
)

APPROVE = "APPROVE"
CHANGES_REQUESTED = "CHANGES_REQUESTED"
VERDICTS = frozenset({APPROVE, CHANGES_REQUESTED})
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")


def _clean_sha(sha: str) -> str:
    if not isinstance(sha, str):
        raise Blocked("BAD_INPUT")
    val = sha.strip().lower()
    if not _SHA_RE.fullmatch(val):
        raise Blocked("BAD_INPUT")
    return val


def _clean_summary(text: str, limit: int = 400) -> str:
    if not isinstance(text, str):
        raise Blocked("BAD_INPUT")
    s = " ".join(text.strip().split())
    if not s or len(s) > limit or "\0" in s:
        raise Blocked("BAD_INPUT")
    return s


def validate_review_record(
    *,
    task_id: int,
    author: str,
    reviewer: str,
    source_branch: str,
    commit_sha: str,
    verdict: str,
    summary: str,
    criteria_checked: bool,
) -> dict:
    if type(task_id) is not int or not (1 <= task_id <= 500):
        raise Blocked("BAD_INPUT")
    if author not in AGENTS or reviewer not in AGENTS:
        raise Blocked("BAD_INPUT")
    if reviewer == author:
        raise Blocked("SELF_REVIEW_FORBIDDEN")
    if not isinstance(source_branch, str) or not source_branch.strip() or source_branch.startswith("-"):
        raise Blocked("BAD_INPUT")
    clean_sha = _clean_sha(commit_sha)
    if verdict not in VERDICTS:
        raise Blocked("BAD_INPUT")
    if type(criteria_checked) is not bool:
        raise Blocked("BAD_INPUT")
    if verdict == APPROVE and not criteria_checked:
        raise Blocked("CRITERIA_UNCHECKED")
    clean_sum = _clean_summary(summary)
    wire_op = "READY" if verdict == APPROVE else "BLOCK"
    wire_body = clean_sum[:240].strip()
    wire_line = wire_encode(task_id, wire_op, [], wire_body)
    return {
        "task_id": task_id,
        "author": author,
        "reviewer": reviewer,
        "source_branch": source_branch.strip(),
        "commit_sha": clean_sha,
        "verdict": verdict,
        "criteria_checked": criteria_checked,
        "summary": clean_sum,
        "wire_line": wire_line,
    }


def build_review_packet(
    repo_or_wt: str | Path,
    source_branch: str,
    base_ref: str,
    *,
    task_id: int,
    author: str,
    criteria: str,
    allowed_files: list[str] | None = None,
    refs: list[str] | None = None,
) -> dict:
    """Build a read-only compact review packet for the peer engineer."""
    root = _ensure_exact_repo_root(repo_or_wt)
    if type(task_id) is not int or not (1 <= task_id <= 500):
        raise Blocked("BAD_INPUT")
    if author not in AGENTS:
        raise Blocked("BAD_INPUT")
    if not isinstance(source_branch, str) or not source_branch.strip() or source_branch.startswith("-"):
        raise Blocked("BAD_INPUT")
    if not isinstance(base_ref, str) or not base_ref.strip() or base_ref.startswith("-"):
        raise Blocked("BAD_INPUT")
    clean_criteria = _clean_summary(criteria, limit=800)

    head_res = _git(root, "rev-parse", "--verify", f"refs/heads/{source_branch}")
    if head_res.returncode != 0 or not head_res.stdout.strip():
        raise Blocked("BRANCH_NOT_FOUND")
    commit_sha = head_res.stdout.strip()

    mb_res = _git(root, "merge-base", base_ref, source_branch)
    if mb_res.returncode != 0 or not mb_res.stdout.strip():
        raise Blocked("GIT_NO_MERGE_BASE")
    merge_base = mb_res.stdout.strip()

    diff_res = _git(root, "diff", "--name-only", f"{merge_base}..{source_branch}")
    if diff_res.returncode != 0:
        raise Blocked("GIT_DIFF_FAILED")
    files = [p for p in diff_res.stdout.splitlines() if p]
    for path in files:
        norm = ensure_safe_path(path)
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")

    stat_res = _git(root, "diff", "--stat", f"{merge_base}..{source_branch}")
    diff_stat = stat_res.stdout.strip()[:1200] if stat_res.returncode == 0 else ""

    reviewer = peer_of(author)
    short_sha = commit_sha[:8]
    note = f"{source_branch}@{short_sha} ({len(files)} dosya)"
    wire_line = wire_encode(task_id, "REVIEW", refs or [], note[:240])
    return {
        "task_id": task_id,
        "author": author,
        "reviewer": reviewer,
        "source_branch": source_branch,
        "base_ref": base_ref,
        "commit_sha": commit_sha,
        "short_sha": short_sha,
        "files": files,
        "diff_stat": diff_stat,
        "criteria": clean_criteria,
        "wire_line": wire_line,
    }


class ReviewLedger:
    """SQLite-backed local cross-review ledger."""

    def __init__(self, state_root: str | Path):
        self.root = Path(state_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "reviews.db"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    task_id INTEGER NOT NULL,
                    author TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    criteria_checked INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    wire_line TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_reviews_lookup ON reviews(run_id, task_id, source_branch)"
            )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "review_id": f"R{row['id']}",
            "run_id": row["run_id"],
            "task_id": row["task_id"],
            "author": row["author"],
            "reviewer": row["reviewer"],
            "source_branch": row["source_branch"],
            "commit_sha": row["commit_sha"],
            "verdict": row["verdict"],
            "criteria_checked": bool(row["criteria_checked"]),
            "summary": row["summary"],
            "wire_line": row["wire_line"],
            "created_at": row["created_at"],
        }

    def record_review(
        self,
        run_id: str,
        *,
        task_id: int,
        author: str,
        reviewer: str,
        source_branch: str,
        commit_sha: str,
        verdict: str,
        summary: str,
        criteria_checked: bool,
        now: float | None = None,
    ) -> dict:
        validate_run_id(run_id)
        rec = validate_review_record(
            task_id=task_id,
            author=author,
            reviewer=reviewer,
            source_branch=source_branch,
            commit_sha=commit_sha,
            verdict=verdict,
            summary=summary,
            criteria_checked=criteria_checked,
        )
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                """
                INSERT INTO reviews (
                    run_id, task_id, author, reviewer, source_branch, commit_sha,
                    verdict, criteria_checked, summary, wire_line, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    rec["task_id"],
                    rec["author"],
                    rec["reviewer"],
                    rec["source_branch"],
                    rec["commit_sha"],
                    rec["verdict"],
                    1 if rec["criteria_checked"] else 0,
                    rec["summary"],
                    rec["wire_line"],
                    ts,
                ),
            )
            row = db.execute("SELECT * FROM reviews WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_dict(row)

    def latest_review(self, run_id: str, task_id: int, source_branch: str) -> dict | None:
        validate_run_id(run_id)
        with closing(self._connect()) as db:
            row = db.execute(
                """
                SELECT * FROM reviews
                WHERE run_id = ? AND task_id = ? AND source_branch = ?
                ORDER BY id DESC LIMIT 1
                """,
                (run_id, task_id, source_branch),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_reviews(self, run_id: str | None = None) -> list[dict]:
        if run_id is not None:
            validate_run_id(run_id)
            with closing(self._connect()) as db:
                rows = db.execute(
                    "SELECT * FROM reviews WHERE run_id = ? ORDER BY id ASC",
                    (run_id,),
                ).fetchall()
        else:
            with closing(self._connect()) as db:
                rows = db.execute("SELECT * FROM reviews ORDER BY id ASC").fetchall()
        return [self._row_to_dict(r) for r in rows]


def verify_review_for_branch(repo_or_wt: str | Path, source_branch: str, review: dict | None) -> dict:
    """Ensure a peer review approves the EXACT current commit of source_branch."""
    if not isinstance(review, dict):
        raise Blocked("REVIEW_REQUIRED")
    root = _ensure_exact_repo_root(repo_or_wt)
    validated = validate_review_record(
        task_id=review.get("task_id"),
        author=review.get("author"),
        reviewer=review.get("reviewer"),
        source_branch=review.get("source_branch"),
        commit_sha=review.get("commit_sha"),
        verdict=review.get("verdict"),
        summary=review.get("summary"),
        criteria_checked=review.get("criteria_checked"),
    )
    if validated["source_branch"] != source_branch:
        raise Blocked("REVIEW_BRANCH_MISMATCH")
    if validated["verdict"] != APPROVE:
        raise Blocked("REVIEW_NOT_APPROVED")

    branch_res = _git(root, "rev-parse", "--verify", f"refs/heads/{source_branch}")
    if branch_res.returncode != 0 or not branch_res.stdout.strip():
        raise Blocked("BRANCH_NOT_FOUND")
    current_full_sha = branch_res.stdout.strip().lower()

    rev_res = _git(root, "rev-parse", "--verify", f"{validated['commit_sha']}^{{commit}}")
    if rev_res.returncode != 0 or rev_res.stdout.strip().lower() != current_full_sha:
        raise Blocked("STALE_REVIEW")

    return {
        **validated,
        "review_id": review.get("review_id"),
        "current_commit": current_full_sha,
    }


def controlled_integrate(
    integration_wt: str | Path,
    source_branch: str,
    test_cmd: list[str] | tuple[str, ...],
    review: dict | None,
    *,
    allowed_files: list[str] | None = None,
    base_branch: str | None = None,
    timeout: int = 60,
) -> dict:
    """Integrate source_branch ONLY after verified peer approval and passing tests."""
    checked = verify_review_for_branch(integration_wt, source_branch, review)
    res = integrate_branch(
        integration_wt,
        source_branch,
        test_cmd,
        allowed_files=allowed_files,
        base_branch=base_branch,
        timeout=timeout,
    )
    wire_op = "DONE" if res["ok"] else "BLOCK"
    wire_note = f"{res['status']} · {checked['reviewer']} onayı"
    res.update(
        review_id=checked.get("review_id"),
        author=checked["author"],
        reviewer=checked["reviewer"],
        reviewed_commit=checked["current_commit"][:8],
        wire_line=wire_encode(checked["task_id"], wire_op, [], wire_note[:240]),
    )
    return res
