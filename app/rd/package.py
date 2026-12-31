"""The copy installed from Microsoft Store. Windows gives it an identity of its own, and three things differ there: the
start with Windows is a task Windows keeps (the Run key inside a package is never read), the taskbar identity is given
by Windows, and the tray identity follows the program's folder, which changes with every update.
"""
from __future__ import annotations

import ctypes
import sys
import uuid

TASK = "RevisalDesktopStartup"        # the same name is in store/AppxManifest.xml
NO_PACKAGE = 15700                    # APPMODEL_ERROR_NO_PACKAGE


def installed() -> bool:
    """This copy came from the Store (or was installed from the same package)."""
    if sys.platform != "win32":
        return False
    length = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != NO_PACKAGE


def tray_guid() -> str:
    """Windows ties a tray identity to the program's path, so each installed version has its own."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, sys.executable.lower()))


def _task():
    from winrt.windows.applicationmodel import StartupTask
    return StartupTask.get_async(TASK).get()


def _on(state) -> bool:
    from winrt.windows.applicationmodel import StartupTaskState
    return state in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY)


def autostart_on() -> bool:
    return _on(_task().state)


def set_autostart(on: bool) -> bool:
    """Turns the start with Windows on or off, and says how it is now: Windows refuses to turn on what the student
    turned off in its own settings."""
    task = _task()
    if on:
        return _on(task.request_enable_async().get())
    task.disable()
    return _on(_task().state)


def check() -> dict:
    """For --selftest: the start with Windows really turns on and off."""
    before = autostart_on()
    result = {"installed": installed(), "startup on": set_autostart(True), "startup off": not set_autostart(False)}
    if before:
        set_autostart(True)
    assert all(result.values()), result
    return result
