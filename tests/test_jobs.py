import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from pydantic import ValidationError

from andromeda.agent import permission, propose, check_links
from andromeda.cline import prepare
from andromeda.core import Job, Blocked, Pilot, pilot, history, config
from andromeda.verify import matches, check_reference, check_reviewed


class JobTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def test_state(self):
        job=Job("probe",self.root)
        with self.assertRaises(ValueError):
            job.record("DONE")
        job.record("RUNNING")
        job.record("TESTING")
        job.record("DONE")
        self.assertEqual(history(self.root)[0]["status"],"DONE")
        with self.assertRaises(ValueError):
            job.record("RUNNING")

    def test_cannot_log_prompt(self):
        j=Job("draft",self.root)
        with self.assertRaises(ValueError):
            j.record("RUNNING",prompt="secret")
        self.assertNotIn("secret",(self.root/"events.jsonl").read_text())

    def test_attempts(self):
        j=Job("draft",self.root)
        for _ in range(2):
            j.record("RUNNING")
            j.record("TESTING")
        with self.assertRaises(Blocked):
            j.record("RUNNING")

    def test_deadline(self):
        with self.assertRaises(Blocked):
            _=Job("probe",self.root,limit=0).remaining

    def test_mismatched_names(self):
        with self.assertRaises(ValueError):
            check_links("def benzersiz(x): return x", "def test_a(): solution.benzersizik([])")
        with self.assertRaises(ValueError):
            check_links("def unique(x): return x", "def test_a(): solution.unique([])", "benzersiz")

    def test_cloud_cannot_be_switched_on_accidentally(self):
        reg=config()
        reg.profiles["super"].enabled=True
        with self.assertRaises(Blocked):
            reg.select("super")

    def test_paths_and_cost(self):
        for k,v in (("max_extra_cost_usd",1),("allowed_write_files",["../out"]),("allow_fallback",True),
                    ("allowed_agent_commands",["run"]),("execution_enabled",True)):
            with self.assertRaises(ValidationError):
                Pilot.model_validate({**pilot().model_dump(),k:v})

    def test_tool_denial(self):
        fs=Mock()
        fn={"name":"read_probe","arguments":'{"path":"probe.txt"}'}
        msg={"tool_calls":[{"id":"1","function":fn}]}
        self.assertEqual(permission(msg,False,fs)["content"],"DENIED")
        fn["arguments"]='{"path":"../other"}'
        with self.assertRaises(Blocked):
            permission(msg,True,fs)
        fs.read_text.assert_not_called()

    def test_cline(self):
        token="fake-local-token"
        args=prepare(self.root,18765,token)
        self.assertEqual(args[args.index("--auto-approve")+1],"false")
        self.assertNotIn(token,args)
        self.assertNotIn("--yolo",args)
        self.assertIn("-i",args)
        self.assertIn("--plan",args)
        self.assertEqual([f.name for f in Path(args[-1]).iterdir()],["probe.txt"])
        cfg=json.loads((Path(args[args.index("--data-dir")+1])/"settings/providers.json").read_text())
        self.assertEqual(cfg["version"],1)
        p=cfg["providers"][cfg["lastUsedProvider"]]
        self.assertIsInstance(p["updatedAt"],str)
        self.assertEqual(p["settings"]["baseUrl"],"http://127.0.0.1:18765/v1")
        self.assertEqual(p["settings"]["model"],"code")

    def test_oracle(self):
        case=pilot().verification["machine_cases"][0]
        self.assertTrue(matches(case,0,'{"toplam":0,"sayi":0}\r\n',""))
        for out in ('{"sayi":false,"toplam":0}','{"sayi":0,"toplam":0,"sayi":0}',
                    '{"sayi":0,"toplam":0}\nextra','{}'):
            self.assertFalse(matches(case,0,out,""))

    def test_reference(self):
        result=check_reference(Job("reference",self.root))
        self.assertEqual((result["passed"],result["tests"]),(10,2))

    def test_reviewed(self):
        result=check_reviewed(Job("reviewed",self.root))
        self.assertEqual((result["passed"],result["tests"]),(10,2))


class DraftTest(unittest.IsolatedAsyncioTestCase):
    async def test_custom_code(self):
        class Fake:
            tokens=30
            async def chat(self,*args,**kwargs):
                assert kwargs["model"]=="code"
                return {"content":json.dumps({"program":"def demo(): return 0","tests":"import solution\ndef test_demo(): assert solution.demo()==0"})}
        with tempfile.TemporaryDirectory() as t:
            j=Job("code",Path(t))
            result=await propose(j,Fake(),"Türkçe metin")
            self.assertEqual(result["status"],"REVIEW")
            review=Path(t)/"proposals"/j.id/"incele.txt"
            self.assertIn("solution.py",review.read_text(encoding="utf8"))
            self.assertFalse(list(Path(t).rglob("*.py")))

    async def test_no_execution(self):
        class Fake:
            tokens=10
            async def chat(self,*args,**kwargs):
                return {"content":json.dumps({"program":"raise RuntimeError('never run')",
                                               "tests":"raise RuntimeError('never run')"})}
        with tempfile.TemporaryDirectory() as t:
            j=Job("draft",Path(t))
            result=await propose(j,Fake())
            self.assertEqual(result["status"],"REVIEW")
            self.assertFalse(list(Path(t).rglob("*.py")))
