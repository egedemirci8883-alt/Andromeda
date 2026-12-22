import json
from pathlib import Path
import tempfile
import unittest

from starlette.testclient import TestClient

from andromeda.core import Blocked
from andromeda.leadership import select_model_profile, validate_difficulty, validate_model_override
from andromeda.orchestrator import build_project_plan
from andromeda.panel import Panel
from andromeda.planner import apply_plan, draft_plan, init_local_repo, parse_plan_json
from andromeda.studio import transact
from andromeda.version import VERSION


SAMPLE_PLAN = {
    "project_name": "KasaTakip",
    "goal": "Basit ve güvenli çok birimli gelir-gider defteri oluşturmak.",
    "repo_name": "KasaTakip",
    "package_name": "kasa",
    "test_preset": "unittest",
    "global_notes": [
        {"kind": "Kural", "text": "Parasal tutarlar yalnızca tamsayı kuruş olarak saklanır."}
    ],
    "project_notes": [
        {"kind": "Sözleşme", "text": "kasa/ledger.py: Ledger(balance:int), deposit(n), withdraw(n). kasa/report.py: summary(ledger)->dict."}
    ],
    "tasks": [
        {
            "title": "Hesap defteri çekirdeği",
            "owner": "Gemini",
            "domain": "backend",
            "difficulty": "standard",
            "weight": 4,
            "deps": [],
            "files": ["kasa/ledger.py"],
            "criteria": "deposit ve withdraw negatif veya bool değerde ValueError fırlatır.",
        },
        {
            "title": "Özet raporlama ve birim testleri",
            "owner": "Codex",
            "domain": "general",
            "difficulty": "simple",
            "weight": 3,
            "deps": [],
            "files": ["kasa/report.py", "tests/test_kasa.py"],
            "criteria": "summary raporu doğru bakiye döndürür ve unittest geçer.",
        },
    ],
}


class ModelRoutingTests(unittest.TestCase):
    def test_minimum_token_selection_by_difficulty_and_domain(self):
        g_simple = select_model_profile("Gemini", "backend", "simple")
        self.assertEqual(g_simple["model"], "gemini-4-hydrogen-low")
        self.assertFalse(g_simple["quota_downshift"])

        g_docs = select_model_profile("Gemini", "docs", "standard")
        self.assertEqual(g_docs["model"], "gemini-4-hydrogen-low")

        g_fe = select_model_profile("Gemini", "frontend", "standard")
        self.assertEqual(g_fe["model"], "gemini-4-neon-low")

        g_be = select_model_profile("Gemini", "backend", "standard")
        self.assertEqual(g_be["model"], "gemini-4-neon-medium")

        g_arch = select_model_profile("Gemini", "architecture", "complex")
        self.assertEqual(g_arch["model"], "gemini-4-neon-high")

        c_simple = select_model_profile("Codex", "backend", "simple")
        self.assertEqual(c_simple["effort"], "low")

        c_std_be = select_model_profile("Codex", "backend", "standard")
        self.assertEqual(c_std_be["effort"], "low")

        c_std_arch = select_model_profile("Codex", "architecture", "standard")
        self.assertEqual(c_std_arch["effort"], "low")

        c_complex_arch = select_model_profile("Codex", "architecture", "complex")
        self.assertEqual(c_complex_arch["effort"], "high")

        c_complex_docs = select_model_profile("Codex", "docs", "complex")
        self.assertEqual(c_complex_docs["effort"], "medium")

    def test_quota_downshift_under_25_percent(self):
        low_q = {"Gemini": {"window": 20, "weekly": 80}, "Codex": {"window": 10, "weekly": 60}}
        g = select_model_profile("Gemini", "architecture", "complex", quotas=low_q)
        self.assertTrue(g["quota_downshift"])
        self.assertEqual(g["model"], "gemini-4-neon-medium")

        g2 = select_model_profile("Gemini", "backend", "standard", quotas=low_q)
        self.assertTrue(g2["quota_downshift"])
        self.assertEqual(g2["model"], "gemini-4-neon-low")

        c = select_model_profile("Codex", "architecture", "complex", quotas=low_q)
        self.assertTrue(c["quota_downshift"])
        self.assertEqual(c["effort"], "low")

        c2 = select_model_profile("Codex", "docs", "complex", quotas=low_q)
        self.assertTrue(c2["quota_downshift"])
        self.assertEqual(c2["effort"], "low")

    def test_manual_override_validation(self):
        self.assertEqual(validate_difficulty("simple"), "simple")
        with self.assertRaises(Blocked):
            validate_difficulty("ultra")

        self.assertEqual(validate_model_override("Gemini", "gemini-4-hydrogen-low"), "gemini-4-hydrogen-low")
        self.assertEqual(validate_model_override("Codex", "high"), "high")
        with self.assertRaises(Blocked):
            validate_model_override("Gemini", "high")
        with self.assertRaises(Blocked):
            validate_model_override("Codex", "gemini-4-neon-high")

        ov = select_model_profile("Gemini", "backend", "simple", override="gemini-4-neon-medium")
        self.assertFalse(ov["auto"])
        self.assertEqual(ov["model"], "gemini-4-neon-medium")


