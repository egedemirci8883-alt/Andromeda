import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".state"


class Blocked(Exception):
    """Only fixed, non-sensitive error codes go in here."""


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["ollama", "nvidia"]
    model: str
    digest: str | None = None
    enabled: bool = False


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    port: int = Field(ge=1024, le=65535)
    profiles: dict[str, Profile]

    def select(self, name):
        profile = self.profiles.get(name)
        if not profile:
            raise Blocked("UNKNOWN_PROFILE")
        if profile.provider != "ollama":
            raise Blocked("BILLING_UNVERIFIED")
        if not profile.enabled or not profile.digest:
            raise Blocked("PROFILE_DISABLED")
        return profile

    def active(self):
        return [k for k, v in self.profiles.items()
                if v.enabled and v.provider == "ollama" and v.digest]


def config():
    return Registry.model_validate_json((ROOT / "config.json").read_bytes())


class Pilot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal["0.1"]
    task_id: Literal["T001"]
    status: Literal["DRAFT"]
    execution_enabled: Literal[False]
    prerequisites: list[str]
    baseline_commit: None
    workspace: None
    agent: Literal["cline"]
    model_candidate: str
    billing_verified_at: None
    data_class: Literal["synthetic_only"]
    approval_mode: Literal["manual"]
    allowed_write_files: list[str]
    allowed_agent_commands: list[str] = Field(max_length=0)
    allow_fallback: Literal[False]
    allow_dependencies: Literal[False]
    max_attempts: int = Field(ge=1, le=2)
    timeout_seconds_total: int = Field(ge=1, le=900)
    max_extra_cost_usd: Literal[0]
    goal: str
    verification: dict

    @model_validator(mode="after")
    def fixed_files(self):
        if self.allowed_write_files != ["src/ozet.py", "tests/test_ozet.py"]:
            raise ValueError("T001 paths")
        return self


def pilot():
    return Pilot.model_validate_json((ROOT / "T001.json").read_bytes())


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


class Job:
    transitions = {
        "NEW": {"RUNNING"},
        "RUNNING": {"TESTING", "REVIEW"},
        "TESTING": {"RUNNING", "REVIEW", "DONE"},
        "REVIEW": set(), "DONE": set(),
    }

    def __init__(self, kind, root=STATE, limit=900):
        self.root, self.kind = root, kind
        self.id = uuid.uuid4().hex
        self.started = time.monotonic()
        self.limit = limit
        self.status = None
        self.attempt = 0
        self.record("NEW")

    @property
    def remaining(self):
        seconds = self.limit - (time.monotonic() - self.started)
        if seconds <= 0:
            raise Blocked("TIMEOUT")
        return seconds

    def record(self, status, **fields):
        if self.status is not None:
            allowed = self.transitions.get(self.status)
            if not allowed or (status not in allowed and status not in {"FAILED","BLOCKED","CANCELLED"}):
                raise ValueError("state")
        if status == "RUNNING":
            if self.attempt >= 2:
                raise Blocked("ATTEMPT_LIMIT")
            self.attempt += 1
        allowed_fields = {"passed", "total", "tokens", "reason", "approved", "denied",
                          "matches", "digest", "tests", "stream", "http"}
        if set(fields) - allowed_fields:
            raise ValueError("unsafe log fields")
        event = dict(id=self.id, kind=self.kind, status=status, attempt=self.attempt,
                     at=int(time.time()), elapsed=round(time.monotonic()-self.started, 3),
                     **fields)
        self.root.mkdir(parents=True, exist_ok=True)
        row = json.dumps(event, ensure_ascii=True)
        with closing(sqlite3.connect(self.root / "jobs.db")) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT, event TEXT)")
            db.execute("INSERT INTO events VALUES(?,?)", (self.id, row))
        with (self.root / "events.jsonl").open("a", encoding="utf8") as f:
            f.write(row + "\n")
        self.status = status
        return event


def history(root=STATE):
    if not (root / "jobs.db").is_file():
        return []
    with closing(sqlite3.connect(root / "jobs.db")) as db:
        rows = db.execute("SELECT event FROM events WHERE rowid IN "
                          "(SELECT MAX(rowid) FROM events GROUP BY id) ORDER BY rowid DESC LIMIT 20")
        return [json.loads(r[0]) for r in rows]
