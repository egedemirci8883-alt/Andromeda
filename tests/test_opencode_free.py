from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
from andromeda import opencode_free as f,work
from andromeda.core import Job,Blocked

class Free(IsolatedAsyncioTestCase):
    def test_price(self):
        item=dict(id=f.ID,name=f.TITLE,cost=dict(input=0,output=0))
        f.price(item)
        for delta in [dict(id="paid"),dict(name="paid"),dict(cost={}),dict(cost=dict(input=0,output=.01)),dict(cost=dict(input=0,output=0,cache_read=.1))]:
            with self.assertRaises(Blocked):f.price({**item,**delta})

    def test_no_credentials(self):
        with patch.dict("os.environ",{"OPENCODE_API_KEY":"test","DEEPSEEK_API_KEY":"test","NVIDIA_API_KEY":"test"}):
            env=f.settings(Path("temp"))
        self.assertFalse(any(k.endswith("_KEY") for k in env))
        self.assertIn('"permission": "deny"',env["OPENCODE_CONFIG_CONTENT"])

    def test_no_critic(self):
        with self.assertRaisesRegex(Blocked,"FREE_REVIEW"):
            work.route(dict(model="deepfree",tool="report",text="Rapor hazırla",check=True))

    async def test_absent(self):
        with patch.object(f,"check",AsyncMock()),patch.object(f,"run",AsyncMock(return_value="opencode/paid")) as run:
            with self.assertRaisesRegex(Blocked,"FREE_PRICE"):await f.complete("OK")
            self.assertEqual(run.await_count,1)

    async def test_run(self):
        with TemporaryDirectory() as folder,patch.object(f,"check",AsyncMock()),patch.object(f,"run",AsyncMock(side_effect=[f.MODEL,'{"type":"text","part":{"text":"OK"}}'])) as run,patch("andromeda.cloud.complete") as other:
            plan=work.route(dict(model="deepfree",tool="report",text="Rapor hazırla"))
            result={}
            await work.run(Job("work",Path(folder)),plan,result)
            self.assertEqual(result["artifact"]["model"],"deepfree")
            self.assertIn(f.MODEL,run.await_args.args[0])
            other.assert_not_called()

    async def test_free_limit(self):
        with TemporaryDirectory() as folder,patch.object(f,"complete",AsyncMock(side_effect=Blocked("FREE_LIMIT"))),patch("andromeda.cloud.complete") as other:
            plan=work.route(dict(model="deepfree",tool="report",text="Rapor hazırla"))
            with self.assertRaisesRegex(Blocked,"FREE_LIMIT"):await work.run(Job("work",Path(folder)),plan,{})
            other.assert_not_called()

