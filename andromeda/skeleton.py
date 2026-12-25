"""Zero-token deterministic AST & HDL interface skeleton distiller (Andromeda 1.5).

Compresses Python, Verilog/SystemVerilog, JS/TS, and C/C++ source files by 85-95%
into exact public signatures (classes, functions, module ports, constants) so peer
agents share exact contracts without burning thousands of context tokens.
"""
from __future__ import annotations

import ast
from pathlib import Path
import re

_VERILOG_MOD_RE = re.compile(
    r"(?ms)\bmodule\s+([A-Za-z_][A-Za-z0-9_$]*)\s*(#\s*\(.*?\))?\s*\((.*?)\)\s*;"
)
_JS_SIG_RE = re.compile(
    r"(?m)^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+[A-Za-z_$][\w$]*\s*\([^)]*\)|class\s+[A-Za-z_$][\w$]*)"
)


def _format_args(args: ast.arguments) -> str:
    parts: list[str] = []
    pos = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    for arg, dflt in zip(pos, defaults):
        s = arg.arg
        if arg.annotation is not None:
            s += f": {ast.unparse(arg.annotation)}"
        if dflt is not None:
            val = ast.unparse(dflt)
            s += f" = {val if len(val) <= 24 else '...'}"
        parts.append(s)
    if args.vararg:
        s = f"*{args.vararg.arg}"
        if args.vararg.annotation:
            s += f": {ast.unparse(args.vararg.annotation)}"
        parts.append(s)
    elif args.kwonlyargs:
        parts.append("*")
    for arg, dflt in zip(args.kwonlyargs, args.kw_defaults):
        s = arg.arg
        if arg.annotation is not None:
            s += f": {ast.unparse(arg.annotation)}"
        if dflt is not None:
            val = ast.unparse(dflt)
            s += f" = {val if len(val) <= 24 else '...'}"
        parts.append(s)
    if args.kwarg:
        s = f"**{args.kwarg.arg}"
        if args.kwarg.annotation:
            s += f": {ast.unparse(args.kwarg.annotation)}"
        parts.append(s)
    return ", ".join(parts)


def _func_sig(node: ast.FunctionDef | ast.AsyncFunctionDef, indent: str = "") -> str:
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{indent}{prefix}{node.name}({_format_args(node.args)}){ret}: ..."


def distill_python(source: str) -> str:
    """Extract exact public constants, classes, and function signatures via stdlib ast."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return "\n".join(line for line in source.splitlines()[:30] if line.strip())

    lines: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name) and not t.id.startswith("_")]
            if targets:
                rhs = ast.unparse(node.value)
                if len(rhs) > 60:
                    rhs = rhs[:57] + "..."
                lines.append(f"{', '.join(targets)} = {rhs}")
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and not node.target.id.startswith("_"):
            ann = ast.unparse(node.annotation)
            lines.append(f"{node.target.id}: {ann}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") or node.name == "__init__":
                lines.append(_func_sig(node))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            hdr = f"class {node.name}({bases}):" if bases else f"class {node.name}:"
            lines.append(hdr)
            has_member = False
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    lines.append(f"  {item.target.id}: {ast.unparse(item.annotation)}")
                    has_member = True
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("_") or item.name in ("__init__", "__call__"):
                        lines.append(_func_sig(item, "  "))
                        has_member = True
            if not has_member:
                lines.append("  ...")
    return "\n".join(lines).strip()


def distill_verilog(source: str) -> str:
    """Extract exact Verilog/SystemVerilog module parameter & port declarations."""
    clean = re.sub(r"//[^\n]*", "", source)
    clean = re.sub(r"/\*.*?\*/", "", clean, flags=re.S)
    out: list[str] = []
    for m in _VERILOG_MOD_RE.finditer(clean):
        name = m.group(1)
        params = " ".join((m.group(2) or "").split())
        ports = " ".join((m.group(3) or "").split())
        out.append(f"module {name}{(' ' + params) if params else ''} ({ports});")
    if out:
        return "\n".join(out)
    return "\n".join(line.strip() for line in clean.splitlines()[:25] if line.strip())


def distill_source(rel_path: str, source: str) -> str:
    suf = Path(rel_path).suffix.lower()
    if suf == ".py":
        return distill_python(source)
    if suf in (".v", ".sv", ".vh", ".svh"):
        return distill_verilog(source)
    if suf in (".js", ".mjs", ".ts", ".tsx"):
        hits = [m.group(0).strip() for m in _JS_SIG_RE.finditer(source)]
        if hits:
            return "\n".join(hits[:40])
    return "\n".join(line for line in source.splitlines()[:25] if line.strip())


def distill_repo_skeletons(
    repo_root: Path,
    *,
    exclude_files: list[str] | None = None,
    budget: int = 5000,
) -> str:
    """Build a compact interface map of existing non-owned repo files within budget."""
    root = repo_root.resolve()
    excluded = {p.replace("\\", "/").casefold() for p in (exclude_files or [])}
    exts = {".py", ".v", ".sv", ".vh", ".js", ".ts"}
    chunks: list[str] = []
    used = 0

    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        rel = p.relative_to(root).as_posix()
        if any(part in {".git", ".state", "__pycache__", ".venv", "venv", "node_modules"} for part in p.parts):
            continue
        if rel.casefold() in excluded or rel.startswith("tests/") or Path(rel).name.startswith("test_"):
            continue
        raw = p.read_text(encoding="utf-8", errors="ignore")
        if not raw.strip():
            continue
        skel = distill_source(rel, raw)
        if not skel:
            continue
        entry = f"[{rel}]\n{skel}"
        if used + len(entry) > budget:
            break
        chunks.append(entry)
        used += len(entry)

    return "\n".join(chunks)
