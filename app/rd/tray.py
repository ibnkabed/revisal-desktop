"""Tray icon: the app's master switch.

The mark is white. Left click toggles the window. Menu: open, then Quit last (it closes at once).
"""
from __future__ import annotations

import ctypes
import logging
import os
import threading
import uuid

from PIL import Image, ImageDraw

from . import package
from .paths import APP_NAME, ASSETS

log = logging.getLogger("rd.tray")

TRAY_SIZE = 48
# the app's own tray identity; never reuse elsewhere. Development runs pass a throwaway one.
ICON_GUID = os.environ.get("REVISAL_TRAY_GUID") or (package.tray_guid() if package.installed() else "") or "9adc8f29-c928-45a1-92e8-7b2071d9caee"
NIF_GUID = 0x20
NIM_ADD, NIM_DELETE = 0, 2
MARK = ASSETS / "tray-mark.png"


def tray_image(size: int = TRAY_SIZE) -> Image.Image:
    try:
        return Image.open(MARK).convert("RGBA").resize((size, size), Image.LANCZOS)
    except OSError:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(img).line((8, 26, 20, 38, 40, 10), fill=(255, 255, 255, 255), width=6)
        return img


def _icon_class(pystray):
    """pystray Icon registered with the app's own GUID, so it never sticks to another app's icon."""
    base = pystray.Icon
    if not hasattr(base, "_message"):
        return base
    raw = uuid.UUID(ICON_GUID)

    class Icon(base):
        def _message(self, code, flags, **kwargs):
            from pystray._util import win32

            value = win32.NOTIFYICONDATAW.GUID(raw.time_low, raw.time_mid, raw.time_hi_version,
                                               (ctypes.c_ubyte * 8)(*raw.bytes[8:]))

            def send(message, message_flags, **extra):
                if getattr(self, "_no_guid", False):
                    identity = {"uID": 0}
                else:
                    identity = {"uFlags": message_flags | NIF_GUID, "guidItem": value}
                return win32.Shell_NotifyIcon(message, win32.NOTIFYICONDATAW(
                    cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW), hWnd=self._hwnd,
                    **{"uFlags": message_flags, **identity}, **extra))

            if code == NIM_ADD and not getattr(self, "_no_guid", False):
                send(NIM_DELETE, 0)
            if not send(code, flags, **kwargs) and code == NIM_ADD and not getattr(self, "_no_guid", False):
                self._no_guid = True
                send(code, flags, **kwargs)

    return Icon


class Tray:
    def __init__(self, on_open, on_stop) -> None:
        self.on_open, self.on_stop = on_open, on_stop
        self.icon = None

    def entries(self):
        return [(f"فتح {APP_NAME}", self.on_open), (None, None), (f"إغلاق {APP_NAME}", self.on_stop)]

    def start(self) -> bool:
        import pystray

        def item(i, label, handler):
            return pystray.MenuItem(label, lambda icon, _: threading.Thread(target=handler, daemon=True).start(), default=(i == 0))
        items = [pystray.Menu.SEPARATOR if label is None else item(i, label, handler) for i, (label, handler) in enumerate(self.entries())]
        try:
            self.icon = _icon_class(pystray)("revisal-desktop", tray_image(), APP_NAME, pystray.Menu(*items))
        except Exception as error:  # noqa: BLE001
            log.warning("tray create failed: %s", error)
            return False
        ready = threading.Event()
        threading.Thread(target=self.icon.run, kwargs={"setup": lambda icon: (setattr(icon, "visible", True), ready.set())},
                         name="tray", daemon=True).start()
        return ready.wait(10)

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass
