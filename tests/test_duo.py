import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
from andromeda import duo,work,delegation
from andromeda.core import Job,Blocked


class Duo(IsolatedAsyncioTestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)

    def test_args(self):
        a=duo.arguments("örnek")
        s=json.loads(a[a.index("--settings")+1])
        self.assertIs(s["useG1Credits"],False)
        self.assertEqual(s["modelProvider"],"")
        self.assertEqual(s["toolPermission"],"strict")
        self.assertIn("--disable-slash-commands",a)

    def test_no_api(self):
        with patch.dict("os.environ",dict(GEMINI_API_KEY="dummy",AGY_ADC_AUTH="true",GOOGLE_APPLICATION_CREDENTIALS="x",OPENAI_API_KEY="dummy")):
            self.assertFalse(set(duo.environment())&{"GEMINI_API_KEY","AGY_ADC_AUTH","GOOGLE_APPLICATION_CREDENTIALS","OPENAI_API_KEY"})

    def test_quota(self):
        raw="Gemini Models\tWeekly Limit Remaining\t99%\tx\nGemini Models\tFive Hour Limit Remaining\t75%\tx"
        self.assertEqual(duo.remaining(dict(response=raw)),dict(weekly=99,window=75))
        for s in ["",raw[:35],raw.replace("99%","4%"),raw.replace("75%","101%")]:
            with self.assertRaises(Blocked):duo.remaining(dict(response=s))

    def test_codex_plan(self):
        r=dict(planType="plus",credits=dict(hasCredits=False,unlimited=False,balance="0"),
               primary=dict(usedPercent=12),secondary=dict(usedPercent=56))
        self.assertEqual(duo.codex_remaining(r)["weekly"],44)
        for changes in [dict(credits={}),dict(credits=dict(hasCredits=True)),dict(primary=dict(usedPercent=99)),dict(spendControlReached=True),dict(planType="api")]:
            with self.assertRaises(Blocked):duo.codex_remaining(dict(r,**changes))

    async def test_no_retry(self):
        with patch.object(duo,"availability",AsyncMock(side_effect=Blocked("AGY_QUOTA"))),patch.object(duo,"invoke") as request:
            with self.assertRaises(Blocked):await duo.ask("rapor",self.root)
            request.assert_not_called()

    async def test_bad_input_and_pause(self):
        with patch.object(duo,"availability") as quota:
            for text in ["password=secret","", "x"*8501]:
                with self.assertRaises(Blocked):await duo.ask(text,self.root)
            delegation.dashboard(self.root,dict(accepting=False))
            with self.assertRaisesRegex(Blocked,"CODEX_PAUSED"):await duo.ask("test",self.root)
            quota.assert_not_called()

    async def test_one_call(self):
        plan=work.route(dict(text="Kısa rapor hazırla",tool="report",model="agy"))
        with patch.object(duo,"availability",AsyncMock(return_value=dict(window=90,weekly=90))),patch.object(duo,"invoke",AsyncMock(return_value=dict(response="OK",usage=dict(total_tokens=12)))) as req,patch("andromeda.cloud.complete") as other:
            result={}
            await work.run(Job("work",self.root),plan,result)
            self.assertEqual(result["artifact"]["tokens"],12)
            req.assert_awaited_once()
            other.assert_not_called()

    def test_no_critic(self):
        with self.assertRaises(Blocked):work.route(dict(text="Rapor hazırla",model="agy",check=True))

    async def test_partial_quota_preserves_available_provider(self):
        from andromeda.panel import Panel
        p=Panel(self.root)
        with patch.object(duo,"availability",AsyncMock(return_value=dict(window=80,weekly=95))),patch.object(duo,"codex_quota",AsyncMock(side_effect=Blocked("CODEX_MISSING"))):
            out=await p.api("duo-quota",{})
        self.assertEqual(out["google"],dict(window=80,weekly=95))
        self.assertIsNone(out["codex"])
        self.assertEqual(out["errors"]["codex"],"CODEX_MISSING")

