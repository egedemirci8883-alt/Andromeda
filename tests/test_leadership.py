from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from andromeda.core import Blocked, ROOT
from andromeda.leadership import (
    DOMAINS,
    domain_board,
    select_leader,
    validate_benchmark,
    validate_outcome,
)
from andromeda.studio import transact


class LeadershipTests(TestCase):
    def test_unverified_default_and_fair_rotation(self):
        rec = select_leader("backend")
        self.assertFalse(rec["verified"])
        self.assertEqual(rec["basis"], "unverified_default")
        self.assertIn(rec["leader"], ("Codex", "Gemini"))
        self.assertNotEqual(rec["leader"], rec["reviewer"])

        # Fair rotation favors agent with fewer recent leads
        r1 = select_leader("backend", recent_leaders=["Codex", "Codex"])
        self.assertEqual(r1["leader"], "Gemini")
        self.assertEqual(r1["reviewer"], "Codex")
        self.assertFalse(r1["verified"])

        r2 = select_leader("frontend", recent_leaders=["Gemini", "Gemini"])
        self.assertEqual(r2["leader"], "Codex")
        self.assertEqual(r2["reviewer"], "Gemini")

    def test_published_benchmark_validation_and_selection(self):
        valid = validate_benchmark({
            "domain": "frontend",
            "source": "Public UI Eval",
            "metric": "pass@1",
            "date": "2026-12-20",
            "codex": 72.5,
            "gemini": 79.0,
            "comparable": True,
        })
        self.assertEqual(valid["domain"], "frontend")

        # Invalid or non-comparable benchmarks rejected
        for bad in (
            {"domain": "unknown", "source": "X", "metric": "m", "date": "2026-12-20", "codex": 1, "gemini": 2},
            {"domain": "backend", "source": "", "metric": "m", "date": "2026-12-20", "codex": 1, "gemini": 2},
            {"domain": "backend", "source": "X", "metric": "m", "date": "20-12-2026", "codex": 1, "gemini": 2},
            {"domain": "backend", "source": "X", "metric": "m", "date": "2026-12-20", "codex": True, "gemini": 2},
            {"domain": "backend", "source": "X", "metric": "m", "date": "2026-12-20", "codex": float("nan"), "gemini": 2},
            {"domain": "backend", "source": "X", "metric": "m", "date": "2026-12-20", "codex": 1, "gemini": 2, "comparable": False},
        ):
            with self.assertRaisesRegex(Blocked, "BAD_BENCHMARK"):
                validate_benchmark(bad)

        rec = select_leader("frontend", benchmarks=[valid])
        self.assertTrue(rec["verified"])
        self.assertEqual(rec["basis"], "published_benchmark")
        self.assertEqual(rec["leader"], "Gemini")
        self.assertEqual(rec["reviewer"], "Codex")

    def test_local_history_requires_three_samples_and_ranks_factually(self):
        # Fewer than 3 samples per agent does NOT override benchmark/default
        few = [
            {"domain": "backend", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 10},
            {"domain": "backend", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 10},
            {"domain": "backend", "agent": "Codex", "passed": False, "first_try_ok": False, "duration_s": 30},
        ]
        r_few = select_leader("backend", outcomes=few)
        self.assertEqual(r_few["basis"], "unverified_default")
        self.assertFalse(r_few["verified"])

        # 3+ samples per agent: pass_rate wins first
        outcomes_acc = [
            {"domain": "backend", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 25},
            {"domain": "backend", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 25},
            {"domain": "backend", "agent": "Gemini", "passed": True, "first_try_ok": False, "duration_s": 25},
            {"domain": "backend", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 12},
            {"domain": "backend", "agent": "Codex", "passed": False, "first_try_ok": False, "duration_s": 12},
            {"domain": "backend", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 12},
        ]
        r_acc = select_leader("backend", outcomes=outcomes_acc)
        self.assertTrue(r_acc["verified"])
        self.assertEqual(r_acc["basis"], "local_history")
        self.assertEqual(r_acc["leader"], "Gemini")

        # Tied pass_rate -> first_try_rate wins
        outcomes_ft = [
            {"domain": "architecture", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 20},
            {"domain": "architecture", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 20},
            {"domain": "architecture", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 20},
            {"domain": "architecture", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 10},
            {"domain": "architecture", "agent": "Gemini", "passed": True, "first_try_ok": False, "duration_s": 10},
            {"domain": "architecture", "agent": "Gemini", "passed": True, "first_try_ok": False, "duration_s": 10},
        ]
        r_ft = select_leader("architecture", outcomes=outcomes_ft)
        self.assertEqual(r_ft["leader"], "Codex")
        self.assertEqual(r_ft["basis"], "local_history")

        # Tied pass_rate & first_try_rate -> faster median duration wins
        outcomes_spd = [
            {"domain": "docs", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 40},
            {"domain": "docs", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 42},
            {"domain": "docs", "agent": "Codex", "passed": True, "first_try_ok": True, "duration_s": 41},
            {"domain": "docs", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 15},
            {"domain": "docs", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 16},
            {"domain": "docs", "agent": "Gemini", "passed": True, "first_try_ok": True, "duration_s": 14},
        ]
        r_spd = select_leader("docs", outcomes=outcomes_spd)
        self.assertEqual(r_spd["leader"], "Gemini")
        self.assertEqual(r_spd["basis"], "local_history")

        # Impossible outcome (first_try_ok=True with passed=False) rejected
        with self.assertRaises(Blocked):
            validate_outcome({"domain": "backend", "agent": "Codex", "passed": False, "first_try_ok": True})

    def test_quota_guard_and_busy_rotation(self):
        # Single low quota rotates to healthy peer
        q_rot = select_leader(
            "architecture",
            quotas={"Codex": {"window": 3, "weekly": 80}, "Gemini": {"window": 60, "weekly": 70}},
        )
        self.assertEqual(q_rot["leader"], "Gemini")
        self.assertEqual(q_rot["basis"], "quota_guard")
        self.assertTrue(q_rot["quota_override"])

        # Both below 5% -> blocked
        q_blk = select_leader(
            "architecture",
            quotas={"Codex": {"window": 2, "weekly": 40}, "Gemini": {"window": 50, "weekly": 4}},
        )
        self.assertIsNone(q_blk["leader"])
        self.assertEqual(q_blk["basis"], "blocked")

        # Busy agent rotates when prefer_idle=True
        idle = select_leader("architecture", busy_agents={"Codex"}, prefer_idle=True)
        self.assertEqual(idle["leader"], "Gemini")
        self.assertFalse(idle["busy_warning"])

        board = domain_board()
        self.assertEqual(set(board.keys()), set(DOMAINS))

    def test_studio_leadership_benchmarks_rework_and_auto_owner(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            p = transact(root, dict(op="create", name="Andromeda", goal="Liderlik"))["project"]

            def ch(op, **kw):
                nonlocal p
                p = transact(root, dict(op=op, id=p["id"], rev=p["rev"], **kw))["project"]
                return p

            self.assertFalse(p["leadership"]["frontend"]["verified"])
            ch(
                "benchmark",
                domain="frontend",
                source="Comparable UI Suite",
                metric="score",
                date="2026-12-22",
                codex=70,
                gemini=85,
                comparable=True,
            )
            self.assertTrue(p["leadership"]["frontend"]["verified"])
            self.assertEqual(p["leadership"]["frontend"]["leader"], "Gemini")

            # Auto-assigned task uses domain leader
            ch("task", owner="auto", domain="frontend", title="UI", criteria="Test")
            self.assertEqual(p["tasks"][0]["owner"], "Gemini")
            self.assertEqual(p["tasks"][0]["domain"], "frontend")

            # Rework (review -> doing) records first_try_ok=False when later completed
            ch("move", task=1, state="doing")
            ch("move", task=1, state="review")
            ch("move", task=1, state="doing")
            ch("move", task=1, state="review")
            ch("move", task=1, state="done", proof="Test geçti", duration_s=18.5)
            self.assertEqual(len(p["outcomes"]), 1)
            self.assertFalse(p["outcomes"][0]["first_try_ok"])
            self.assertTrue(p["outcomes"][0]["passed"])
            self.assertEqual(p["outcomes"][0]["duration_s"], 18.5)

            # Explicit failed local outcome can also be recorded
            ch("outcome", domain="frontend", agent="Codex", passed=False, first_try_ok=False, duration_s=12)
            self.assertEqual(len(p["outcomes"]), 2)

    def test_launcher_uses_dynamic_version(self):
        launcher = (ROOT / "Andromeda.pyw").read_text(encoding="utf-8")
        self.assertIn("from andromeda.version import VERSION", launcher)
        self.assertIn('r.json().get("version") != VERSION', launcher)
