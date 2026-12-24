"""Core paths, fixed non-sensitive error codes, file locks, and privacy regexes."""
from contextlib import contextmanager
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".state"

SENSITIVE = re.compile(
    r"(?i)(?:[\w.+-]+@(?!example\.(?:com|org|net)\b|local\.invalid\b|test\.local\b)[\w.-]+\.[a-z]{2,}"
    r"|(?:(?<![A-Za-z0-9_])[A-Za-z]:\\(?![nrtbf\"'\\])[^\s\"'<>|]{2,}|(?<![A-Za-z0-9_])/(?:home|users)/[A-Za-z0-9_.-]+/)"
    r"|\bbearer\s+[A-Za-z0-9._\-]{8,}"
    r"|\b(?:password|secret|token|api[_ -]?key|parola|şifre)['\"]?\s*(?::\s*(?!(?:str|int|bytes|bool|float|None|Any|Optional|Union|dict|list)\b)|=\s*(?!(?:(?:None|False|True|0)\b|\"\"|'')))[^\s,)\]}]+"
    r"|(?:github_pat_|ghp_|AKIA[0-9A-Z]{12,}|nvapi-)[\w-]{6,}"
    r"|\b(?:\d{4}[-\s]){3}\d{4}\b)"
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
