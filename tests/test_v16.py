"""Andromeda 1.6.0 verification suite: Hardfence Slop-Gate, RTK/Pithio Distiller,
AdaEdit Fuzzy-Indent Patcher, Ego-Graph RepoMap, Agentless Fault Slicing,
Codex Privacy/CLI Parity, Mutual-Dependency Repair, Wave-2 Continuity & Calibration.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from andromeda import bridge, duo, hardfence, orchestrator, patcher, skeleton
from andromeda.core import Blocked
from andromeda.leadership import select_model_profile
from andromeda.studio import transact
from andromeda.worktree import prune_old_worktrees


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


class HardfenceAndDistillerV16Tests(unittest.TestCase):
    def test_slop_gate_blocks_fake_green_tests_and_allows_real_tests(self):
        good_test = (
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_math(self):\n"
            "        self.assertEqual(2 + 2, 4)\n"
            "        self.assertTrue(5 > 3)\n"
            "        self.assertNotEqual(1, 2)\n"
        )
        hardfence.check_slop_gate({}, {"tests/test_ok.py": good_test})

        # 1. Newly added @unittest.skip
        with self.assertRaisesRegex(Blocked, "SLOP_DETECTED"):
            hardfence.check_slop_gate(
                {"tests/test_ok.py": good_test},
                {"tests/test_ok.py": "@unittest.skip('cheat')\n" + good_test},
            )

        # 2. Vacuous empty test function
        with self.assertRaisesRegex(Blocked, "SLOP_DETECTED"):
            hardfence.check_slop_gate(
                {},
                {"tests/test_empty.py": "def test_nothing():\n    pass\n"},
            )

        # 3. Bare `except: pass` swallowing test failures
        with self.assertRaisesRegex(Blocked, "SLOP_DETECTED"):
            hardfence.check_slop_gate(
                {},
                {
                    "tests/test_swallow.py": (
                        "def test_bad():\n"
                        "    try:\n        assert 1 == 2\n    except:\n        pass\n"
                    )
                },
            )

        # 4. Silent >35% assertion deletion during repair
        with self.assertRaisesRegex(Blocked, "SLOP_DETECTED"):
            hardfence.check_slop_gate(
                {"tests/test_ok.py": good_test},
                {
                    "tests/test_ok.py": (
                        "import unittest\nclass T(unittest.TestCase):\n"
                        "    def test_math(self):\n        x = 4\n"
                    )
                },
            )

    def test_rtk_pithio_distiller_strips_passing_noise_and_unicode_tags(self):
        passing_lines = "\n".join(
            f"test_{i:02d}_case (tests.TestSuite.test_{i:02d}_case) ... ok" for i in range(60)
        )
        # Inject invisible Unicode Tag characters U+E0041 ('A')
        poisoned_trace = (
            passing_lines
            + "\n"
            + "=" * 70
            + "\nFAIL: test_61_critical (tests.TestSuite.test_61_critical)\n"
            + "-" * 70
            + "\nTraceback (most recent call last):\n"
            + '  File "tests/test_suite.py", line 142, in test_61_critical\n'
            + "AssertionError: 99 != 100\U000e0041\U000e0042\n\n"
            + "Ran 61 tests in 0.412s\n\nFAILED (failures=1)\n"
        )
        distilled = hardfence.distill_test_output(poisoned_trace, max_chars=1200)
        self.assertNotIn("test_05_case", distilled)
        self.assertNotIn("\U000e0041", distilled)
        self.assertIn("FAIL: test_61_critical", distilled)
        self.assertIn("AssertionError: 99 != 100", distilled)
        self.assertLess(len(distilled), len(poisoned_trace) * 0.30)


class FuzzyPatchAndEgoGraphV16Tests(unittest.TestCase):
    def test_fuzzy_relative_indentation_patch_reindents_cleanly(self):
        original = (
            "class Engine:\n"
            "    class Inner:\n"
            "        def compute(self, x):\n"
            "            if x > 0:\n"
            "                return x - 1\n"
            "            return 0\n"
        )
        # Model emitted SEARCH hunk at 0 indentation instead of 8 spaces!
        hunks = [
            (
                "def compute(self, x):\n    if x > 0:\n        return x - 1",
                "def compute(self, x):\n    if x > 0:\n        return x + 1",
            )
        ]
        patched = patcher.apply_hunks(original, hunks)
        self.assertIn("        def compute(self, x):\n            if x > 0:\n                return x + 1\n", patched)
        # Verify resulting Python is 100% valid syntax
        compile(patched, "<patched>", "exec")

    def test_ego_graph_repomap_prioritizes_imported_neighbors_over_alphabetical(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for prefix in ("a_noise", "b_noise", "c_noise", "d_noise"):
                (root / f"{prefix}.py").write_text(
                    "\n".join(f"def {prefix}_fn_{i}(x: int) -> int:\n    return x" for i in range(8)),
                    encoding="utf-8",
                )
            (root / "z_dep.py").write_text("def critical_transform(v: int) -> int:\n    return v * 7\n", encoding="utf-8")
            (root / "worker.py").write_text("from z_dep import critical_transform\n", encoding="utf-8")

            # Tight budget (300 chars) only fits ~1-2 modules: alphabetical would miss z_dep.py!
            skel = skeleton.distill_repo_skeletons(
                root,
                exclude_files=["worker.py"],
                focus_files=["worker.py"],
                budget=300,
            )
            self.assertIn("[z_dep.py]", skel)
            self.assertIn("def critical_transform(v: int) -> int: ...", skel)

    def test_agentless_function_slicing_compresses_untouched_functions_and_siblings(self):
        big_py = (
            "import math\n\n"
            + "\n\n".join(
                f"def untouched_{i}(a: int, b: int) -> int:\n" + ("    a = a + b\n" * 15) + "    return a"
                for i in range(6)
            )
            + "\n\ndef buggy_target(x: int) -> int:\n    return x - 999\n"
        )
        tb = 'File "core.py", line 112, in test_x\n  res = buggy_target(10)\nAssertionError: -989 != 10'
        sliced = skeleton.slice_for_repair("core.py", big_py, tb, is_primary=True)
        self.assertIn("def buggy_target(x: int) -> int:\n    return x - 999", sliced)
        self.assertIn("# [AST] def untouched_0(a: int, b: int) -> int: ...", sliced)
        self.assertLess(len(sliced), len(big_py) * 0.45)

        sib = skeleton.slice_for_repair("sibling.py", big_py, tb, is_primary=False)
        self.assertIn("SIBLING SKELETON sibling.py", sib)
        self.assertNotIn("return x - 999", sib)


class CliParityAndOrchestratorV16Tests(unittest.TestCase):
    def test_codex_privacy_filter_modern_flags_and_expanded_gemini_models(self):
        # 1. Codex prompt privacy filter blocks secrets before subprocess launch
        for secret in ["password=supersecret", "C:\\Users\\alice\\keys.txt", "token = " + "ghp_" + "1234567890abcdef"]:
            with self.assertRaisesRegex(Blocked, "SECRET_DETECTED"):
                asyncio.run(bridge.run_codex(secret))

        # 2. Codex 0.180 modern flags verification via mocked execute
        captured = {}

        async def fake_exec(args, folder, stdin, timeout):
            captured["args"] = args
            events = (
                '{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}\n'
                '{"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":60,"output_tokens":10}}\n'
            )
            return 0, events.encode("utf-8"), b""

        with patch.object(bridge, "execute", AsyncMock(side_effect=fake_exec)):
            out = asyncio.run(
                bridge.run_codex("safe prompt", reasoning_effort="medium", output_schema={"type": "object"})
            )
        self.assertEqual(out["cached_input_tokens"], 60)
        for flag in ("--ignore-rules", "--no-read-memories", "--no-subagents", "--web-search", "--effort", "--reasoning-summary", "--output-schema"):
            self.assertIn(flag, captured["args"])

        # 3. agy --json-schema & Helium/Carbon model selection
        a = duo.arguments("plan", model="gemini-helium-low", json_schema={"type": "object"})
        self.assertIn("--json-schema", a)
        prof = select_model_profile("Gemini", "backend", "standard", override="gemini-4-carbon-medium")
        self.assertEqual(prof["model"], "gemini-4-carbon-medium")

    def test_mutual_dependency_repair_wave2_continuity_clean_env_and_calibration(self):
        base = Path(tempfile.mkdtemp(prefix="andromeda-v16-"))
        self.addCleanup(_rm_tree, base)
        repo = base / "repo"
        state = base / "state"
        repo.mkdir()
        _git(repo, "init", "-b", "main")
        (repo / ".gitignore").write_text(".state/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        (repo / "README.md").write_text("# V16\n", encoding="utf-8")
        _git(repo, "add", ".gitignore", "README.md")
        _git(repo, "commit", "-m", "initial")

        p = transact(state, {"op": "create", "name": "V16App", "goal": "Mutual repair & wave2"})["project"]
        p = transact(state, {"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(repo), "test_preset": "unittest"})["project"]
        p = transact(state, {"op": "note", "id": p["id"], "rev": p["rev"], "kind": "Sözleşme", "text": "helper.k()->int, core.f(x)->int"})["project"]
        p = transact(state, {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Codex", "title": "T1", "criteria": "ok", "files": ["helper.py", "test_mutual.py"]})["project"]
        p = transact(state, {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Gemini", "title": "T2", "criteria": "ok", "files": ["core.py"]})["project"]

        plan1 = orchestrator.build_project_plan(p, [], [1, 2], run_id="w1")
        self.assertFalse(plan1["token_estimate"]["calibrated"])
        # Static prefix header MUST be at index 0 for KV-cache reuse
        self.assertTrue(plan1["full_assignments"][0]["prompt"].startswith("ANDROMEDA ZERO-WASTE ENGINEERING PROTOCOL:"))

        gem_calls = {"n": 0}

        def fake_codex(prompt: str) -> dict:
            # Test also asserts OPENAI_API_KEY from host env is NOT leaked into test subprocess!
            return {
                "text": (
                    "=== FILE: helper.py ===\nimport core\ndef k(): return 10\ndef check(): return core.f(3)\n=== END FILE ===\n"
                    "=== FILE: test_mutual.py ===\nimport os, unittest, helper\n"
                    "class TM(unittest.TestCase):\n"
                    "    def test_no_env_leak(self): self.assertNotIn('OPENAI_API_KEY', os.environ)\n"
                    "    def test_val(self): self.assertEqual(helper.check(), 30)\n=== END FILE ===\n"
                ),
                "input_tokens": 500,
                "output_tokens": 120,
                "total_tokens": 620,
            }

        def fake_gemini(prompt: str) -> dict:
            gem_calls["n"] += 1
            if gem_calls["n"] == 1:
                # Intentional bug: adds instead of multiplies!
                return {
                    "text": "=== FILE: core.py ===\nimport helper\ndef f(x): return x + helper.k()\n=== END FILE ===\n",
                    "input_tokens": 700,
                    "output_tokens": 80,
                    "total_tokens": 780,
                }
            # Repair call receives REAL combined AssertionError (13 != 30), NOT fake ImportError!
            self.assertIn("13 != 30", prompt)
            self.assertTrue(prompt.startswith("ANDROMEDA ZERO-WASTE ENGINEERING PROTOCOL:"))
            return {
                "text": (
                    "=== PATCH: core.py ===\n"
                    "<<< SEARCH\ndef f(x): return x + helper.k()\n===\ndef f(x): return x * helper.k()\n>>> REPLACE\n"
                    "=== END PATCH ===\n"
                ),
                "input_tokens": 400,
                "output_tokens": 30,
                "total_tokens": 430,
            }

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-should-never-leak-into-tests"}):
            res1 = orchestrator.run_coordinated(
                repo,
                plan1["workspace_root"],
                state,
                "w1",
                plan1["full_assignments"],
                plan1["test_cmd"],
                runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
                review_mode="fast",
            )
            self.assertFalse(res1["ok"])
            gem_target = next(t for t in res1["repair_targets"] if t["agent"] == "Gemini")
            self.assertIn("peer_branch", gem_target)

            rep = orchestrator.run_single_repair(
                gem_target,
                res1["integration_worktree"],
                state,
                "w1",
                plan1["test_cmd"],
                base_ref=res1["base_ref"],
                runner_map={"Codex": fake_codex, "Gemini": fake_gemini},
                review_mode="fast",
            )
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["integration"]["status"], "MERGED")

        # Record MERGED w1 run (unpromoted!) -> Wave 2 automatically builds on andromeda/w1/integration & calibrates tokens!
        p = transact(
            state,
            {
                "op": "record_run",
                "id": p["id"],
                "rev": p["rev"],
                "run": {
                    "run_id": "w1",
                    "status": "MERGED",
                    "review_mode": "fast",
                    "integration_branch": res1["integration_branch"],
                    "total_seconds": 1.2,
                    "parallel_seconds": 0.9,
                    "telemetry": res1["telemetry"],
                    "integrations": [{"agent": "Codex", "status": "MERGED", "ok": True}, {"agent": "Gemini", "status": "MERGED", "ok": True}],
                },
            },
        )["project"]
        p = transact(state, {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Gemini", "title": "T3 Wave2", "criteria": "ok", "files": ["wave2.py"]})["project"]
        plan2 = orchestrator.build_project_plan(p, [], [3], run_id="w2")
        self.assertEqual(plan2["base_branch"], "andromeda/w1/integration")
        self.assertTrue(plan2["token_estimate"]["calibrated"])
        # Wave 2 prompt sees Wave 1's core.py & helper.py in REPO INTERFACE SKELETONS even before promote-to-main!
        self.assertIn("[core.py]", plan2["full_assignments"][0]["prompt"])


if __name__ == "__main__":
    unittest.main()
