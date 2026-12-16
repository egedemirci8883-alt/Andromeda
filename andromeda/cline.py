"""Interactive Cline adapter with a disposable local-only profile."""
import os
import json
import subprocess
import sys
import tempfile
import secrets
import shutil
import time
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

from .core import Blocked

BIN = Path(os.environ.get("APPDATA",".")) / "npm/node_modules/cline/node_modules/@cline/cli-windows-x64/bin/cline.exe"


def prepare(root, port, token):
    data, work = root / ".cline" / "data", root / "sample"
    (data / "settings").mkdir(parents=True)
    work.mkdir()
    (work / "probe.txt").write_text(secrets.token_hex(8),encoding="ascii")
    settings = {"provider":"openai-compatible", "model":"code",
                "baseUrl":f"http://127.0.0.1:{port}/v1","apiKey":token}
    (data / "settings/providers.json").write_text(json.dumps({
        "version":1, "lastUsedProvider":"openai-compatible",
        "providers":{"openai-compatible":{"settings":settings, "tokenSource":"manual",
                                        "updatedAt":datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")}},
        "modes":{}}), encoding="utf8")
    (data / "settings/global-settings.json").write_text(
        '{"telemetryOptOut":true,"autoUpdateEnabled":false}', encoding="utf8")
    return [str(BIN), "-i", "--plan", "--auto-approve", "false",
            "--config",str(root / ".cline"),"--data-dir",str(data),
            "--hooks-dir",str(root / "hooks"),"--cwd",str(work)]


def environment(temp, port=18765):
    keys = {"SYSTEMROOT","WINDIR","TEMP","TMP","PATH","COMSPEC","PATHEXT","TERM","SYSTEMDRIVE"}
    env = {k:v for k,v in os.environ.items() if k.upper() in keys}
    env.update(HOME=str(temp), USERPROFILE=str(temp), APPDATA=str(temp), LOCALAPPDATA=str(temp))
    base = f"http://127.0.0.1:{port}/v1"
    env.update(OPENAI_BASE_URL=base, OPENAI_API_BASE=base, NO_PROXY="127.0.0.1,localhost",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")
    return env


@contextmanager
def session(root):
    # On Windows CLI helper processes can briefly retain open database handles.
    # Keep the sample outside the project tree, including parent Git rules.
    base = Path(tempfile.gettempdir()).resolve()
    tmp = Path(tempfile.mkdtemp(dir=base,prefix="andromeda-cline-"))
    try:
        yield tmp
    finally:
        removed = False
        for _ in range(5):
            time.sleep(0.5)
            if tmp.is_symlink() or tmp.is_junction() or tmp.parent.resolve()!=base:
                break
            try:
                shutil.rmtree(tmp)
                removed = True
                break
            except OSError:
                continue
        if not removed:
            print("Geçici Cline oturum klasörü kullanımda.",file=sys.stderr)


def interactive(root, port, token):
    if not sys.stdin.isatty() or not BIN.is_file():
        raise Blocked("INTERACTIVE_CLINE_REQUIRED")
    print("Cline için ayrı profil açılacak. Yalnız probe.txt okuması için izin ver.")
    print("Model code ve adres 127.0.0.1 değilse görev vermeden çık.")
    if input("Başlatmak için ONAY yazın > ") != "ONAY":
        raise Blocked("NOT_APPROVED")
    with session(root) as temp:
        args = prepare(temp,port,token)
        return subprocess.run(args, shell=False, env=environment(temp,port), cwd=args[-1], check=True).returncode


def smoke(root, port, token):
    """Synthetic, no tools requested. Validate both completion and the local receipt."""
    with session(root) as temp:
        args = prepare(temp, port, token)
        args.remove("-i")
        cwd = args[-1]
        args.extend(["--json","--timeout","55","--retries","1",
                     "--system","Reply OK to the user and do not call any tool.","Sadece OK yaz."])
        r = subprocess.run(args, cwd=cwd, env=environment(temp,port), stdin=subprocess.DEVNULL,
                           capture_output=True, check=False, timeout=75, shell=False,
                           creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        for line in r.stdout.splitlines():
            if not line.startswith(b"{"):
                continue
            event = json.loads(line)
            if (event.get("type")=="run_result" and r.returncode==0
                and event.get("finishReason")=="completed" and event.get("iterations")==1
                and event.get("model",{}).get("id")=="code"
                and event.get("text","").strip().strip(".*!").upper()=="OK"):
                return event.get("usage",{})
        raise Blocked("CLINE_CHECK_FAILED")
