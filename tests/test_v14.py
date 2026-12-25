import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

from starlette.testclient import TestClient

from andromeda import duo
from andromeda.core import Blocked
from andromeda.leadership import select_model_profile, select_review_profile
from andromeda.orchestrator import _sanitize_feedback, build_project_plan, preset_test_cmd, run_coordinated, run_single_repair
from andromeda.panel import Panel
from andromeda.planner import apply_plan, build_planner_prompt, draft_plan, init_local_repo
from andromeda.studio import transact
from andromeda.version import VERSION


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


class PrivacyAndRoutingV14Tests(unittest.TestCase):
    def test_sensitive_filter_eliminates_code_false_positives_but_blocks_real_secrets(self):
        # Must NOT falsely block normal code, timestamps, JSON escapes, or RFC-2606 test emails
        safe_samples = [
            '{"msg": "a:\\n", "tab": "b:\\t"}',
            "def verify(token: str, password: Optional[str] = None) -> bool:\n    secret = ''\n    return False",
            "epoch_ms = 1700000000000\nverilog_const = 100000000001",
            "sender = 'alice@example.com'\nlocal = 'andromeda@local.invalid'",
        ]
        for s in safe_samples:
            duo.validate(s)

        # Must STILL block real secrets, real emails, real paths, card numbers, keys
        blocked_samples = [
            "password=secret",
            "+password=dummy",
            "api_key: 'live_key_998877'",
            "C:\\Users\\demo\\Desktop\\secrets.txt",
            "/home/alice/private.txt",
            "contact = 'person@gmail.com'",
            "card = '4111-2222-3333-4444'",
            "Bearer eyJhbGciOiJIUzI1NiJ9.abcdef",
            "token = " + "ghp_" + "1234567890abcdef",
        ]
        for s in blocked_samples:
            with self.assertRaises(Blocked, msg=f"Should have blocked: {s}"):
                duo.validate(s)

    def test_select_review_profile_uses_lightweight_models_and_downshifts(self):
        g = select_review_profile("Gemini")
        self.assertEqual(g["model"], "gemini-4-hydrogen-medium")
        self.assertFalse(g["quota_downshift"])

        g_low = select_review_profile("Gemini", quotas={"Gemini": {"window": 20, "weekly": 80}})
        self.assertEqual(g_low["model"], "gemini-4-hydrogen-low")
        self.assertTrue(g_low["quota_downshift"])

        c = select_review_profile("Codex")
        self.assertEqual(c["effort"], "low")

    def test_multi_language_presets_and_non_python_repo_init(self):
        for p in ("unittest", "pytest", "py_compile", "node_test", "verilog", "none"):
            cmd = preset_test_cmd(p)
            self.assertTrue(isinstance(cmd, list) and len(cmd) >= 2)
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_local_repo("RadarHDL", test_preset="verilog", base_dir=tmp)
            self.assertTrue((Path(repo) / ".git").exists())
            self.assertTrue((Path(repo) / "README.md").exists())
            self.assertFalse((Path(repo) / "tests" / "test_smoke.py").exists())

    def test_v141_effort_conversation_flags_lightweight_test_routing_and_sanitizer(self):
        # 1. duo.arguments emits --effort on base models, suppresses conflicting --effort on suffixed models
        args = duo.arguments("merhaba", model="gemini-4-hydrogen", effort="low", conversation_id="conv_12345678")
        self.assertIn("--effort", args)
        self.assertEqual(args[args.index("--effort") + 1], "low")
        self.assertIn("--conversation", args)
        self.assertEqual(args[args.index("--conversation") + 1], "conv_12345678")
        suffixed = duo.arguments("merhaba", model="gemini-4-hydrogen-medium", effort="low")
        self.assertNotIn("--effort", suffixed)
        with self.assertRaises(Blocked):
            duo.arguments("x", effort="invalid")
        with self.assertRaises(Blocked):
            duo.arguments("x", conversation_id="bad id!")

        # 2. Lightweight file sets (tests/static/sample) route Gemini standard tasks to Hydrogen Low
        g_tests = select_model_profile("Gemini", "backend", "standard", files=["tests/test_solver.py", "tests/test_validator.py"])
        self.assertEqual(g_tests["model"], "gemini-4-hydrogen-low")
        g_core = select_model_profile("Gemini", "backend", "standard", files=["acilnobet/solver.py"])
        self.assertEqual(g_core["model"], "gemini-4-neon-medium")

        # 3. Planner prompt enforces single-wave 2-block parallel split
        prompt = build_planner_prompt("AcilNobet uygulaması yap")
        self.assertIn("EXACTLY 2 balanced parallel tasks", prompt)

        # 4. Feedback path sanitizer strips host absolute paths so repair never hits SECRET_DETECTED
        raw_tb = r'File "C:\Users\demo\.gemini\scratch\App-worktrees\r1\gemini\tests\test_a.py", line 12'
        cleaned = _sanitize_feedback(raw_tb, Path(r"C:\Users\demo\.gemini\scratch\App-worktrees\r1\gemini"))
        duo.validate(cleaned)
        self.assertNotIn("Users\\demo", cleaned)


