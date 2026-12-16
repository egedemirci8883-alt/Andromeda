import json
import tempfile
import unittest
from pathlib import Path

import httpx
from starlette.testclient import TestClient

from andromeda.core import config, exclusive
from andromeda.gateway import create_app

TOKEN = "test-only-local-not-real-" * 2
AUTH = {"Authorization":"Bearer "+TOKEN}
REQ = dict(model="local", messages=[{"role":"user","content":"ok"}])


class Fragments(httpx.AsyncByteStream):
    async def __aiter__(self):
        for line in (b'data: {"tool_calls":[', b'{"id":"1"}]}\n\n',b'data: [DONE]\n\n'):
            yield line


class GatewayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        reg = config()
        reg.profiles['code'].enabled = True  # Exercise both profiles with the mock transport.
        self.profile = reg.select("local")
        self.digest = self.profile.digest
        self.loaded = []
        self.calls = []
        self.outputs = []
        self.client = TestClient(create_app(TOKEN,reg,httpx.MockTransport(self.upstream),self.root))
        self.addCleanup(self.client.close)

    def upstream(self, request):
        self.assertEqual(request.url.host, "127.0.0.1")
        self.assertNotIn("authorization",request.headers)
        if request.url.path == "/api/tags":
            return httpx.Response(200,json={"models":[{"name":self.profile.model,"digest":self.digest}]})
        if request.url.path == "/api/ps":
            return httpx.Response(200,json={"models":[{"name":x} for x in self.loaded]})
        self.calls.append(json.loads(request.content))
        if self.outputs:
            value = self.outputs.pop(0)
            if isinstance(value,Exception):
                raise value
            return value
        return httpx.Response(200,json={"usage":{"total_tokens":5},"choices":[{"finish_reason":"stop"}]})

    def chat(self, **opts):
        return self.client.post("/v1/chat/completions",headers=AUTH,json={**REQ,**opts})

    def test_auth(self):
        self.assertEqual(self.client.get("/health").status_code,200)
        self.assertEqual(self.client.get("/v1/models").status_code,401)
        self.assertEqual(self.client.post("/v1/chat/completions",json=REQ).status_code,401)
        models=self.client.get("/v1/models",headers=AUTH).json()
        self.assertEqual([m["id"] for m in models["data"]],["local","code"])

    def test_no_paid_or_unknown(self):
        for key in ("super","random"):
            self.assertEqual(self.chat(model=key).status_code,403)
        self.assertFalse(self.calls)

    def test_changed_digest(self):
        self.digest="changed"
        self.assertEqual(self.chat().status_code,409)
        self.assertFalse(self.calls)

    def test_gpu_busy(self):
        self.loaded=["other-model"]
        self.assertEqual(self.chat().status_code,409)
        self.assertFalse(self.calls)

    def test_gpu_lock(self):
        with exclusive("inference",self.root):
            self.assertEqual(self.chat().status_code,409)
        self.assertEqual(self.chat().status_code,200)

    def test_unsupported(self):
        self.assertEqual(self.chat(api_key="discard").status_code,400)
        self.assertEqual(self.chat(messages=[{"role":"user","content":[]}]).status_code,400)
        self.assertEqual(self.chat(stream="false").status_code,400)
        self.assertFalse(self.calls)

    def test_tool_roundtrip(self):
        messages=REQ["messages"]+[{"role":"assistant","tool_calls":[],"reasoning_content":"reason"},
                               {"role":"tool","content":"ok","tool_call_id":"1"}]
        body=dict(messages=messages,tools=[{"type":"function"}],tool_choice="auto")
        self.assertEqual(self.chat(**body).json()["usage"]["total_tokens"],5)
        self.assertEqual(self.calls,[dict(body,model=self.profile.model)])

    def test_stream(self):
        self.outputs=[httpx.Response(200,stream=Fragments())]
        self.assertEqual(self.chat(stream=True).content,
                         b'data: {"tool_calls":[{"id":"1"}]}\n\ndata: [DONE]\n\n')
        self.assertEqual(len(self.calls),1)

    def test_no_retry_auth_and_server(self):
        for code in (401,403,500,503):
            self.outputs=[httpx.Response(code,text="sensitive")]
            r=self.chat()
            self.assertEqual(r.status_code,code)
            self.assertNotIn("sensitive",r.text)
        self.assertEqual(len(self.calls),4)

    def test_rate_limit_once(self):
        self.outputs=[httpx.Response(429,headers={"retry-after":"0"}) for _ in range(2)]
        self.assertEqual(self.chat().status_code,429)
        self.assertEqual(len(self.calls),2)

    def test_never_retry_tool_history(self):
        self.outputs=[httpx.Response(429,headers={"retry-after":"0"})]
        self.assertEqual(self.chat(messages=[{"role":"tool","content":"output"}]).status_code,429)
        self.assertEqual(len(self.calls),1)

    def test_timeout(self):
        self.outputs=[httpx.ReadTimeout("synthetic")]
        self.assertEqual(self.chat().status_code,504)
        self.assertEqual(len(self.calls),1)
