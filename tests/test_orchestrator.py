import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import TestCase

from andromeda.core import Blocked
from andromeda.orchestrator import parse_file_bundle, run_coordinated
from andromeda.studio import transact


def _rm_tree(path: Path) -> None:
    def _on_exc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=_on_exc)


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local.invalid", *args],
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        shell=False,
    )
    return res.stdout.strip()


class OrchestratorTests(TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-orch-"))
        self.addCleanup(_rm_tree, self.base)
        self.repo = self.base / "repo"
        self.ws = self.base / "worktrees"
        self.state = self.base / "state"
        self.repo.mkdir()
        _git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".state/\n.env*\n*.db\n*.key\n__pycache__/\n", encoding="utf-8")
        (self.repo / "alpha.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (self.repo / "beta.py").write_text("def mul(a, b):\n    return a * b\n", encoding="utf-8")
        (self.repo / "test_app.py").write_text(
            "import unittest\n"
            "import alpha, beta\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(alpha.add(2, 3), 5)\n"
            "        self.assertEqual(beta.mul(2, 3), 6)\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", ".gitignore", "alpha.py", "beta.py", "test_app.py")
        _git(self.repo, "commit", "-m", "initial")

    def test_parse_file_bundle_and_guards(self):
        raw = (
            "=== FILE: alpha.py ===\n"
            "```python\n"
            "def add(a, b):\n"
            "    return a + b\n"
            "```\n"
            "=== END FILE ===\n"
        )
        out = parse_file_bundle(raw, allowed_files=["alpha.py"])
        self.assertEqual(out, {"alpha.py": "def add(a, b):\n    return a + b\n"})

        with self.assertRaisesRegex(Blocked, "OWNERSHIP_VIOLATION"):
            parse_file_bundle(raw, allowed_files=["beta.py"])

        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            parse_file_bundle("=== FILE: .env ===\nSECRET=1\n=== END FILE ===\n")

        with self.assertRaisesRegex(Blocked, "BAD_BUNDLE_FORMAT"):
            parse_file_bundle("no file headers here")

    def test_coordinated_parallel_run_peer_review_and_integration(self):
        main_before = _git(self.repo, "rev-parse", "main")
        barrier = threading.Barrier(2, timeout=10)

        def fake_codex(_prompt: str) -> dict:
            barrier.wait()
            return {
                "text": "=== FILE: alpha.py ===\ndef add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n=== END FILE ===\n",
                "input_tokens": 500,
                "cached_input_tokens": 200,
                "output_tokens": 80,
                "total_tokens": 580,
                "seconds": 0.4,
                "overages": False,
            }

        def fake_gemini(_prompt: str) -> dict:
            barrier.wait()
            return {
                "text": "=== FILE: beta.py ===\ndef mul(a, b):\n    return a * b\n\ndef sq(x):\n    return x * x\n=== END FILE ===\n",
                "input_tokens": 600,
                "cached_input_tokens": 0,
                "output_tokens": 90,
                "total_tokens": 690,
                "seconds": 0.5,
                "overages": False,
            }

        res = run_coordinated(
            self.repo,
            self.ws,
            self.state,
            "v10run",
            [
                {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "prompt": "p1", "criteria": "alpha passes"},
                {"agent": "Gemini", "task_id": 2, "files": ["beta.py"], "prompt": "p2", "criteria": "beta passes"},
            ],
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
        )

        self.assertTrue(res["ok"])
        self.assertEqual(len(res["reviews"]), 2)
        self.assertEqual({r["reviewer"] for r in res["reviews"]}, {"Codex", "Gemini"})
        self.assertEqual([i["status"] for i in res["integrations"]], ["MERGED", "MERGED"])
        integ = Path(res["integration_worktree"])
        self.assertIn("def sub", (integ / "alpha.py").read_text(encoding="utf-8"))
        self.assertIn("def sq", (integ / "beta.py").read_text(encoding="utf-8"))
        self.assertEqual(_git(self.repo, "rev-parse", "main"), main_before)

    def test_studio_archive_edit_task_and_live_quota_leadership(self):
        root = self.base / "studio"
        p = transact(root, dict(op="create", name="V1", goal="Test"))["project"]

        def ch(op, **kw):
            nonlocal p
            p = transact(root, dict(op=op, id=p["id"], rev=p["rev"], **kw))["project"]
            return p

        ch("task", owner="Codex", domain="architecture", title="Eski", criteria="K1", weight=2)
        ch("edit_task", task=1, title="Yeni", criteria="K2", domain="backend", weight=4)
        self.assertEqual(p["tasks"][0]["title"], "Yeni")
        self.assertEqual(p["tasks"][0]["domain"], "backend")
        self.assertEqual(p["tasks"][0]["weight"], 4)

        # Live quota < 5% for Gemini (which fair rotation would pick) rotates leadership to Codex
        read_low = transact(
            root,
            dict(op="read", id=p["id"], quotas={"Codex": {"window": 80, "weekly": 90}, "Gemini": {"window": 2, "weekly": 50}}),
        )["project"]
        self.assertEqual(read_low["leadership"]["architecture"]["leader"], "Codex")
        self.assertEqual(read_low["leadership"]["architecture"]["basis"], "quota_guard")

        read_both_low = transact(
            root,
            dict(op="read", id=p["id"], quotas={"Codex": {"window": 2, "weekly": 50}, "Gemini": {"window": 2, "weekly": 50}}),
        )["project"]
        self.assertIsNone(read_both_low["leadership"]["architecture"]["leader"])
        self.assertEqual(read_both_low["leadership"]["architecture"]["basis"], "blocked")

        # Archive & unarchive project
        ch("archive", archived=True)
        self.assertTrue(p["archived"])
        ch("archive", archived=False)
        self.assertFalse(p["archived"])
        self.assertEqual(p["metrics"]["total_tasks"], 1)
