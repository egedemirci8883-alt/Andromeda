"""Authenticated, loopback-only OpenAI-compatible relay. No cloud credentials."""
import asyncio
import hmac
import json
from contextlib import asynccontextmanager

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from .core import Blocked, config, exclusive, STATE

OLLAMA = "http://127.0.0.1:11434"
MAX_BODY = 1024 * 1024


def error(code, status=403):
    return JSONResponse({"error": {"message": code, "type": "andromeda", "code": code}},
                        status_code=status)


async def inventory(client):
    tags = await client.get("/api/tags", timeout=5)
    ps = await client.get("/api/ps", timeout=5)
    tags.raise_for_status()
    ps.raise_for_status()
    return ({p["name"]: p["digest"] for p in tags.json()["models"]},
            [p["name"] for p in ps.json()["models"]])


@asynccontextmanager
async def inference(client, profile, body, root):
    with exclusive("inference", root):
        tags, loaded = await inventory(client)
        if tags.get(profile.model) != profile.digest:
            raise Blocked("MODEL_MISSING_OR_CHANGED")
        if any(name != profile.model for name in loaded):
            raise Blocked("GPU_BUSY")
        payload = dict(body, model=profile.model)
        # At most one retry, before any response body, never with tool context.
        retry = not any(k in body for k in ("tools", "tool_choice")) and all(
            m.get("role") in {"system","user"} for m in body["messages"])
        for attempt in range(2):
            async with client.stream("POST", "/v1/chat/completions", json=payload) as upstream:
                delay = upstream.headers.get("retry-after", "")
                if not (retry and attempt == 0 and upstream.status_code == 429
                        and delay in {"0","1","2","3","4","5"}):
                    yield upstream
                    return
            await asyncio.sleep(int(delay))


def create_app(token, registry=None, transport=None, root=STATE, receipts=None):
    if not token or len(token) < 24 or not token.isascii():
        raise ValueError("Use a random local access token")
    reg = registry or config()

    async def health(request):
        return JSONResponse({"status":"ok", "mode":"local", "cloud":False})

    def authorized(request):
        return hmac.compare_digest(request.headers.get("authorization","").encode(),
                                   ("Bearer " + token).encode())

    async def models(request):
        if not authorized(request):
            return error("UNAUTHORIZED", 401)
        return JSONResponse({"object":"list","data":[
            {"id": k, "object":"model", "created":0, "owned_by":"andromeda"}
            for k in reg.active()]})

    async def chat(request: Request):
        if not authorized(request):
            return error("UNAUTHORIZED", 401)
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_BODY:
                return error("BODY_TOO_LARGE", 413)
            raw.extend(part)
        try:
            body = json.loads(raw)
            if (not isinstance(body, dict) or not isinstance(body.get("model"), str)
                or not isinstance(body.get("messages"), list) or not body["messages"]
                or any(not isinstance(m,dict) or not isinstance(m.get("content",""), (str,type(None)))
                       for m in body["messages"])
                or type(body.get("stream", False)) is not bool):
                return error("TEXT_MESSAGES_REQUIRED", 400)
            if set(body) - {"messages","model","stream","stream_options","tools","tool_choice",
                            "response_format","temperature","top_p","seed","stop","max_tokens",
                            "frequency_penalty","presence_penalty","reasoning_effort","parallel_tool_calls"}:
                return error("UNSUPPORTED_PARAMETER", 400)
            profile = reg.select(body["model"])
        except (ValueError, RecursionError):
            return error("INVALID_JSON", 400)
        except Blocked as exc:
            return error(str(exc))
        # The response owns both the HTTP connection and the GPU lease until the last byte.
        return Relay(profile, body, transport, root, receipts)

    return Starlette(routes=[Route("/health",health), Route("/v1/models",models),
                             Route("/v1/chat/completions",chat,methods=["POST"])])


class Relay:
    def __init__(self, profile, body, transport, root, receipts=None):
        self.args = profile, body, transport, root
        self.receipts = receipts

    async def __call__(self, scope, receive, send):
        profile, body, transport, root = self.args
        started = False

        async def track(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            async with asyncio.timeout(150), httpx.AsyncClient(
                base_url=OLLAMA, timeout=90, transport=transport, trust_env=False
            ) as client:
                async with inference(client, profile, body, root) as upstream:
                    if self.receipts is not None:
                        self.receipts.append((body["model"],upstream.status_code))
                    if upstream.status_code != 200:
                        response = error("UPSTREAM_REJECTED",
                                         upstream.status_code if upstream.status_code >= 400 else 502)
                        delay = upstream.headers.get("retry-after","")
                        if delay.isdigit() and len(delay) < 6:
                            response.headers["Retry-After"] = delay
                    elif body.get("stream"):
                        response = StreamingResponse(upstream.aiter_bytes(), media_type="text/event-stream")
                    else:
                        await upstream.aread()
                        response = JSONResponse(upstream.json())
                    return await response(scope, receive, track)
        except Blocked as exc:
            response = error(str(exc), 409)
        except (httpx.TimeoutException, TimeoutError):
            response = error("TIMEOUT", 504)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            response = error("UPSTREAM_ERROR", 502)
        if started:
            # Close an interrupted stream without a fake [DONE] or replay.
            return await send({"type":"http.response.body","body":b"","more_body":False})
        await response(scope, receive, send)
