"""Revisal Desktop for Windows: review tests from two question banks and from the student's own books.

Tray icon + flyout window + local server, in one process. A second start only shows the window of the copy already
running. `--background` starts hidden (used at sign-in to Windows); `--quit` closes the running copy; `--selftest` checks a build.
"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import time
import winreg

from rd import package, paths, run
from rd.paths import APP_ID, APP_NAME

MUTEX = "Local\\IbnKabed.RevisalDesktop" + os.environ.get("REVISAL_INSTANCE", "")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(on: bool) -> bool:
    """Starts the app hidden at sign-in to Windows, ready beside the clock. Off until the student turns it on. Says how
    it is now."""
    if package.installed():
        return package.set_autostart(on)
    if not getattr(sys, "frozen", False):
        return on
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --background')
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError as error:
        logging.warning("autostart: %s", error)
    return on


def main(argv: list[str]) -> int:
    paths.ensure()
    if "--selftest" in argv:
        return run.selftest("pystray._win32", "rd.flyout", "rd.tray", extra=package.check if package.installed() else None)
    if "--quit" in argv:
        return 0 if run.tell_running_copy("quit") else 1
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, MUTEX)
    if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        run.tell_running_copy("show")
        return 0
    run.setup_logging()
    if not package.installed():
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:  # noqa: BLE001
            pass

    from rd.flyout import Flyout
    from rd.tray import ICON_GUID, Tray

    local = run.Local()
    service = local.service
    flyout = Flyout(local.url, ICON_GUID)

    tray = Tray(on_open=flyout.toggle, on_stop=flyout.quit)
    for _ in range(3):
        if tray.start():
            break
        time.sleep(2)
    else:
        logging.error("tray icon failed three times; the app does not run without it")
        return 1
    service.window, service.autostart = flyout, set_autostart
    if package.installed():
        try:                    # Windows' own settings can change it too: what they say is shown
            service.store.settings["autostart"] = package.autostart_on()
        except Exception:  # noqa: BLE001
            logging.exception("autostart")
    else:
        set_autostart(bool(service.store.settings.get("autostart")))
    if "--background" not in argv:
        threading.Timer(0.5, flyout.show).start()
    try:
        flyout.run()
    finally:
        local.stop()
        tray.stop()
        kernel32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