class CombinedIntegrationAndRepairV14Tests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-v14-"))
        self.addCleanup(_rm_tree, self.base)
        self.repo = self.base / "repo"
        self.ws = self.base / "worktrees"
        self.state = self.base / "state"
        self.repo.mkdir()
        _git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".state/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        (self.repo / "README.md").write_text("# Demo\n", encoding="utf-8")
        _git(self.repo, "add", ".gitignore", "README.md")
        _git(self.repo, "commit", "-m", "initial")

    def test_mutually_dependent_parallel_branches_merge_cleanly_in_fast_mode(self):
        # Codex creates test importing core.calc AND helper; Gemini creates core.py importing helper AND test_core.py
        # Neither branch passes tests alone, yet together they pass 100%!
        calls = {"Codex": 0, "Gemini": 0}

        def fake_codex(prompt: str) -> dict:
            calls["Codex"] += 1
            return {
                "text": (
                    "=== FILE: helper.py ===\ndef factor(): return 3\n=== END FILE ===\n"
                    "=== FILE: test_helper.py ===\nimport unittest, core, helper\n"
                    "class TH(unittest.TestCase):\n"
                    "    def test_both(self): self.assertEqual(core.calc(4), 12)\n=== END FILE ===\n"
                ),
                "total_tokens": 100,
            }

        def fake_gemini(prompt: str) -> dict:
            calls["Gemini"] += 1
            return {
                "text": (
                    "=== FILE: core.py ===\nimport helper\ndef calc(x): return x * helper.factor()\n=== END FILE ===\n"
                    "=== FILE: test_core.py ===\nimport unittest, core\n"
                    "class TC(unittest.TestCase):\n"
                    "    def test_calc(self): self.assertEqual(core.calc(2), 6)\n=== END FILE ===\n"
                ),
                "total_tokens": 120,
            }

        res = run_coordinated(
            self.repo,
            self.ws,
            self.state,
            "combo14",
            [
                {"agent": "Codex", "task_id": 1, "files": ["helper.py", "test_helper.py"], "prompt": "p1", "criteria": "ok"},
                {"agent": "Gemini", "task_id": 2, "files": ["core.py", "test_core.py"], "prompt": "p2", "criteria": "ok"},
            ],
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
            review_mode="fast",
        )
        self.assertTrue(res["ok"])
        self.assertEqual([i["status"] for i in res["integrations"]], ["MERGED", "MERGED"])
        # Fast mode skipped extra peer-review LLM calls (1 call per agent, not 2!)
        self.assertEqual(calls, {"Codex": 1, "Gemini": 1})

    def test_repair_allows_fixing_sibling_owned_file_when_traceback_names_test_file(self):
        # Gemini owns both calc.py and test_calc.py; failure tail mentions only test_calc.py; repair fixes calc.py!
        attempt = {"n": 0}

        def fake_gemini(prompt: str) -> dict:
            attempt["n"] += 1
            if attempt["n"] == 1:
                return {
                    "text": (
                        "=== FILE: calc.py ===\ndef double(x): return x + 1\n=== END FILE ===\n"
                        "=== FILE: test_calc.py ===\nimport unittest, calc\n"
                        "class T(unittest.TestCase):\n"
                        "    def test_d(self): self.assertEqual(calc.double(5), 10)\n=== END FILE ===\n"
                    ),
                    "total_tokens": 90,
                }
            # Repair emits ONLY calc.py even though traceback mentioned test_calc.py
            return {
                "text": "=== FILE: calc.py ===\ndef double(x): return x * 2\n=== END FILE ===\n",
                "total_tokens": 50,
            }

        def fake_codex(prompt: str) -> dict:
            return {"text": '{"verdict":"APPROVE","criteria_checked":true,"summary":"ok"}', "total_tokens": 10}

        res = run_coordinated(
            self.repo,
            self.ws,
            self.state,
            "rep14",
            [{"agent": "Gemini", "task_id": 1, "files": ["calc.py", "test_calc.py"], "prompt": "p", "criteria": "double"}],
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
            review_mode="fast",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(res["repair_targets"]), 1)
        rep = run_single_repair(
            res["repair_targets"][0],
            res["integration_worktree"],
            self.state,
            "rep14",
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            base_ref=res["base_ref"],
            runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
            review_mode="fast",
        )
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["telemetry"]["files_written"], ["calc.py"])


