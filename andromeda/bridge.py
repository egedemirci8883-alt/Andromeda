"""Local handoff. Only explicitly released text can be retrieved by the issuer."""
import asyncio
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from .core import Blocked, STATE


@contextmanager
def store(root=STATE):
    root.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(root/"exchange.db")) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS inbox(ticket TEXT PRIMARY KEY, id TEXT UNIQUE,created INTEGER,task TEXT,reply TEXT)")
        db.execute("DELETE FROM inbox WHERE created < ?",(int(time.time())-86400,))
        yield db


def offer(text,root=STATE):
    if not isinstance(text,str) or not text.strip() or len(text)>5000:
        raise Blocked("TASK_LENGTH")
    with store(root) as db:
        if db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0]>=30:
            raise Blocked("INBOX_FULL")
        ticket=secrets.token_urlsafe(32)
        db.execute("INSERT INTO inbox VALUES (?,?,?,?,NULL)",(ticket,secrets.token_hex(8),int(time.time()),text.strip()))
        return ticket


def inbox(root=STATE):
    with store(root) as db:
        return [dict(id=i,created=t,text=s) for i,t,s in db.execute(
            "SELECT id,created,task FROM inbox WHERE reply IS NULL ORDER BY created DESC")]


def publish(ident,reply,root=STATE):
    if not isinstance(ident,str) or not isinstance(reply,str) or not 0<len(reply.strip())<=12000:
        raise Blocked("BAD_INPUT")
    with store(root) as db:
        if db.execute("UPDATE inbox SET reply=?,task='' WHERE id=? AND reply IS NULL",(reply,ident)).rowcount!=1:
            raise Blocked("NOT_FOUND")


def collect(ticket,root=STATE):
    with store(root) as db:
        row=db.execute("SELECT reply FROM inbox WHERE ticket=?",(ticket,)).fetchone()
        if row is None:
            return {"state":"expired_or_unknown"}
        if row[0] is None:
            return {"state":"waiting_for_user"}
        return {"state":"approved","reply":row[0]}


def _appx_codex_paths(apps_dir):
    found=[]
    try:
        import winreg
        key_path=r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key_path) as k:
            i=0
            while True:
                try:
                    name=winreg.EnumKey(k,i)
                    i+=1
                except OSError:
                    break
                if not name.startswith("OpenAI.Codex_"):
                    continue
                try:
                    with winreg.OpenKey(k,name) as sk:
                        root,_=winreg.QueryValueEx(sk,"PackageRootFolder")
                    exe=Path(root)/"app"/"resources"/"codex.exe"
                    if (exe.name.lower()=="codex.exe" and exe.is_file() and
                            exe.resolve().is_relative_to(apps_dir.resolve())):
                        found.append(exe)
                except OSError:
                    continue
    except (ImportError,OSError):
        pass
    return found


def binary():
    apps_dir=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"WindowsApps"
    direct=shutil.which("codex.exe")
    if direct and Path(direct).name.lower()=="codex.exe" and Path(direct).is_file():
        return Path(direct)
    for finder in (
        lambda: list(apps_dir.glob("OpenAI.Codex_*/app/resources/codex.exe")),
        lambda: _appx_codex_paths(apps_dir),
    ):
        try:
            paths=finder()
            if paths:
                return max(paths,key=lambda f:f.stat().st_mtime)
        except OSError:
            pass
    for path in (STATE/"codex_path.txt",STATE.parent.parent/"Andromeda"/".state"/"codex_path.txt"):
        if path.is_file():
            exe=Path(path.read_text(encoding="utf-8-sig").strip())
            if (exe.name.lower()=="codex.exe" and exe.is_file() and
                    exe.resolve().is_relative_to(apps_dir.resolve()) and
                    exe.parent.parent.parent.name.startswith("OpenAI.Codex_")):
                return exe
    raise Blocked("CODEX_MISSING")


async def execute(args,folder,stdin,timeout):
    env={k:v for k,v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","PATH","APPDATA","LOCALAPPDATA","USERPROFILE","HOMEDRIVE","HOMEPATH",
        "TEMP","TMP","COMSPEC","PATHEXT","SYSTEMDRIVE","PROGRAMFILES","PROGRAMFILES(X86)"}}
    proc=await asyncio.create_subprocess_exec(str(binary()),*args,cwd=folder,env=env,
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        async with asyncio.timeout(timeout):
            out,err=await proc.communicate(stdin)
            return proc.returncode,out,err
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def consult(job,text,result):
    job.record("RUNNING")
    with tempfile.TemporaryDirectory(prefix="andromeda-consult-") as folder:
        rc,out,err=await execute(["login","status"],folder,b"",15)
        if rc or b"logged in using chatgpt" not in (out+err).lower():
            raise Blocked("CODEX_LOGIN")
        args=["-a","never","exec","--ephemeral","--ignore-user-config","--skip-git-repo-check",
              "--sandbox","read-only","--json","-c","web_search=\"disabled\""]
        for feature in ("shell_tool","apps","plugins","multi_agent","shell_snapshot"):
            args.extend(["--disable",feature])
        args.append("-")
        prompt=("Yalnızca aşağıdaki metin hakkında Türkçe danışmanlık ver. Araç kullanma veya dosya okuma. "
                "Yanıtın 200 kelimeyi geçmesin.\n\n"+text)
        rc,out,_=await execute(args,folder,prompt.encode(),150)
        if rc:
            raise Blocked("CODEX_FAILED")
        answer=""
        tokens=None
        for line in out.splitlines():
            try:
                event=json.loads(line)
            except ValueError:
                continue
            item=event.get("item") or {}
            if event.get("type")=="item.completed" and item.get("type")=="agent_message":
                answer=item.get("text","")
            if event.get("type")=="turn.completed":
                usage=event.get("usage") or {}
                if type(usage.get("input_tokens")) is int and type(usage.get("output_tokens")) is int:
                    tokens=usage["input_tokens"]+usage["output_tokens"]
        if not answer.strip():
            raise Blocked("EMPTY_RESPONSE")
        result["text"]=answer
        job.record("TESTING")
        return job.record("DONE",tokens=tokens)
