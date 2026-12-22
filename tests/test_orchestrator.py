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
            if _prompt.startswith("PEER_REVIEW"):
                return dict(text='{"verdict":"APPROVE","summary":"fixture peer","criteria_checked":true}')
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
            if _prompt.startswith("PEER_REVIEW"):
                return dict(text='{"verdict":"APPROVE","summary":"fixture peer","criteria_checked":true}')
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

    def test_global_memory_persists_across_projects_and_panel_live_orchestration_and_repair(self):
        import time
        from starlette.testclient import TestClient
        from andromeda.panel import Panel

        seen_prompts: dict[str, list[str]] = {"Codex": [], "Gemini": []}

        def fake_codex(prompt: str) -> dict:
            if prompt.startswith("PEER_REVIEW"):
                return dict(text='{"verdict":"APPROVE","summary":"fixture peer","criteria_checked":true}')
            seen_prompts["Codex"].append(prompt)
            return {
                "text": "=== FILE: alpha.py ===\ndef add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n=== END FILE ===\n",
                "input_tokens": 420,
                "cached_input_tokens": 120,
                "output_tokens": 60,
                "total_tokens": 480,
                "seconds": 0.2,
                "overages": False,
            }

        def fake_gemini(prompt: str) -> dict:
            if prompt.startswith("PEER_REVIEW"):
                return dict(text='{"verdict":"APPROVE","summary":"fixture peer","criteria_checked":true}')
            seen_prompts["Gemini"].append(prompt)
            # First call breaks mul() so test gate triggers TEST_FAILED; repair call fixes it
            if len(seen_prompts["Gemini"]) == 1:
                body = "def mul(a, b):\n    return a + b\n"
            else:
                body = "def mul(a, b):\n    return a * b\n\ndef cube(x):\n    return x * x * x\n"
            return {
                "text": f"=== FILE: beta.py ===\n{body}=== END FILE ===\n",
                "input_tokens": 510,
                "cached_input_tokens": 0,
                "output_tokens": 75,
                "total_tokens": 585,
                "seconds": 0.25,
                "overages": False,
            }

        panel = Panel(self.state, runner_map={"Codex": fake_codex, "Gemini": fake_gemini})
        headers = {"Origin": panel.origin, "X-Panel": panel.key}
        with TestClient(panel.app(), base_url=panel.origin) as client:
            def post(ep, payload):
                return client.post(f"/api/{ep}", headers=headers, json=payload)

            # 1. Save a global rule before creating project -> carries into new project!
            r = post("studio", {"op": "global_note", "kind": "Kural", "text": "Tamsayı kuruş hesabı kullan"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.json()["global_notes"]), 1)

            # 2. Create project, configure repo, add project note + 2 disjoint tasks
            p = post("studio", {"op": "create", "name": "CanlıProje", "goal": "Paralel 1.1 testi"}).json()["project"]
            p = post("studio", {"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(self.repo), "test_preset": "unittest"}).json()["project"]
            p = post("studio", {"op": "note", "id": p["id"], "rev": p["rev"], "kind": "Sözleşme", "text": "alpha.add ve beta.mul korunacak"}).json()["project"]
            p = post("studio", {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Codex", "title": "Alpha", "criteria": "alpha testleri", "files": ["alpha.py"]}).json()["project"]
            p = post("studio", {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Gemini", "title": "Beta", "criteria": "beta testleri", "files": ["beta.py"]}).json()["project"]

            # 3. Preview (0 tokens spent)
            prev_r = post("orchestrate-preview", {"project_id": p["id"], "tasks": [1, 2]})
            self.assertEqual(prev_r.status_code, 200)
            prev = prev_r.json()
            self.assertEqual(prev["memory_counts"], {"global": 1, "project": 1})
            self.assertEqual(len(seen_prompts["Codex"]), 0)
            self.assertEqual(len(seen_prompts["Gemini"]), 0)

            # Unconfirmed start blocked
            self.assertEqual(post("orchestrate-start", {"digest": prev["digest"], "confirm": False}).status_code, 409)

            # 4. Confirmed start -> runs parallel, Codex merges, Gemini fails test gate
            start_r = post("orchestrate-start", {"digest": prev["digest"], "confirm": True})
            self.assertEqual(start_r.status_code, 200)
            ticket = start_r.json()["ticket"]

            polled = None
            for _ in range(250):
                polled = post("orchestrate-poll", {}).json()
                if not polled["active"]:
                    break
                time.sleep(0.1)
            self.assertTrue(polled["run"]["done"])
            self.assertEqual(polled["run"]["status"], "TEST_FAILED")
            self.assertTrue(polled["run"]["repair_available"])

            # Both agents received global AND project shared memory automatically!
            self.assertIn("Tamsayı kuruş hesabı kullan", seen_prompts["Codex"][0])
            self.assertIn("alpha.add ve beta.mul korunacak", seen_prompts["Codex"][0])
            self.assertIn("Tamsayı kuruş hesabı kullan", seen_prompts["Gemini"][0])
            self.assertIn("alpha.add ve beta.mul korunacak", seen_prompts["Gemini"][0])

            # 5. Single-turn targeted repair for Gemini -> passes test gate & merges!
            rep_r = post("orchestrate-repair", {"ticket": ticket, "agent": "Gemini", "confirm": True})
            self.assertEqual(rep_r.status_code, 200)
            for _ in range(250):
                polled = post("orchestrate-poll", {}).json()
                if not polled["active"]:
                    break
                time.sleep(0.1)
            self.assertTrue(polled["run"]["done"])
            self.assertEqual(polled["run"]["status"], "MERGED")
            self.assertTrue(polled["run"]["repair_used"])

            # Second repair on same run strictly blocked (REPAIR_LIMIT)
            rep2 = post("orchestrate-repair", {"ticket": ticket, "agent": "Gemini", "confirm": True})
            self.assertEqual(rep2.status_code, 409)
            self.assertEqual(rep2.json()["error"], "REPAIR_LIMIT")

            # Live cumulative tokens persisted in Studio metrics
            after = post("studio", {"op": "read", "id": p["id"]}).json()
            self.assertEqual(after["project"]["metrics"]["live_runs"], 2)
            self.assertEqual(after["project"]["metrics"]["tokens"]["codex_total"], 480)
            self.assertEqual(after["project"]["metrics"]["tokens"]["gemini_total"], 1170)

            # New project also sees the global rule automatically
            p2 = post("studio", {"op": "create", "name": "YeniProje", "goal": "İkinci"}).json()
            self.assertEqual(p2["global_notes"][0]["text"], "Tamsayı kuruş hesabı kullan")

    def test_peer_rejection_blocks_integration_and_targets_only_relevant_files(self):
        def author(prompt):
            return {"text":"=== FILE: alpha.py ===\ndef add(a,b): return a-b\n=== END FILE ==="}
        def reviewer(prompt):
            self.assertIn("+def add(a,b): return a-b",prompt)
            return {"text":'{"criteria_checked":true,"verdict":"CHANGES_REQUESTED","summary":"alpha.py subtracts"}',
                    "total_tokens":77}
        result=run_coordinated(self.repo,self.ws,self.state,"review13",
            [dict(agent="Codex",task_id=1,files=["alpha.py"],prompt="test",criteria="add")],
            [sys.executable,"-B","-m","unittest"],runner_map={"Codex":author,"Gemini":reviewer})
        self.assertFalse(result["ok"])
        self.assertEqual(result["repair_targets"][0]["output_tail"],"alpha.py subtracts")
        self.assertEqual(result["telemetry"]["Gemini"]["total_tokens"],77)
        self.assertEqual((self.repo/"alpha.py").read_text(),"def add(a, b):\n    return a + b\n")
