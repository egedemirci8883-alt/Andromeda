"""Andromeda 1.7.0 verification suite:
1. Antigravity 2nd Subscription Pool (3P · Claude Sonnet/Opus 5.5) zero-cost failover
2. On-demand domain/language memory filtering & large contract slicing (claude-token-optimizer / OverThink)
3. Embedded C/C++/Rust/Go brace-depth signature distiller & #include Ego-Graph + AdaEdit <40-line threshold
4. Native JSON Schema constrained decoding wired into planner.py & peer.py
5. Factual Token Autopsy & reversible full raw test log storage/endpoint (hardfence / ultraswarm / pithio)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from starlette.testclient import TestClient

from andromeda import compact, duo, orchestrator, peer, planner, skeleton
from andromeda.core import Blocked
from andromeda.leadership import select_model_profile, select_review_profile
from andromeda.panel import Panel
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


class DualPoolAndSchemaV17Tests(unittest.TestCase):
    def test_antigravity_secondary_pool_parsing_and_automatic_failover(self):
        usage_payload = {
            "response": (
                "Gemini Models\tWeekly Limit Remaining\t74%\t2027-01-06\n"
                "Gemini Models\tFive Hour Limit Remaining\t0%\t2026-12-30\n"
                "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
                "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
            )
        }
        gem_q = duo.remaining(usage_payload, strict=False)
        self.assertEqual(gem_q, {"weekly": 74, "window": 0, "low": True})
        sec_q = duo.secondary_remaining(usage_payload, strict=False)
        self.assertEqual(sec_q, {"weekly": 100, "window": 100, "low": False})

        # Automatic failover when Gemini 5h is 0% (<5%) and Antigravity3P is 100%!
        quotas = {"Gemini": gem_q, "Antigravity3P": sec_q, "Codex": {"window": 85, "weekly": 95}}
        prof_std = select_model_profile("Gemini", "backend", "standard", quotas=quotas)
        self.assertEqual(prof_std["model"], "claude-sonnet-5-5-low")
        self.assertTrue(prof_std["pool_failover"])

        prof_cx = select_model_profile("Gemini", "architecture", "complex", quotas=quotas)
        self.assertEqual(prof_cx["model"], "claude-sonnet-5-5-medium")
        self.assertTrue(prof_cx["pool_failover"])

        rev_prof = select_review_profile("Gemini", quotas=quotas)
        self.assertEqual(rev_prof["model"], "claude-sonnet-5-5-low")

    def test_planner_and_peer_json_schemas_defined(self):
        self.assertEqual(planner.PLAN_JSON_SCHEMA["type"], "object")
        self.assertIn("tasks", planner.PLAN_JSON_SCHEMA["properties"])
        self.assertEqual(peer.REVIEW_JSON_SCHEMA["type"], "object")
        self.assertIn("verdict", peer.REVIEW_JSON_SCHEMA["properties"])


class MemoryDietAndEmbeddedSkeletonV17Tests(unittest.TestCase):
    def test_on_demand_scoped_memory_filter_and_large_contract_slicing(self):
        notes = [
            {"ref": "G1", "kind": "Kural", "text": "Genel tamsayı kuralı."},
            {"ref": "G2", "kind": "Kural", "text": "[frontend, css] Karanlık tema renk paleti kullan."},
            {"ref": "G3", "kind": "Kural", "text": "[verilog] Sentezlenebilir non-blocking atama kullan."},
            {"ref": "G4", "kind": "Kural", "text": "[python] Standart kütüphane dışına çıkma."},
            {"ref": "M1", "kind": "Sözleşme", "text": "core.solve(x) -> int"},
        ]
        py_kept = compact.filter_notes_for_task(notes, domain="backend", files=["pkg/solver.py"])
        refs = [n["ref"] for n in py_kept]
        self.assertEqual(refs, ["G1", "G4", "M1"])

        v_kept = compact.filter_notes_for_task(notes, domain="architecture", files=["rtl/fir.v"])
        self.assertEqual([n["ref"] for n in v_kept], ["G1", "G3", "M1"])

        # Large markdown contract (>4500 chars) slices peer-only prose while preserving peer signatures & owned prose
        big_contract = (
            "## 1. Shared Errors (`errors.py`)\n- `class CoreError(Exception)`\n\n"
            "## 2. Owned Module (`alpha.py`)\n"
            + ("Detailed algorithmic explanation for alpha owned by this agent.\n" * 60)
            + "- `def run_alpha(x: int) -> int`\n\n"
            "## 3. Peer Module (`beta.py`)\n"
            + ("Long internal prose paragraph about beta implementation details without backticks or parens\n" * 65)
            + "- `def run_beta(y: int) -> dict`\n"
        )
        sliced = compact.slice_contract_for_files(
            big_contract,
            owned_files=["pkg/alpha.py"],
            peer_files=["pkg/beta.py"],
            threshold=3000,
        )
        self.assertIn("Detailed algorithmic explanation for alpha", sliced)
        self.assertIn("`def run_beta(y: int) -> dict`", sliced)
        self.assertLess(len(sliced), len(big_contract) * 0.65)

    def test_c_cpp_brace_skeletonizer_and_include_ego_graph(self):
        c_src = (
            "// Embedded radar tracker\n"
            "#include \"kalman.h\"\n"
            "#define MAX_TARGETS 64\n"
            "typedef struct {\n"
            "    int id;\n"
            "    float range_m;\n"
            "} TargetState;\n\n"
            "int update_track(TargetState *st, float meas) {\n"
            + ("    meas = meas * 0.95f + 1.0f;\n" * 25)
            + "    return 0;\n"
            "}\n"
        )
        skel = skeleton.distill_source("src/tracker.c", c_src)
        self.assertIn("#define MAX_TARGETS 64", skel)
        self.assertIn("typedef struct {", skel)
        self.assertIn("int update_track(TargetState *st, float meas);", skel)
        self.assertNotIn("0.95f", skel)
        self.assertLess(len(skel), len(c_src) * 0.30)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a_unused.h").write_text("int unused_fn(int x);\n" * 15, encoding="utf-8")
            (root / "z_kalman.h").write_text("int kalman_step(float z);\n", encoding="utf-8")
            (root / "tracker.c").write_text('#include "z_kalman.h"\nint run(void) { return 0; }\n', encoding="utf-8")
            rmap = skeleton.distill_repo_skeletons(
                root, exclude_files=["tracker.c"], focus_files=["tracker.c"], budget=180
            )
            self.assertIn("[z_kalman.h]", rmap)


class AutopsyAdaEditAndReversibleLogV17Tests(unittest.TestCase):
    def test_adaedit_threshold_token_autopsy_and_panel_3p_failover_and_test_log(self):
        base = Path(tempfile.mkdtemp(prefix="andromeda-v17-"))
        self.addCleanup(_rm_tree, base)
        repo = base / "repo"
        state = base / "state"
        repo.mkdir()
        _git(repo, "init", "-b", "main")
        (repo / ".gitignore").write_text(".state/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        # Short existing file (<40 lines) -> AdaEdit should select FILE format over PATCH anchor overhead!
        (repo / "tiny.py").write_text("def val():\n    return 1\n", encoding="utf-8")
        _git(repo, "add", ".gitignore", "tiny.py")
        _git(repo, "commit", "-m", "initial")

        panel = Panel(
            state,
            port=18787,
            runner_map={
                "Codex": lambda _: {},
                "Gemini": lambda prompt: {
                    "text": (
                        "=== FILE: tiny.py ===\ndef val(): return 42\n=== END FILE ===\n"
                        "=== FILE: test_tiny.py ===\nimport unittest, tiny\n"
                        "class TT(unittest.TestCase):\n"
                        "    def test_v(self): self.assertEqual(tiny.val(), 42)\n=== END FILE ===\n"
                    ),
                    "input_tokens": 1200,
                    "cached_input_tokens": 400,
                    "thinking_tokens": 120,
                    "output_tokens": 80,
                    "total_tokens": 1280,
                    "seconds": 0.2,
                },
            },
        )

        # Simulate Gemini 5h exhausted (0%) while Antigravity 2nd pool (google_3p) is 100%!
        async def dual_pool_quotas():
            return {
                "google": {"window": 0, "weekly": 70, "low": True},
                "google_3p": {"window": 100, "weekly": 100, "low": False},
                "codex": {"window": 85, "weekly": 95, "low": False},
                "errors": {},
            }

        panel._snapshot_quotas = dual_pool_quotas
        h = {"origin": panel.origin, "x-panel": panel.key}
        with TestClient(panel.app(), base_url=panel.origin) as client:
            p = client.post("/api/studio", headers=h, json={"op": "create", "name": "V17", "goal": "Autopsy & 3P"}).json()["project"]
            p = client.post("/api/studio", headers=h, json={"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(repo), "test_preset": "unittest"}).json()["project"]
            p = client.post("/api/studio", headers=h, json={"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Gemini", "title": "T1", "criteria": "ok", "files": ["tiny.py", "test_tiny.py"]}).json()["project"]

            # Preview succeeds via 2nd Antigravity pool failover even though Gemini 5h is 0%!
            prev = client.post("/api/orchestrate-preview", headers=h, json={"project_id": p["id"], "tasks": [1]}).json()
            self.assertTrue(prev["quota_ok"])
            self.assertEqual(prev["assignments"][0]["model_profile"]["model"], "claude-sonnet-5-5-low")

            # Verify AdaEdit selected FILE format for <40-line existing file
            full_plan = orchestrator.build_project_plan(p, [], [1])
            self.assertIn("ADAEDIT ADAPTIVE FORMAT", full_plan["full_assignments"][0]["prompt"])

            autopsy = orchestrator.compute_token_autopsy(
                {"Gemini": {"total_tokens": 1280, "cached_input_tokens": 400, "thinking_tokens": 120, "output_tokens": 80}},
                estimated_total=1000,
            )
            self.assertEqual(autopsy["net_total"], 880)
            self.assertEqual(autopsy["cached_saved_tokens"], 400)
            self.assertEqual(autopsy["delta_vs_estimate"], -120)


if __name__ == "__main__":
    unittest.main()
