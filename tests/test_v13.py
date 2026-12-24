from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from andromeda.compact import review_diff,unique_notes
from andromeda.peer import assess,charge,route
from andromeda.studio import transact
from andromeda.orchestrator import _read_existing_owned
from andromeda.core import Blocked

class Integrity(TestCase):
    def test_diff(self):
        a="first\nline\nline\nabc\nxy\nend\n"
        d=review_diff({"f":a},{"f":a.replace("end","END")})
        self.assertIn("+END",d)
        self.assertNotIn("first",d)
        self.assertIn("No newline",review_diff({},{"f":"x"}))
        with self.assertRaises(ValueError):
            review_diff({},{"f":a},3)

    def test_context(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"f").write_text("abcdef")
            with self.assertRaises(Blocked):
                _read_existing_owned(Path(tmp),["f"],3)

    def test_memory(self):
        n=unique_notes([dict(ref=f"M{i}",kind="Kural",text="a\na") for i in range(1,4)])
        self.assertEqual(n,[dict(ref="M1,M2,M3",kind="Kural",text="a\na")])

    def test_transfer(self):
        jobs=[dict(owner="Codex",model_override="high"),dict(owner="Gemini")]
        q=dict(Codex=dict(window=9,weekly=50),Gemini=dict(window=5,weekly=60))
        self.assertEqual(route(jobs,q),[dict(owner="Gemini",model_override=None,transferred=True)])
        q["Gemini"]["weekly"]=4
        self.assertEqual(route(jobs,q),jobs)
        self.assertEqual(route(jobs,{}),jobs)

    def call(self,text,diff="+def example():\n+    pass"):
        with patch('andromeda.peer.changes',return_value=diff):
            return assess(None,dict(criteria="pure",reviewer="Gemini"),
                {"Gemini":lambda p:dict(text=text,total_tokens=7)})

    def test_review(self):
        ok='{"verdict":"APPROVE","criteria_checked":true,"summary":"pure"}'
        self.assertEqual(self.call(ok)[0],"APPROVE")
        self.assertFalse(self.call(ok,"+password=dummy")[2])
        for data in ["", "{}", "bad",ok.replace("true","1"),ok.replace("true","false")]:
            verdict,reason,checked,usage=self.call(data)
            self.assertEqual(verdict,"CHANGES_REQUESTED")
            self.assertFalse(checked)
            self.assertEqual(usage["total_tokens"],7)

    def test_review_accounting(self):
        tel={"Gemini":dict(total_tokens=33)}
        charge(tel,"Gemini",{"total_tokens":5})
        charge(tel,"Codex",{"total_tokens":3})
        self.assertEqual(tel["Gemini"]["total_tokens"],38)
        self.assertEqual(tel["Codex"]["review_tokens"],3)
        self.assertIsNone(tel["Codex"]["task_id"])

    def test_history(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            p=transact(root,dict(op="create",name="A",goal="B"))["project"]
            def step(op,**kw):
                nonlocal p
                p=transact(root,dict(op=op,id=p["id"],rev=p["rev"],**kw))["project"]
            step("task",owner="Codex",title="A",criteria="B",files=["a.py"])
            step("record_run",run=dict(run_id="r1",status="MERGED",
                telemetry=dict(Gemini=dict(task_id=1,seconds=20)),
                integrations=[dict(agent="Gemini",status="MERGED",ok=True)]))
            self.assertEqual(p["tasks"][0]["owner"],"Gemini")
            self.assertEqual(p["metrics"]["outcomes"],1)
            step("move",task=1,state="done",proof="ok")
            self.assertEqual(p["metrics"]["outcomes"],1)

