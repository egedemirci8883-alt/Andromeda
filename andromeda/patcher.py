"""Surgical `=== PATCH ===` + full `=== FILE ===` bundle engine (Andromeda 1.6).

Eliminates 75-98% of output tokens during repairs and iterative edits on existing files
by allowing content-addressed `<<< SEARCH ... === ... >>> REPLACE` hunks alongside full
`=== FILE ===` blocks, with 3-stage matching (exact -> trailing-whitespace -> unique
relative-indentation fuzzy match inspired by AdaEdit & Aider Search/Replace benchmarks).
"""
from __future__ import annotations

from pathlib import Path
import re
import textwrap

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


def _leading_ws(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def _min_indent(lines: list[str]) -> str:
    non_empty = [_leading_ws(ln) for ln in lines if ln.strip()]
    if not non_empty:
        return ""
    return min(non_empty, key=len)


def _dedent_stripped(lines: list[str]) -> list[str]:
    dedented = textwrap.dedent("\n".join(lines)).split("\n")
    return [ln.rstrip() for ln in dedented]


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

        # Stage 1: Exact substring match
        cnt = cur.count(s)
        if cnt == 1:
            cur = cur.replace(s, r, 1)
            continue
        if cnt > 1:
            raise Blocked("AMBIGUOUS_PATCH")

        # Stage 2: Line-by-line match ignoring trailing horizontal whitespace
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
            continue
        if len(matches) > 1:
            raise Blocked("AMBIGUOUS_PATCH")

        # Stage 3: Unique relative-indentation match (AdaEdit / Aider fuzzy-indent tolerance)
        s_dedented = _dedent_stripped(s.split("\n"))
        indent_matches = [
            idx
            for idx in range(len(cur_lines) - m_len + 1)
            if _dedent_stripped(cur_lines[idx : idx + m_len]) == s_dedented
        ]
        if len(indent_matches) == 1:
            idx = indent_matches[0]
            target_base_indent = _min_indent(cur_lines[idx : idx + m_len])
            r_dedented = textwrap.dedent(r).split("\n") if r else []
            reindented = [
                (target_base_indent + ln) if ln.strip() else ""
                for ln in r_dedented
            ]
            cur_lines = cur_lines[:idx] + reindented + cur_lines[idx + m_len :]
            cur = "\n".join(cur_lines)
        elif len(indent_matches) > 1:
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
