"""Codex CLI discovery and isolated read-only execution (Andromeda 1.0)."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from .core import Blocked, PRIVATE, SENSITIVE, STATE

CLEAN_ENV = frozenset({
    "SYSTEMROOT", "WINDIR", "PATH", "APPDATA", "LOCALAPPDATA", "USERPROFILE",
    "HOMEDRIVE", "HOMEPATH", "TEMP", "TMP", "COMSPEC", "PATHEXT",
    "SYSTEMDRIVE", "PROGRAMFILES", "PROGRAMFILES(X86)",
})


def clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper() in CLEAN_ENV}


def _appx_codex_paths(apps_dir: Path) -> list[Path]:
    found: list[Path] = []
    try:
        import winreg

        key_path = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                    i += 1
                except OSError:
                    break
                if not name.startswith("OpenAI.Codex_"):
                    continue
                try:
                    with winreg.OpenKey(k, name) as sk:
                        root, _ = winreg.QueryValueEx(sk, "PackageRootFolder")
                    exe = Path(root) / "app" / "resources" / "codex.exe"
                    if (
                        exe.name.lower() == "codex.exe"
                        and exe.is_file()
                        and exe.resolve().is_relative_to(apps_dir.resolve())
                    ):
                        found.append(exe)
                except OSError:
                    continue
    except (ImportError, OSError):
        pass
    return found


def binary() -> Path:
    apps_dir = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "WindowsApps"
    direct = shutil.which("codex.exe")
    if direct and Path(direct).name.lower() == "codex.exe" and Path(direct).is_file():
        return Path(direct)
    for finder in (
        lambda: list(apps_dir.glob("OpenAI.Codex_*/app/resources/codex.exe")),
        lambda: _appx_codex_paths(apps_dir),
    ):
        try:
            paths = finder()
            if paths:
                return max(paths, key=lambda f: f.stat().st_mtime)
        except OSError:
            pass
    for path in (STATE / "codex_path.txt", STATE.parent.parent / "Andromeda" / ".state" / "codex_path.txt"):
        if path.is_file():
            exe = Path(path.read_text(encoding="utf-8-sig").strip())
            if (
                exe.name.lower() == "codex.exe"
                and exe.is_file()
                and exe.resolve().is_relative_to(apps_dir.resolve())
                and exe.parent.parent.parent.name.startswith("OpenAI.Codex_")
            ):
                return exe
    raise Blocked("CODEX_MISSING")


async def execute(args: list[str], folder: str | Path, stdin: bytes, timeout: int) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        str(binary()),
        *args,
        cwd=str(folder),
        env=clean_env(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        async with asyncio.timeout(timeout):
            out, err = await proc.communicate(stdin)
            return proc.returncode or 0, out, err
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


@contextmanager
def _safe_tempdir(prefix: str = "andromeda-codex-"):
    """Non-recursive temp dir cleanup avoiding Python 3.12.0 Windows RecursionError."""
    path = tempfile.mkdtemp(prefix=prefix)
    try:
        yield path
    finally:
        try:
            shutil.rmtree(path, ignore_errors=True)
        except Exception:
            pass


def validate_codex_prompt(prompt: str, *, max_len: int = 90000) -> None:
    """Enforce identical privacy/secret egress guardrails on Codex as on Gemini."""
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= max_len or "\0" in prompt:
        raise Blocked("BAD_INPUT")
    if SENSITIVE.search(prompt) or PRIVATE.search(prompt):
        raise Blocked("SECRET_DETECTED")


async def run_codex(
    prompt: str,
    *,
    timeout: int = 240,
    reasoning_effort: str = "low",
    max_len: int = 90000,
    output_schema: dict | None = None,
) -> dict:
    """Run one bounded, ephemeral, read-only Codex CLI turn and return exact usage."""
    validate_codex_prompt(prompt, max_len=max_len)
    started = time.monotonic()
    with _safe_tempdir(prefix="andromeda-codex-") as folder:
        args = [
            "-a", "never",
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--no-read-memories",
            "--no-subagents",
            "--skip-git-repo-check",
            "--sandbox", "read-only",
            "--web-search", "disabled",
            "--effort", reasoning_effort,
            "--reasoning-summary", "none",
            "--json",
        ]
        for feature in ("shell_tool", "apps", "plugins", "multi_agent", "shell_snapshot"):
            args.extend(["--disable", feature])
        if isinstance(output_schema, dict):
            schema_path = Path(folder) / "output_schema.json"
            schema_path.write_text(json.dumps(output_schema, separators=(",", ":")), encoding="utf-8")
            args.extend(["--output-schema", str(schema_path)])
        args.append("-")
        rc, out, _err = await execute(args, folder, prompt.encode("utf-8"), timeout)
    seconds = round(time.monotonic() - started, 3)
    if rc != 0:
        raise Blocked("CODEX_FAILED")

    answer = ""
    input_tokens = 0
    cached_tokens = 0
    output_tokens = 0
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "agent_message":
            answer = item.get("text", "")
        if event.get("type") == "turn.completed":
            usage = event.get("usage") or {}
            if type(usage.get("input_tokens")) is int:
                input_tokens = usage["input_tokens"]
            if type(usage.get("cached_input_tokens")) is int:
                cached_tokens = usage["cached_input_tokens"]
            if type(usage.get("output_tokens")) is int:
                output_tokens = usage["output_tokens"]

    if not answer.strip():
        raise Blocked("EMPTY_RESPONSE")
    return {
        "agent": "Codex",
        "text": answer,
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "non_cached_tokens": max(0, input_tokens - cached_tokens) + output_tokens,
        "seconds": seconds,
        "overages": False,
    }
