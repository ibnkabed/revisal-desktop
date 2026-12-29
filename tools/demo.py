"""Runs the window's page in a browser with invented data: for looking at the design and for the pictures of the README,
the site and the video. No window or tray icon opens, and no provider is called.

    python tools/demo.py [port] [--empty]        then open http://127.0.0.1:<port>/
"""
import os
import sys
import tempfile
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8797
HOME = Path(tempfile.mkdtemp(prefix="revisal-demo-"))
os.environ.update(REVISAL_DATA=str(HOME / "data"), REVISAL_KEYS="memory")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "app"), str(Path(__file__).resolve().parents[1] / "app" / "tests")]

import conftest  # noqa: E402
import demo_data  # noqa: E402
from rd import ai, paths, server  # noqa: E402
from rd.service import Service  # noqa: E402
from rd.store import Store  # noqa: E402

os.environ["REVISAL_KEYS"] = "memory"
paths.ensure()
store = Store(paths.DATA)
provider = conftest.FakeProvider()
service = Service(store, ai.AI(store, provider, lambda _: None))
service.open_url = lambda url: None


class Window:                       # what the computer's own dialogs would answer
    def pick(self, kind):
        return str(demo_data.pdf(HOME / "كتاب جديد.pdf", 40)) if kind == "pdf" else None

    def save(self, name):
        return str(HOME / name)

    show = hide = quit = lambda self: None


service.window = Window()
service.autostart = lambda on: None
if "--empty" not in sys.argv:
    demo_data.fill(service, HOME)
    service.do_ai_link({"id": "gemini", "key": "demo-key-000"})
print("ready", flush=True)
server.build(service, "demo", PORT).serve_forever()
