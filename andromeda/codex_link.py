"""Use the installed MCP registration. A local preview precedes any generated work."""
import asyncio
from contextlib import asynccontextmanager
import json
import subprocess
from . import bridge,hybrid
from .core import ROOT,Blocked


@asynccontextmanager
async def connection():
    proc=await asyncio.create_subprocess_exec(str(bridge.binary()),"app-server",cwd=ROOT,
        stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
        limit=4000000,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    seq=0
    async def rpc(method,params,notify=False):
        nonlocal seq
        seq+=1
        request={"method":method,"params":params}
        if not notify:
            request["id"]=seq
        proc.stdin.write((json.dumps(request)+"\n").encode())
        await proc.stdin.drain()
        while not notify:
            line=await proc.stdout.readline()
            if not line:
                raise Blocked("MCP_SERVER_EXIT")
            msg=json.loads(line)
            if msg.get("id")==seq and "method" not in msg:
                if "error" in msg:
                    raise Blocked("MCP_RPC_"+str(msg["error"].get("code","ERROR")))
                return msg["result"]
    guard=asyncio.Lock()
    async def call(tool,args):
        if tool not in ("andromeda_status","andromeda_task","andromeda_reply","andromeda_cases",
                        "andromeda_plan","andromeda_component","andromeda_check","andromeda_batch","andromeda_deepseek_free",
                        "andromeda_antigravity"):
            raise Blocked("MCP_TOOL")
        async with guard,asyncio.timeout(215 if tool=="andromeda_antigravity" else 60):
            result=await rpc("mcpServer/tool/call",dict(threadId=th,server="andromeda",tool=tool,arguments=args))
            if result.get("isError"):
                raise Blocked("MCP_TOOL_FAILED")
            data=result.get("structuredContent") or json.loads(result["content"][0]["text"])
            if not isinstance(data,dict):
                raise Blocked("MCP_BAD_RESULT")
            return data
    try:
        async with asyncio.timeout(35):
            await rpc("initialize",dict(clientInfo=dict(name="andromeda_check",title="Andromeda",version=hybrid.VERSION),
                                        capabilities=dict(experimentalApi=True)))
            await rpc("initialized",{},True)
            data=await rpc("thread/start",dict(cwd=str(ROOT),sandbox="read-only",ephemeral=True))
            th=data["thread"]["id"]
            state=await call("andromeda_status",{})
            if state.get("version") not in ("0.8",hybrid.VERSION) or not {"cases","plan","component","check","batch","antigravity"}.issubset(state.get("tools",[])):
                raise Blocked("MCP_VERSION")
            probe=await call("andromeda_task",dict(text="Test senaryoları yaz",tool="tests",complexity="routine",preview=True))
            if probe.get("owner")!="andromeda" or probe.get("tool")!="tests":
                raise Blocked("MCP_PREVIEW")
        yield call,state
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(),3)
        except TimeoutError:
            proc.kill()
            await proc.wait()


async def check():
    async with connection() as (call,state):
        modules=[dict(name="part",contract="Pure Python function"),
                 dict(name="main",contract="Combine",needs=["part"])]
        batch=await call("andromeda_plan",dict(modules=modules,verified=["part"]))
        preview=await call("andromeda_batch",dict(modules=[
            dict(name="measure",entry="size",args=["x"],api="size(x) -> int",contract="size(x) -> int. Count elements.")]))
        if preview.get("batches")!=[["measure"]]:
            raise Blocked("MCP_PREVIEW")
        free=await call("andromeda_deepseek_free",dict(text="Kısa bir rapor hazırla",preview=True))
        if free.get("model")!="opencode/deepseek-v4.1-flash-free" or not free.get("preview"):
            raise Blocked("MCP_PREVIEW")
        team=await call("andromeda_antigravity",dict(text="Önizleme",preview=True))
        if not team.get("preview") or team.get("overages") is not False:
            raise Blocked("MCP_PREVIEW")
        check=await call("andromeda_check",dict(source="def f(x): return x / 2",entry="f",args=["x"],integer=True))
        if batch.get("handoff")!=["main"] or "FLOAT" not in check.get("issues",[]):
            raise Blocked("MCP_PREVIEW")
        return dict(version=state["version"],accepting=state["accepting"],preview=True)


if __name__=="__main__":
    print(json.dumps(asyncio.run(check())))
