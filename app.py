"""Andromeda CLI entry point. Supports Python isolated mode on Windows."""
import argparse
import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import httpx
import uvicorn
from andromeda import agent, cline
from andromeda.core import STATE, Job, Blocked, config, pilot, exclusive, history
from andromeda.gateway import create_app, inventory, OLLAMA
from andromeda.verify import check_reference, check_reviewed


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2),flush=True)


async def doctor():
    reg = config()
    result = {"python":sys.version.split()[0], "cline":cline.BIN.is_file(),
              "cloud":"BLOCKED", "task":pilot().task_id, "enabled":reg.active()}
    try:
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False) as client:
            tags, loaded = await inventory(client)
            result.update(loaded=loaded, verified={k:tags.get(reg.select(k).model)==reg.select(k).digest
                                                 for k in reg.active()})
    except httpx.HTTPError:
        result["ollama"] = "UNAVAILABLE"
    show(result)
    return 0 if result.get("verified",{}).get("local") else 1


async def preflight_code():
    profile = config().select("code")
    if not cline.BIN.is_file():
        raise Blocked("CLINE_NOT_FOUND")
    async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False) as client:
        tags, loaded = await inventory(client)
        if tags.get(profile.model) != profile.digest:
            raise Blocked("MODEL_MISSING_OR_CHANGED")
        if any(m != profile.model for m in loaded):
            raise Blocked("GPU_BUSY")


async def release():
    reg = config()
    with exclusive("inference"):
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False,timeout=20) as client:
            tags, loaded = await inventory(client)
            if not loaded:
                print("Bellekte model yok.")
                return 0
            if len(loaded)!=1 or loaded[0] not in {
                p.model for k in reg.active() if tags.get((p:=reg.select(k)).model)==p.digest
            }:
                raise Blocked("UNEXPECTED_MODEL")
            print("Bellekteki profil",loaded[0])
            if not sys.stdin.isatty() or input("Başka iş yoksa boşaltmak için ONAY yazın > ")!="ONAY":
                raise Blocked("NOT_APPROVED")
            if (await inventory(client))[1]!=loaded:
                raise Blocked("GPU_BUSY")
            result=await client.post("/api/generate",json={"model":loaded[0],"keep_alive":0})
            result.raise_for_status()
            return 0


async def run_local(job, command, text):
    local = agent.Local(job)
    async with local.client, asyncio.timeout(job.remaining):
        if command == "ask":
            return await agent.ask(job, local, text)
        if command == "probe":
            return await agent.probe(job,local)
        return await agent.propose(job,local,text if command=="code" else None)


@contextmanager
def server(port,token,receipts=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",port))
        sock.listen(32)
        app = create_app(token,receipts=receipts)
        service = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1", port=port, access_log=False,
                                               proxy_headers=False, log_level="warning", ws="none",
                                               timeout_graceful_shutdown=3))
        t = threading.Thread(target=service.run, kwargs={"sockets":[sock]},daemon=True)
        t.start()
        try:
            for _ in range(100):
                if service.started:
                    break
                if not t.is_alive():
                    raise Blocked("GATEWAY_START")
                time.sleep(.05)
            else:
                raise Blocked("START_TIMEOUT")
            yield
        finally:
            service.should_exit = True
            t.join(6)


