"""Zero-token deterministic guardrails & tool-output compactor (Andromeda 1.6).

Inspired by open-source & academic context-engineering systems:
- `mikaozhao-dot/hardfence` (`slop-gate` & invisible Unicode Tag `Cf` shield, 0 LLM tokens)
- `rtk-ai/rtk` (Rust Token Killer) & `allenjoseph05/pithio` (pre-LLM test/build output distillation)
"""
from __future__ import annotations

import ast
from pathlib import Path
import re
import unicodedata

from .core import Blocked

_SKIP_PATTERNS = re.compile(
    r"(?:@\s*(?:unittest\.)?skip(?:If|Unless)?\b"
    r"|@\s*pytest\.mark\.(?:skip|xfail)\b"
    r"|\bself\.skipTest\s*\("
    r"|\bpytest\.skip\s*\("
    r"|\b(?:it|test|describe)\.skip\s*\()"
)
_JS_ASSERT_RE = re.compile(r"\b(?:assert|expect)\b")
_VERILOG_CHECK_RE = re.compile(r"(?:\$error|\$fatal|\bif\s*\()")
_PASS_LINE_RE = re.compile(
    r"^(?:"
    r"test_[\w.]+\s+\([^)]+\)\s+\.\.\.\s+ok\s*$"
    r"|[\w/\\.-]+::test_[\w\[\]-]+\s+PASSED(?:\s+\[\s*\d+%\])?\s*$"
    r"|ok\s+\d+\s+-\s+.*$"
    r"|✔\s+.*$"
    r"|\.{4,}\s*$"
    r")",
    re.I,
)


def strip_invisible_tags(text: str) -> str:
    """Remove invisible Unicode format/tag characters (e.g. U+E0000..U+E007F prompt-injection tags)."""
    if not text:
        return ""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def is_test_file(rel_path: str) -> bool:
    low = rel_path.replace("\\", "/").lower()
    name = Path(low).name
    stem = Path(low).stem
    return (
        low.startswith("tests/")
        or "/tests/" in low
        or name.startswith(("test_", "tb_"))
        or name.endswith(("_test.py", ".test.js", ".spec.js", "_tb.v", "_tb.sv"))
        or stem.startswith("tb_")
    )


def _count_py_assertions_and_check_vacuous(source: str, *, check_vacuous: bool) -> int:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return 0

    total_asserts = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            total_asserts += 1
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if name.startswith("assert") or name in ("fail", "raises"):
                total_asserts += 1
        elif isinstance(node, ast.ExceptHandler):
            # Block bare `except: pass` inside test files that silently swallows failures
            if check_vacuous and node.type is None and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                raise Blocked("SLOP_DETECTED")

    if check_vacuous:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                # Reject completely vacuous `def test_x(): pass` or `def test_x(): ...`
                stmts = [
                    s for s in node.body
                    if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))
                ]
                if not stmts or all(
                    isinstance(s, ast.Pass)
                    or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
                    for s in stmts
                ):
                    raise Blocked("SLOP_DETECTED")
    return total_asserts


def _count_generic_assertions(rel_path: str, source: str, *, check_vacuous: bool) -> int:
    suf = Path(rel_path).suffix.lower()
    if suf == ".py":
        return _count_py_assertions_and_check_vacuous(source, check_vacuous=check_vacuous)
    if suf in (".js", ".mjs", ".ts"):
        return len(_JS_ASSERT_RE.findall(source))
    if suf in (".v", ".sv"):
        return len(_VERILOG_CHECK_RE.findall(source))
    return 0


def check_slop_gate(before_files: dict[str, str], after_files: dict[str, str]) -> None:
    """Deterministic zero-token guard blocking fake test greening (skips, empty tests, deleted assertions)."""
    for rel, new_src in after_files.items():
        if not is_test_file(rel):
            continue
        old_src = before_files.get(rel, "")
        old_skips = len(_SKIP_PATTERNS.findall(old_src))
        new_skips = len(_SKIP_PATTERNS.findall(new_src))
        if new_skips > old_skips:
            raise Blocked("SLOP_DETECTED")

        new_asserts = _count_generic_assertions(rel, new_src, check_vacuous=True)
        if old_src:
            old_asserts = _count_generic_assertions(rel, old_src, check_vacuous=False)
            if old_asserts >= 2 and (new_asserts == 0 or new_asserts < int(old_asserts * 0.65)):
                raise Blocked("SLOP_DETECTED")


def distill_test_output(raw_output: str, *, max_chars: int = 2200) -> str:
    """Filter verbose test/compiler output down to high-signal failure traces (RTK / pithio pattern)."""
    clean = strip_invisible_tags(raw_output or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not clean:
        return ""

    kept: list[str] = []
    blank_streak = 0
    for line in clean.split("\n"):
        stripped = line.strip()
        if not stripped:
            blank_streak += 1
            if blank_streak <= 1 and kept:
                kept.append("")
            continue
        blank_streak = 0
        if _PASS_LINE_RE.match(stripped):
            continue
        # Collapse repetitive 70-char separator bars to compact markers
        if set(stripped) in ({"="}, {"-"}) and len(stripped) >= 40:
            kept.append(stripped[:16])
            continue
        kept.append(line)

    filtered = "\n".join(kept).strip()
    if len(filtered) <= max_chars:
        return filtered

    # Preserve both the first failure header/traceback AND the final summary assertion
    head_budget = int(max_chars * 0.65)
    tail_budget = max_chars - head_budget - 25
    return filtered[:head_budget].rstrip() + "\n...[compressed]...\n" + filtered[-tail_budget:].lstrip()
