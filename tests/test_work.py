import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from andromeda import work,bridge,delegation
from andromeda.core import Blocked, Job
from andromeda.panel import Panel
from andromeda.agent import fingerprint


class Tasks(IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_routing(self):
        for text,tool in (("iş planı","plan"),("python script","python"),("özet","report"),("hata bul","review"),("sınav","study")):
            self.assertEqual(work.route(dict(text=text))["tool"],tool)
        with self.assertRaises(Blocked):
            work.route(dict(text="özet",model="bad"))

    def test_csv_privacy(self):
        plan=work.route(dict(text="csv",source="ad;tutar\nAda;1,40\nDeniz;2,50"))
        self.assertIn("3.90",plan["source"])
        self.assertNotIn("Ada",plan["source"])
        with self.assertRaises(Blocked):
            work.route(dict(text="csv",source="a;b\n1"))

    def test_safe_output(self):
        self.assertIn("'=x",work.table([["=x","y"]]))
        with self.assertRaises(Blocked):
            work.render("python","def broken(")
        with self.assertRaises(Blocked):
            work.render("study",'[["a","b"]]')
        with self.assertRaises(Blocked):
            work.read(self.root,"../outside")
        with self.assertRaises(Blocked):
            work.route(dict(text="token='fake'"))

    async def test_requires_unchanged_plan(self):
        p=Panel(self.root)
        data=dict(kind="work",text="plan",profile="super",confirm="super")
        pre=await p.api("preview",data)
        with self.assertRaises(Blocked):
            await p.api("run",dict(data,digest=pre["digest"],text="new plan"))

    async def test_check_is_optional(self):
        plan=work.route(dict(text="plan",check=True))
        content=json.dumps([["a","b","c"],["d","e","f"]])
        j=Job("work",self.root)
        with patch("andromeda.cloud.complete",side_effect=[(content,40,"stop"),Blocked("NVIDIA_429")]) as request:
            event=await work.run(j,plan,{})
            self.assertEqual(request.call_count,2)
        self.assertEqual(event["status"],"DONE")
        item=work.read(self.root,j.id)
        self.assertEqual(item["audit"],"NVIDIA_429")
        self.assertEqual(set(item["files"]),{"plan.csv","plan.md"})

    async def test_approved_workflow(self):
        p=Panel(self.root)
        payload=dict(kind="work",text="sınav",profile="lightning",confirm="lightning")
        preview=await p.api("preview",payload)
        with patch("andromeda.cloud.catalog",return_value={"lightning":{"configured":True}}),patch(
            "andromeda.cloud.complete",return_value=('[[ "q","a"],["b","c"],["d","e"]]',3,"stop")) as request:
            handle=await p.api("run",dict(payload,digest=preview["digest"]))
            await p.task
            self.assertEqual(request.call_count,1)
        out=await p.api("poll",handle)
        self.assertEqual(out["status"],"DONE")
        self.assertIn("kartlar.csv",out["artifact"]["files"])

    async def test_local_csv_on_outage(self):
        plan=work.route(dict(text="csv",source="ürün;tutar\na;3\nb;2",origin="1234567890abcdef"))
        result={}
        with patch("andromeda.cloud.complete",side_effect=Blocked("NVIDIA_503")):
            event=await work.run(Job("work",self.root),plan,result)
        self.assertEqual(event["status"],"BLOCKED")
        out=result["artifact"]
        self.assertEqual(out["origin"],plan["origin"])
        self.assertIn(";5;",out["files"]["istatistik.csv"])
        self.assertIn("toplam 5",out["files"]["analiz.md"])

    def test_csv_totals_use_input(self):
        source=work.stats("ürün;adet;satış\na;2;13\nb;3;18")
        report=work.csv_summary(source,"Toplam 10 eksik hücre.")
        self.assertIn("2 veri satırı · 3 sütun · 0 eksik hücre",report)
        self.assertIn("toplam 31",report)
        self.assertNotIn("10 eksik",report)

    async def test_delegation_cache_and_reply(self):
        with patch("andromeda.cloud.complete",return_value=("def kare(x): return x*x",42,"stop")) as request:
            a=await delegation.delegate("Kare hesapla","python",root=self.root)
            b=await delegation.delegate("Kare hesapla","python",root=self.root)
            self.assertFalse(a["cached"])
            self.assertTrue(b["cached"])
            self.assertEqual(a["ticket"],b["ticket"])
            self.assertEqual(request.call_count,1)
            reply=delegation.reply(a["ticket"],self.root)
            self.assertIn("def kare",reply["files"][a["files"][0]])

    async def test_no_private_delegation(self):
        with patch("andromeda.cloud.complete") as request:
            for source in ("parola=test123","example@example.com","C:/example/demo"):
                with self.assertRaisesRegex(Blocked,"SECRET_DETECTED"):
                    await delegation.delegate("Özetle",source=source,root=self.root)
            request.assert_not_called()

    async def test_codex_controls_and_concurrent_dedup(self):
        p=Panel(self.root)
        async def task():
            return await delegation.delegate("Kare hesapla","python",root=self.root)
        with patch("andromeda.cloud.complete",return_value=("def kare(x): return x*x",42,"stop")) as request:
            a,b=await asyncio.gather(task(),task())
            self.assertEqual(a["ticket"],b["ticket"])
            self.assertTrue(b["shared"])
            self.assertEqual(request.call_count,1)
            data=await p.api("codex",{})
            self.assertEqual(len(data["items"]),1)
            self.assertNotIn("ticket",data["items"][0])
            self.assertTrue(data["accepting"])
            await p.api("codex",{"accepting":False})
            self.assertFalse(delegation.status(self.root)["accepting"])
            with self.assertRaisesRegex(Blocked,"CODEX_PAUSED"):
                await task()
            with self.assertRaises(Blocked):
                await p.api("codex",{"accepting":"false"})
            await p.api("codex",{"accepting":True})
            self.assertTrue((await task())["cached"])
            self.assertEqual(request.call_count,1)
        part=delegation.reply(a["ticket"],self.root,"arac.py",4,4)
        self.assertEqual((part["text"],part["next"]),("kare",8))
        with self.assertRaises(Blocked):
            delegation.reply(a["ticket"],self.root,"../config.json")

    def test_inbox(self):
        ticket=bridge.offer("Test",self.root)
        self.assertEqual(bridge.collect(ticket,self.root)["state"],"waiting_for_user")
        ident=bridge.inbox(self.root)[0]["id"]
        bridge.publish(ident,"OK",self.root)
        self.assertEqual(bridge.collect(ticket,self.root)["reply"],"OK")

    async def test_consult_no_usage(self):
        j=Job("consult",self.root)
        mock=b'{"type":"item.completed","item":{"type":"agent_message","text":"OK"}}\n'
        with patch("andromeda.bridge.execute",side_effect=[(0,b"",b"Logged in using ChatGPT"),(0,mock,b"")]):
            result={}
            await bridge.consult(j,"test",result)
            self.assertEqual(result["text"],"OK")
