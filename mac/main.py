"""Revisal Desktop for Mac: the same app as on Windows (app/rd) in a normal Mac window.

Closing the window stops the app, as Quit (Cmd+Q) does. A second start only shows the window of the copy already running.
`--quit` closes the running copy; `--selftest` checks a build.
"""
from __future__ import annotations

import fcntl
import logging
import os
import sys
import threading
import time
from pathlib import Path

if not getattr(sys, "frozen", False):          # from the source tree
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from rd import paths, run  # noqa: E402
from rd.flyout import file_types  # noqa: E402
from rd.paths import APP_NAME, DATA  # noqa: E402

LOCK = DATA / "running.lock"
WIDTH, HEIGHT = 480, 700
PAGE = (460, 640)             # the page's own size: a smaller window draws it smaller, and nothing is cut off


def room() -> int:
    """The height between the menu bar and the Dock, in points (REVISAL_ROOM: another one, for the build's check)."""
    from AppKit import NSScreen
    return int(os.environ.get("REVISAL_ROOM") or NSScreen.mainScreen().visibleFrame().size.height)


log = logging.getLogger("rd.mac")


class MacWindow:
    """The page in a normal Mac window, with the same commands as the Windows flyout."""

    def __init__(self, url: str):
        self.url, self.window = url, None

    def show(self) -> None:
        if self.window:
            self.window.restore()
            self.window.show()

    def hide(self) -> None:
        if self.window:
            self.window.minimize()

    def quit(self) -> None:
        if self.window:
            self.window.destroy()

    def _dialog(self, kind, **options):
        try:
            return self.window.create_file_dialog(kind, **options) if self.window else None
        except Exception:  # noqa: BLE001
            log.exception("file dialog")
            return None

    def pick(self, kind: str) -> str | None:
        import webview
        picked = self._dialog(webview.OPEN_DIALOG, file_types=file_types(kind))
        return picked[0] if picked else None

    def save(self, name: str) -> str | None:
        import webview
        picked = self._dialog(webview.SAVE_DIALOG, save_filename=name)
        return (picked if isinstance(picked, str) else picked[0]) if picked else None

    def _picture(self, path: str) -> None:
        """For the build's check: the window as macOS draws it, saved as a PNG (REVISAL_PICTURE)."""
        from AppKit import NSBitmapImageRep
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        def save(image, _error):
            if image:
                rep = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
                rep.representationUsingType_properties_(4, None).writeToFile_atomically_(path, True)      # 4: PNG

        time.sleep(6)
        AppHelper.callAfter(lambda: BrowserView.instances[self.window.uid].webview.takeSnapshotWithConfiguration_completionHandler_(None, save))

    def _fit(self, *_size) -> None:
        """Keeps the whole page in the window, on a short screen too."""
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        def apply():
            view = BrowserView.instances[self.window.uid].webview
            size = view.frame().size
            zoom = min(1.0, size.width / PAGE[0], size.height / PAGE[1])
            if abs(view.pageZoom() - zoom) > .005:
                view.setPageZoom_(zoom)
                # the page is told, so it lays itself out again in the room it has now
                view.evaluateJavaScript_completionHandler_("setTimeout(() => dispatchEvent(new Event('resize')), 60); 0", None)
        AppHelper.callAfter(apply)

    def run(self) -> None:
        import webview
        self.window = webview.create_window(APP_NAME, self.url, width=WIDTH, height=min(HEIGHT, room()), resizable=True, min_size=(322, 476),
                                            background_color="#0c1311", text_select=True)
        self.window.events.loaded += self._fit
        self.window.events.resized += self._fit
        if os.environ.get("REVISAL_PICTURE"):
            self.window.events.loaded += lambda: threading.Thread(target=self._picture, args=(os.environ["REVISAL_PICTURE"],), daemon=True).start()
        webview.start(private_mode=False, storage_path=str(DATA / "webview"))


def main(argv: list[str]) -> int:
    paths.ensure()
    if "--selftest" in argv:
        code = run.selftest()
        print((DATA / "selftest.json").read_text(encoding="utf-8"))
        return code
    if "--quit" in argv:
        return 0 if run.tell_running_copy("quit") else 1
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        run.tell_running_copy("show")
        return 0
    run.setup_logging()
    local = run.Local()
    window = local.service.window = MacWindow(local.url)
    try:
        window.run()                  # blocks until Quit
    finally:
        local.stop()
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
