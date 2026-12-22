from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from andromeda.wire import encode,decode
from andromeda.studio import transact
from andromeda.core import Blocked

class Wire(TestCase):
    def test_roundtrip(self):
        for op in ("REQ","READY","BLOCK","REVIEW","DONE"):
            for refs in ([],["M1","M999999"]):
                for body in ("","Çizim | güncel","a"*240):
                    self.assertEqual(decode(encode(500,op,refs,body)),dict(task=500,op=op,refs=refs,body=body))
        self.assertEqual(encode(1,"READY",[],""),"T1 READY -")

    def test_invalid(self):
        for line in ["T0 DONE -","T501 DONE -","T01 DONE -","T1 REQ M0","T1 REQ M1,M1","T1 DONE - | ",
                     "T1 DONE - | x\n","T1 DONE - | a\u200bb","T1 DONE - | a\u2028b","T1  REQ -","T1 RUN -",None]:
            with self.assertRaises(ValueError):decode(line)
        for args in [(True,[],""),(1,["M"+str(i) for i in range(1,10)],""),(1,[],"x"*241)]:
            with self.assertRaises(ValueError):encode(args[0],"REQ",*args[1:])

    def test_mailbox(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            def send(op,**kw):
                p=transact(root,{})["project"] or {}
                return transact(root,dict(op=op,id=p.get("id"),rev=p.get("rev"),**kw))["project"]
            send("create",name="A",goal="Test")
            send("task",owner="Codex",title="T",criteria="Başarılı")
            send("note",kind="Karar",text="Kural")
            p=send("message",sender="Gemini",line="T1 DONE M1 | Bitti")
            self.assertEqual(p["progress"],0)
            self.assertEqual(p["messages"][0]["recipient"],"Codex")
            for line in ["T1 DONE M1 | Bitti","T1 REQ M2","T2 REQ M1","T1 FAKE -"]:
                with self.assertRaises(Blocked):send("message",sender="Gemini",line=line)
            self.assertTrue(send("ack",message=1)["messages"][0]["read"])
            p=send("message",sender="Codex",task=1,code="REVIEW",refs=["M1"])
            self.assertEqual(p["messages"][1]["line"],"T1 REVIEW M1")
            self.assertFalse(send("create",name="B",goal="Test")["messages"])