def serve(command):
    port = config().port
    token = secrets.token_urlsafe(32) if command != "serve" else os.environ.get("ANDROMEDA_TOKEN","")
    if not token.isascii() or len(token)<24:
        raise Blocked("SET_RANDOM_ANDROMEDA_TOKEN_MIN_24")
    receipts = [] if command=="cline-check" else None
    with server(port,token,receipts):
        url = f"http://127.0.0.1:{port}"
        if command=="cline-check":
            usage=cline.smoke(STATE,port,token)
            if receipts != [("code",200)]:
                raise Blocked("LOCAL_ROUTE_UNCONFIRMED")
            show({"route":"Cline > Andromeda > Ollama","http":200,"profile":"code",
                  "input":usage.get("inputTokens"),"output":usage.get("outputTokens"),"answer":"OK"})
            return 0
        if command == "cline":
            return cline.interactive(STATE, port, token)
        if command == "smoke":
            with httpx.Client(base_url=url,trust_env=False,timeout=100) as client:
                assert client.get("/health").json()["status"] == "ok"
                assert client.get("/v1/models").status_code == 401
                client.headers["Authorization"] = "Bearer " + token
                assert "local" in {x["id"] for x in client.get("/v1/models").json()["data"]}
                payload = {"model":"local","messages":[{"role":"user","content":"Sadece OK yaz."}],
                           "stream":True, "temperature":0, "reasoning_effort":"none", "max_tokens":24}
                r=client.post("/v1/chat/completions", json=payload)
                if r.status_code != 200:
                    raise Blocked("STREAM_HTTP_" + str(r.status_code))
                frames = [s[6:] for s in r.text.splitlines() if s.startswith("data: ")]
                if not frames or frames[-1] != "[DONE]":
                    raise Blocked("STREAM_INCOMPLETE")
                content = "".join(x.get("delta",{}).get("content") or "" for part in frames[:-1]
                                  for x in json.loads(part)["choices"])
                if content.strip() != "OK":
                    raise Blocked("STREAM_CONTENT")
                show({"stream":"ok","http":r.status_code,"auth":"ok","frames":len(frames)})
                return 0
        print("Andromeda · "+url+"/v1 · Çıkış Ctrl+C",flush=True)
        while True:
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description="Andromeda | yerel kodlama yardımcısı")
    parser.add_argument("command",nargs="?",default="doctor",choices=[
        "doctor","probe","ask","code","draft","reference","reviewed","history","smoke","serve","cline","cline-check","release","test"])
    parser.add_argument("text",nargs="?")
    args = parser.parse_args()
    cmd = args.command
    if cmd=="test":
        import unittest
        suite=unittest.defaultTestLoader.discover(str(Path(__file__).parent/"tests"))
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if cmd=="doctor":
        return asyncio.run(doctor())
    if cmd=="history":
        show(history())
        return 0
    if cmd in {"ask","code"} and not args.text:
        args.text=input("Yerel Qwen > ").strip()
        if not args.text:
            return 1
    if cmd=="serve":
        return serve(cmd)
    with exclusive("writer"):
        if cmd=="release":
            return asyncio.run(release())
        if cmd in {"cline","cline-check","smoke"}:
            if cmd.startswith("cline"):
                asyncio.run(preflight_code())
            return serve(cmd)
        job = Job(cmd, limit=pilot().timeout_seconds_total)
        try:
            verifier = {"reference":check_reference, "reviewed":check_reviewed}.get(cmd)
            result = verifier(job) if verifier else asyncio.run(run_local(job,cmd,args.text))
        except (KeyboardInterrupt,Exception) as exc:
            reason = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
            status = ("CANCELLED" if isinstance(exc,KeyboardInterrupt) else
                      "BLOCKED" if isinstance(exc,Blocked) else "FAILED")
            result = job.record(status,reason=reason)
        show(result)
        if result["status"]=="REVIEW":
            print("İnceleme dosyası",STATE / "proposals" / job.id / "incele.txt")
        if result.get("reason")=="GPU_BUSY":
            print("Başka bir model yüklü. Boşalmasını bekleyin veya menüde 8'i kullanın.")
        return int(result["status"] not in ("DONE","REVIEW"))


if __name__=="__main__":
    try:
        sys.exit(main())
    except Blocked as exc:
        print("Durduruldu:",exc)
        sys.exit(2)
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError,ValueError,subprocess.SubprocessError,httpx.HTTPError) as exc:
        print("İşlem tamamlanamadı:",type(exc).__name__)
        sys.exit(1)