class PanelV14EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="andromeda-panel14-"))
        self.addCleanup(_rm_tree, self.base)
        self.repo = self.base / "repo"
        self.state = self.base / "state"
        self.repo.mkdir()
        _git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".state/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        (self.repo / "README.md").write_text("# Demo\n", encoding="utf-8")
        _git(self.repo, "add", ".gitignore", "README.md")
        _git(self.repo, "commit", "-m", "initial")

    def test_reviewer_quota_blocked_in_deep_mode_but_allowed_in_fast_mode(self):
        panel = Panel(self.state, port=18781, runner_map={"Codex": lambda _: {}, "Gemini": lambda _: {}})
        # Override _snapshot_quotas to simulate Codex low (<10%) and Gemini healthy
        async def low_codex():
            return {
                "google": {"window": 80, "weekly": 90, "low": False},
                "codex": {"window": 5, "weekly": 50, "low": True},
                "errors": {},
            }

        panel._snapshot_quotas = low_codex
        client = TestClient(panel.app(), base_url=panel.origin)
        h = {"origin": panel.origin, "x-panel": panel.key}

        p = client.post("/api/studio", headers=h, json={"op": "create", "name": "QTest", "goal": "G"}).json()["project"]
        p = client.post("/api/studio", headers=h, json={"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(self.repo), "test_preset": "unittest"}).json()["project"]
        p = client.post("/api/studio", headers=h, json={"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Codex", "title": "T1", "criteria": "ok", "files": ["mod.py"]}).json()["project"]

        # Deep mode MUST block upfront with REVIEWER_QUOTA instead of wasting Gemini tokens!
        r_deep = client.post("/api/orchestrate-preview", headers=h, json={"project_id": p["id"], "tasks": [1], "review_mode": "deep"}).json()
        self.assertFalse(r_deep["quota_ok"])
        self.assertIn("REVIEWER_QUOTA", r_deep["quota_issues"])

        # Fast mode transfers Codex -> Gemini and allows execution cleanly!
        r_fast = client.post("/api/orchestrate-preview", headers=h, json={"project_id": p["id"], "tasks": [1], "review_mode": "fast"}).json()
        self.assertTrue(r_fast["quota_ok"])
        self.assertEqual(r_fast["assignments"][0]["agent"], "Gemini")
        self.assertTrue(r_fast["assignments"][0]["transferred"])

    def test_append_planner_note_ops_inspect_diff_and_consent_gated_promote_to_main(self):
        def fake_planner(prompt: str) -> dict:
            self.assertIn("MODE: APPEND TO EXISTING PROJECT", prompt)
            return {
                "text": json.dumps(
                    {
                        "project_name": "IgnoredInAppend",
                        "goal": "IgnoredInAppend",
                        "project_notes": [{"kind": "Not", "text": "ek sözleşme"}],
                        "tasks": [
                            {
                                "title": "Yeni modül",
                                "owner": "Gemini",
                                "domain": "backend",
                                "difficulty": "simple",
                                "weight": 2,
                                "deps": [],
                                "files": ["extra.py"],
                                "criteria": "extra.ping() -> 'pong'",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                "total_tokens": 210,
            }

        def fake_gemini(prompt: str) -> dict:
            return {
                "text": "=== FILE: extra.py ===\ndef ping():\n    return 'pong'\n=== END FILE ===\n",
                "input_tokens": 100,
                "output_tokens": 30,
                "total_tokens": 130,
                "seconds": 0.1,
            }

        panel = Panel(
            self.state,
            port=18782,
            runner_map={"Codex": lambda _: {}, "Gemini": fake_gemini},
            planner_runner=fake_planner,
        )
        h = {"origin": panel.origin, "x-panel": panel.key}
        with TestClient(panel.app(), base_url=panel.origin) as client:
            # Create project + test edit_note & delete_note
            p = client.post("/api/studio", headers=h, json={"op": "create", "name": "Demo", "goal": "Hedef"}).json()["project"]
            p = client.post("/api/studio", headers=h, json={"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(self.repo), "test_preset": "py_compile", "review_mode": "fast"}).json()["project"]
            p = client.post("/api/studio", headers=h, json={"op": "note", "id": p["id"], "rev": p["rev"], "kind": "Karar", "text": "eski not"}).json()["project"]
            p = client.post("/api/studio", headers=h, json={"op": "edit_note", "id": p["id"], "rev": p["rev"], "ref": "M1", "kind": "Sözleşme", "text": "yeni not"}).json()["project"]
            self.assertEqual(p["notes"][0]["text"], "yeni not")
            p = client.post("/api/studio", headers=h, json={"op": "delete_note", "id": p["id"], "rev": p["rev"], "ref": "M1"}).json()["project"]
            self.assertEqual(p["notes"], [])
            p = client.post("/api/studio", headers=h, json={"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Codex", "title": "İlk", "criteria": "ok", "files": ["first.py"]}).json()["project"]

            # Append mode natural-language planner adds T2 to existing project without duplicating project
            draft = client.post("/api/plan-draft", headers=h, json={"instruction": "extra modülü ekle", "project_id": p["id"]}).json()
            self.assertEqual(draft["mode"], "append")
            self.assertEqual(draft["target_project_id"], p["id"])
            applied = client.post("/api/plan-apply", headers=h, json={"digest": draft["digest"], "confirm": True}).json()
            self.assertEqual(len(applied["projects"]), 1)
            self.assertEqual(len(applied["project"]["tasks"]), 2)
            self.assertEqual(applied["project"]["tasks"][1]["files"], ["extra.py"])

            # Run T2 in fast mode -> integrates to integration branch, main still untouched
            prev = client.post("/api/orchestrate-preview", headers=h, json={"project_id": p["id"], "tasks": [2], "review_mode": "fast"}).json()
            client.post("/api/orchestrate-start", headers=h, json={"digest": prev["digest"], "confirm": True})
            polled = None
            for _ in range(300):
                polled = client.post("/api/orchestrate-poll", headers=h, json={}).json()
                if not polled["active"]:
                    break
                time.sleep(0.1)
            self.assertTrue(polled["run"]["ok"])
            branch = polled["run"]["integration_branch"]
            self.assertTrue(branch.startswith("andromeda/"))
            self.assertFalse((self.repo / "extra.py").exists())

            # Inspect diff read-only
            insp = client.post("/api/inspect-run", headers=h, json={"project_id": p["id"], "branch": branch}).json()
            self.assertEqual(insp["files"], ["extra.py"])
            self.assertIn("def ping()", insp["diff"])

            # Promote preview + unconfirmed block + confirmed promote to main
            pp = client.post("/api/promote-preview", headers=h, json={"project_id": p["id"], "branch": branch}).json()
            self.assertFalse(pp["already_merged"])
            r_block = client.post("/api/promote-apply", headers=h, json={"digest": pp["digest"], "confirm": False})
            self.assertEqual(r_block.status_code, 409)
            r_ok = client.post("/api/promote-apply", headers=h, json={"digest": pp["digest"], "confirm": True}).json()
            self.assertTrue(r_ok["ok"])
            self.assertEqual(r_ok["status"], "PROMOTED")
            self.assertTrue((self.repo / "extra.py").exists())
            self.assertEqual(VERSION, "1.5.0")


if __name__ == "__main__":
    unittest.main()
