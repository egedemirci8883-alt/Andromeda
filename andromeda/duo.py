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


def _expected_pins() -> set[str]:
    pins = {PIN}
    pin_file = STATE / "agy.sha512"
    if pin_file.is_file():
        custom = pin_file.read_text(encoding="utf-8-sig").strip().lower()
        if re.fullmatch(r"[0-9a-f]{128}", custom):
            pins.add(custom)
    return pins


def checked() -> None:
    if not AGY.is_file() or AGY.is_symlink():
        raise Blocked("AGY_INSTALL")
    with AGY.open("rb") as stream:
        if hashlib.file_digest(stream, "sha512").hexdigest().lower() not in _expected_pins():
            raise Blocked("AGY_INSTALL")


def arguments(text: str, *, model: str = MODEL) -> list[str]:
    settings = dict(
        useG1Credits=False,
        modelProvider="",
        toolPermission="strict",
        permissions={"deny": ["command(*)", "write_file(*)", "read_url(*)"]},
    )
    return [
        "--settings",
        json.dumps(settings, separators=(",", ":")),
        "--model",
        model,
        "--disable-slash-commands",
        "--output-format",
        "json",
        "-p",
        "Return only the requested text. No tools, files, agents or commands.\n" + text,
    ]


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


async def availability(*, strict: bool = True) -> dict:
    await asyncio.to_thread(checked)
    return remaining(await invoke(["usage", "--json"], 25), strict=strict)


def validate(text: str, *, max_len: int = 8500) -> None:
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= max_len or "\0" in text:
        raise Blocked("BAD_INPUT")
    if SENSITIVE.search(text) or PRIVATE.search(text):
        raise Blocked("SECRET_DETECTED")


async def ask(
    text: str,
    *,
    timeout: int = 175,
    max_len: int = 8500,
    max_reply: int = 60000,
    model: str = MODEL,
) -> dict:
    validate(text, max_len=max_len)
    quota = await availability(strict=True)
    started = time.monotonic()
    data = await invoke(arguments(text, model=model), timeout)
    seconds = round(time.monotonic() - started, 3)
    answer = data.get("response")
    if not isinstance(answer, str) or not answer.strip() or len(answer) > max_reply:
        raise Blocked("AGY_FAILED")
    usage = data.get("usage") or {}
    counts = {k: v for k, v in usage.items() if type(v) is int}
    in_tok = counts.get("input_tokens") or counts.get("prompt_tokens") or 0
    out_tok = counts.get("output_tokens") or counts.get("completion_tokens") or 0
    tot_tok = counts.get("total_tokens") or (in_tok + out_tok)
    return dict(
        agent="Gemini",
        model=model,
        quota=quota,
        usage=counts,
        input_tokens=in_tok,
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
