"""Andromeda 1.0 local Studio UI backend. Loopback-only, per-process CSRF key, zero legacy models."""
import asyncio
import hmac
import json
import secrets
import time

from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .core import Blocked, ROOT, STATE
from .version import VERSION

PORT = 18769
ASSETS = ROOT / "ui"
STATIC = {
    "studio.html": "text/html",
    "studio.css": "text/css",
    "studio.js": "text/javascript",
    "logo.svg": "image/svg+xml",
}


class Panel:
    def __init__(self, root=STATE, port=PORT):
        self.root = root
        self.origin = f"http://127.0.0.1:{port}"
        self.key = secrets.token_urlsafe(32)
        self.last_seen = time.monotonic()

    def busy(self):
        return False

    async def api(self, op, data):
        self.last_seen = time.monotonic()
        if op == "studio":
            from .studio import transact

            return await asyncio.to_thread(transact, self.root, data)
        if op == "duo-quota":
            from . import duo

            res = await asyncio.gather(
                duo.availability(strict=False),
                duo.codex_quota(strict=False),
                return_exceptions=True,
            )
            out = {"google": None, "codex": None, "errors": {}, "model": duo.MODEL}
            for key, val in zip(("google", "codex"), res):
                if isinstance(val, Blocked):
                    out["errors"][key] = str(val)
                elif isinstance(val, Exception):
                    out["errors"][key] = "DUO_CHECK"
                else:
                    out[key] = val
            if out["google"] is None and out["codex"] is None:
                raise Blocked(out["errors"].get("google") or out["errors"].get("codex") or "DUO_CHECK")
            return out
        if op == "decisions":
            return {"text": (ROOT / "KARARLAR.txt").read_text(encoding="utf-8-sig")}
        raise Blocked("NOT_FOUND")

    async def handle(self, req):
        if req.headers.get("host") != self.origin[7:]:
            return Response(status_code=403)
        path = req.path_params["path"] or "studio.html"
        if req.method == "GET" and path in STATIC:
            raw = (ASSETS / path).read_bytes()
            if path == "studio.html":
                raw = raw.replace(b"__SESSION__", self.key.encode()).replace(b"__VERSION__", VERSION.encode())
                self.last_seen = time.monotonic()
            return Response(
                raw,
                media_type=STATIC[path],
                headers={
                    "Content-Security-Policy": (
                        "default-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
                        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
                    ),
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                },
            )
        if req.method == "GET" and path == "ready":
            return JSONResponse({"app": "andromeda-panel", "version": VERSION})
        if (
            req.method != "POST"
            or not path.startswith("api/")
            or req.headers.get("origin") != self.origin
            or not hmac.compare_digest(req.headers.get("x-panel", "").encode(), self.key.encode())
        ):
            return Response(status_code=403)
        try:
            buf = bytearray()
            async for part in req.stream():
                buf.extend(part)
                if len(buf) > 120000:
                    raise Blocked("TASK_LENGTH")
            data = json.loads(buf)
            if not isinstance(data, dict):
                raise Blocked("BAD_INPUT")
            out = await self.api(path[4:], data)
            return JSONResponse(out, headers={"Cache-Control": "no-store"})
        except Blocked as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
        except (ValueError, TypeError, KeyError, OSError):
            return JSONResponse({"error": "UNAVAILABLE"}, status_code=400)

    def app(self):
        return Starlette(routes=[Route("/{path:path}", self.handle, methods=["GET", "POST"])])
