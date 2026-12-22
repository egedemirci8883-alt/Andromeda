import tempfile
import unittest
from pathlib import Path

from starlette.testclient import TestClient

from andromeda.panel import Panel
from andromeda.version import VERSION


class PanelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.panel = Panel(Path(temp.name))
        self.client = TestClient(self.panel.app(), base_url=self.panel.origin)
        self.addCleanup(self.client.close)
        self.headers = {"Origin": self.panel.origin, "X-Panel": self.panel.key}

    def test_origin_session_and_version(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(self.panel.key, page.text)
        self.assertIn(VERSION, page.text)
        self.assertNotIn("__VERSION__", page.text)
        ready = self.client.get("/ready").json()
        self.assertEqual(ready, {"app": "andromeda-panel", "version": VERSION})

        for headers in (
            {},
            {"Origin": self.panel.origin},
            {**self.headers, "Origin": "https://outside.invalid"},
            {**self.headers, "host": "another.invalid"},
        ):
            self.assertEqual(self.client.post("/api/studio", json={}, headers=headers).status_code, 403)

    def test_only_studio_ui_assets(self):
        for path in ("/.state/studio.db", "/app.py", "/config.json", "/ui/studio.html", "/index.html", "/panel.js"):
            self.assertEqual(self.client.get(path).status_code, 403)

    def test_unknown_and_legacy_apis_blocked(self):
        for ep in ("run", "file", "release", "info", "preview", "codex"):
            self.assertEqual(self.client.post(f"/api/{ep}", headers=self.headers, json={}).status_code, 409)
