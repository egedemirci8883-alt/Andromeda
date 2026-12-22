from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from andromeda.core import Blocked
from andromeda.studio import transact
from andromeda.panel import Panel
from starlette.testclient import TestClient


class Studio(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.p=transact(self.root,dict(op="create",name="A",goal="Hedef"))["project"]

    def change(self,op,**kw):
        self.p=transact(self.root,dict(op=op,id=self.p["id"],rev=self.p["rev"],**kw))["project"]

    def task(self,**kw):
        self.change("task",owner="Gemini",criteria="Test geçti",title="Görev",**kw)

    def move(self,n,state,proof=""):
        self.change("move",task=n,state=state,proof=proof)

    def test_dependencies(self):
        self.task(weight=3)
        self.task(deps=[1])
        with self.assertRaisesRegex(Blocked,"DEPENDENCY"):self.move(2,"doing")
        self.move(1,"doing")
        self.move(1,"review")
        self.assertEqual(self.p["progress"],0)
        with self.assertRaises(Blocked):self.move(1,"done")
        self.move(1,"done","Test geçti")
        self.assertEqual(self.p["progress"],75)
        self.move(2,"doing")

    def test_owners(self):
        self.task()
        self.task()
        self.move(1,"doing")
        with self.assertRaisesRegex(Blocked,"BUSY"):self.move(2,"doing")
        self.change("assign",task=2)
        self.move(2,"doing")
        self.assertEqual(self.p["tasks"][1]["owner"],"Codex")

    def test_validation(self):
        for kw in [dict(weight=True),dict(weight=12),dict(deps=[1])]:
            with self.assertRaises(Blocked):self.task(**kw)
        self.task()
        with self.assertRaises(Blocked):self.move(1,"done","x")

    def test_separate_projects(self):
        self.change("note",kind="Karar",text="Birim testi")
        self.change("create",name="B",goal="İkinci")
        self.assertEqual(self.p["notes"],[])
        self.assertEqual(transact(self.root,{"id":1})["project"]["notes"][0]["text"],"Birim testi")

    def test_stale(self):
        self.task()
        with self.assertRaisesRegex(Blocked,"STALE"):
            transact(self.root,dict(id=1,rev=1,op="assign",task=1))

    def test_api(self):
        p=Panel(self.root)
        with TestClient(p.app(),base_url=p.origin) as c:
            self.assertIn(p.key,c.get("/studio.html").text)
            self.assertEqual(c.post("/api/studio",json={}).status_code,403)
            r=c.post("/api/studio",headers={"origin":p.origin,"x-panel":p.key},json={})
            self.assertEqual(r.json()["project"]["name"],"A")

