"""Read-only MCP connectivity check against Codex app-server (Andromeda 1.0)."""
import asyncio
from contextlib import asynccontextmanager
import json

from . import bridge
from .core import Blocked, ROOT
from .version import VERSION


@asynccontextmanager
async def connection():
    proc = await asyncio.create_subprocess_exec(
        str(bridge.binary()),
        "app-server",
        cwd=ROOT,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=4000000,
        creationflags=getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0),
    )
    seq = 0

    async def rpc(method, params, notify=False):
        nonlocal seq
        seq += 1
        request = {"method": method, "params": params}
        if not notify:
            request["id"] = seq
        proc.stdin.write((json.dumps(request) + "\n").encode())
        await proc.stdin.drain()
        while not notify:
            line = await proc.stdout.readline()
            if not line:
                raise Blocked("MCP_SERVER_EXIT")
            msg = json.loads(line)
            if msg.get("id") == seq and "method" not in msg:
                if "error" in msg:
                    raise Blocked("MCP_RPC_" + str(msg["error"].get("code", "ERROR")))
                return msg["result"]

    guard = asyncio.Lock()

    async def call(tool, args):
        if tool not in ("andromeda_status", "andromeda_antigravity", "andromeda_studio_summary", "andromeda_wire_post"):
            raise Blocked("MCP_TOOL")
        async with guard, asyncio.timeout(215 if tool == "andromeda_antigravity" else 60):
            result = await rpc("mcpServer/tool/call", dict(threadId=th, server="andromeda", tool=tool, arguments=args))
            if result.get("isError"):
                raise Blocked("MCP_TOOL_FAILED")
            data = result.get("structuredContent") or json.loads(result["content"][0]["text"])
            if not isinstance(data, dict):
                raise Blocked("MCP_BAD_RESULT")
            return data

    try:
        async with asyncio.timeout(35):
            await rpc(
                "initialize",
                dict(clientInfo=dict(name="andromeda_check", title="Andromeda", version=VERSION), capabilities=dict(experimentalApi=True)),
            )
            await rpc("initialized", {}, True)
            data = await rpc("thread/start", dict(cwd=str(ROOT), sandbox="read-only", ephemeral=True))
            th = data["thread"]["id"]
            state = await call("andromeda_status", {})
        yield call, state
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 3)
        except TimeoutError:
            proc.kill()
            await proc.wait()


async def check():
    async with connection() as (call, state):
        preview = await call("andromeda_antigravity", dict(text="Kısa özet hazırla", preview=True))
        if not preview.get("preview"):
            raise Blocked("MCP_PREVIEW")
        return {"ok": True, "version": state.get("version"), "tools": state.get("tools", [])}
