"""Surgical `=== PATCH ===` + full `=== FILE ===` bundle engine (Andromeda 1.5).

Eliminates 75-95% of output tokens during repairs and iterative edits on existing files
by allowing exact `<<< SEARCH ... === ... >>> REPLACE` hunks alongside full `=== FILE ===` blocks.
"""
from __future__ import annotations

from pathlib import Path
import re

from .core import Blocked
from .worktree import ensure_safe_path, file_allowed

_FILE_BLOCK_RE = re.compile(
    r"(?ms)^===\s*FILE:\s*([^\r\n=]+?)\s*===\r?\n(.*?)\r?\n===\s*END\s+FILE\s*==="
)
_PATCH_BLOCK_RE = re.compile(
    r"(?ms)^===\s*PATCH:\s*([^\r\n=]+?)\s*===\r?\n(.*?)\r?\n===\s*END\s+PATCH\s*==="
)
_HUNK_RE = re.compile(
    r"(?ms)^<<<\s*SEARCH\r?\n(.*?)\r?\n===\r?\n(.*?)\r?\n>>>\s*REPLACE\s*$"
)


def _norm_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def apply_hunks(original: str, hunks: list[tuple[str, str]]) -> str:
    """Apply ordered (search, replace) hunks deterministically; fail closed on mismatch/ambiguity."""
    if not hunks:
        raise Blocked("BAD_PATCH_FORMAT")
    cur = _norm_lf(original)
    for search_raw, replace_raw in hunks:
        s = _norm_lf(search_raw)
        r = _norm_lf(replace_raw)
        if not s.strip():
            raise Blocked("BAD_PATCH_FORMAT")
        cnt = cur.count(s)
        if cnt == 1:
            cur = cur.replace(s, r, 1)
            continue
        if cnt > 1:
            raise Blocked("AMBIGUOUS_PATCH")
        # Fallback: match ignoring trailing horizontal whitespace on each line
        cur_lines = cur.split("\n")
        s_lines = [ln.rstrip() for ln in s.split("\n")]
        m_len = len(s_lines)
        matches = [
            idx
            for idx in range(len(cur_lines) - m_len + 1)
            if [ln.rstrip() for ln in cur_lines[idx : idx + m_len]] == s_lines
        ]
        if len(matches) == 1:
            idx = matches[0]
            r_lines = r.split("\n") if r else []
            cur_lines = cur_lines[:idx] + r_lines + cur_lines[idx + m_len :]
            cur = "\n".join(cur_lines)
        elif len(matches) > 1:
            raise Blocked("AMBIGUOUS_PATCH")
        else:
            raise Blocked("PATCH_MISMATCH")
    return cur.rstrip() + "\n"


def parse_mixed_bundle(
    text: str,
    *,
    worktree_root: Path | None = None,
    allowed_files: list[str] | None = None,
) -> dict[str, str]:
    """Parse `=== FILE: ... ===` and/or `=== PATCH: ... ===` blocks into final file contents."""
    if not isinstance(text, str) or not text.strip():
        raise Blocked("EMPTY_RESPONSE")

    resolved_files: dict[str, str] = {}

    for match in _FILE_BLOCK_RE.finditer(text):
        raw_path = match.group(1).strip()
        content = match.group(2)
        fence = re.match(r"^\s*```[a-zA-Z0-9_-]*\r?\n(.*)\r?\n```\s*$", content, re.S)
        if fence:
            content = fence.group(1)
        norm = ensure_safe_path(raw_path)
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")
        if norm in resolved_files:
            raise Blocked("DUPLICATE_FILE")
        resolved_files[norm] = _norm_lf(content).rstrip() + "\n"

    for match in _PATCH_BLOCK_RE.finditer(text):
        if worktree_root is None:
            raise Blocked("BAD_PATCH_FORMAT")
        raw_path = match.group(1).strip()
        body = match.group(2)
        norm = ensure_safe_path(raw_path)
        if allowed_files is not None and not file_allowed(norm, allowed_files):
            raise Blocked("OWNERSHIP_VIOLATION")
        hunks = [(hm.group(1), hm.group(2)) for hm in _HUNK_RE.finditer(body)]
        if not hunks:
            raise Blocked("BAD_PATCH_FORMAT")
        if norm in resolved_files:
            base_text = resolved_files[norm]
        else:
            target = (worktree_root.resolve() / norm).resolve()
            if not target.is_relative_to(worktree_root.resolve()) or not target.is_file():
                raise Blocked("PATCH_TARGET_MISSING")
            base_text = target.read_text(encoding="utf-8", errors="replace")
        resolved_files[norm] = apply_hunks(base_text, hunks)

    if not resolved_files:
        raise Blocked("BAD_BUNDLE_FORMAT")
    return resolved_files
