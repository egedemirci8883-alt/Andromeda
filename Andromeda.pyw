"""Launch the Andromeda 1.0 local desktop Studio without a terminal."""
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
sys.path.insert(0, str(ROOT))
if sys.stdout is None:
    sys.stdout = sys.stderr = open(os.devnull, "w")


def launch(address):
    address += "/studio.html"
    for location in ("ProgramFiles(x86)", "ProgramFiles"):
        exe = Path(os.environ.get(location, "C:/Program Files")) / "Microsoft/Edge/Application/msedge.exe"
        if exe.is_file():
            try:
                subprocess.Popen([str(exe), "--app=" + address, "--window-size=1380,912"], cwd=ROOT)
                return
            except OSError:
                continue
    if not webbrowser.open(address):
        ctypes.windll.user32.MessageBoxW(0, address, "Andromeda", 64)


def ready(address):
    import httpx
    from andromeda.version import VERSION

    with httpx.Client(trust_env=False, timeout=1.5) as c:
        try:
            r = c.get(address + "/ready")
            if r.status_code != 200 or r.json().get("app") != "andromeda-panel" or r.json().get("version") != VERSION:
                raise RuntimeError("Port occupied")
            for path in ("/studio.html", "/studio.js", "/studio.css"):
                if c.get(address + path).status_code != 200:
                    raise RuntimeError("Missing UI asset")
            return True
        except httpx.HTTPError:
            return False


def main():
    import uvicorn
    from andromeda.core import Blocked, exclusive
    from andromeda.panel import PORT, Panel

    panel = Panel()
    headless = "--serve" in sys.argv

    def open_once():
        if headless:
            return
        try:
            with exclusive("desktop-launch"):
                launch(panel.origin)
                time.sleep(1.25)
        except Blocked:
            pass

    with socket.socket() as sock:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        for i in range(12):
            try:
                sock.bind(("127.0.0.1", PORT))
                break
            except OSError:
                if headless or i == 11:
                    raise
                if ready(panel.origin):
                    open_once()
                    return
                time.sleep(0.25)
        sock.listen(64)
        service = uvicorn.Server(
            uvicorn.Config(
                panel.app(),
                host="127.0.0.1",
                port=PORT,
                access_log=False,
                proxy_headers=False,
                log_level="warning",
                ws="none",
                log_config=None,
                timeout_graceful_shutdown=4,
            )
        )

        def watch():
            for _ in range(120):
                if service.started and ready(panel.origin):
                    open_once()
                    break
                time.sleep(0.1)
            else:
                service.should_exit = True
                if not headless:
                    ctypes.windll.user32.MessageBoxW(0, "Yerel hizmet zamanında başlatılamadı.", "Andromeda", 16)
                return
            while not service.should_exit:
                time.sleep(5)
                if not panel.busy() and time.monotonic() - panel.last_seen > 1800:
                    service.should_exit = True

        threading.Thread(target=watch, daemon=True).start()
        service.run(sockets=[sock])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if "--serve" in sys.argv:
            raise
        ctypes.windll.user32.MessageBoxW(
            0,
            "Andromeda açılamadı. Python 3.12 kurulumu ve 18769 bağlantı noktasını kontrol et.\n" + type(exc).__name__,
            "Andromeda",
            16,
        )
