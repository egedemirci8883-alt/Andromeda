import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.testclient import TestClient

from andromeda import cloud
from andromeda.core import Blocked
from andromeda.panel import Panel, messages


class PanelTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.panel=Panel(Path(temp.name))
        self.client=TestClient(self.panel.app(),base_url=self.panel.origin)
        self.addCleanup(self.client.close)
        self.headers={"Origin":self.panel.origin, "X-Panel":self.panel.key}

    def test_origin_and_session(self):
        page=self.client.get("/")
        self.assertIn(self.panel.key,page.text)
        self.assertNotIn("nvapi-",page.text)
        for headers in ({},{"Origin":self.panel.origin},{**self.headers,"Origin":"https://outside.invalid"},
                        {**self.headers,"host":"another.invalid"}):
            self.assertEqual(self.client.post("/api/run",json={},headers=headers).status_code,403)

    def test_only_ui_assets(self):
        for path in ("/.state/jobs.db","/app.py","/config.json","/ui/index.html"):
            self.assertEqual(self.client.get(path).status_code,403)

    def test_no_path_input(self):
        r=self.client.post("/api/file",headers=self.headers,json={"id":"../config.json"})
        self.assertEqual(r.status_code,409)

    def test_block_unknown_actions(self):
        for kind in ("shell","execute","install","cloud"):
            self.assertEqual(self.client.post("/api/run",headers=self.headers,json={"kind":kind}).status_code,409)

    def test_cloud_requires_explicit_selection(self):
        for profile in cloud.CLOUD:
            r=self.client.post("/api/run",headers=self.headers,
                               json={"kind":"ask","profile":profile,"text":"private"})
            self.assertEqual(r.json()["error"],"CONSENT_REQUIRED")

    def test_context_limited(self):
        seq=messages({"text":"ok","previous":[["old","response"]]*10})
        self.assertEqual(len(seq),14)
        self.assertEqual(seq[-1],{"role":"user","content":"ok"})
        with self.assertRaises(Blocked):
            messages({"text":"abc","previous":[{"role":"system"}]})


class CloudTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_request_no_fallback(self):
        calls=[]
        def fake(req):
            calls.append(req.url)
            return httpx.Response(429)
        with patch.object(cloud,"credential",return_value="test-only"):
            with self.assertRaisesRegex(Blocked,"NVIDIA_429"):
                await cloud.complete("super",[],transport=httpx.MockTransport(fake))
        self.assertEqual([str(s) for s in calls],[cloud.BASE+"/chat/completions"])

    async def test_stream_preserves_content_only(self):
        def fake(req):
            self.assertEqual(json.loads(req.content)["max_tokens"],2048)
            return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"Merhaba","reasoning_content":"private"}}]}\n\ndata: [DONE]\n\n')
        with patch.object(cloud,"credential",return_value="test-only"):
            output=await cloud.complete("ultra",[],transport=httpx.MockTransport(fake))
        self.assertEqual(output[0],"Merhaba")

    async def test_retired_model_and_caps(self):
        for name,limit in (("review",200),("other",200),("super",4000)):
            with self.assertRaises(Blocked):
                await cloud.complete(name,[],limit=limit,transport=httpx.MockTransport(lambda r:self.fail()))

    async def test_cancel(self):
        async def slow(*args,**kwargs):
            await asyncio.sleep(30)
        with tempfile.TemporaryDirectory() as root, patch.object(cloud,"complete",slow),patch.object(cloud,"credential",return_value="test"):
            p=Panel(Path(root))
            handle=await p.api("run",{"kind":"ask","profile":"super","text":"ok","confirm":"super"})
            await asyncio.sleep(.05)
            with self.assertRaisesRegex(Blocked,"BUSY"):
                await p.api("run",{"kind":"ask","text":"second"})
            await p.api("cancel",handle)
            await p.task
            self.assertEqual((await p.api("poll",handle))["status"],"CANCELLED")
