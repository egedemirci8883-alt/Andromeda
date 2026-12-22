"""Core paths, fixed non-sensitive error codes, file locks, and privacy regexes."""
from contextlib import contextmanager
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".state"

SENSITIVE = re.compile(
    r"(?i)(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:[a-z]:[\\/]|/(?:home|users)/)|\bbearer\s+\S+"
    r"|(?:password|secret|token|api[_ -]?key|parola|şifre)['\"]?\s*[:=]\s*\S+"
    r"|(?:github_pat_|ghp_|AKIA|nvapi-)[\w-]{6,}|\b\d{11,16}\b)"
)
PRIVATE = re.compile(
    r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[a-zA-Z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,})"
)


class Blocked(Exception):
    """Only fixed, non-sensitive error codes go in here."""


@contextmanager
def exclusive(name, root=STATE):
    """OS releases the file lock even if the process is interrupted."""
    root.mkdir(exist_ok=True, parents=True)
    with (root / (name + ".lock")).open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Blocked("BUSY") from None
        yield
