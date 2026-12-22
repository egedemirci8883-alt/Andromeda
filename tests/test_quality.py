from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
import json

from andromeda import quality as q, delegation
from andromeda.core import Blocked


class Quality(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.item=dict(name="leaf",contract="Saf Python işlevi",entry="f",args=["x"])
        self.src="def f(x):\n    return x\n"

    def test_topology(self):
        routes=q.plan([dict(self.item,name="top",needs=["leaf"]),self.item],self.root)
        self.assertEqual(routes["order"],["leaf","top"])
        self.assertEqual(q.consolidate(routes,{}),["leaf","top"])
        self.assertEqual(q.consolidate(routes,{"leaf":True,"top":True}),["top"])

    def test_bad_graph(self):
        for value in [[],[self.item,self.item],[dict(self.item,name="../bad")],
                      [dict(self.item,needs=["leaf"])],[dict(self.item,needs=["absent"])],
                      [dict(self.item,needs=["two"]),dict(self.item,name="two",needs=["leaf"])]]:
            with self.assertRaises(Blocked):
                q.plan(value,self.root)

    def test_policy(self):
        for contract in ("Kargo ücreti hesapla","API_KEY=xxxxx","Ödeme onayı","x"*2801):
            self.assertEqual(q.plan([dict(self.item,contract=contract)],self.root)["codex"],["leaf"])
        self.assertEqual(q.plan([dict(self.item,risk="money")],self.root)["codex"],["leaf"])

    def test_history_threshold(self):
        for _ in range(2):
            q.history(self.root,(self.item["contract"],"super",False,False))
        self.assertEqual(q.plan([self.item],self.root)["workers"],["leaf"])
        q.history(self.root,(self.item["contract"],"super",True,True))
        self.assertEqual(q.plan([self.item],self.root)["reasons"]["leaf"],"prior_failures")
        self.assertEqual(q.plan([dict(self.item,contract="Yeni")],self.root)["workers"],["leaf"])
        self.assertEqual(delegation.dashboard(self.root,{})["quality"]["repaired"],1)

    def test_library_hashes(self):
        for name,item in q.catalogue().items():
            self.assertEqual(q.hashlib.sha256((q.LIB/(name+".py")).read_bytes()).hexdigest(),item["source"])
        with patch.object(q,"LIB",self.root):
            (self.root/"manifest.json").write_text(json.dumps(dict(leaf=dict(
                source=q.digest(self.src),contract=q.digest("test")))))
            path=self.root/"leaf.py"
            path.write_bytes(self.src.encode())
            self.assertEqual(q.component("leaf","test"),self.src)
            self.assertIsNone(q.component("leaf","Test"))
            self.assertIsNone(q.component("../leaf","test"))
            path.write_bytes(b"changed")
            self.assertIsNone(q.component("leaf","test"))

    def test_static(self):
        self.assertFalse(q.inspect_source(self.src,"f",["x"]))
        for src,issue in [("def(","SYNTAX"),("def f(a):pass","SIGNATURE"),
                           ("def g(x):pass","ENTRY"),("import os","IMPORT"),
                           ("print(1)","TOP_LEVEL"),("def f(x):return open(x)","DYNAMIC"),
                           ("def f(x):return x/2","FLOAT"),("def f(x):return 1.0","FLOAT")]:
            self.assertIn(issue,q.inspect_source(src,"f",["x"],integer=True))
        self.assertIn("DEPENDENCY",q.inspect_source(self.src,"f",["x"],["leaf"]))

    def test_one_repair(self):
        item=dict(self.item,guard=("x","int","TYPE"))
        check=Mock(side_effect=[dict(count=1,failures=["type"]),dict(count=1,failures=[])])
        result=q.review_batch([item],{"leaf":self.src},check,self.root,fresh=["leaf"])
        self.assertEqual(result["codex"],[])
        fixed=result["accepted"]["leaf"]
        self.assertIn("type(x) is not int",fixed)
        self.assertEqual(q.add_guard(fixed,"f",*item["guard"]),fixed)
        self.assertEqual(q.summary(self.root)["repaired"],1)
        self.assertEqual(check.call_count,2)

    def test_failed_repair_discarded(self):
        item=dict(self.item,guard=("x","int","TYPE"))
        check=Mock(return_value=dict(count=1,failures=["wrong"]))
        result=q.review_batch([item],{"leaf":self.src},check,self.root)
        self.assertEqual(result["codex"],["leaf"])
        self.assertFalse(result["accepted"])
        self.assertEqual(check.call_count,2)
        self.assertEqual(q.summary(self.root)["attempts"],0)

    def test_static_failure_not_run(self):
        check=Mock()
        for sources in [{},{"leaf":"import os\n"+self.src}]:
            result=q.review_batch([self.item],sources,check,self.root)
            self.assertEqual(result["codex"],["leaf"])
        check.assert_not_called()

    def test_empty_test_set(self):
        for check in [Mock(return_value=dict(count=0,failures=[])),Mock(side_effect=TimeoutError)]:
            result=q.review_batch([self.item],{"leaf":self.src},check,self.root)
            self.assertFalse(result["accepted"])
            self.assertEqual(result["codex"],["leaf"])

