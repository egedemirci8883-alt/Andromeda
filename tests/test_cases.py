import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from andromeda import cases,delegation,work
from andromeda.core import Blocked


class Validation(IsolatedAsyncioTestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.raw=["Müzik etkinliği için örnek bir metin hazırla ve "+k for k,_ in cases.RULES]

    def test_short_auto(self):
        for t in ("10 farklı Türkçe regresyon testi üret","Tek cümle yaz","3 senaryo yaz"):
            self.assertEqual(delegation.prepare(t)["owner"],"codex")
        self.assertEqual(delegation.prepare("60 farklı Türkçe regresyon testi yaz","tests")["owner"],"andromeda")

    def test_validation(self):
        rows,bad,fixed=cases.validate("müzik",self.raw)
        self.assertEqual((len(rows),bad,fixed),(10,{},0))
        raw=self.raw.copy()
        raw[1]="Bu karmaşık olmayan açıklamayı sadeleştir"
        raw[0]="Bu metindeki yazım hatalarını düzelt"
        raw[2]="=formula yeniden yaz"
        rows,bad,fixed=cases.validate("müzik",raw)
        self.assertEqual((len(rows),fixed),(8,1))
        self.assertEqual(bad,{1:"routing",2:"invalid"})
        self.assertTrue(all(len(row[1].split())>=9 for row in rows))

    def test_topic(self):
        for v in ("","../test","test@example.com","Parola=test","veri taşıma"):
            with self.assertRaises(Blocked):
                cases.plan(v)

    async def test_repair_and_cache(self):
        raw=self.raw.copy()
        raw[3]="invalid"
        with patch("andromeda.cloud.complete",side_effect=[(json.dumps(raw),55,"stop"),
            (json.dumps([self.raw[3]]),18,"stop")]) as request:
            plan=cases.plan("müzik",True)
            a=await delegation.submit(plan,self.root)
            b=await delegation.submit(plan,self.root)
            self.assertEqual((a["passed"],a["tokens"],a["requests"]),(10,73,2))
            self.assertNotIn("preview",a)
            self.assertTrue(b["cached"])
            self.assertEqual((b["tokens"],b["requests"]),(0,0))
            self.assertEqual(request.call_count,2)
            last=request.call_args.args[1][-1]["content"].split("Zorunlu ifadeler: ")[1]
            self.assertEqual(json.loads(last),["özetle"])
        self.assertIn("senaryolar.csv",work.read(self.root,a["artifact"])["files"])

    async def test_no_extra_call_without_repair(self):
        with patch("andromeda.cloud.complete",return_value=("invalid",30,"stop")) as req:
            result=await delegation.submit(cases.plan("müzik"),self.root)
            self.assertEqual(result["next"],"codex")
            self.assertEqual(result["passed"],0)
            req.assert_called_once()

    async def test_pause(self):
        delegation.dashboard(self.root,{"accepting":False})
        with patch("andromeda.cloud.complete") as req:
            with self.assertRaisesRegex(Blocked,"CODEX_PAUSED"):
                await delegation.submit(cases.plan("müzik"),self.root)
            req.assert_not_called()
