"""Subscription-only Gemini (Antigravity CLI) and Codex quota/execution bridge.

Zero paid API keys, zero credit overages (useG1Credits=False), zero retries.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from . import bridge
from .core import Blocked, PRIVATE, SENSITIVE, STATE
from .version import VERSION

AGY = STATE / "agy.exe"
if not AGY.is_file():
    AGY = STATE.parent.parent / "Andromeda" / ".state" / "agy.exe"
PIN = "21c225dd4ffa6f7981768bc51deb5cb16dfb9a99487077776e4c52a67a0b5274ddc849c3e2fa99400a620a5122fed90e446c48ec9ec84004c42c6722668424f2"
MODEL = "gemini-4-neon-medium"
CLEAN = (
    "PATH USERPROFILE SYSTEMROOT TEMP TMP WINDIR APPDATA LOCALAPPDATA "
    "COMSPEC SYSTEMDRIVE PATHEXT HOMEDRIVE HOMEPATH PROGRAMDATA"
).split()


def environment() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper() in CLEAN}


@contextmanager
def _safe_tempdir(prefix: str = "andromeda-"):
    """Non-recursive temp dir cleanup avoiding Python 3.12.0 Windows RecursionError."""
    path = tempfile.mkdtemp(prefix=prefix)
    try:
        yield path
    finally:
        try:
            shutil.rmtree(path, ignore_errors=True)
        except Exception:
            pass


_TRUSTED_AGY_DIRS = (
    STATE.resolve(),
    (STATE.parent.parent / "Andromeda" / ".state").resolve(),
)


def checked() -> None:
    if not AGY.is_file() or AGY.is_symlink():
        raise Blocked("AGY_INSTALL")
    resolved = AGY.resolve()
    if resolved.parent not in _TRUSTED_AGY_DIRS or resolved.name.lower() != "agy.exe":
        raise Blocked("AGY_INSTALL")
    with resolved.open("rb") as stream:
        header = stream.read(2)
        if header != b"MZ":
            raise Blocked("AGY_INSTALL")
        pin_file = STATE / "agy.sha512"
        if pin_file.is_file():
            custom = pin_file.read_text(encoding="utf-8-sig").strip().lower()
            if re.fullmatch(r"[0-9a-f]{128}", custom):
                stream.seek(0)
                if hashlib.file_digest(stream, "sha512").hexdigest().lower() != custom:
                    raise Blocked("AGY_INSTALL")


_VALID_EFFORTS = frozenset({"none", "low", "medium", "high"})
_CONV_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,80}$")


_EFFORT_SUFFIXES = ("-low", "-medium", "-high", "-xhigh")


def arguments(
    text: str,
    *,
    model: str = MODEL,
    effort: str | None = None,
    conversation_id: str | None = None,
    json_schema: dict | str | None = None,
) -> list[str]:
    settings = dict(
        useG1Credits=False,
        modelProvider="",
        toolPermission="strict",
        permissions={"deny": ["command(*)", "write_file(*)", "read_url(*)"]},
    )
    args = [
        "--settings",
        json.dumps(settings, separators=(",", ":")),
        "--model",
        model,
        "--disable-slash-commands",
        "--output-format",
        "json",
    ]
    if json_schema is not None:
        schema_str = json.dumps(json_schema, separators=(",", ":")) if isinstance(json_schema, dict) else str(json_schema)
        args.extend(["--json-schema", schema_str])
    if effort is not None:
        if effort not in _VALID_EFFORTS:
            raise Blocked("BAD_INPUT")
        # agy model IDs ending in -low/-medium/-high/-xhigh already encode effort and reject a mismatched --effort flag
        if not model.endswith(_EFFORT_SUFFIXES):
            args.extend(["--effort", effort])
    if conversation_id is not None:
        if not isinstance(conversation_id, str) or not _CONV_ID_RE.fullmatch(conversation_id):
            raise Blocked("BAD_INPUT")
        args.extend(["--conversation", conversation_id])
    args.extend([
        "-p",
        "Return only the requested text. No tools, files, agents or commands.\n" + text,
    ])
    return args


async def invoke(args: list[str], timeout: int) -> dict:
    with _safe_tempdir(prefix="andromeda-agy-") as folder:
        proc = await asyncio.create_subprocess_exec(
            str(AGY),
            *args,
            env=environment(),
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode:
            raise Blocked("AGY_FAILED")
        try:
            data = json.loads(out)
        except ValueError:
            raise Blocked("AGY_FAILED") from None
        if not isinstance(data, dict) or data.get("status") != "SUCCESS":
            raise Blocked("AGY_FAILED")
        return data


def remaining(data: dict, *, strict: bool = True) -> dict:
    values: dict[str, int] = {}
    for key, value in re.findall(
        r"(?m)^Gemini Models\t(Weekly|Five Hour) Limit Remaining\t([0-9]{1,3})%(?:\t|$)",
        str(data.get("response", "")),
    ):
        values[key] = int(value)
    if len(values) != 2 or not all(0 <= v <= 100 for v in values.values()):
        raise Blocked("AGY_QUOTA")
    low = any(v < 5 for v in values.values())
    if strict and low:
        raise Blocked("AGY_QUOTA")
    out = dict(weekly=values["Weekly"], window=values["Five Hour"])
    if not strict:
        out["low"] = low
    return out


def secondary_remaining(data: dict, *, strict: bool = False) -> dict | None:
    """Parse Antigravity's independent 2nd subscription quota pool (Claude / 3P models)."""
    values: dict[str, int] = {}
    for key, value in re.findall(
        r"(?m)^Claude and GPT models\t(Weekly|Five Hour) Limit Remaining\t([0-9]{1,3})%(?:\t|$)",
        str(data.get("response", "")),
    ):
        values[key] = int(value)
    if len(values) != 2 or not all(0 <= v <= 100 for v in values.values()):
        if strict:
            raise Blocked("AGY_QUOTA")
        return None
    low = any(v < 5 for v in values.values())
    if strict and low:
        raise Blocked("AGY_QUOTA")
    out: dict = dict(weekly=values["Weekly"], window=values["Five Hour"])
    if not strict:
        out["low"] = low
    return out


