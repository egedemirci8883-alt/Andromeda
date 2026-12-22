from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from andromeda import packets,quality
from andromeda.core import Blocked

def module(name,needs=(),**flags):
    return dict(name=name,entry=name,args=["x"],contract=name+"(x) -> int. Count items.",
                api=name+"(x) -> int",needs=list(needs),**flags)


class Packets(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.mods=[module("a"),module("b",["a"],portable=True),module("c",["b"],risk="critical")]

    def stage(self,**kw):
        return packets.stage(self.mods,root=self.root,**kw)

    def test_two_waves(self):
        p=self.stage()
        self.assertEqual(p["batches"][0]["names"],["a"])
        self.assertEqual(p["pending"],["b"])
        self.assertEqual(p["codex"],["c"])
        q=self.stage(verified=["a"],attempted=["a"])
        self.assertEqual(q["batches"][0]["names"],["b"])
        self.assertIn("a.a(x)",q["batches"][0]["text"])

    def test_no_retry(self):
        self.assertEqual(self.stage(attempted=["a"])["codex"],["a","b","c"])

    def test_batch_cap(self):
        self.mods=[module(c) for c in "abcdefg"]
        self.assertEqual([len(b["names"]) for b in self.stage()["batches"]],[3,3,1])

    def test_conflicting_signatures(self):
        self.mods=[module("a"),dict(module("a"),name="aa")]
        self.assertEqual(len(self.stage()["batches"]),2)

    def test_missing_evidence(self):
        with self.assertRaises(Blocked):self.stage(verified=["b"])
        with self.assertRaises(Blocked):self.stage(attempted=["other"])

    def test_privacy(self):
        self.assertEqual(self.stage(context="password=dummysecret")["batches"],[])
        self.mods[0]["risk"]="money"
        self.assertFalse(self.stage()["batches"])

    def test_no_dependency_opt_in(self):
        self.mods[1].pop("portable")
        self.assertFalse(self.stage(verified=["a"])["batches"])

    def test_direct_interfaces_only(self):
        p=packets.handoff(self.mods,["a","b"],root=self.root)
        self.assertEqual(p["interfaces"],["b"])
        self.assertEqual(p["names"],["c"])
        self.assertNotIn("a.a(",p["prompt"])
        self.assertEqual(packets.handoff(self.mods,["a","b","c"],root=self.root)["prompt"],"")
        self.assertEqual(packets.handoff(self.mods,["b"],root=self.root)["names"],["a","b","c"])

    def test_signature_mismatch(self):
        self.mods[0]["api"]="a(z)"
        with self.assertRaises(Blocked):self.stage()

    def test_split(self):
        source="import math, re\ndef a(x):return math.floor(x)\ndef z(x):return len(x)\nprint('unused')"
        result=packets.split(source,[module("a"),module("z")])
        self.assertIn("import math",result["a"])
        self.assertNotIn("import",result["z"])
        self.assertNotIn("print",result["z"])

    def test_bad_worker(self):
        for src in ["def a(x):return open(x)","def a(x):return z(x)\ndef z(x):pass",
                    "def a(x):pass\ndef a(x):pass","def a(y):pass","def a("]:
            self.assertEqual(packets.split(src,[module("a")]),{})

    def test_failed_dependency(self):
        test=Mock(return_value=dict(count=2,failures=[1]))
        result=packets.review(self.mods,{"a":"def a(x):return x","b":"import a\ndef b(x):return a.a(x)"},test,self.root)
        self.assertEqual(test.call_count,1)
        self.assertEqual(result["codex"],["a","b","c"])
        self.assertEqual(quality.summary(self.root)["attempts"],0)

    def test_trusted_runner(self):
        test=Mock(return_value=dict(count=2,failures=[]))
        result=packets.review(self.mods,{"a":"def a(x):return x","b":"import a\ndef b(x):return a.a(x)"},test,self.root,fresh=["a","b"])
        self.assertEqual(result["codex"],["c"])
        self.assertEqual(quality.summary(self.root)["passes"],2)
        self.assertEqual(test.call_args.args[2],{"a":"def a(x):return x"})

