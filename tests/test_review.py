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
from andromeda.leadership import peer_of, select_leader
from andromeda.review import (
    APPROVE,
    CHANGES_REQUESTED,
    ReviewLedger,
    build_review_packet,
    controlled_integrate,
)
from andromeda.sessions import DONE, SessionManager
from andromeda.studio import transact
from andromeda.wire import decode as wire_decode
from andromeda.worktree import commit_worktree, prepare_worktrees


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


class CrossReviewTests(TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-rev-"))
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
        self.ledger = ReviewLedger(self.state)

    def _test_cmd(self):
        return [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"]

    def test_self_review_and_unchecked_criteria_blocked(self):
        sha = _git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(Blocked, "SELF_REVIEW_FORBIDDEN"):
            self.ledger.record_review(
                "r1",
                task_id=1,
                author="Codex",
                reviewer="Codex",
                source_branch="andromeda/r1/codex",
                commit_sha=sha,
                verdict=APPROVE,
                summary="Kendi onayım",
                criteria_checked=True,
            )

        with self.assertRaisesRegex(Blocked, "CRITERIA_UNCHECKED"):
            self.ledger.record_review(
                "r1",
                task_id=1,
                author="Codex",
                reviewer="Gemini",
                source_branch="andromeda/r1/codex",
                commit_sha=sha,
                verdict=APPROVE,
                summary="Kontrolsüz onay",
                criteria_checked=False,
            )

        chg = self.ledger.record_review(
            "r1",
            task_id=1,
            author="Codex",
            reviewer="Gemini",
            source_branch="andromeda/r1/codex",
            commit_sha=sha,
            verdict=CHANGES_REQUESTED,
            summary="Sınır testi eksik",
            criteria_checked=False,
        )
        self.assertEqual(chg["verdict"], CHANGES_REQUESTED)
        self.assertEqual(wire_decode(chg["wire_line"])["op"], "BLOCK")

    def test_integration_blocked_without_approval_or_on_changes_requested(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_gate")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        branch = prep["worktrees"]["codex"]["branch"]

        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return a + b\n# v1\n", encoding="utf-8")
        commit_worktree(codex_wt, "T1 change", allowed_files=["alpha.py"])
        packet = build_review_packet(
            integ_wt, branch, "main", task_id=1, author="Codex", criteria="Testler geçer", allowed_files=["alpha.py"]
        )
        self.assertEqual(packet["reviewer"], "Gemini")
        self.assertEqual(wire_decode(packet["wire_line"])["op"], "REVIEW")

        # Missing review -> blocked
        with self.assertRaisesRegex(Blocked, "REVIEW_REQUIRED"):
            controlled_integrate(integ_wt, branch, self._test_cmd(), None, allowed_files=["alpha.py"])

        # CHANGES_REQUESTED -> blocked
        chg = self.ledger.record_review(
            "r_gate",
            task_id=1,
            author="Codex",
            reviewer="Gemini",
            source_branch=branch,
            commit_sha=packet["commit_sha"],
            verdict=CHANGES_REQUESTED,
            summary="Düzeltme gerekli",
            criteria_checked=False,
        )
        with self.assertRaisesRegex(Blocked, "REVIEW_NOT_APPROVED"):
            controlled_integrate(integ_wt, branch, self._test_cmd(), chg, allowed_files=["alpha.py"])

        # Branch mismatch -> blocked
        wrong_br = self.ledger.record_review(
            "r_gate",
            task_id=1,
            author="Codex",
            reviewer="Gemini",
            source_branch="andromeda/r_gate/gemini",
            commit_sha=packet["commit_sha"],
            verdict=APPROVE,
            summary="Başka dal",
            criteria_checked=True,
        )
        with self.assertRaisesRegex(Blocked, "REVIEW_BRANCH_MISMATCH"):
            controlled_integrate(integ_wt, branch, self._test_cmd(), wrong_br, allowed_files=["alpha.py"])

    def test_stale_review_invalidated_by_new_commit(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_stale")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        branch = prep["worktrees"]["codex"]["branch"]

        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return a + b\n# rev1\n", encoding="utf-8")
        commit_worktree(codex_wt, "rev1", allowed_files=["alpha.py"])
        p1 = build_review_packet(integ_wt, branch, "main", task_id=1, author="Codex", criteria="Test", allowed_files=["alpha.py"])

        old_approval = self.ledger.record_review(
            "r_stale",
            task_id=1,
            author="Codex",
            reviewer="Gemini",
            source_branch=branch,
            commit_sha=p1["commit_sha"],
            verdict=APPROVE,
            summary="rev1 uygun",
            criteria_checked=True,
        )

        # Author pushes an unreviewed second commit -> old approval becomes STALE_REVIEW
        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return a + b\n# rev2\n", encoding="utf-8")
        commit_worktree(codex_wt, "rev2", allowed_files=["alpha.py"])
        with self.assertRaisesRegex(Blocked, "STALE_REVIEW"):
            controlled_integrate(integ_wt, branch, self._test_cmd(), old_approval, allowed_files=["alpha.py"])

        # Fresh review on rev2 -> integration succeeds
        p2 = build_review_packet(integ_wt, branch, "main", task_id=1, author="Codex", criteria="Test", allowed_files=["alpha.py"])
        fresh = self.ledger.record_review(
            "r_stale",
            task_id=1,
            author="Codex",
            reviewer="Gemini",
            source_branch=branch,
            commit_sha=p2["commit_sha"],
            verdict=APPROVE,
            summary="rev2 onaylandı",
            criteria_checked=True,
        )
        res = controlled_integrate(integ_wt, branch, self._test_cmd(), fresh, allowed_files=["alpha.py"], base_branch="main")
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "MERGED")
        self.assertEqual(wire_decode(res["wire_line"])["op"], "DONE")
        self.assertIn("# rev2", (integ_wt / "alpha.py").read_text(encoding="utf-8"))

    def test_approved_but_failing_tests_still_blocked(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_fail")
        gemini_wt = Path(prep["worktrees"]["gemini"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        branch = prep["worktrees"]["gemini"]["branch"]

        (gemini_wt / "beta.py").write_text("def mul(a, b):\n    return a - b\n", encoding="utf-8")
        commit_worktree(gemini_wt, "broken", allowed_files=["beta.py"])
        pkt = build_review_packet(integ_wt, branch, "main", task_id=2, author="Gemini", criteria="Test", allowed_files=["beta.py"])

        approval = self.ledger.record_review(
            "r_fail",
            task_id=2,
            author="Gemini",
            reviewer="Codex",
            source_branch=branch,
            commit_sha=pkt["commit_sha"],
            verdict=APPROVE,
            summary="İncelendi",
            criteria_checked=True,
        )

        # Even with peer approval, failing tests block merge and main stays protected
        res = controlled_integrate(integ_wt, branch, self._test_cmd(), approval, allowed_files=["beta.py"], base_branch="main")
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "TEST_FAILED")
        self.assertFalse(res["merged"])
        self.assertEqual(wire_decode(res["wire_line"])["op"], "BLOCK")

        with self.assertRaisesRegex(Blocked, "PROTECTED_BRANCH"):
            controlled_integrate(self.repo, branch, self._test_cmd(), approval, allowed_files=["beta.py"])

    def test_end_to_end_leadership_parallel_sessions_cross_review_and_integration(self):
        main_before = _git(self.repo, "rev-parse", "main")
        # 1. Leadership & peer reviewer pairing (0.9.4)
        lead_backend = select_leader("backend")
        lead_frontend = select_leader("frontend")
        self.assertEqual(lead_backend["reviewer"], peer_of(lead_backend["leader"]))
        self.assertEqual(lead_frontend["reviewer"], peer_of(lead_frontend["leader"]))

        # 2. Parallel isolated worktree sessions (0.9.2 + 0.9.3) without auto-merge
        mgr = SessionManager(self.state)
        barrier = threading.Barrier(2, timeout=10)

        def codex_work(ctx):
            barrier.wait()
            (ctx["worktree_path"] / "alpha.py").write_text(
                "def add(a, b):\n    return a + b\n\ndef dec(x):\n    return x - 1\n",
                encoding="utf-8",
            )
            return {"proof": "alpha ready"}

        def gemini_work(ctx):
            barrier.wait()
            (ctx["worktree_path"] / "beta.py").write_text(
                "def mul(a, b):\n    return a * b\n\ndef triple(x):\n    return x * 3\n",
                encoding="utf-8",
            )
            return {"proof": "beta ready"}

        run = mgr.run_parallel(
            self.repo,
            self.ws,
            "e2e",
            [
                {"agent": "Codex", "task_id": 1, "files": ["alpha.py"], "worker": codex_work, "commit_message": "T1 alpha"},
                {"agent": "Gemini", "task_id": 2, "files": ["beta.py"], "worker": gemini_work, "commit_message": "T2 beta"},
            ],
            integrate=False,
        )
        self.assertTrue(run["ok"])
        self.assertEqual([s["status"] for s in run["sessions"]], [DONE, DONE])

        # Prepare integration worktree
        prep = prepare_worktrees(self.repo, self.ws, "e2e", roles=("integration",))
        integ_wt = Path(prep["worktrees"]["integration"]["path"])

        # 3. Cross-review each branch by peer engineer + controlled integration (0.9.1 + 0.9.5)
        for sess in run["sessions"]:
            pkt = build_review_packet(
                integ_wt,
                sess["branch"],
                "main",
                task_id=sess["task_id"],
                author=sess["agent"],
                criteria="Birim testleri geçer",
                allowed_files=sess["files"],
            )
            self.assertEqual(pkt["reviewer"], peer_of(sess["agent"]))
            rev = self.ledger.record_review(
                "e2e",
                task_id=sess["task_id"],
                author=sess["agent"],
                reviewer=pkt["reviewer"],
                source_branch=sess["branch"],
                commit_sha=pkt["commit_sha"],
                verdict=APPROVE,
                summary=f"{pkt['reviewer']} çapraz onayı",
                criteria_checked=True,
            )
            merged = controlled_integrate(
                integ_wt,
                sess["branch"],
                self._test_cmd(),
                rev,
                allowed_files=sess["files"],
                base_branch="main",
            )
            self.assertTrue(merged["ok"])
            self.assertEqual(merged["status"], "MERGED")

        self.assertIn("def dec", (integ_wt / "alpha.py").read_text(encoding="utf-8"))
        self.assertIn("def triple", (integ_wt / "beta.py").read_text(encoding="utf-8"))
        self.assertEqual(_git(self.repo, "rev-parse", "main"), main_before)
        self.assertEqual(len(self.ledger.list_reviews("e2e")), 2)

    def test_studio_cross_review_workflow(self):
        root = self.base / "studio"
        p = transact(root, dict(op="create", name="Andromeda", goal="Çapraz inceleme"))["project"]

        def ch(op, **kw):
            nonlocal p
            p = transact(root, dict(op=op, id=p["id"], rev=p["rev"], **kw))["project"]
            return p

        ch("task", owner="Codex", domain="backend", title="T1", criteria="Test", files=["alpha.py"])
        ch("move", task=1, state="doing")
        ch("move", task=1, state="review")

        # Self-review blocked
        with self.assertRaisesRegex(Blocked, "SELF_REVIEW_FORBIDDEN"):
            ch("review", task=1, reviewer="Codex", verdict="APPROVE", summary="Kendi onayım", criteria_checked=True)

        # Unchecked criteria on APPROVE blocked
        with self.assertRaisesRegex(Blocked, "CRITERIA_UNCHECKED"):
            ch("review", task=1, reviewer="Gemini", verdict="APPROVE", summary="Eksik", criteria_checked=False)

        # Strict done blocked before peer approval
        with self.assertRaisesRegex(Blocked, "REVIEW_REQUIRED"):
            ch("move", task=1, state="done", proof="Test geçti", require_review=True)

        # CHANGES_REQUESTED sends task back to doing and increments rework
        ch("review", task=1, reviewer="Gemini", verdict="CHANGES_REQUESTED", summary="Hata yolu ekle", criteria_checked=False)
        self.assertEqual(p["tasks"][0]["state"], "doing")
        self.assertEqual(p["tasks"][0]["rework"], 1)
        self.assertEqual(p["tasks"][0]["approved_by"], "")

        # Back to review -> peer approves -> strict done succeeds with first_try_ok=False
        ch("move", task=1, state="review")
        ch("review", task=1, reviewer="Gemini", verdict="APPROVE", summary="Tamam", commit="abcdef1", criteria_checked=True)
        self.assertEqual(p["tasks"][0]["approved_by"], "Gemini")

        ch("move", task=1, state="done", proof="138 test geçti", require_review=True)
        self.assertEqual(p["tasks"][0]["state"], "done")
        self.assertFalse(p["outcomes"][0]["first_try_ok"])
        self.assertEqual(len(p["reviews"]), 2)
