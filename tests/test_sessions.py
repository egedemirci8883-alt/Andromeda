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
from andromeda.sessions import ABORTED, ACTIVE, DONE, FAILED, SessionManager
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


class ParallelSessionTests(TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-sess-"))
        self.addCleanup(_rm_tree, self.base)
        self.repo = self.base / "repo"
        self.ws = self.base / "worktrees"
        self.state = self.base / "state"
        self.repo.mkdir()
        _git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".state/\n.env*\n*.db\n*.key\n__pycache__/\n", encoding="utf-8")
        (self.repo / "alpha.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (self.repo / "beta.py").write_text("def mul(a, b):\n    return a * b\n", encoding="utf-8")
        (self.repo / "test_sample.py").write_text(
            "import unittest\n"
            "import alpha, beta\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(alpha.add(2, 3), 5)\n"
            "        self.assertEqual(beta.mul(2, 3), 6)\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", ".gitignore", "alpha.py", "beta.py", "test_sample.py")
        _git(self.repo, "commit", "-m", "initial")
        self.mgr = SessionManager(self.state)

    def _test_cmd(self):
        return [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"]

    def test_concurrent_open_codex_and_gemini_parallel(self):
        s_codex = self.mgr.open_session(self.repo, self.ws, "p1", "Codex", 1, ["alpha.py"])
        self.assertEqual(s_codex["status"], ACTIVE)
        self.assertEqual(s_codex["branch"], "andromeda/p1/codex")

        # Codex begins editing its worktree (now dirty) while Gemini opens its own parallel session
        (Path(s_codex["worktree_path"]) / "alpha.py").write_text("def add(a, b):\n    return a + b\n# wip\n", encoding="utf-8")

        # Same agent cannot open a second concurrent session
        with self.assertRaisesRegex(Blocked, "AGENT_BUSY"):
            self.mgr.open_session(self.repo, self.ws, "p1", "Codex", 2, ["gamma.py"])

        # Overlapping file across agents is blocked
        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            self.mgr.open_session(self.repo, self.ws, "p1", "Gemini", 2, ["Alpha.py"])

        # Private file is blocked
        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            self.mgr.open_session(self.repo, self.ws, "p1", "Gemini", 2, [".state/studio.db"])

        # Disjoint file for Gemini opens cleanly in parallel while Codex is active & dirty
        s_gemini = self.mgr.open_session(self.repo, self.ws, "p1", "Gemini", 2, ["beta.py"])
        self.assertEqual(s_gemini["status"], ACTIVE)
        self.assertEqual(s_gemini["branch"], "andromeda/p1/gemini")

        active = self.mgr.list_sessions("p1", status=ACTIVE)
        self.assertEqual([x["agent"] for x in active], ["Codex", "Gemini"])

    def test_heartbeat_and_stale_lease_recovery_preserves_dirty_files(self):
        s = self.mgr.open_session(self.repo, self.ws, "p2", "Codex", 1, ["alpha.py"], lease_sec=60, now=1000.0)
        wip = Path(s["worktree_path"]) / "alpha.py"
        wip.write_text("# unsaved work\n", encoding="utf-8")

        # Wrong token rejected
        with self.assertRaisesRegex(Blocked, "BAD_TOKEN"):
            self.mgr.heartbeat(s["id"], "wrong-token", now=1020.0)

        # Valid heartbeat extends lease
        hb = self.mgr.heartbeat(s["id"], s["token"], now=1030.0)
        self.assertEqual(hb["heartbeat_at"], 1030.0)
        self.assertEqual(self.mgr.recover_stale("p2", now=1080.0), [])

        # Past lease expiry -> recovered cleanly without touching dirty files
        recovered = self.mgr.recover_stale("p2", now=1095.0)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["status"], ABORTED)
        self.assertEqual(recovered[0]["reason"], "LEASE_EXPIRED")
        self.assertEqual(wip.read_text(encoding="utf-8"), "# unsaved work\n")

        # Heartbeat and close on already-closed session rejected
        with self.assertRaisesRegex(Blocked, "SESSION_CLOSED"):
            self.mgr.heartbeat(s["id"], s["token"], now=1100.0)
        with self.assertRaisesRegex(Blocked, "SESSION_CLOSED"):
            self.mgr.close_session(s["id"], s["token"], DONE)

    def test_parallel_threads_real_concurrent_execution_and_integration(self):
        main_before = _git(self.repo, "rev-parse", "main")
        barrier = threading.Barrier(2, timeout=10)

        def codex_worker(ctx):
            barrier.wait()  # Proves Codex and Gemini run concurrently
            ctx["heartbeat"]()
            (ctx["worktree_path"] / "alpha.py").write_text(
                "def add(a, b):\n    return a + b\n\ndef inc(x):\n    return x + 1\n",
                encoding="utf-8",
            )
            return {"proof": "alpha updated", "tokens": 120}

        def gemini_worker(ctx):
            barrier.wait()  # Proves Codex and Gemini run concurrently
            ctx["heartbeat"]()
            (ctx["worktree_path"] / "beta.py").write_text(
                "def mul(a, b):\n    return a * b\n\ndef dbl(x):\n    return x * 2\n",
                encoding="utf-8",
            )
            return {"proof": "beta updated", "tokens": 150}

        result = self.mgr.run_parallel(
            self.repo,
            self.ws,
            "p_par",
            [
                {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "worker": codex_worker, "commit_message": "T1 alpha"},
                {"agent": "Gemini", "task_id": 2, "files": ["beta.py"], "worker": gemini_worker, "commit_message": "T2 beta"},
            ],
            integrate=True,
            test_cmd=self._test_cmd(),
        )

        self.assertTrue(result["ok"])
        self.assertEqual([s["status"] for s in result["sessions"]], [DONE, DONE])
        self.assertEqual([i["status"] for i in result["integrations"]], ["MERGED", "MERGED"])
        integ_wt = self.ws / "p_par" / "integration"
        self.assertIn("def inc", (integ_wt / "alpha.py").read_text(encoding="utf-8"))
        self.assertIn("def dbl", (integ_wt / "beta.py").read_text(encoding="utf-8"))
        # Main branch never touched
        self.assertEqual(_git(self.repo, "rev-parse", "main"), main_before)

    def test_worker_ownership_violation_isolated_from_sibling(self):
        def codex_worker(ctx):
            (ctx["worktree_path"] / "alpha.py").write_text(
                "def add(a, b):\n    return a + b\n# codex ok\n",
                encoding="utf-8",
            )
            return {"proof": "ok"}

        def rogue_gemini_worker(ctx):
            # Modifies alpha.py which belongs to Codex, not Gemini
            (ctx["worktree_path"] / "alpha.py").write_text("# unauthorized\n", encoding="utf-8")
            return {"proof": "rogue"}

        result = self.mgr.run_parallel(
            self.repo,
            self.ws,
            "p_rogue",
            [
                {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "worker": codex_worker},
                {"agent": "Gemini", "task_id": 2, "files": ["beta.py"], "worker": rogue_gemini_worker},
            ],
            integrate=True,
            test_cmd=self._test_cmd(),
        )

        self.assertFalse(result["ok"])
        by_agent = {s["agent"]: s for s in result["sessions"]}
        self.assertEqual(by_agent["Codex"]["status"], DONE)
        self.assertEqual(by_agent["Gemini"]["status"], FAILED)
        self.assertEqual(by_agent["Gemini"]["reason"], "OWNERSHIP_VIOLATION")

        integ_by_agent = {i["agent"]: i for i in result["integrations"]}
        self.assertEqual(integ_by_agent["Codex"]["status"], "MERGED")
        self.assertEqual(integ_by_agent["Gemini"]["status"], "SKIPPED_SESSION_FAILED")

        integ_wt = self.ws / "p_rogue" / "integration"
        alpha_text = (integ_wt / "alpha.py").read_text(encoding="utf-8")
        self.assertIn("# codex ok", alpha_text)
        self.assertNotIn("# unauthorized", alpha_text)

    def test_worker_exception_does_not_crash_sibling_and_preserves_wip(self):
        def codex_worker(ctx):
            (ctx["worktree_path"] / "alpha.py").write_text("def add(a, b):\n    return a + b\n# ok\n", encoding="utf-8")
            return {"proof": "ok"}

        def crashing_gemini_worker(ctx):
            (ctx["worktree_path"] / "beta.py").write_text("# partial wip\n", encoding="utf-8")
            raise RuntimeError("boom")

        result = self.mgr.run_parallel(
            self.repo,
            self.ws,
            "p_err",
            [
                {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "worker": codex_worker},
                {"agent": "Gemini", "task_id": 2, "files": ["beta.py"], "worker": crashing_gemini_worker},
            ],
            integrate=False,
        )
        self.assertFalse(result["ok"])
        by_agent = {s["agent"]: s for s in result["sessions"]}
        self.assertEqual(by_agent["Codex"]["status"], DONE)
        self.assertEqual(by_agent["Gemini"]["status"], FAILED)
        self.assertEqual(by_agent["Gemini"]["reason"], "RuntimeError")
        # Dirty WIP file in Gemini's worktree is preserved
        self.assertEqual((Path(by_agent["Gemini"]["worktree_path"]) / "beta.py").read_text(encoding="utf-8"), "# partial wip\n")

    def test_run_parallel_blocks_conflicting_ownership_before_launch(self):
        called = 0

        def worker(_ctx):
            nonlocal called
            called += 1
            return {}

        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            self.mgr.run_parallel(
                self.repo,
                self.ws,
                "p_failfast",
                [
                    {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "worker": worker},
                    {"agent": "Gemini", "task_id": 2, "files": ["alpha.py"], "worker": worker},
                ],
            )
        self.assertEqual(called, 0)

    def test_studio_parallel_sessions_lifecycle(self):
        root = self.base / "studio"
        p = transact(root, dict(op="create", name="Andromeda", goal="Paralel oturumlar"))["project"]

        def ch(op, **kw):
            nonlocal p
            p = transact(root, dict(op=op, id=p["id"], rev=p["rev"], **kw))["project"]
            return p

        ch("task", owner="Codex", title="T1", criteria="Test", files=["alpha.py"])
        ch("task", owner="Gemini", title="T2", criteria="Test", files=["beta.py"])
        ch("task", owner="Codex", title="T3", criteria="Test", deps=[1], files=["gamma.py"])

        # Dependency unmet -> blocked
        with self.assertRaisesRegex(Blocked, "DEPENDENCY"):
            ch("session_start", task=3)

        # Start Codex (T1) and Gemini (T2) sessions simultaneously
        ch("session_start", task=1)
        ch("session_start", task=2)
        self.assertEqual(len([s for s in p["sessions"] if s["state"] == "active"]), 2)
        self.assertEqual(p["tasks"][0]["state"], "doing")
        self.assertEqual(p["tasks"][1]["state"], "doing")
        self.assertEqual(p["sessions"][0]["branch"], "andromeda/p1/codex")
        self.assertEqual(p["sessions"][1]["branch"], "andromeda/p1/gemini")

        # Same agent cannot start another active session
        ch("task", owner="Gemini", title="T4", criteria="Test", files=["delta.py"])
        with self.assertRaisesRegex(Blocked, "BUSY"):
            ch("session_start", task=4)

        # Close Codex session -> moves task to review, does NOT auto-mark done
        ch("session_end", session=1, outcome="review", note="Birim testleri hazır")
        self.assertEqual(p["sessions"][0]["state"], "review")
        self.assertEqual(p["tasks"][0]["state"], "review")
        self.assertEqual(p["progress"], 0)

        # Re-closing closed session fails
        with self.assertRaisesRegex(Blocked, "SESSION_CLOSED"):
            ch("session_end", session=1, outcome="paused")

        # Close Gemini session as paused -> returns T2 to todo
        ch("session_end", session=2, outcome="paused", note="Ara verildi")
        self.assertEqual(p["sessions"][1]["state"], "paused")
        self.assertEqual(p["tasks"][1]["state"], "todo")

        # Restart Gemini session, then move T2 manually to review -> auto-closes active session cleanly
        ch("session_start", task=2)
        self.assertEqual(p["sessions"][2]["state"], "active")
        ch("move", task=2, state="review")
        self.assertEqual(p["sessions"][2]["state"], "review")
