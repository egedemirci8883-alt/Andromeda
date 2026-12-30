"""Local Git worktree isolation for Codex, Gemini, and integration branches.

Safety invariants:
- Local Git only: never push, pull, fetch, force, reset --hard, clean, or delete branches.
- Exact repo root verification: never absorb a parent directory repository.
- Private/local-state files are never claimed, staged, committed, or merged.
- No two agents may own the same or overlapping file paths.
- Dirty working trees are always preserved untouched.
- Integration never targets main/master/base branches, stops on conflict, and
  aborts the merge unless the test command passes.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from .bridge import clean_env
from .core import Blocked, STATE
from .hardfence import distill_test_output

AGENTS = ("Codex", "Gemini")
ROLES = ("codex", "gemini", "integration")
PROTECTED_BRANCHES = frozenset({"main", "master"})

_RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_BAD_CATS = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})
_PRIVATE_DIRS = frozenset({
    ".state",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".codex",
    ".gemini",
})
_PRIVATE_FILES = frozenset({
    "credentials.json",
    "secrets.json",
    "secret.json",
    "token.json",
    "auth.json",
    "cookies.txt",
    "studio.db",
    "jobs.db",
})
_PRIVATE_PREFIXES = (".env", "id_rsa", "id_ed25519", "id_ecdsa")
_PRIVATE_SUFFIXES = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".db-journal",
    ".sqlite",
    ".sqlite3",
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".jks",
    ".log",
    ".pyc",
    ".pyo",
    ".pyd",
    ".secret",
    ".secrets",
)


def _norm_fs(path: str | Path) -> str:
    return os.path.normcase(str(Path(path).resolve()))


def _is_within(child: str | Path, parent: str | Path) -> bool:
    c = _norm_fs(child)
    p = _norm_fs(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:
        return False


def _hidden_subprocess_kwargs() -> dict:
    kw: dict = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kw["creationflags"] = flags
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        kw["startupinfo"] = si
    return kw


def _git(cwd: str | Path, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-c", "core.quotepath=false", *args]
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            **_hidden_subprocess_kwargs(),
        )
    except FileNotFoundError:
        raise Blocked("GIT_NOT_FOUND") from None
    except subprocess.TimeoutExpired:
        raise Blocked("GIT_TIMEOUT") from None


def _git_identity_args(cwd: str | Path) -> list[str]:
    name = _git(cwd, "config", "--get", "user.name")
    email = _git(cwd, "config", "--get", "user.email")
    extra: list[str] = []
    if name.returncode != 0 or not name.stdout.strip():
        extra.extend(["-c", "user.name=Andromeda Local"])
    if email.returncode != 0 or not email.stdout.strip():
        extra.extend(["-c", "user.email=andromeda@local.invalid"])
    return extra


def validate_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise Blocked("BAD_RUN_ID")
    return run_id


def normalize_relpath(raw: str) -> str:
    if not isinstance(raw, str):
        raise Blocked("BAD_PATH")
    text = raw.strip()
    if not text or len(text) > 240 or "\0" in text:
        raise Blocked("BAD_PATH")
    if any(unicodedata.category(c) in _BAD_CATS for c in text):
        raise Blocked("BAD_PATH")
    if text.startswith(("/", "\\")) or ":" in text or text.endswith(("/", "\\")):
        raise Blocked("BAD_PATH")
    posix = text.replace("\\", "/")
    if "//" in posix:
        raise Blocked("BAD_PATH")
    parts = posix.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise Blocked("BAD_PATH")
    return "/".join(parts)


def is_private_path(rel_path: str) -> bool:
    norm = normalize_relpath(rel_path)
    parts = [p.casefold() for p in norm.split("/")]
    for part in parts:
        if part in _PRIVATE_DIRS:
            return True
    name = parts[-1]
    if name in _PRIVATE_FILES:
        return True
    if any(name == pref or name.startswith(pref + ".") or name.startswith(pref + "_") for pref in _PRIVATE_PREFIXES):
        return True
    if any(name.endswith(suf) for suf in _PRIVATE_SUFFIXES):
        return True
    return False


def ensure_safe_path(raw: str) -> str:
    norm = normalize_relpath(raw)
    if is_private_path(norm):
        raise Blocked("PRIVATE_PATH")
    return norm


def _paths_overlap(a: str, b: str) -> bool:
    ak = a.casefold()
    bk = b.casefold()
    return ak == bk or ak.startswith(bk + "/") or bk.startswith(ak + "/")


def validate_ownership(claims: dict[str, list[str]]) -> dict[str, list[str]]:
    if not isinstance(claims, dict):
        raise Blocked("BAD_INPUT")
    cleaned: dict[str, list[str]] = {}
    seen_all: list[tuple[str, str]] = []
    for owner, paths in claims.items():
        if owner not in AGENTS or not isinstance(paths, list):
            raise Blocked("BAD_INPUT")
        owner_list: list[str] = []
        owner_keys: set[str] = set()
        for raw in paths:
            norm = ensure_safe_path(raw)
            key = norm.casefold()
            if key in owner_keys:
                continue
            for other_owner, other_path in seen_all:
                if other_owner != owner and _paths_overlap(norm, other_path):
                    raise Blocked("FILE_OWNERSHIP_CONFLICT")
            owner_keys.add(key)
            owner_list.append(norm)
            seen_all.append((owner, norm))
        cleaned[owner] = owner_list
    return cleaned


def file_allowed(rel_path: str, owned_paths: list[str]) -> bool:
    norm = normalize_relpath(rel_path)
    nk = norm.casefold()
    for owned in owned_paths:
        ok = normalize_relpath(owned).casefold()
        if nk == ok or nk.startswith(ok + "/"):
            return True
    return False


def _parse_porcelain_status(stdout: str) -> tuple[list[str], list[str]]:
    tracked_dirty: list[str] = []
    untracked: list[str] = []
    for line in stdout.splitlines():
        if len(line) < 4:
            continue
        code = line[:2]
        entry = line[3:]
        if " -> " in entry and code != "??":
            parts = entry.split(" -> ", 1)
            for p in parts:
                tracked_dirty.append(p.strip('"'))
            continue
        path = entry.strip('"')
        if code == "??":
            untracked.append(path)
        else:
            tracked_dirty.append(path)
    return tracked_dirty, untracked


def _parse_worktrees(stdout: str) -> list[dict[str, str | bool | None]]:
    items: list[dict[str, str | bool | None]] = []
    current: dict[str, str | bool | None] = {}
    for line in stdout.splitlines():
        if not line.strip():
            if current:
                items.append(current)
                current = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            current = {"path": str(Path(val).resolve()), "head": None, "branch": None, "detached": False, "bare": False}
        elif key == "HEAD":
            current["head"] = val.strip()
        elif key == "branch":
            ref = val.strip()
            current["branch"] = ref.removeprefix("refs/heads/")
        elif key in ("detached", "bare"):
            current[key] = True
    if current:
        items.append(current)
    return items


def _ensure_exact_repo_root(repo_path: str | Path) -> Path:
    target = Path(repo_path)
    if not target.exists() or not target.is_dir():
        raise Blocked("GIT_REPO_INVALID")
    resolved = target.resolve()
    top = _git(resolved, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not top.stdout.strip():
        raise Blocked("GIT_NOT_REPO")
    if _norm_fs(top.stdout.strip()) != _norm_fs(resolved):
        raise Blocked("GIT_PARENT_REPO")
    return resolved


def inspect_repo(repo_path: str | Path) -> dict:
    root = _ensure_exact_repo_root(repo_path)
    head_res = _git(root, "rev-parse", "--verify", "HEAD")
    if head_res.returncode != 0:
        raise Blocked("GIT_NO_HEAD")
    short_head = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    sym = _git(root, "symbolic-ref", "--short", "HEAD")
    branch = sym.stdout.strip() if sym.returncode == 0 else None

    status_res = _git(root, "status", "--porcelain=v1", "-uall")
    if status_res.returncode != 0:
        raise Blocked("GIT_STATUS_FAILED")
    tracked_dirty, untracked = _parse_porcelain_status(status_res.stdout)

    ls_res = _git(root, "ls-files")
    tracked_files = [p for p in ls_res.stdout.splitlines() if p]
    private_tracked = [p for p in tracked_files if is_private_path(p)]
    private_untracked = [p for p in untracked if is_private_path(p)]

    branches_res = _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    branches = [b for b in branches_res.stdout.splitlines() if b]

    wt_res = _git(root, "worktree", "list", "--porcelain")
    worktrees = _parse_worktrees(wt_res.stdout) if wt_res.returncode == 0 else []

    return {
        "root": str(root),
        "branch": branch,
        "head": short_head,
        "dirty": bool(tracked_dirty or untracked),
        "tracked_dirty": tracked_dirty,
        "untracked": untracked,
        "private_tracked": private_tracked,
        "private_untracked": private_untracked,
        "branches": branches,
        "worktrees": worktrees,
    }


def _branch_exists(repo_root: Path, branch: str) -> bool:
    res = _git(repo_root, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    return res.returncode == 0


def _worktree_is_dirty(wt_path: Path) -> bool:
    res = _git(wt_path, "status", "--porcelain=v1", "-uall")
    if res.returncode != 0:
        raise Blocked("GIT_STATUS_FAILED")
    return bool(res.stdout.strip())


def branch_name(run_id: str, role: str) -> str:
    validate_run_id(run_id)
    if role not in ROLES:
        raise Blocked("BAD_INPUT")
    return f"andromeda/{run_id}/{role}"


def prepare_worktrees(
    repo_path: str | Path,
    workspace_root: str | Path,
    run_id: str,
    *,
    base_branch: str | None = None,
    roles: tuple[str, ...] = ROLES,
    require_clean: bool = True,
) -> dict:
    validate_run_id(run_id)
    if not roles or any(r not in ROLES for r in roles) or len(set(roles)) != len(roles):
        raise Blocked("BAD_INPUT")

    info = inspect_repo(repo_path)
    repo_root = Path(info["root"])
    if info["private_tracked"]:
        raise Blocked("PRIVATE_PATH")
    if require_clean and info["dirty"]:
        raise Blocked("DIRTY_WORKTREE")

    ws_root = Path(workspace_root).resolve()
    if _is_within(ws_root, repo_root):
        raise Blocked("WORKTREE_INSIDE_REPO")
    if _is_within(repo_root, ws_root):
        raise Blocked("WORKTREE_OVERLAPS_REPO")

    if base_branch is not None:
        if not isinstance(base_branch, str) or not base_branch.strip() or base_branch.startswith("-"):
            raise Blocked("BAD_INPUT")
        if not _branch_exists(repo_root, base_branch):
            raise Blocked("BRANCH_NOT_FOUND")
        base_ref = base_branch
    else:
        base_ref = info["branch"] or "HEAD"

    base_commit = _git(repo_root, "rev-parse", "--short", base_ref).stdout.strip()
    run_dir = ws_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    existing_by_path = {_norm_fs(w["path"]): w for w in info["worktrees"] if w.get("path")}
    existing_by_branch = {w["branch"]: w for w in info["worktrees"] if w.get("branch")}

    created: dict[str, dict] = {}
    for role in roles:
        br = branch_name(run_id, role)
        wt_path = (run_dir / role).resolve()
        wt_key = _norm_fs(wt_path)

        if wt_key in existing_by_path:
            cur = existing_by_path[wt_key]
            if cur.get("branch") != br:
                raise Blocked("WORKTREE_CONFLICT")
            if require_clean and _worktree_is_dirty(wt_path):
                raise Blocked("DIRTY_WORKTREE")
            head = _git(wt_path, "rev-parse", "--short", "HEAD").stdout.strip()
            created[role] = {"role": role, "branch": br, "path": str(wt_path), "reused": True, "commit": head}
            continue

        if wt_path.exists():
            raise Blocked("WORKTREE_PATH_EXISTS")

        if br in existing_by_branch:
            raise Blocked("BRANCH_IN_USE")

        if _branch_exists(repo_root, br):
            res = _git(repo_root, "worktree", "add", str(wt_path), br)
        else:
            res = _git(repo_root, "worktree", "add", "-b", br, str(wt_path), base_ref)
        if res.returncode != 0:
            raise Blocked("WORKTREE_ADD_FAILED")

        head = _git(wt_path, "rev-parse", "--short", "HEAD").stdout.strip()
        created[role] = {"role": role, "branch": br, "path": str(wt_path), "reused": False, "commit": head}

    return {
        "repo_root": str(repo_root),
        "base_ref": base_ref,
        "base_commit": base_commit,
        "run_id": run_id,
        "workspace_dir": str(run_dir),
        "worktrees": created,
    }


def commit_worktree(
    wt_path: str | Path,
    message: str,
    *,
    allowed_files: list[str] | None = None,
    protected_branches: frozenset[str] = PROTECTED_BRANCHES,
) -> dict:
    root = _ensure_exact_repo_root(wt_path)
    if not isinstance(message, str) or not message.strip() or len(message) > 240 or "\0" in message:
        raise Blocked("BAD_INPUT")
    if any(unicodedata.category(c) in _BAD_CATS for c in message):
        raise Blocked("BAD_INPUT")

    sym = _git(root, "symbolic-ref", "--short", "HEAD")
    if sym.returncode != 0 or not sym.stdout.strip():
        raise Blocked("DETACHED_HEAD")
    branch = sym.stdout.strip()
    if branch in protected_branches:
        raise Blocked("PROTECTED_BRANCH")

    status_res = _git(root, "status", "--porcelain=v1", "-uall")
    if status_res.returncode != 0:
        raise Blocked("GIT_STATUS_FAILED")
    tracked_dirty, untracked = _parse_porcelain_status(status_res.stdout)
    changed = sorted(set(tracked_dirty + untracked))
    if not changed:
        head = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
        return {"committed": False, "status": "CLEAN", "branch": branch, "files": [], "commit": head}

    for path in changed:
        norm = ensure_safe_path(path)
        if (root / norm).is_symlink():
            raise Blocked("PRIVATE_PATH")
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")

    add_res = _git(root, "add", "--", *changed)
    if add_res.returncode != 0:
        raise Blocked("GIT_ADD_FAILED")

    commit_args = [*_git_identity_args(root), "commit", "-m", message.strip()]
    commit_res = _git(root, *commit_args)
    if commit_res.returncode != 0:
        raise Blocked("GIT_COMMIT_FAILED")
    head = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    return {"committed": True, "status": "COMMITTED", "branch": branch, "files": changed, "commit": head}


def _merge_in_progress(root: Path) -> bool:
    return _git(root, "rev-parse", "--verify", "--quiet", "MERGE_HEAD").returncode == 0


def _abort_merge(root: Path) -> None:
    if _merge_in_progress(root):
        _git(root, "merge", "--abort")


def _persist_raw_test_log(branch: str, raw_text: str) -> None:
    """Reversible output compression (pithio pattern): store full raw log locally in .state while LLM reads distilled trace."""
    if not raw_text:
        return
    try:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", branch).strip("_")[:90] or "latest"
        log_dir = STATE / "test_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / f"{slug}.log").write_text(raw_text[-120000:], encoding="utf-8", errors="replace")
    except OSError:
        pass


def integrate_branch(
    integration_wt: str | Path,
    source_branch: str,
    test_cmd: list[str] | tuple[str, ...],
    *,
    allowed_files: list[str] | None = None,
    protected_branches: frozenset[str] = PROTECTED_BRANCHES,
    base_branch: str | None = None,
    timeout: int = 60,
) -> dict:
    root = _ensure_exact_repo_root(integration_wt)
    if not isinstance(source_branch, str) or not source_branch.strip() or source_branch.startswith("-"):
        raise Blocked("BAD_INPUT")
    if not isinstance(test_cmd, (list, tuple)) or not test_cmd or not all(isinstance(x, str) and x for x in test_cmd):
        raise Blocked("TEST_REQUIRED")

    sym = _git(root, "symbolic-ref", "--short", "HEAD")
    if sym.returncode != 0 or not sym.stdout.strip():
        raise Blocked("DETACHED_HEAD")
    target_branch = sym.stdout.strip()
    if target_branch in protected_branches or (base_branch and target_branch == base_branch):
        raise Blocked("PROTECTED_BRANCH")
    if source_branch == target_branch:
        raise Blocked("BAD_INPUT")
    if _merge_in_progress(root):
        raise Blocked("MERGE_IN_PROGRESS")
    if _worktree_is_dirty(root):
        raise Blocked("DIRTY_WORKTREE")
    if not _branch_exists(root, source_branch):
        raise Blocked("BRANCH_NOT_FOUND")

    head_sha = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()

    # Check if already merged (idempotent)
    if _git(root, "merge-base", "--is-ancestor", source_branch, "HEAD").returncode == 0:
        return {
            "ok": True,
            "status": "ALREADY_MERGED",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": source_branch,
            "files": [],
            "conflicts": [],
            "test_passed": True,
            "returncode": 0,
            "commit": head_sha,
        }

    # Inspect files introduced by source_branch relative to merge-base
    mb_res = _git(root, "merge-base", "HEAD", source_branch)
    if mb_res.returncode != 0 or not mb_res.stdout.strip():
        raise Blocked("GIT_NO_MERGE_BASE")
    merge_base = mb_res.stdout.strip()
    diff_res = _git(root, "diff", "--name-only", f"{merge_base}..{source_branch}")
    if diff_res.returncode != 0:
        raise Blocked("GIT_DIFF_FAILED")
    changed_files = [p for p in diff_res.stdout.splitlines() if p]
    for path in changed_files:
        norm = ensure_safe_path(path)
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")

    # Stage merge without committing so conflicts and failing tests never land on integration branch
    merge_res = _git(root, *_git_identity_args(root), "merge", "--no-commit", "--no-ff", source_branch)
    if merge_res.returncode != 0:
        unmerged_res = _git(root, "diff", "--name-only", "--diff-filter=U")
        conflicts = sorted(p for p in unmerged_res.stdout.splitlines() if p)
        _abort_merge(root)
        if not conflicts:
            raise Blocked("GIT_MERGE_FAILED")
        return {
            "ok": False,
            "status": "CONFLICT",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": source_branch,
            "files": changed_files,
            "conflicts": conflicts,
            "test_passed": False,
            "returncode": merge_res.returncode,
            "commit": head_sha,
        }

    # Defense in depth: inspect staged files before running tests
    staged_res = _git(root, "diff", "--cached", "--name-only")
    staged_files = [p for p in staged_res.stdout.splitlines() if p]
    for path in staged_files:
        if is_private_path(path):
            _abort_merge(root)
            raise Blocked("PRIVATE_PATH")

    # Test gate: tests must pass before committing the merge
    test_env = {**clean_env(), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        test_run = subprocess.run(
            list(test_cmd),
            cwd=str(root),
            env=test_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            **_hidden_subprocess_kwargs(),
        )
        rc = test_run.returncode
        combined = ((test_run.stdout or "") + "\n" + (test_run.stderr or "")).strip()
        _persist_raw_test_log(source_branch, combined)
        tail = distill_test_output(combined, max_chars=2200)
    except (FileNotFoundError, OSError):
        _abort_merge(root)
        raise Blocked("TEST_RUNNER_ERROR") from None
    except subprocess.TimeoutExpired:
        _abort_merge(root)
        return {
            "ok": False,
            "status": "TEST_TIMEOUT",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": source_branch,
            "files": changed_files,
            "conflicts": [],
            "test_passed": False,
            "returncode": -1,
            "output_tail": "TEST_TIMEOUT",
            "commit": head_sha,
        }

    if rc != 0:
        _abort_merge(root)
        return {
            "ok": False,
            "status": "TEST_FAILED",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": source_branch,
            "files": changed_files,
            "conflicts": [],
            "test_passed": False,
            "returncode": rc,
            "output_tail": tail,
            "commit": head_sha,
        }

    # Tests passed -> finalize merge commit
    commit_args = [*_git_identity_args(root), "commit", "--no-edit"]
    commit_res = _git(root, *commit_args)
    if commit_res.returncode != 0:
        _abort_merge(root)
        raise Blocked("GIT_COMMIT_FAILED")
    new_sha = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    return {
        "ok": True,
        "status": "MERGED",
        "merged": True,
        "target_branch": target_branch,
        "source_branch": source_branch,
        "files": changed_files,
        "conflicts": [],
        "test_passed": True,
        "returncode": 0,
        "output_tail": tail,
        "commit": new_sha,
    }


def inspect_branch_diff(
    repo_path: str | Path,
    branch: str,
    base_ref: str | None = None,
    *,
    max_chars: int = 40000,
) -> dict:
    """Read-only summary of files and unified diff between base_ref and an Andromeda branch."""
    info = inspect_repo(repo_path)
    root = Path(info["root"])
    if not isinstance(branch, str) or not branch.startswith("andromeda/") or not _branch_exists(root, branch):
        raise Blocked("BRANCH_NOT_FOUND")
    base = base_ref or info["branch"] or "HEAD"
    mb_res = _git(root, "merge-base", base, branch)
    if mb_res.returncode != 0 or not mb_res.stdout.strip():
        raise Blocked("GIT_NO_MERGE_BASE")
    merge_base = mb_res.stdout.strip()
    head_sha = _git(root, "rev-parse", "--short", branch).stdout.strip()
    already = _git(root, "merge-base", "--is-ancestor", branch, base).returncode == 0
    names_res = _git(root, "diff", "--name-only", f"{merge_base}..{branch}")
    files = [p for p in names_res.stdout.splitlines() if p]
    stat_res = _git(root, "diff", "--stat", f"{merge_base}..{branch}")
    diff_res = _git(root, "diff", "--unified=2", f"{merge_base}..{branch}")
    raw_diff = diff_res.stdout or ""
    truncated = len(raw_diff) > max_chars
    return {
        "repo_root": str(root),
        "base_branch": base,
        "branch": branch,
        "commit": head_sha,
        "already_merged": already,
        "files": files,
        "stat": stat_res.stdout.strip(),
        "diff": raw_diff[:max_chars],
        "truncated": truncated,
    }


def integrate_pair_atomic(
    integration_wt: str | Path,
    branches: list[tuple[str, list[str] | None]],
    test_cmd: list[str] | tuple[str, ...],
    *,
    base_branch: str | None = None,
    timeout: int = 60,
) -> dict:
    """Test two mutually dependent approved branches together before committing onto integration."""
    root = _ensure_exact_repo_root(integration_wt)
    if len(branches) != 2:
        raise Blocked("BAD_INPUT")
    sym = _git(root, "symbolic-ref", "--short", "HEAD")
    if sym.returncode != 0 or not sym.stdout.strip():
        raise Blocked("DETACHED_HEAD")
    target_branch = sym.stdout.strip()
    if target_branch in PROTECTED_BRANCHES or (base_branch and target_branch == base_branch):
        raise Blocked("PROTECTED_BRANCH")
    if _merge_in_progress(root) or _worktree_is_dirty(root):
        raise Blocked("DIRTY_WORKTREE")

    # Validate ownership & private files upfront for both branches
    all_files: dict[str, list[str]] = {}
    for br, allowed in branches:
        if not _branch_exists(root, br):
            raise Blocked("BRANCH_NOT_FOUND")
        mb = _git(root, "merge-base", "HEAD", br)
        if mb.returncode != 0 or not mb.stdout.strip():
            raise Blocked("GIT_NO_MERGE_BASE")
        d = _git(root, "diff", "--name-only", f"{mb.stdout.strip()}..{br}")
        cfiles = [p for p in d.stdout.splitlines() if p]
        for path in cfiles:
            norm = ensure_safe_path(path)
            if allowed is not None and not file_allowed(norm, allowed):
                raise Blocked("OWNERSHIP_VIOLATION")
        all_files[br] = cfiles

    # Probe combined merge in a detached temporary worktree first (never pollutes integration)
    tmp_dir = Path(tempfile.mkdtemp(prefix="andromeda-combo-"))
    probe_wt = tmp_dir / "wt"
    head_sha = _git(root, "rev-parse", "HEAD").stdout.strip()
    try:
        add_r = _git(root, "worktree", "add", "--detach", str(probe_wt), head_sha)
        if add_r.returncode != 0:
            raise Blocked("WORKTREE_ADD_FAILED")
        for idx, (br, _) in enumerate(branches):
            flag = "--no-edit" if idx == 0 else "--no-commit"
            m = _git(probe_wt, *_git_identity_args(probe_wt), "merge", flag, "--no-ff", br)
            if m.returncode != 0:
                _abort_merge(probe_wt)
                return {"ok": False, "status": "CONFLICT", "output_tail": "CONFLICT"}
        staged = _git(probe_wt, "diff", "--cached", "--name-only").stdout.splitlines()
        for path in staged:
            if path and is_private_path(path):
                _abort_merge(probe_wt)
                raise Blocked("PRIVATE_PATH")
        test_env = {**clean_env(), "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            tr = subprocess.run(
                list(test_cmd),
                cwd=str(probe_wt),
                env=test_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                shell=False,
                **_hidden_subprocess_kwargs(),
            )
        except (FileNotFoundError, OSError):
            raise Blocked("TEST_RUNNER_ERROR") from None
        except subprocess.TimeoutExpired:
            return {"ok": False, "status": "TEST_TIMEOUT", "output_tail": "TEST_TIMEOUT"}
        combined_out = ((tr.stdout or "") + "\n" + (tr.stderr or "")).strip()
        for br_name, _ in branches:
            _persist_raw_test_log(br_name, combined_out)
        tail = distill_test_output(combined_out, max_chars=2200)
        if tr.returncode != 0:
            return {"ok": False, "status": "TEST_FAILED", "returncode": tr.returncode, "output_tail": tail}
    finally:
        _git(root, "worktree", "remove", "--force", str(probe_wt))
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass

    # Combined tests passed! Commit both branches cleanly onto integration
    commits: dict[str, str] = {}
    for br, _ in branches:
        m = _git(root, *_git_identity_args(root), "merge", "--no-edit", "--no-ff", br)
        if m.returncode != 0:
            _abort_merge(root)
            raise Blocked("GIT_MERGE_FAILED")
        commits[br] = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    return {
        "ok": True,
        "status": "MERGED",
        "target_branch": target_branch,
        "commits": commits,
        "files_by_branch": all_files,
        "output_tail": tail,
    }


def promote_to_main(
    repo_path: str | Path,
    integration_branch: str,
    test_cmd: list[str] | tuple[str, ...],
    *,
    timeout: int = 60,
) -> dict:
    """Explicitly user-confirmed merge from an Andromeda integration branch into main/base branch."""
    info = inspect_repo(repo_path)
    root = Path(info["root"])
    if info["private_tracked"]:
        raise Blocked("PRIVATE_PATH")
    if info["dirty"]:
        raise Blocked("DIRTY_WORKTREE")
    target_branch = info["branch"]
    if not target_branch:
        raise Blocked("DETACHED_HEAD")
    if not isinstance(integration_branch, str) or not integration_branch.startswith("andromeda/"):
        raise Blocked("BAD_INPUT")
    if not _branch_exists(root, integration_branch):
        raise Blocked("BRANCH_NOT_FOUND")
    if integration_branch == target_branch:
        raise Blocked("BAD_INPUT")
    if not isinstance(test_cmd, (list, tuple)) or not test_cmd:
        raise Blocked("TEST_REQUIRED")
    if _merge_in_progress(root):
        raise Blocked("MERGE_IN_PROGRESS")

    head_sha = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    if _git(root, "merge-base", "--is-ancestor", integration_branch, "HEAD").returncode == 0:
        return {
            "ok": True,
            "status": "ALREADY_MERGED",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": integration_branch,
            "files": [],
            "commit": head_sha,
        }

    mb = _git(root, "merge-base", "HEAD", integration_branch)
    if mb.returncode != 0 or not mb.stdout.strip():
        raise Blocked("GIT_NO_MERGE_BASE")
    diff_res = _git(root, "diff", "--name-only", f"{mb.stdout.strip()}..{integration_branch}")
    changed_files = [p for p in diff_res.stdout.splitlines() if p]
    for path in changed_files:
        ensure_safe_path(path)

    merge_res = _git(root, *_git_identity_args(root), "merge", "--no-commit", "--no-ff", integration_branch)
    if merge_res.returncode != 0:
        unmerged = _git(root, "diff", "--name-only", "--diff-filter=U")
        conflicts = sorted(p for p in unmerged.stdout.splitlines() if p)
        _abort_merge(root)
        if not conflicts:
            raise Blocked("GIT_MERGE_FAILED")
        return {
            "ok": False,
            "status": "CONFLICT",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": integration_branch,
            "conflicts": conflicts,
            "commit": head_sha,
        }

    staged = _git(root, "diff", "--cached", "--name-only").stdout.splitlines()
    for path in staged:
        if path and is_private_path(path):
            _abort_merge(root)
            raise Blocked("PRIVATE_PATH")

    test_env = {**clean_env(), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        tr = subprocess.run(
            list(test_cmd),
            cwd=str(root),
            env=test_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            **_hidden_subprocess_kwargs(),
        )
        combined = ((tr.stdout or "") + "\n" + (tr.stderr or "")).strip()
        tail = distill_test_output(combined, max_chars=2200)
    except (FileNotFoundError, OSError):
        _abort_merge(root)
        raise Blocked("TEST_RUNNER_ERROR") from None
    except subprocess.TimeoutExpired:
        _abort_merge(root)
        return {"ok": False, "status": "TEST_TIMEOUT", "merged": False, "target_branch": target_branch, "output_tail": "TEST_TIMEOUT"}

    if tr.returncode != 0:
        _abort_merge(root)
        return {
            "ok": False,
            "status": "TEST_FAILED",
            "merged": False,
            "target_branch": target_branch,
            "source_branch": integration_branch,
            "output_tail": tail,
            "commit": head_sha,
        }

    commit_res = _git(root, *_git_identity_args(root), "commit", "--no-edit")
    if commit_res.returncode != 0:
        _abort_merge(root)
        raise Blocked("GIT_COMMIT_FAILED")
    new_sha = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    return {
        "ok": True,
        "status": "PROMOTED",
        "merged": True,
        "target_branch": target_branch,
        "source_branch": integration_branch,
        "files": changed_files,
        "output_tail": tail,
        "commit": new_sha,
    }


def prune_old_worktrees(
    repo_path: str | Path,
    workspace_root: str | Path,
    *,
    keep_last: int = 3,
    exclude_run_id: str | None = None,
) -> int:
    """Retire clean worktrees from older completed runs so disk space never bloats (SwarmOS / spaceguard)."""
    ws = Path(workspace_root)
    if not ws.is_dir():
        return 0
    root = _ensure_exact_repo_root(repo_path)
    run_dirs = [
        d for d in ws.iterdir()
        if d.is_dir() and d.name != exclude_run_id
    ]
    run_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    removed = 0
    for old_dir in run_dirs[max(0, keep_last):]:
        # Never touch any run directory that has uncommitted/dirty work in any role worktree
        dirty = False
        role_wts = [old_dir / r for r in ROLES if (old_dir / r).is_dir()]
        for rwt in role_wts:
            try:
                if _worktree_is_dirty(rwt):
                    dirty = True
                    break
            except Blocked:
                dirty = True
                break
        if dirty:
            continue
        for rwt in role_wts:
            _git(root, "worktree", "remove", str(rwt))
        try:
            shutil.rmtree(old_dir, ignore_errors=True)
            removed += 1
        except Exception:
            pass
    _git(root, "worktree", "prune")
    return removed
