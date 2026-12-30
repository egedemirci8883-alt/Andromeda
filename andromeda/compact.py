"""Deterministic note compaction, domain/language memory filtering, contract slicing & unified diffs (Andromeda 1.7).

Incorporates context-diet techniques from `nadimtuhin/claude-token-optimizer` and `OverThink` (arXiv:2502.02542):
- Scoped rules (`[frontend]`, `[backend]`, `[verilog]`, `[python]`, `[c/c++]`, `[js]`, `[docs]`) are injected
  ONLY into tasks whose domain or owned file extensions match, eliminating irrelevant prompt noise.
- Large multi-module `Sözleşme` specs (>4,500 chars) keep owned-file & shared sections 100% verbatim while
  compacting verbose internal prose in peer-only sections without dropping signatures.
"""
from __future__ import annotations

import difflib
from pathlib import Path
import re

_SCOPE_TAG_RE = re.compile(r"^\s*\[([A-Za-z0-9_+/,\sçğıöşüÇĞİÖŞÜ-]+)\]\s*(.*)$", re.S)
_DOMAIN_ALIASES = {
    "frontend": {"frontend", "ui", "arayüz", "arayuz", "web", "css", "html"},
    "backend": {"backend", "arka uç", "arkauc", "api", "server", "db", "sql"},
    "architecture": {"architecture", "mimari", "core", "çekirdek"},
    "integration": {"integration", "entegrasyon", "test"},
    "docs": {"docs", "belge", "doküman", "readme"},
}
_EXT_TAGS = {
    "python": {".py"},
    "py": {".py"},
    "verilog": {".v", ".sv", ".vh", ".svh"},
    "fpga": {".v", ".sv", ".vh", ".svh"},
    "hdl": {".v", ".sv", ".vh", ".svh"},
    "c": {".c", ".h"},
    "cpp": {".cpp", ".hpp", ".cc", ".hh", ".c", ".h"},
    "c/c++": {".c", ".h", ".cpp", ".hpp", ".cc"},
    "rust": {".rs"},
    "go": {".go"},
    "js": {".js", ".mjs", ".ts", ".tsx"},
    "node": {".js", ".mjs", ".ts", ".tsx"},
    "web": {".html", ".css", ".js", ".ts", ".tsx"},
}
_KNOWN_SCOPES = set().union(*_DOMAIN_ALIASES.values(), _EXT_TAGS.keys())


def _normalize(text: str) -> str:
    """Normalize CRLF and CR line endings to LF."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _split_lines(text: str) -> list[str]:
    """Normalize line endings and split text while preserving LF terminators."""
    normalized = _normalize(text)
    if not normalized:
        return []
    parts = normalized.split("\n")
    lines = [f"{part}\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def compact_notes(text: str) -> str:
    """Remove duplicate identical nonempty lines while preserving order."""
    seen: set[str] = set()
    kept: list[str] = []
    for line in _normalize(text).split("\n"):
        if line.strip():
            if line in seen:
                continue
            seen.add(line)
        kept.append(line)
    return "\n".join(kept)


def review_diff(
    before: dict[str, str], after: dict[str, str], limit: int = 14000
) -> str:
    """Build deterministic unified diffs for files in after within limit."""
    if limit < 0:
        raise ValueError(f"Invalid budget limit: {limit}")
    chunks: list[str] = []
    for path in sorted(after):
        is_new = path not in before
        after_lines = _split_lines(after[path])
        before_lines = [] if is_new else _split_lines(before[path])
        if not is_new and before_lines == after_lines:
            continue
        fromfile = "/dev/null" if is_new else f"a/{path}"
        tofile = f"b/{path}"
        diff_lines = list(
            difflib.unified_diff(
                before_lines, after_lines, fromfile=fromfile, tofile=tofile, n=2
            )
        )
        if not diff_lines and is_new:
            chunks.append(f"--- {fromfile}\n+++ {tofile}\n")
            continue
        chunks.append(
            "".join(
                line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n"
                for line in diff_lines
            )
        )
    result = "".join(chunks)
    if len(result) > limit:
        raise ValueError(f"Diff length {len(result)} exceeds budget {limit}")
    return result


def unique_notes(notes):
    """Compress identical records, keeping reference aliases and multiline text intact."""
    unique = {}
    for note in notes:
        key = (note.get("kind"), note.get("text"))
        if key not in unique:
            unique[key] = dict(note)
        elif note.get("ref"):
            item = unique[key]
            refs = item.get("ref", "") + "\n" + note["ref"]
            item["ref"] = compact_notes(refs.replace(",", "\n")).strip().replace("\n", ",")
    return list(unique.values())


def filter_notes_for_task(
    notes: list[dict],
    *,
    domain: str = "general",
    files: list[str] | None = None,
) -> list[dict]:
    """On-demand note filter: keeps unscoped & contract notes always; filters `[scope]` tagged notes by task fit."""
    if not notes:
        return []
    exts = {Path(f).suffix.lower() for f in (files or []) if Path(f).suffix}
    dom_aliases = _DOMAIN_ALIASES.get(domain, {domain.lower()})
    kept: list[dict] = []
    for n in unique_notes(notes):
        if n.get("kind") == "Sözleşme":
            kept.append(n)
            continue
        txt = str(n.get("text") or "")
        m = _SCOPE_TAG_RE.match(txt)
        if not m:
            kept.append(n)
            continue
        raw_tags = [t.strip().lower() for t in m.group(1).split(",") if t.strip()]
        recognized = [t for t in raw_tags if t in _KNOWN_SCOPES]
        if not recognized:
            kept.append(n)
            continue
        matched = False
        for tag in recognized:
            if tag in dom_aliases:
                matched = True
                break
            if tag in _EXT_TAGS and (exts & _EXT_TAGS[tag]):
                matched = True
                break
        if matched:
            kept.append(n)
    return kept


def slice_contract_for_files(
    contract_text: str,
    *,
    owned_files: list[str] | None = None,
    peer_files: list[str] | None = None,
    threshold: int = 4500,
) -> str:
    """Compact peer-only prose sections in huge markdown contracts while keeping all signatures intact."""
    if not contract_text or len(contract_text) <= threshold or not peer_files:
        return contract_text
    owned_names = {Path(f).name.lower() for f in (owned_files or [])}
    peer_names = {Path(f).name.lower() for f in (peer_files or [])} - owned_names
    if not peer_names:
        return contract_text

    sections = re.split(r"(?m)(?=^#{2,3}\s+)", contract_text)
    if len(sections) < 3:
        return contract_text

    out_sections: list[str] = []
    for sec in sections:
        lines = sec.splitlines()
        if not lines:
            continue
        hdr = lines[0].lower()
        mentions_owned = any(on in hdr for on in owned_names) or "__init__" in hdr or "ortak" in hdr or "shared" in hdr or "error" in hdr
        mentions_peer = any(pn in hdr for pn in peer_names)
        if mentions_peer and not mentions_owned:
            slim = [lines[0]]
            in_fence = False
            for ln in lines[1:]:
                st = ln.strip()
                if st.startswith("```"):
                    in_fence = not in_fence
                    slim.append(ln)
                elif in_fence or "`" in st or "(" in st or ":" in st or st.startswith(("class ", "def ", "module ", "struct ")):
                    slim.append(ln)
            out_sections.append("\n".join(slim))
        else:
            out_sections.append(sec.rstrip())
    return "\n\n".join(out_sections)
