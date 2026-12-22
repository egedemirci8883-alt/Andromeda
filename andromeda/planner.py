"""Natural-language project planner and safe one-click Git workspace initializer (Andromeda 1.2).

Turns a plain Turkish/English user prompt into a structured, previewable Studio plan:
- Project name, goal, clean Git repo name, and test preset
- Global shared memory rules (G*) and project interface contract notes (M*)
- Parallel, disjoint-file-ownership Codex & Gemini tasks with minimum-token model profiles
Uses the cheapest healthy model (gemini-4-hydrogen-medium by default, zero extra credits).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Callable

from . import bridge, duo
from .core import Blocked
from .leadership import (
    AGENTS,
    DIFFICULTIES,
    DOMAINS,
    select_model_profile,
    validate_difficulty,
    validate_domain,
)
from .studio import TEST_PRESETS, transact
from .worktree import _hidden_subprocess_kwargs, ensure_safe_path, inspect_repo, validate_ownership

DEFAULT_REPOS_ROOT = Path.home() / ".gemini" / "antigravity" / "scratch"
PLANNER_MODEL = "gemini-4-hydrogen-medium"
_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,48}$")
_PKG_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,30}$")


def _extract_json(raw: str) -> dict:
    if not isinstance(raw, str) or not raw.strip():
        raise Blocked("BAD_PLAN_JSON")
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S | re.I)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        obj = json.loads(text)
    except ValueError:
        raise Blocked("BAD_PLAN_JSON") from None
    if not isinstance(obj, dict):
        raise Blocked("BAD_PLAN_JSON")
    return obj


def _check_acyclic(tasks: list[dict]) -> None:
    n = len(tasks)
    state = [0] * n  # 0=unvisited, 1=visiting, 2=done

    def dfs(i: int) -> None:
        state[i] = 1
        for dep in tasks[i]["deps"]:
            j = dep - 1
            if state[j] == 1:
                raise Blocked("BAD_PLAN_JSON")
            if state[j] == 0:
                dfs(j)
        state[i] = 2

    for idx in range(n):
        if state[idx] == 0:
            dfs(idx)


def parse_plan_json(raw_text: str, *, quotas: dict[str, dict] | None = None) -> dict:
    """Strictly validate and normalize a planner JSON response."""
    obj = _extract_json(raw_text)

    name = str(obj.get("project_name") or "").strip()
    goal = str(obj.get("goal") or "").strip()
    if not name or len(name) > 75 or "\0" in name:
        raise Blocked("BAD_PLAN_JSON")
    if not goal or len(goal) > 3500 or "\0" in goal:
        raise Blocked("BAD_PLAN_JSON")

    repo_name = str(obj.get("repo_name") or "").strip()
    if not _REPO_NAME_RE.fullmatch(repo_name):
        # Sanitize a clean ASCII repo folder name from project_name
        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_-")[:40]
        repo_name = slug if _REPO_NAME_RE.fullmatch(slug) else "AndromedaProje"

    pkg_raw = str(obj.get("package_name") or "").strip().lower()
    package_name = pkg_raw if _PKG_NAME_RE.fullmatch(pkg_raw) else ""

    test_preset = str(obj.get("test_preset") or "unittest").strip()
    if test_preset not in TEST_PRESETS:
        test_preset = "unittest"

    def _clean_notes(raw_list, allowed_kinds, limit):
        if raw_list is None:
            return []
        if not isinstance(raw_list, list):
            raise Blocked("BAD_PLAN_JSON")
        out = []
        for item in raw_list[:limit]:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("kind") or allowed_kinds[0]).strip()
            if kind not in allowed_kinds:
                kind = allowed_kinds[0]
            txt = str(item.get("text") or "").strip()
            if txt and len(txt) <= 1800 and "\0" not in txt:
                out.append({"kind": kind, "text": txt})
        return out

    global_notes = _clean_notes(obj.get("global_notes"), ("Kural", "Karar", "Sözleşme"), 5)
    project_notes = _clean_notes(obj.get("project_notes"), ("Sözleşme", "Karar", "Not"), 10)

    raw_tasks = obj.get("tasks")
    if not isinstance(raw_tasks, list) or not (1 <= len(raw_tasks) <= 12):
        raise Blocked("BAD_PLAN_JSON")

    tasks: list[dict] = []
    claims: dict[str, list[str]] = {"Codex": [], "Gemini": []}
    for idx, t in enumerate(raw_tasks, start=1):
        if not isinstance(t, dict):
            raise Blocked("BAD_PLAN_JSON")
        title = str(t.get("title") or "").strip()
        criteria = str(t.get("criteria") or "").strip()
        if not title or len(title) > 170 or not criteria or len(criteria) > 800:
            raise Blocked("BAD_PLAN_JSON")
        owner = str(t.get("owner") or ("Gemini" if idx % 2 == 1 else "Codex")).strip()
        if owner not in AGENTS:
            raise Blocked("BAD_PLAN_JSON")
        domain = str(t.get("domain") or "general").strip().lower()
        if domain not in DOMAINS:
            domain = "general"
        validate_domain(domain)
        difficulty = str(t.get("difficulty") or "standard").strip().lower()
        if difficulty not in DIFFICULTIES:
            difficulty = "standard"
        validate_difficulty(difficulty)
        weight = t.get("weight", 3)
        if type(weight) is not int or not (1 <= weight <= 10):
            weight = 3
        raw_deps = t.get("deps") or []
        if not isinstance(raw_deps, list):
            raise Blocked("BAD_PLAN_JSON")
        deps: list[int] = []
        for d in raw_deps:
            if type(d) is int and 1 <= d <= len(raw_tasks) and d != idx and d not in deps:
                deps.append(d)
        raw_files = t.get("files") or []
        if not isinstance(raw_files, list) or not raw_files or len(raw_files) > 20:
            raise Blocked("BAD_PLAN_JSON")
        files: list[str] = []
        seen_f: set[str] = set()
        for f in raw_files:
            norm = ensure_safe_path(str(f))
            if norm.casefold() not in seen_f:
                seen_f.add(norm.casefold())
                files.append(norm)
        claims[owner].extend(files)
        profile = select_model_profile(owner, domain, difficulty, quotas=quotas)
        tasks.append(
            {
                "id": idx,
                "title": title,
                "owner": owner,
                "domain": domain,
                "difficulty": difficulty,
                "weight": weight,
                "deps": deps,
                "files": files,
                "criteria": criteria,
                "model_profile": profile,
            }
        )

    validate_ownership(claims)
    _check_acyclic(tasks)

    plan_core = {
        "project_name": name,
        "goal": goal,
        "repo_name": repo_name,
        "package_name": package_name,
        "test_preset": test_preset,
        "global_notes": global_notes,
        "project_notes": project_notes,
        "tasks": tasks,
    }
    digest = hashlib.sha256(
        json.dumps(plan_core, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]
    return {**plan_core, "digest": digest}


def build_planner_prompt(instruction: str, *, existing_global_notes: list[dict] | None = None) -> str:
    g_lines = ""
    if existing_global_notes:
        g_lines = "EXISTING GLOBAL RULES (do not repeat them in global_notes):\n" + "\n".join(
            f"- {n.get('ref','G?')}: {n.get('text','')}" for n in existing_global_notes[:20]
        ) + "\n\n"
    return (
        "You are Andromeda's project planner. Convert the user's Turkish/English request into ONE strict JSON object.\n"
        "RULES:\n"
        "1. Output ONLY valid JSON (no prose outside JSON).\n"
        "2. Split the work into 2 to 6 clean tasks shared between 'Gemini' and 'Codex'.\n"
        "3. Every task MUST have disjoint relative file paths (no file or folder overlap between Codex and Gemini, no private files like .env/.state/*.db).\n"
        "4. Put a complete, exact shared interface contract in project_notes (kind='Sözleşme') so Codex and Gemini can work IN PARALLEL with deps: [] whenever possible!\n"
        "5. Assign each task an honest difficulty ('simple', 'standard', or 'complex') and domain ('architecture','backend','frontend','integration','docs','general') so Andromeda picks the lowest-token sufficient model.\n"
        "6. Only add global_notes if the user explicitly stated a permanent cross-project rule.\n"
        "7. Write project_name, goal, notes, task titles, and criteria in Turkish.\n\n"
        + g_lines
        + "JSON SCHEMA:\n"
        '{"project_name":"str<=75","goal":"str","repo_name":"AsciiFolderName","package_name":"lowercase_pkg_or_empty",'
        '"test_preset":"unittest|pytest|py_compile",'
        '"global_notes":[{"kind":"Kural|Karar|Sözleşme","text":"..."}],'
        '"project_notes":[{"kind":"Sözleşme|Karar|Not","text":"..."}],'
        '"tasks":[{"title":"...","owner":"Gemini|Codex","domain":"backend","difficulty":"simple|standard|complex",'
        '"weight":4,"deps":[],"files":["pkg/mod.py"],"criteria":"..."}]}\n\n'
        + f"USER REQUEST:\n{instruction.strip()}"
    )


def draft_plan(
    instruction: str,
    *,
    existing_global_notes: list[dict] | None = None,
    quotas: dict[str, dict] | None = None,
    runner: Callable[[str], dict] | None = None,
) -> dict:
    """Generate a validated, previewable plan from natural language using the lightest healthy model."""
    duo.validate(instruction, max_len=4000)
    prompt = build_planner_prompt(instruction, existing_global_notes=existing_global_notes)

    if runner is not None:
        raw = runner(prompt)
        planner_used = raw.get("model") or PLANNER_MODEL
    else:
        g_q = (quotas or {}).get("Gemini")
        g_low = isinstance(g_q, dict) and min(g_q.get("window", 100), g_q.get("weekly", 100)) < 5
        if not g_low:
            raw = asyncio.run(duo.ask(prompt, timeout=120, max_len=12000, max_reply=40000, model=PLANNER_MODEL))
            planner_used = PLANNER_MODEL
        else:
            raw = asyncio.run(bridge.run_codex(prompt, timeout=120, reasoning_effort="low"))
            planner_used = "Codex (low)"

    plan = parse_plan_json(raw.get("text", ""), quotas=quotas)
    plan["planner"] = {
        "model": planner_used,
        "input_tokens": int(raw.get("input_tokens") or 0),
        "output_tokens": int(raw.get("output_tokens") or 0),
        "total_tokens": int(raw.get("total_tokens") or 0),
        "seconds": float(raw.get("seconds") or 0.0),
    }
    return plan


def init_local_repo(
    repo_name: str,
    *,
    package_name: str = "",
    base_dir: str | Path | None = None,
) -> str:
    """Safely create a clean local Git repository with initial commit (no CMD popups)."""
    if not isinstance(repo_name, str) or not _REPO_NAME_RE.fullmatch(repo_name):
        raise Blocked("BAD_PATH")
    parent = Path(base_dir).resolve() if base_dir is not None else DEFAULT_REPOS_ROOT.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    repo = (parent / repo_name).resolve()
    if not repo.is_relative_to(parent):
        raise Blocked("BAD_PATH")

    if repo.exists():
        # Reuse if it is already a clean exact Git root
        try:
            info = inspect_repo(repo)
            if info["dirty"]:
                raise Blocked("DIRTY_WORKTREE")
            return str(repo)
        except Blocked as exc:
            if str(exc) == "DIRTY_WORKTREE":
                raise
            if any(repo.iterdir()):
                raise Blocked("REPO_EXISTS") from None

    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".gitignore").write_text(".state/\n__pycache__/\n*.pyc\n.env*\n*.db\n*.log\n*.key\n", encoding="utf-8", newline="\n")
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")

    staged = [".gitignore", "tests/__init__.py"]
    if package_name and _PKG_NAME_RE.fullmatch(package_name):
        (repo / package_name).mkdir(exist_ok=True)
        (repo / package_name / "__init__.py").write_text(f'"""{repo_name} paketi."""\n', encoding="utf-8", newline="\n")
        (repo / "tests" / "test_smoke.py").write_text(
            "import importlib, pathlib, unittest\n\n"
            "class SmokeTests(unittest.TestCase):\n"
            f"    def test_{package_name}_imports(self):\n"
            f"        pkg = pathlib.Path(__file__).resolve().parents[1] / {package_name!r}\n"
            "        for f in sorted(pkg.glob('*.py')):\n"
            "            if f.name != '__init__.py':\n"
            f"                importlib.import_module(f'{package_name}.{{f.stem}}')\n",
            encoding="utf-8",
            newline="\n",
        )
        staged.extend([f"{package_name}/__init__.py", "tests/test_smoke.py"])

    kw = dict(
        cwd=str(repo),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        shell=False,
        **_hidden_subprocess_kwargs(),
    )
    for args in (
        ["git", "init", "-b", "main"],
        ["git", "add", *staged],
        ["git", "-c", f"user.name={repo_name}", "-c", "user.email=andromeda@local.invalid", "commit", "-m", f"initial {repo_name} workspace"],
    ):
        res = subprocess.run(args, **kw)
        if res.returncode != 0:
            raise Blocked("GIT_INIT_FAILED")
    return str(repo)


def apply_plan(
    state_root: str | Path,
    plan: dict,
    *,
    create_repo: bool = True,
    base_dir: str | Path | None = None,
) -> dict:
    """Persist a confirmed draft plan into Studio (global notes, project, notes, repo, tasks)."""
    root = Path(state_root)
    cur = transact(root, {"op": "read"})
    existing_globals = {g["text"].strip().casefold() for g in cur.get("global_notes", [])}
    for gn in plan.get("global_notes", []):
        if gn["text"].strip().casefold() not in existing_globals:
            transact(root, {"op": "global_note", "kind": gn["kind"], "text": gn["text"]})
            existing_globals.add(gn["text"].strip().casefold())

    repo_path = ""
    if create_repo:
        repo_path = init_local_repo(
            plan["repo_name"],
            package_name=plan.get("package_name", ""),
            base_dir=base_dir,
        )

    created = transact(root, {"op": "create", "name": plan["project_name"], "goal": plan["goal"]})
    p = created["project"]
    p = transact(
        root,
        {
            "op": "configure_run",
            "id": p["id"],
            "rev": p["rev"],
            "repo_path": repo_path,
            "test_preset": plan.get("test_preset", "unittest"),
        },
    )["project"]

    for pn in plan.get("project_notes", []):
        p = transact(
            root,
            {"op": "note", "id": p["id"], "rev": p["rev"], "kind": pn["kind"], "text": pn["text"]},
        )["project"]

    # Create tasks without deps first if out-of-order, then apply exact deps
    for t in plan.get("tasks", []):
        p = transact(
            root,
            {
                "op": "task",
                "id": p["id"],
                "rev": p["rev"],
                "owner": t["owner"],
                "domain": t["domain"],
                "difficulty": t.get("difficulty", "standard"),
                "title": t["title"],
                "criteria": t["criteria"],
                "weight": t["weight"],
                "deps": [d for d in t.get("deps", []) if d < t["id"]],
                "files": t["files"],
            },
        )["project"]

    # Apply any forward deps if present via edit_task
    for t in plan.get("tasks", []):
        forward = [d for d in t.get("deps", []) if d > t["id"]]
        if forward:
            p = transact(
                root,
                {"op": "edit_task", "id": p["id"], "rev": p["rev"], "task": t["id"], "deps": t["deps"]},
            )["project"]

    return transact(root, {"op": "read", "id": p["id"]})