class PlannerValidationTests(unittest.TestCase):
    def test_parse_valid_json_and_fenced_json(self):
        raw = "```json\n" + json.dumps(SAMPLE_PLAN, ensure_ascii=False) + "\n```"
        plan = parse_plan_json(raw)
        self.assertEqual(plan["project_name"], "KasaTakip")
        self.assertEqual(len(plan["tasks"]), 2)
        self.assertEqual(plan["tasks"][0]["model_profile"]["model"], "gemini-4-neon-medium")
        self.assertEqual(plan["tasks"][1]["model_profile"]["effort"], "low")
        self.assertEqual(len(plan["digest"]), 24)

    def test_rejects_overlapping_files_private_paths_and_cycles(self):
        overlap = json.loads(json.dumps(SAMPLE_PLAN))
        overlap["tasks"][1]["files"] = ["kasa/ledger.py"]
        with self.assertRaises(Blocked) as ctx:
            parse_plan_json(json.dumps(overlap))
        self.assertEqual(str(ctx.exception), "FILE_OWNERSHIP_CONFLICT")

        priv = json.loads(json.dumps(SAMPLE_PLAN))
        priv["tasks"][0]["files"] = [".env"]
        with self.assertRaises(Blocked) as ctx2:
            parse_plan_json(json.dumps(priv))
        self.assertEqual(str(ctx2.exception), "PRIVATE_PATH")

        cyc = json.loads(json.dumps(SAMPLE_PLAN))
        cyc["tasks"][0]["deps"] = [2]
        cyc["tasks"][1]["deps"] = [1]
        with self.assertRaises(Blocked) as ctx3:
            parse_plan_json(json.dumps(cyc))
        self.assertEqual(str(ctx3.exception), "BAD_PLAN_JSON")

        with self.assertRaises(Blocked):
            parse_plan_json("not json at all")

    def test_init_local_repo_creates_clean_git_and_protects_existing_non_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = init_local_repo("DemoApp", package_name="demo", base_dir=base)
            self.assertTrue((Path(repo) / ".git").exists())
            self.assertTrue((Path(repo) / "demo" / "__init__.py").exists())
            self.assertTrue((Path(repo) / "tests" / "test_smoke.py").exists())
            # Reusing clean repo is idempotent
            self.assertEqual(init_local_repo("DemoApp", package_name="demo", base_dir=base), repo)

            # Non-empty non-git directory is rejected
            bad = base / "Occupied"
            bad.mkdir()
            (bad / "readme.txt").write_text("do not overwrite", encoding="utf-8")
            with self.assertRaises(Blocked) as ctx:
                init_local_repo("Occupied", base_dir=base)
            self.assertEqual(str(ctx.exception), "REPO_EXISTS")

            # Traversal rejected
            with self.assertRaises(Blocked):
                init_local_repo("../escape", base_dir=base)


