"""Andromeda 1.4 CLI entry point (Codex + Gemini peer engineering platform)."""
import argparse
import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from andromeda import bridge, duo
from andromeda.core import Blocked, STATE
from andromeda.version import VERSION


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2), flush=True)


async def doctor():
    info = {
        "version": VERSION,
        "python": sys.version.split()[0],
        "git": bool(shutil.which("git")),
        "studio_db": (STATE / "studio.db").is_file(),
        "codex": {"installed": False},
        "gemini": {"installed": False, "model": duo.MODEL, "overages": False},
    }
    try:
        exe = bridge.binary()
        info["codex"]["installed"] = True
        info["codex"]["binary"] = exe.name
    except Blocked as exc:
        info["codex"]["error"] = str(exc)

    try:
        duo.checked()
        info["gemini"]["installed"] = True
    except Blocked as exc:
        info["gemini"]["error"] = str(exc)

    q_google, q_codex, q_3p = await asyncio.gather(
        duo.availability(strict=False),
        duo.codex_quota(strict=False),
        duo.secondary_availability(strict=False),
        return_exceptions=True,
    )
    if isinstance(q_google, dict):
        info["gemini"]["quota"] = q_google
    else:
        info["gemini"]["quota_error"] = str(q_google) if isinstance(q_google, Blocked) else type(q_google).__name__
    if isinstance(q_3p, dict):
        info["gemini"]["secondary_pool_claude_5_5"] = q_3p

    if isinstance(q_codex, dict):
        info["codex"]["quota"] = q_codex
    else:
        info["codex"]["quota_error"] = str(q_codex) if isinstance(q_codex, Blocked) else type(q_codex).__name__

    show(info)
    return 0 if info["git"] and (info["codex"]["installed"] or info["gemini"]["installed"]) else 1


def main():
    parser = argparse.ArgumentParser(description="Andromeda 1.4 | Codex & Gemini mühendislik merkezi")
    parser.add_argument("command", nargs="?", default="doctor", choices=["doctor", "test", "version"])
    args = parser.parse_args()
    if args.command == "version":
        print(VERSION)
        return 0
    if args.command == "test":
        import unittest

        suite = unittest.defaultTestLoader.discover(str(Path(__file__).parent / "tests"))
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if args.command == "doctor":
        return asyncio.run(doctor())
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Blocked as exc:
        print("Durduruldu:", exc)
        sys.exit(2)
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("İşlem tamamlanamadı:", type(exc).__name__)
        sys.exit(1)
