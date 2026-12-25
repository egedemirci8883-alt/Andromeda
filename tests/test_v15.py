import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from andromeda.core import Blocked
from andromeda.leadership import select_model_profile
from andromeda.orchestrator import build_project_plan, run_coordinated, run_single_repair
from andromeda.patcher import apply_hunks, parse_mixed_bundle
from andromeda.skeleton import distill_python, distill_repo_skeletons, distill_verilog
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


class ZeroWasteV15Tests(unittest.TestCase):
    def test_ast_and_verilog_skeletonizer_compresses_over_80_percent(self):
        py_src = (
            '"""Big module docstring."""\n'
            "MAX_LIMIT = 130\n"
            "def _private_helper(x):\n"
            "    return x * 2\n\n"
            "class Scheduler(object):\n"
            "    count: int\n"
            "    def __init__(self, year: int, month: int = 12) -> None:\n"
            "        self.year = year\n"
            "        self.month = month\n"
            "        for i in range(50):\n"
            "            _private_helper(i)\n"
            "    def solve(self, nurses: list[dict]) -> dict:\n"
            "        # 30 lines of heavy body omitted in skeleton\n"
            + ("        x = sum(range(100))\n" * 25)
            + "        return {'ok': True}\n"
        )
        skel = distill_python(py_src)
        self.assertIn("MAX_LIMIT = 130", skel)
        self.assertIn("class Scheduler(object):", skel)
        self.assertIn("def __init__(self, year: int, month: int = 12) -> None: ...", skel)
        self.assertIn("def solve(self, nurses: list[dict]) -> dict: ...", skel)
        self.assertNotIn("_private_helper", skel)
        self.assertLess(len(skel), len(py_src) * 0.25)

        v_src = (
            "// Radar MAC\n"
            "module sat_mac #(parameter W = 16) (\n"
            "    input clk,\n    input rst,\n    input signed [15:0] a, b,\n    output reg signed [31:0] acc\n);\n"
            + ("    always @(posedge clk) acc <= acc + a * b;\n" * 20)
            + "endmodule\n"
        )
        v_skel = distill_verilog(v_src)
        self.assertIn("module sat_mac #(parameter W = 16)", v_skel)
        self.assertIn("output reg signed [31:0] acc", v_skel)
        self.assertNotIn("always @", v_skel)
        self.assertLess(len(v_skel), len(v_src) * 0.25)

    def test_surgical_patch_engine_and_guards(self):
        orig = "\n".join([f"line_{i} = {i}" for i in range(1, 51)]) + "\n"
        patched = apply_hunks(orig, [("line_25 = 25", "line_25 = 999")])
        self.assertIn("line_25 = 999", patched)
        self.assertIn("line_1 = 1", patched)
        self.assertIn("line_50 = 50", patched)

        with self.assertRaisesRegex(Blocked, "PATCH_MISMATCH"):
            apply_hunks(orig, [("nonexistent_line = 0", "x = 1")])

        with self.assertRaisesRegex(Blocked, "AMBIGUOUS_PATCH"):
            apply_hunks("dup = 1\ndup = 1\n", [("dup = 1", "dup = 2")])

        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            (wt / "calc.py").write_text("def add(a, b):\n    return a - b\n\ndef keep():\n    return 42\n", encoding="utf-8")
            raw = (
                "=== PATCH: calc.py ===\n"
                "<<< SEARCH\n"
                "def add(a, b):\n"
                "    return a - b\n"
                "===\n"
                "def add(a, b):\n"
                "    return a + b\n"
                ">>> REPLACE\n"
                "=== END PATCH ===\n"
                "=== FILE: extra.py ===\n"
                "X = 7\n"
                "=== END FILE ===\n"
            )
            out = parse_mixed_bundle(raw, worktree_root=wt, allowed_files=["calc.py", "extra.py"])
            self.assertIn("return a + b", out["calc.py"])
            self.assertIn("def keep():", out["calc.py"])
            self.assertEqual(out["extra.py"], "X = 7\n")

            with self.assertRaisesRegex(Blocked, "OWNERSHIP_VIOLATION"):
                parse_mixed_bundle(raw, worktree_root=wt, allowed_files=["calc.py"])

    def test_contract_aware_low_thinking_routing_repo_skeleton_injection_and_surgical_repair(self):
        base = Path(tempfile.mkdtemp(prefix="andromeda-v15-"))
        self.addCleanup(_rm_tree, base)
        repo = base / "repo"
        ws = base / "wt"
        state = base / "state"
        repo.mkdir()
        _git(repo, "init", "-b", "main")
        (repo / ".gitignore").write_text(".state/\n__pycache__/\n", encoding="utf-8")
        (repo / "shared.py").write_text("def base_rate(level: int) -> int:\n    return level * 10\n", encoding="utf-8")
        _git(repo, "add", ".gitignore", "shared.py")
        _git(repo, "commit", "-m", "initial")

        # 1. Without contract -> Neon Medium; WITH contract -> Neon Low!
        no_c = select_model_profile("Gemini", "backend", "standard", files=["core.py"], has_contract=False)
        with_c = select_model_profile("Gemini", "backend", "standard", files=["core.py"], has_contract=True)
        self.assertEqual(no_c["model"], "gemini-4-neon-medium")
        self.assertEqual(with_c["model"], "gemini-4-neon-low")

        # 2. build_project_plan detects Sözleşme -> routes Gemini to Neon Low & injects shared.py skeleton!
        p = transact(state, {"op": "create", "name": "V15", "goal": "Zero waste"})["project"]
        p = transact(state, {"op": "configure_run", "id": p["id"], "rev": p["rev"], "repo_path": str(repo), "test_preset": "unittest"})["project"]
        p = transact(state, {"op": "note", "id": p["id"], "rev": p["rev"], "kind": "Sözleşme", "text": "worker.compute(x)->int"})["project"]
        p = transact(state, {"op": "task", "id": p["id"], "rev": p["rev"], "owner": "Gemini", "domain": "backend", "difficulty": "standard", "title": "T1", "criteria": "ok", "files": ["worker.py", "test_worker.py"]})["project"]

        plan = build_project_plan(p, [], [1])
        self.assertEqual(plan["assignments"][0]["model_profile"]["model"], "gemini-4-neon-low")
        full_prompt = plan["full_assignments"][0]["prompt"]
        self.assertIn("REPO INTERFACE SKELETONS", full_prompt)
        self.assertIn("def base_rate(level: int) -> int: ...", full_prompt)

        # 3. Surgical PATCH repair fixes a 60-line file with a 5-line hunk!
        n = {"calls": 0}
        filler = "\n".join([f"CONST_{i} = {i}" for i in range(40)])

        def fake_gemini(prompt: str) -> dict:
            n["calls"] += 1
            if n["calls"] == 1:
                return {
                    "text": (
                        f"=== FILE: worker.py ===\n{filler}\ndef compute(x):\n    return x - 1\n=== END FILE ===\n"
                        "=== FILE: test_worker.py ===\nimport unittest, worker\n"
                        "class TW(unittest.TestCase):\n"
                        "    def test_c(self): self.assertEqual(worker.compute(5), 6)\n=== END FILE ===\n"
                    ),
                    "thinking_tokens": 120,
                    "output_tokens": 300,
                    "total_tokens": 900,
                }
            # Second call (repair) emits ONLY a 5-line surgical PATCH!
            return {
                "text": (
                    "=== PATCH: worker.py ===\n"
                    "<<< SEARCH\n"
                    "def compute(x):\n"
                    "    return x - 1\n"
                    "===\n"
                    "def compute(x):\n"
                    "    return x + 1\n"
                    ">>> REPLACE\n"
                    "=== END PATCH ===\n"
                ),
                "thinking_tokens": 20,
                "output_tokens": 45,
                "total_tokens": 250,
            }

        res = run_coordinated(
            repo,
            ws,
            state,
            "v15rep",
            plan["full_assignments"],
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            runner_map={"Codex": lambda _: {}, "Gemini": fake_gemini},
            review_mode="fast",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["telemetry"]["Gemini"]["thinking_tokens"], 120)

        rep = run_single_repair(
            res["repair_targets"][0],
            res["integration_worktree"],
            state,
            "v15rep",
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
            base_ref=res["base_ref"],
            runner_map={"Codex": lambda _: {}, "Gemini": fake_gemini},
            review_mode="fast",
        )
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["telemetry"]["output_tokens"], 45)
        self.assertIn("CONST_39 = 39", (Path(res["integration_worktree"]) / "worker.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
