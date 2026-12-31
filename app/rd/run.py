"""What both computers share when starting: the log, the local server and the running copy's address."""
from __future__ import annotations

import json
import logging
import os
import secrets
import sys
import threading
import urllib.request
from logging.handlers import RotatingFileHandler

from .paths import DATA, LOGS, STATIC, VERSION

SESSION = DATA / "session.json"
PREFERRED_PORT = 47824


def setup_logging() -> None:
    handler = RotatingFileHandler(LOGS / "revisal-desktop.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("pywebview").setLevel(logging.WARNING)


def tell_running_copy(command: str) -> bool:
    """Asks the copy already running to show its window or to close."""
    try:
        session = json.loads(SESSION.read_text(encoding="utf-8"))
        request = urllib.request.Request(f"http://127.0.0.1:{int(session['port'])}/api/{command}", data=b"{}", method="POST",
                                         headers={"x-rd": str(session["secret"]), "Content-Type": "application/json"})
        urllib.request.urlopen(request, timeout=5).close()        # noqa: S310 - this computer
        return True
    except Exception:  # noqa: BLE001
        return False


class Local:
    """The service and its local server, running until stop()."""

    def __init__(self):
        from .server import build
        from .service import Service
        from .store import Store
        self.secret = secrets.token_urlsafe(24)
        self.service = Service(Store(DATA))
        try:
            self.server = build(self.service, self.secret, PREFERRED_PORT)
        except OSError:                 # another program has the port
            self.server = build(self.service, self.secret, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, name="server", daemon=True).start()
        SESSION.write_text(json.dumps({"port": self.port, "secret": self.secret}), encoding="utf-8")
        if os.name == "posix":
            os.chmod(SESSION, 0o600)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def stop(self) -> None:
        self.service.job.cancelled = True
        self.server.shutdown()
        self.server.server_close()
        SESSION.unlink(missing_ok=True)


def selftest(*modules: str, extra=None) -> int:
    """Takes a review from each bank, reads a real PDF and reaches a provider, with the parts inside the built app."""
    import importlib
    import tempfile
    from pathlib import Path
    result = {"ok": True, "version": VERSION}
    try:
        for name in ("webview", "keyring", "PIL.Image", "pypdfium2", *modules):
            importlib.import_module(name)
        assert (STATIC / "index.html").exists(), "the page is missing"
        from . import ai, books, keys
        from .errors import AIError
        from .paths import BANK
        from .service import Service
        from .store import Store
        with tempfile.TemporaryDirectory() as folder:
            s = Service(Store(Path(folder)))
            for track in ("qudurat", "tahsili"):
                made = s.do_set(s.do_start({"track": track, "count": 30}))
                assert len(made["questions"]) == 30, track
                assert all((BANK / "images" / q["image"]).exists() for q in made["questions"] if q.get("image")), "a picture is missing"
            from PIL import Image
            pdf = Path(folder) / "صفحة.pdf"
            Image.new("RGB", (600, 800), "white").save(pdf)
            book = books.add(s.store, pdf)
            assert book["pages"] == 1 and len(books.page_images(s.store.book_path(book["id"]), [1])[0]) > 1000
            if "--online" in sys.argv:          # the certificates inside the app are good: the provider answers, and refuses the key
                try:
                    s.do_ai_link({"id": "groq", "key": "not-a-real-key"})
                    raise AssertionError("a false key was accepted")
                except AIError as error:
                    assert "المفتاح" in str(error), str(error)
                result["online"] = True
        if extra:
            result["extra"] = extra()
        result["keys"], result["providers"] = keys.backend(), len(ai.PROVIDERS)
    except Exception as error:  # noqa: BLE001
        import traceback
        result = {"ok": False, "error": f"{error.__class__.__name__}: {error}", "trace": traceback.format_exc()[-1500:]}
    (DATA / "selftest.json").write_text(json.dumps(result), encoding="utf-8")
    return 0 if result["ok"] else 1