class StudioTaskOpsTests(unittest.TestCase):
    def test_edit_task_deps_difficulty_override_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = transact(root, {"op": "create", "name": "Ops", "goal": "Test ops"})["project"]
            p = transact(root, {
                "op": "task", "id": p["id"], "rev": p["rev"],
                "owner": "Gemini", "domain": "backend", "difficulty": "simple",
                "title": "T1", "criteria": "ok", "weight": 2, "files": ["a.py"],
            })["project"]
            p = transact(root, {
                "op": "task", "id": p["id"], "rev": p["rev"],
                "owner": "Codex", "domain": "architecture", "difficulty": "complex",
                "title": "T2", "criteria": "ok", "weight": 5, "deps": [1], "files": ["b.py"],
            })["project"]
            self.assertEqual(p["tasks"][0]["model_profile"]["model"], "gemini-4-hydrogen-low")
            self.assertEqual(p["tasks"][1]["model_profile"]["effort"], "high")
            self.assertTrue(p["tasks"][1]["blocked"])

            # Removing dep makes T2 unblocked, and changing difficulty/override updates model_profile
            p = transact(root, {
                "op": "edit_task", "id": p["id"], "rev": p["rev"],
                "task": 2, "deps": [], "difficulty": "standard", "model_override": "medium",
            })["project"]
            self.assertFalse(p["tasks"][1]["blocked"])
            self.assertEqual(p["tasks"][1]["difficulty"], "standard")
            self.assertEqual(p["tasks"][1]["model_profile"]["effort"], "medium")
            self.assertFalse(p["tasks"][1]["model_profile"]["auto"])

            # Cycle detection on edit_task
            p = transact(root, {
                "op": "edit_task", "id": p["id"], "rev": p["rev"], "task": 2, "deps": [1],
            })["project"]
            with self.assertRaises(Blocked) as cyc:
                transact(root, {"op": "edit_task", "id": p["id"], "rev": p["rev"], "task": 1, "deps": [2]})
            self.assertEqual(str(cyc.exception), "BAD_INPUT")

            # Cannot cancel T1 while T2 depends on it
            with self.assertRaises(Blocked) as dep_err:
                transact(root, {"op": "cancel_task", "id": p["id"], "rev": p["rev"], "task": 1})
            self.assertEqual(str(dep_err.exception), "DEPENDENCY")

            # Cancel T2 succeeds, releases b.py, and removes T2 from total weight
            p = transact(root, {"op": "cancel_task", "id": p["id"], "rev": p["rev"], "task": 2})["project"]
            self.assertEqual(p["tasks"][1]["state"], "cancelled")
            self.assertEqual(p["total"], 2)
            # Now Gemini can take b.py since Codex's T2 was cancelled
            p = transact(root, {
                "op": "files", "id": p["id"], "rev": p["rev"], "task": 1, "files": ["a.py", "b.py"],
            })["project"]
            self.assertEqual(p["tasks"][0]["files"], ["a.py", "b.py"])


class PanelAutoPlannerEndToEndTests(unittest.TestCase):
    def test_plan_draft_consent_apply_and_orchestrate_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            repos_dir = Path(tmp) / "repos"

            def fake_planner(prompt: str) -> dict:
                self.assertIn("Kasa uygulaması", prompt)
                return {
                    "text": json.dumps(SAMPLE_PLAN, ensure_ascii=False),
                    "model": "gemini-4-hydrogen-medium",
                    "input_tokens": 320,
                    "output_tokens": 210,
                    "total_tokens": 530,
                    "seconds": 1.2,
                }

            panel = Panel(root=state_dir, port=18779, planner_runner=fake_planner, repos_root=repos_dir)
            client = TestClient(panel.app(), base_url="http://127.0.0.1:18779")
            headers = {"origin": "http://127.0.0.1:18779", "x-panel": panel.key}

            r_ready = client.get("/ready")
            self.assertEqual(r_ready.status_code, 200)
            self.assertEqual(r_ready.json()["version"], VERSION)

            r_draft = client.post("/api/plan-draft", json={"instruction": "Kasa uygulaması yapalım"}, headers=headers)
            self.assertEqual(r_draft.status_code, 200)
            draft = r_draft.json()
            self.assertEqual(draft["project_name"], "KasaTakip")
            self.assertEqual(draft["planner"]["total_tokens"], 530)

            # Unconfirmed apply blocked
            r_unconf = client.post("/api/plan-apply", json={"digest": draft["digest"], "confirm": False}, headers=headers)
            self.assertEqual(r_unconf.status_code, 409)
            self.assertEqual(r_unconf.json()["error"], "CONSENT_REQUIRED")

            # Confirmed apply creates project, global note, project note, repo, and parallel tasks
            r_apply = client.post(
                "/api/plan-apply",
                json={"digest": draft["digest"], "confirm": True, "create_repo": True},
                headers=headers,
            )
            self.assertEqual(r_apply.status_code, 200)
            applied = r_apply.json()
            proj = applied["project"]
            self.assertEqual(proj["name"], "KasaTakip")
            self.assertEqual(len(applied["global_notes"]), 1)
            self.assertEqual(len(proj["notes"]), 1)
            self.assertEqual(len(proj["tasks"]), 2)
            self.assertTrue(Path(proj["runner"]["repo_path"]).joinpath(".git").exists())

            # Immediately preview parallel execution on the auto-created repo
            r_prev = client.post(
                "/api/orchestrate-preview",
                json={"project_id": proj["id"], "tasks": [1, 2]},
                headers=headers,
            )
            self.assertEqual(r_prev.status_code, 200)
            prev = r_prev.json()
            self.assertEqual(len(prev["assignments"]), 2)
            self.assertTrue(prev["quota_ok"])
            by_agent = {a["agent"]: a for a in prev["assignments"]}
            self.assertEqual(by_agent["Gemini"]["model_profile"]["model"], "gemini-4-neon-medium")
            self.assertEqual(by_agent["Codex"]["model_profile"]["effort"], "low")


if __name__ == "__main__":
    unittest.main()
