import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from andromeda.core import Blocked
from andromeda.studio import transact
from andromeda.worktree import (
    branch_name,
    commit_worktree,
    inspect_repo,
    integrate_branch,
    is_private_path,
    prepare_worktrees,
    validate_ownership,
)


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


class WorktreeTests(TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-wt-"))
        self.addCleanup(_rm_tree, self.base)
        self.repo = self.base / "repo"
        self.ws = self.base / "worktrees"
        self.repo.mkdir()
        _git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".state/\n.env*\n*.db\n*.key\n__pycache__/\n", encoding="utf-8")
        (self.repo / "alpha.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (self.repo / "beta.py").write_text("def mul(a, b):\n    return a * b\n", encoding="utf-8")
        (self.repo / "shared.py").write_text("VALUE = 'base'\n", encoding="utf-8")
        (self.repo / "test_sample.py").write_text(
            "import unittest\n"
            "import alpha, beta\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(alpha.add(2, 3), 5)\n"
            "        self.assertEqual(beta.mul(2, 3), 6)\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", ".gitignore", "alpha.py", "beta.py", "shared.py", "test_sample.py")
        _git(self.repo, "commit", "-m", "initial")

    def _test_cmd(self):
        return [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"]

    def test_inspect_and_parent_repo_blocked(self):
        info = inspect_repo(self.repo)
        self.assertEqual(Path(info["root"]).resolve(), self.repo.resolve())
        self.assertEqual(info["branch"], "main")
        self.assertFalse(info["dirty"])
        self.assertEqual(info["private_tracked"], [])

        sub = self.repo / "sub"
        sub.mkdir()
        with self.assertRaisesRegex(Blocked, "GIT_PARENT_REPO"):
            inspect_repo(sub)

        not_repo = self.base / "plain"
        not_repo.mkdir()
        with self.assertRaisesRegex(Blocked, "GIT_NOT_REPO"):
            inspect_repo(not_repo)

        empty_repo = self.base / "empty_repo"
        empty_repo.mkdir()
        _git(empty_repo, "init", "-b", "main")
        with self.assertRaisesRegex(Blocked, "GIT_NO_HEAD"):
            inspect_repo(empty_repo)

    def test_private_files_blocked(self):
        for bad in (
            ".state/studio.db",
            ".env",
            ".env.local",
            "dir/secrets.json",
            "tls/server.key",
            "data/local.db",
            "logs/run.log",
            "pkg/__pycache__/a.pyc",
        ):
            self.assertTrue(is_private_path(bad), bad)

        for invalid in ("../escape.py", "/abs/path.py", "C:\\win\\a.py", "a//b.py", "", "a\nb.py"):
            with self.assertRaisesRegex(Blocked, "BAD_PATH"):
                is_private_path(invalid)

        # Ignored .state/ file must not block prepare_worktrees
        (self.repo / ".state").mkdir()
        (self.repo / ".state" / "studio.db").write_text("local", encoding="utf-8")
        prep = prepare_worktrees(self.repo, self.ws, "r_priv")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])

        # Unignored private file inside worktree must block commit
        (codex_wt / "secrets.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            commit_worktree(codex_wt, "should fail")

        # Even if committed directly with raw git, integration must block PRIVATE_PATH
        _git(codex_wt, "add", "secrets.json")
        _git(codex_wt, "commit", "-m", "sneaky secret")
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            integrate_branch(integ_wt, prep["worktrees"]["codex"]["branch"], self._test_cmd())

    def test_file_ownership_exclusivity(self):
        ok = validate_ownership({"Codex": ["alpha.py"], "Gemini": ["beta.py"]})
        self.assertEqual(ok, {"Codex": ["alpha.py"], "Gemini": ["beta.py"]})

        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            validate_ownership({"Codex": ["Alpha.py"], "Gemini": ["alpha.py"]})

        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            validate_ownership({"Codex": ["andromeda"], "Gemini": ["andromeda/wire.py"]})

        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            validate_ownership({"Codex": [".state/studio.db"], "Gemini": ["beta.py"]})

        prep = prepare_worktrees(self.repo, self.ws, "r_own")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        (codex_wt / "beta.py").write_text("def mul(a, b):\n    return a * b + 0\n", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "OWNERSHIP_VIOLATION"):
            commit_worktree(codex_wt, "out of scope", allowed_files=["alpha.py"])

        # Raw commit outside owned scope must also be rejected during integration
        _git(codex_wt, "add", "beta.py")
        _git(codex_wt, "commit", "-m", "raw out of scope")
        with self.assertRaisesRegex(Blocked, "OWNERSHIP_VIOLATION"):
            integrate_branch(
                integ_wt,
                prep["worktrees"]["codex"]["branch"],
                self._test_cmd(),
                allowed_files=["alpha.py"],
            )

    def test_separate_worktrees_and_controlled_integration(self):
        main_before = _git(self.repo, "rev-parse", "main")
        with self.assertRaisesRegex(Blocked, "WORKTREE_INSIDE_REPO"):
            prepare_worktrees(self.repo, self.repo / "wt", "r1")

        prep = prepare_worktrees(self.repo, self.ws, "r1")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        gemini_wt = Path(prep["worktrees"]["gemini"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])

        self.assertEqual(prep["worktrees"]["codex"]["branch"], branch_name("r1", "codex"))
        self.assertEqual(prep["worktrees"]["gemini"]["branch"], branch_name("r1", "gemini"))
        self.assertEqual(prep["worktrees"]["integration"]["branch"], branch_name("r1", "integration"))

        # Codex updates alpha.py, Gemini updates beta.py in separate worktrees
        (codex_wt / "alpha.py").write_text(
            "def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n",
            encoding="utf-8",
        )
        c_res = commit_worktree(codex_wt, "T1 add sub", allowed_files=["alpha.py"])
        self.assertTrue(c_res["committed"])

        (gemini_wt / "beta.py").write_text(
            "def mul(a, b):\n    return a * b\n\ndef square(a):\n    return a * a\n",
            encoding="utf-8",
        )
        g_res = commit_worktree(gemini_wt, "T2 add square", allowed_files=["beta.py"])
        self.assertTrue(g_res["committed"])

        # Integrate both into integration worktree with test gate
        r_codex = integrate_branch(
            integ_wt,
            prep["worktrees"]["codex"]["branch"],
            self._test_cmd(),
            allowed_files=["alpha.py"],
            base_branch="main",
        )
        self.assertTrue(r_codex["ok"])
        self.assertEqual(r_codex["status"], "MERGED")

        r_gemini = integrate_branch(
            integ_wt,
            prep["worktrees"]["gemini"]["branch"],
            self._test_cmd(),
            allowed_files=["beta.py"],
            base_branch="main",
        )
        self.assertTrue(r_gemini["ok"])
        self.assertEqual(r_gemini["status"], "MERGED")

        # Integration worktree contains both changes; main branch untouched
        self.assertIn("def sub", (integ_wt / "alpha.py").read_text(encoding="utf-8"))
        self.assertIn("def square", (integ_wt / "beta.py").read_text(encoding="utf-8"))
        self.assertEqual(_git(self.repo, "rev-parse", "main"), main_before)

    def test_dirty_worktree_preserved(self):
        # Dirty main repo blocks prepare_worktrees and preserves dirty content
        (self.repo / "alpha.py").write_text("# dirty edit\n", encoding="utf-8")
        (self.repo / "notes.txt").write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "DIRTY_WORKTREE"):
            prepare_worktrees(self.repo, self.ws, "r_dirty")
        self.assertEqual((self.repo / "alpha.py").read_text(encoding="utf-8"), "# dirty edit\n")
        self.assertEqual((self.repo / "notes.txt").read_text(encoding="utf-8"), "keep me")

        # Clean repo, prepare worktrees, then dirty integration worktree
        _git(self.repo, "checkout", "--", "alpha.py")
        (self.repo / "notes.txt").unlink()
        prep = prepare_worktrees(self.repo, self.ws, "r_dirty2")
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        codex_wt = Path(prep["worktrees"]["codex"]["path"])

        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return int(a) + int(b)\n", encoding="utf-8")
        commit_worktree(codex_wt, "update alpha")

        (integ_wt / "local_wip.txt").write_text("unsaved", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "DIRTY_WORKTREE"):
            integrate_branch(integ_wt, prep["worktrees"]["codex"]["branch"], self._test_cmd())
        self.assertEqual((integ_wt / "local_wip.txt").read_text(encoding="utf-8"), "unsaved")

        # Re-running prepare_worktrees with dirty worktree also refuses and preserves
        with self.assertRaisesRegex(Blocked, "DIRTY_WORKTREE"):
            prepare_worktrees(self.repo, self.ws, "r_dirty2")
        self.assertEqual((integ_wt / "local_wip.txt").read_text(encoding="utf-8"), "unsaved")

    def test_merge_conflict_stops_and_recovers(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_conf")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        gemini_wt = Path(prep["worktrees"]["gemini"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])

        (codex_wt / "shared.py").write_text("VALUE = 'codex'\n", encoding="utf-8")
        commit_worktree(codex_wt, "codex shared")

        (gemini_wt / "shared.py").write_text("VALUE = 'gemini'\n", encoding="utf-8")
        commit_worktree(gemini_wt, "gemini shared")

        first = integrate_branch(integ_wt, prep["worktrees"]["codex"]["branch"], self._test_cmd())
        self.assertTrue(first["ok"])
        integ_head = _git(integ_wt, "rev-parse", "HEAD")

        # Conflicting merge must stop, abort cleanly, and report conflicting files
        second = integrate_branch(integ_wt, prep["worktrees"]["gemini"]["branch"], self._test_cmd())
        self.assertFalse(second["ok"])
        self.assertEqual(second["status"], "CONFLICT")
        self.assertFalse(second["merged"])
        self.assertEqual(second["conflicts"], ["shared.py"])
        self.assertEqual(_git(integ_wt, "rev-parse", "HEAD"), integ_head)
        self.assertEqual(_git(integ_wt, "status", "--porcelain"), "")

        # Retrying after conflict behaves deterministically without broken MERGE_HEAD
        retry = integrate_branch(integ_wt, prep["worktrees"]["gemini"]["branch"], self._test_cmd())
        self.assertEqual(retry["status"], "CONFLICT")
        self.assertEqual(retry["conflicts"], ["shared.py"])

    def test_failing_tests_block_merge_and_retry_succeeds(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_test")
        gemini_wt = Path(prep["worktrees"]["gemini"]["path"])
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        integ_before = _git(integ_wt, "rev-parse", "HEAD")

        # Introduce bug that breaks test_sample.py
        (gemini_wt / "beta.py").write_text("def mul(a, b):\n    return a + b\n", encoding="utf-8")
        commit_worktree(gemini_wt, "broken mul", allowed_files=["beta.py"])

        failed = integrate_branch(integ_wt, prep["worktrees"]["gemini"]["branch"], self._test_cmd())
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["status"], "TEST_FAILED")
        self.assertFalse(failed["merged"])
        self.assertEqual(_git(integ_wt, "rev-parse", "HEAD"), integ_before)
        self.assertEqual(_git(integ_wt, "status", "--porcelain"), "")

        # Repeated attempt with same broken code still cleanly fails
        failed_again = integrate_branch(integ_wt, prep["worktrees"]["gemini"]["branch"], self._test_cmd())
        self.assertEqual(failed_again["status"], "TEST_FAILED")

        # Fix bug in Gemini worktree and retry integration
        (gemini_wt / "beta.py").write_text("def mul(a, b):\n    return a * b\n# fixed\n", encoding="utf-8")
        commit_worktree(gemini_wt, "fix mul", allowed_files=["beta.py"])

        passed = integrate_branch(integ_wt, prep["worktrees"]["gemini"]["branch"], self._test_cmd())
        self.assertTrue(passed["ok"])
        self.assertEqual(passed["status"], "MERGED")
        self.assertTrue(passed["test_passed"])
        self.assertIn("# fixed", (integ_wt / "beta.py").read_text(encoding="utf-8"))

    def test_idempotent_prepare_and_integrate_and_partial_recovery(self):
        first = prepare_worktrees(self.repo, self.ws, "r_idem")
        self.assertFalse(first["worktrees"]["codex"]["reused"])

        # Re-running prepare_worktrees safely reuses existing clean worktrees
        second = prepare_worktrees(self.repo, self.ws, "r_idem")
        self.assertTrue(second["worktrees"]["codex"]["reused"])
        self.assertTrue(second["worktrees"]["gemini"]["reused"])
        self.assertTrue(second["worktrees"]["integration"]["reused"])

        codex_wt = Path(first["worktrees"]["codex"]["path"])
        integ_wt = Path(first["worktrees"]["integration"]["path"])
        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return a + b\n# ok\n", encoding="utf-8")
        commit_worktree(codex_wt, "t1")
        # Clean commit call is idempotent
        clean_commit = commit_worktree(codex_wt, "noop")
        self.assertFalse(clean_commit["committed"])
        self.assertEqual(clean_commit["status"], "CLEAN")

        m1 = integrate_branch(integ_wt, first["worktrees"]["codex"]["branch"], self._test_cmd())
        self.assertEqual(m1["status"], "MERGED")
        head_after = _git(integ_wt, "rev-parse", "HEAD")

        # Integrating already-merged branch is an idempotent no-op
        m2 = integrate_branch(integ_wt, first["worktrees"]["codex"]["branch"], self._test_cmd())
        self.assertTrue(m2["ok"])
        self.assertEqual(m2["status"], "ALREADY_MERGED")
        self.assertFalse(m2["merged"])
        self.assertEqual(_git(integ_wt, "rev-parse", "HEAD"), head_after)

        # Partial failure recovery: branch exists without worktree
        _git(self.repo, "branch", branch_name("r_partial", "codex"), "main")
        recovered = prepare_worktrees(self.repo, self.ws, "r_partial", roles=("codex",))
        self.assertFalse(recovered["worktrees"]["codex"]["reused"])

        # Pre-existing unrelated folder at worktree target path is preserved (not deleted)
        blocker = self.ws / "r_block" / "codex"
        blocker.mkdir(parents=True)
        (blocker / "precious.txt").write_text("do not delete", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "WORKTREE_PATH_EXISTS"):
            prepare_worktrees(self.repo, self.ws, "r_block", roles=("codex",))
        self.assertEqual((blocker / "precious.txt").read_text(encoding="utf-8"), "do not delete")

    def test_protected_branch_never_merged_or_committed(self):
        prep = prepare_worktrees(self.repo, self.ws, "r_prot")
        codex_wt = Path(prep["worktrees"]["codex"]["path"])
        (codex_wt / "alpha.py").write_text("def add(a, b):\n    return a + b\n# prot\n", encoding="utf-8")
        commit_worktree(codex_wt, "change")

        # Never merge into main
        with self.assertRaisesRegex(Blocked, "PROTECTED_BRANCH"):
            integrate_branch(self.repo, prep["worktrees"]["codex"]["branch"], self._test_cmd())

        # Never commit directly on main via commit_worktree
        with self.assertRaisesRegex(Blocked, "PROTECTED_BRANCH"):
            commit_worktree(self.repo, "direct main commit")

        # Missing test command is rejected
        integ_wt = Path(prep["worktrees"]["integration"]["path"])
        with self.assertRaisesRegex(Blocked, "TEST_REQUIRED"):
            integrate_branch(integ_wt, prep["worktrees"]["codex"]["branch"], [])

    def test_studio_file_ownership_and_worktree_plan(self):
        root = self.base / "studio_state"
        p = transact(root, dict(op="create", name="Andromeda", goal="Worktree testi"))["project"]

        def ch(op, **kw):
            nonlocal p
            p = transact(root, dict(op=op, id=p["id"], rev=p["rev"], **kw))["project"]
            return p

        self.assertEqual(p["worktree"]["branches"]["codex"], "andromeda/p1/codex")
        self.assertEqual(p["worktree"]["branches"]["gemini"], "andromeda/p1/gemini")
        self.assertEqual(p["worktree"]["branches"]["integration"], "andromeda/p1/integration")

        # Task 1 owned by Codex with alpha.py
        ch("task", owner="Codex", title="T1", criteria="Test", files=["alpha.py"])
        self.assertEqual(p["worktree"]["claims"]["Codex"], ["alpha.py"])

        # Gemini cannot claim same file (case-insensitive)
        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            ch("task", owner="Gemini", title="T2", criteria="Test", files=["Alpha.py"])

        # Private file blocked
        with self.assertRaisesRegex(Blocked, "PRIVATE_PATH"):
            ch("task", owner="Gemini", title="T2", criteria="Test", files=[".state/studio.db"])

        # Disjoint file succeeds
        ch("task", owner="Gemini", title="T2", criteria="Test", files=["beta.py"])
        self.assertEqual(p["worktree"]["claims"]["Gemini"], ["beta.py"])

        # Updating files to conflict with Codex is blocked
        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            ch("files", task=2, files=["alpha.py"])

        # Switching owner via assign when Codex also owns another task with same file?
        # Add T3 for Codex with gamma.py, then assign T2 (beta.py) to Codex -> OK, then create Gemini T4 with beta.py -> blocked
        ch("assign", task=2)
        self.assertEqual(p["tasks"][1]["owner"], "Codex")
        with self.assertRaisesRegex(Blocked, "FILE_OWNERSHIP_CONFLICT"):
            ch("task", owner="Gemini", title="T3", criteria="Test", files=["beta.py"])

        # Once T1 is verified done, Gemini can claim alpha.py in a follow-up task
        ch("move", task=1, state="doing")
        ch("move", task=1, state="review")
        ch("move", task=1, state="done", proof="Test geçti")
        ch("task", owner="Gemini", title="T3", criteria="Takip", files=["alpha.py"])
        self.assertEqual(p["worktree"]["claims"]["Gemini"], ["alpha.py"])

    def test_windows_subprocess_hides_console_window(self):
        from andromeda.worktree import _hidden_subprocess_kwargs

        kw = _hidden_subprocess_kwargs()
        if os.name == "nt":
            self.assertEqual(kw["creationflags"], subprocess.CREATE_NO_WINDOW)
            self.assertIn("startupinfo", kw)
