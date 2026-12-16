"""Launch the local desktop panel without a terminal."""
import ctypes
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
if sys.stdout is None:
    sys.stdout = sys.stderr = open(os.devnull,"w")


def launch(address):
    for location in ("ProgramFiles(x86)","ProgramFiles"):
        exe=Path(os.environ.get(location,"C:/Program Files"))/"Microsoft/Edge/Application/msedge.exe"
        if exe.is_file():
            subprocess.Popen([str(exe),"--app="+address,"--window-size=1380,912"],cwd=ROOT)
            return
    webbrowser.open(address)


def main():
    import httpx
    import uvicorn
    from andromeda.panel import Panel, PORT
    panel=Panel()
    headless="--serve" in sys.argv
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1",PORT))
        except OSError:
            if headless:
                raise
            with httpx.Client(trust_env=False,timeout=3) as client:
                if client.get(panel.origin+"/ready").json().get("app")!="andromeda-panel":
                    raise RuntimeError("Port occupied")
            launch(panel.origin)
            return
        sock.listen(64)
        service=uvicorn.Server(uvicorn.Config(panel.app(),host="127.0.0.1",port=PORT,
            access_log=False,proxy_headers=False,log_level="warning",ws="none",log_config=None,
            timeout_graceful_shutdown=4))
        def watch():
            while not service.started:
                time.sleep(.05)
            if not headless:
                launch(panel.origin)
            while not service.should_exit:
                time.sleep(5)
                if not panel.busy() and time.monotonic()-panel.last_seen>300:
                    service.should_exit=True
        threading.Thread(target=watch,daemon=True).start()
        service.run(sockets=[sock])


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        if "--serve" in sys.argv:
            raise
        ctypes.windll.user32.MessageBoxW(0,"Andromeda açılamadı. Python 3.12 kurulumu ve 18766 bağlantı noktasını kontrol et.\n"+type(exc).__name__,"Andromeda",16)
