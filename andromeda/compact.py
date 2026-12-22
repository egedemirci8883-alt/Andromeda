"""Deterministic note compaction and budgeted unified diff generation."""

import difflib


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
            refs = item.get("ref","") + "\n" + note["ref"]
            item["ref"] = compact_notes(refs.replace(",", "\n")).strip().replace("\n", ",")
    return list(unique.values())
