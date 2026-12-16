"""Only reviewed, hash-pinned fixtures are executed. Never take a user path."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .core import ROOT, Blocked, pilot
from .agent import fingerprint

REVIEWED = "f5b5b9ef2dec4e634d8eb709d860588979b7a734aab5321e1f34829e45035934"


def matches(case, rc, stdout, stderr):
    out, err = stdout.replace("\r\n","\n"), stderr.replace("\r\n","\n")
    if rc != case["exit"] or err != case["stderr"]:
        return False
    if "stdout_json" not in case:
        return out == case["stdout"]
    if len(out.splitlines()) != 1:
        return False
    try:
        pairs = json.loads(out, object_pairs_hook=lambda pairs: pairs)
        return (out.strip().startswith("{") and len(pairs) == 2
                and all(type(value) is int for _, value in pairs)
                and dict(pairs) == case["stdout_json"])
    except (ValueError, TypeError):
        return False


def check_reference(job):
    task = pilot()
    checks = json.loads((ROOT / "reference.sha256.json").read_text(encoding="utf8"))
    changes = []
    for name in task.allowed_write_files:
        content = (ROOT / "reference" / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != checks[name]:
            raise Blocked("REFERENCE_CHANGED")
        changes.append((name, content))
    return _run(job, task, changes)


def check_reviewed(job):
    task = pilot()
    files = json.loads((ROOT / "tests/fixtures/qwen-t001.json").read_text(encoding="utf8"))
    if fingerprint(files) != REVIEWED or set(files) != set(task.allowed_write_files):
        raise Blocked("REVIEWED_FILES_CHANGED")
    return _run(job, task, [(name, files[name].encode()) for name in task.allowed_write_files])


def _run(job, task, changes):
    job.record("RUNNING")
    with tempfile.TemporaryDirectory(dir=job.root) as tmp:
        for name, content in changes:
            path = Path(tmp) / name
            path.parent.mkdir()
            path.write_bytes(content)

        def run(args, data=""):
            env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
            result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", *args],
                                    input=data.encode(), capture_output=True, cwd=tmp, env=env,
                                    timeout=min(10,job.remaining), shell=False,
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            return result.returncode, result.stdout.decode(), result.stderr.decode()

        job.record("TESTING")
        rc, _, report = run(["-m","unittest","discover","-s","tests","-p","test_*.py"])
        count = re.search(r"Ran (\d+) tests?", report)
        tests = int(count[1]) if count and rc == 0 and report.strip().endswith("OK") else 0
        cases = task.verification["machine_cases"]
        passed = sum(matches(c, *run(["src/ozet.py"], c["stdin"])) for c in cases)
        ok = tests >= 2 and passed == len(cases) == 10
        return job.record("DONE" if ok else "FAILED", passed=passed, total=len(cases), tests=tests)
