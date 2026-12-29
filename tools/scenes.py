"""The pictures of the video: pages of the window with the invented reviews and book of app/tests/demo_data.py.

    python tools/scenes.py <folder>
"""
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT, OUT = Path(__file__).resolve().parents[1], Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "app" / "tests"))
from demo_data import BOOK, EXPLAINED, EXPLANATION  # noqa: E402

PORT = 47931
OUT.mkdir(parents=True, exist_ok=True)
BANK = {t: json.loads((ROOT / "app" / "bank" / f"{t}.json").read_text(encoding="utf-8"))["questions"] for t in ("qudurat", "tahsili")}


def main() -> None:
    server = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).with_name("demo.py")), str(PORT)], stdout=subprocess.PIPE)
    try:
        assert server.stdout.readline().strip() == b"ready"
        with sync_playwright() as p:
            page = p.chromium.launch(channel="msedge").new_page(viewport={"width": 460, "height": 640}, device_scale_factor=3, color_scheme="dark")
            page.set_default_timeout(8000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{PORT}/")
            page.wait_for_selector("nav button")
            assert page.title() == "Revisal Desktop"

            def shot(name):
                page.wait_for_function("!document.querySelector('.spin') && [...document.images].every(i => i.complete)")
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / f"{name}.png"))

            def click(a, x=None):
                page.locator(f'[data-a="{a}"]' + (f'[data-x="{x}"]' if x is not None else "")).first.click()

            def question(name, track, title, q, i, many, chosen=None, explanation=""):
                page.evaluate("""([track, title, q, i, many, chosen, text]) => { stack = [{v: track}, {v: 'run', id: 'x', i, set: {title, track, note: '',
                  questions: Array(many).fill(q), choices: Array.from({length: many}, (_, k) => k < i ? q.answer : k === i ? chosen : null), explanations: Array(many).fill(text)}}]; draw(); }""",
                              [track, title, q, i, many, chosen, explanation])
                shot(name)

            shot("qudurat")
            click("tab", "tahsili")
            shot("tahsili")
            q = next(q for q in BANK["qudurat"] if q["id"] == "qd-7cb5ed0f88")
            question("passage", "qudurat", "القدرات · اللفظي", q, 6, 15)
            q = next(q for q in BANK["tahsili"] if q["section"] == "physics" and q.get("image"))
            question("physics", "tahsili", "التحصيلي · الفيزياء", q, 3, 20)
            q = next(q for q in BANK["qudurat"] if q["id"] == EXPLAINED)
            question("explained", "qudurat", "القدرات · اللفظي", q, 3, 10, (q["answer"] + 1) % 4, EXPLANATION)
            skill, text, options = BOOK[0]
            question("book-question", "book", "الأحياء 3 · الخلية والوراثة", {"id": "b", "skill": skill, "text": text, "options": options, "answer": 0}, 1, 5, 0)
            page.goto(page.url)
            page.wait_for_selector("nav button")
            sets = page.evaluate("async () => (await api('state')).sets")
            best = next(s for s in sets if s["title"].startswith("القدرات") and s["count"] == 30)
            page.evaluate("id => open_(id)", best["id"])
            page.wait_for_selector(".big")
            shot("result")
            click("reviewAll")
            click("set", "bad")
            shot("review")
            page.goto(page.url)
            page.wait_for_selector("nav button")
            click("tab", "book")
            click("pickBook")
            shot("book")
            click("tab", "skills")
            click("set", "tahsili")
            page.wait_for_selector(".sp")
            page.evaluate("() => { const p = top_(), i = p.list.findIndex(x => x.percent >= 40); p.pg = Math.max(0, Math.floor(i / 4)); draw(); }")
            shot("skills")
            click("page", "settings")
            shot("settings")
            click("page", "ai")
            shot("ai")
            assert not errors, errors
    finally:
        server.kill()


if __name__ == "__main__":
    main()
