"""Small Windows activity indicator for MCP tasks only."""
from contextlib import contextmanager
import os
import threading
import time

TITLE="Codex Andromeda’yı kullanıyor"
_lock=threading.Lock()
_count=0
_until=0.
_worker=None


@contextmanager
def activity():
    global _count,_until,_worker
    if os.name!="nt":
        yield
        return
    with _lock:
        _count+=1
        _until=time.monotonic()+2.2
        if _worker is None:
            _worker=threading.Thread(target=_display,daemon=True)
            try:
                _worker.start()
            except RuntimeError:
                _worker=None
    try:
        yield
    finally:
        with _lock:
            _count-=1


def _display():
    global _worker
    try:
        _window()
    except Exception:
        # A disconnected or noninteractive desktop must not break the job.
        pass
    finally:
        with _lock:
            if _worker is threading.current_thread():
                _worker=None


def _window():
    global _worker
    import ctypes as c
    from ctypes import wintypes as w
    u,g=c.windll.user32,c.windll.gdi32
    H,I,S=c.c_void_p,c.c_int,c.c_wchar_p
    def fn(lib,name,result,*args):
        proc=getattr(lib,name)
        proc.argtypes=args
        proc.restype=result
        return proc
    area=w.RECT()
    if not u.SystemParametersInfoW(48,0,c.byref(area),0):
        return
    width,height=258,36
    bounds=w.RECT(0,0,width,height)
    # Layered, click-through, tool window and no activation. No taskbar entry.
    flags=0x80000|0x20|0x80|0x08000000
    hwnd=fn(u,"CreateWindowExW",H,w.DWORD,S,S,w.DWORD,I,I,I,I,H,H,H,H)(
        flags,"STATIC",TITLE,0x8800000E,area.right-width-18,area.top+18,width,height,None,None,None,None)
    if not hwnd:
        return
    bitmap=None
    delete=fn(g,"DeleteObject",I,H)
    try:
        screen=fn(u,"GetDC",H,H)(None)
        dc=fn(g,"CreateCompatibleDC",H,H)(screen)
        bitmap=fn(g,"CreateCompatibleBitmap",H,H,I,I)(screen,width,height)
        fn(u,"ReleaseDC",I,H,H)(None,screen)
        font=fn(g,"CreateFontW",H,*([I]*13),S)(-14,0,0,0,400,0,0,0,1,0,0,4,0,"Segoe UI")
        select=fn(g,"SelectObject",H,H,H)
        old=select(dc,bitmap)
        original=select(dc,font)
        try:
            for rect,color in ((bounds,0x282019),(w.RECT(15,15,21,21),0xC8D48D)):
                brush=fn(g,"CreateSolidBrush",H,w.DWORD)(color)
                fn(u,"FillRect",I,H,H,H)(dc,c.byref(rect),brush)
                delete(brush)
            fn(g,"SetBkMode",I,H,I)(dc,1)
            fn(g,"SetTextColor",w.DWORD,H,w.DWORD)(dc,0xEBDDD2)
            text=w.RECT(31,0,width-6,height)
            fn(u,"DrawTextW",I,H,S,I,H,I)(dc,TITLE,-1,c.byref(text),0x24)
        finally:
            select(dc,original)
            select(dc,old)
            delete(font)
            fn(g,"DeleteDC",I,H)(dc)
        fn(u,"SendMessageW",H,H,I,H,H)(hwnd,0x172,None,bitmap)
        region=fn(g,"CreateRoundRectRgn",H,I,I,I,I,I,I)(0,0,width+1,height+1,18,18)
        if not fn(u,"SetWindowRgn",I,H,H,I)(hwnd,region,1):
            delete(region)
        fn(u,"SetLayeredWindowAttributes",I,H,I,c.c_ubyte,I)(hwnd,0,226,2)
        fn(u,"SetWindowPos",I,H,H,I,I,I,I,I)(hwnd,-1,0,0,0,0,0x53)
        msg=w.MSG()
        peek=fn(u,"PeekMessageW",I,H,H,I,I,I)
        while True:
            while peek(c.byref(msg),hwnd,0,0,1):
                u.DispatchMessageW(c.byref(msg))
            with _lock:
                if not _count and time.monotonic()>=_until:
                    _worker=None
                    break
            time.sleep(.08)
    finally:
        fn(u,"DestroyWindow",I,H)(hwnd)
        if bitmap:
            delete(bitmap)