async def availability(*, strict: bool = True) -> dict:
    await asyncio.to_thread(checked)
    return remaining(await invoke(["usage", "--json"], 25), strict=strict)


async def secondary_availability(*, strict: bool = False) -> dict | None:
    await asyncio.to_thread(checked)
    return secondary_remaining(await invoke(["usage", "--json"], 25), strict=strict)


async def availability_for_model(model: str = MODEL, *, strict: bool = True) -> dict:
    if model.startswith("claude-"):
        q = await secondary_availability(strict=strict)
        if q is None:
            raise Blocked("AGY_QUOTA")
        return q
    return await availability(strict=strict)


def validate(text: str, *, max_len: int = 8500) -> None:
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= max_len or "\0" in text:
        raise Blocked("BAD_INPUT")
    if SENSITIVE.search(text) or PRIVATE.search(text):
        raise Blocked("SECRET_DETECTED")


async def ask(
    text: str,
    *,
    timeout: int = 360,
    max_len: int = 8500,
    max_reply: int = 60000,
    model: str = MODEL,
    effort: str | None = None,
    conversation_id: str | None = None,
    json_schema: dict | str | None = None,
) -> dict:
    validate(text, max_len=max_len)
    quota = await availability_for_model(model, strict=True)
    started = time.monotonic()
    data = await invoke(
        arguments(text, model=model, effort=effort, conversation_id=conversation_id, json_schema=json_schema),
        timeout,
    )
    seconds = round(time.monotonic() - started, 3)
    answer = data.get("response")
    if not isinstance(answer, str) or not answer.strip() or len(answer) > max_reply:
        raise Blocked("AGY_FAILED")
    usage = data.get("usage") or {}
    counts = {k: v for k, v in usage.items() if type(v) is int}
    in_tok = counts.get("input_tokens") or counts.get("prompt_tokens") or 0
    cached_tok = counts.get("cache_read_tokens") or counts.get("cached_input_tokens") or 0
    think_tok = counts.get("thinking_tokens") or 0
    out_tok = counts.get("output_tokens") or counts.get("completion_tokens") or 0
    tot_tok = counts.get("total_tokens") or (in_tok + out_tok)
    conv_out = data.get("conversation_id") or data.get("session_id") or ""
    return dict(
        agent="Gemini",
        model=model,
        effort=effort,
        conversation_id=conv_out if isinstance(conv_out, str) else "",
        quota=quota,
        usage=counts,
        input_tokens=in_tok,
        cached_input_tokens=cached_tok,
        thinking_tokens=think_tok,
        output_tokens=out_tok,
        total_tokens=tot_tok,
        seconds=seconds,
        reply=answer,
        text=answer,
        overages=False,
    )


def codex_remaining(r: dict, *, strict: bool = True) -> dict:
    credits = r.get("credits") or {}
    if (
        r.get("planType") not in ("plus", "pro")
        or credits.get("hasCredits") is not False
        or credits.get("unlimited") is not False
        or credits.get("balance") not in ("0", "0.00")
        or r.get("spendControlReached")
    ):
        raise Blocked("CODEX_BUDGET")
    vals = [(r.get(key) or {}).get("usedPercent") for key in ("primary", "secondary")]
    if any(type(v) is not int or not 0 <= v <= 100 for v in vals):
        raise Blocked("CODEX_BUDGET")
    rate_hit = bool(r.get("rateLimitReachedType"))
    low = rate_hit or any(v > 90 for v in vals)
    if strict and low:
        raise Blocked("CODEX_BUDGET")
    out = dict(window=100 - vals[0], weekly=100 - vals[1])
    if not strict:
        out["low"] = low
    return out


async def codex_quota(*, strict: bool = True) -> dict:
    with _safe_tempdir(prefix="andromeda-codexq-") as dst:
        proc = await asyncio.create_subprocess_exec(
            str(bridge.binary()),
            "app-server",
            env=environment(),
            cwd=dst,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            limit=4000000,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            async with asyncio.timeout(20):
                for i, (key, args) in enumerate(
                    [
                        ("initialize", dict(clientInfo=dict(name="andromeda", version=VERSION))),
                        ("account/rateLimits/read", {}),
                    ]
                ):
                    proc.stdin.write((json.dumps(dict(method=key, id=i, params=args)) + "\n").encode())
                    await proc.stdin.drain()
                    while True:
                        line = await proc.stdout.readline()
                        if not line:
                            raise Blocked("CODEX_BUDGET")
                        data = json.loads(line)
                        if data.get("id") == i:
                            break
                return codex_remaining((data.get("result") or {}).get("rateLimits") or {}, strict=strict)
        finally:
            proc.stdin.close()
            if proc.returncode is None:
                proc.terminate()
            await proc.wait()
