"""Opens every page of the window in a browser with the invented data (tools/demo.py), checks that nothing overflows,
is cut or fails, and saves a picture of each.

    python tools/shots.py <folder> [scale]            every page
    python tools/shots.py <folder> --bank <track>     every question of a bank, before and after its answer: only what overflows is saved
"""
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT, OUT = Path(__file__).resolve().parents[1], Path(sys.argv[1])
TRACK = sys.argv[3] if "--bank" in sys.argv else ""
SCALE = float(sys.argv[2]) if len(sys.argv) > 2 and not TRACK else 1.5
with socket.socket() as free:
    free.bind(("127.0.0.1", 0))
    PORT = free.getsockname()[1]
OUT.mkdir(parents=True, exist_ok=True)
CHECK = """() => { const m = document.querySelector('#main'), r = m.getBoundingClientRect(), bad = [];
  if (m.scrollHeight > m.clientHeight + 1) bad.push('main overflows by ' + (m.scrollHeight - m.clientHeight));
  if (document.documentElement.scrollWidth > innerWidth) bad.push('sideways scroll');
  for (const e of m.querySelectorAll('button,input,select,b,.panel,.c')) { const q = e.getBoundingClientRect(); if (q.width && !e.closest('.exp,.qc,.chips') && (q.left < r.left - 1 || q.right > r.right + 1 || q.bottom > r.bottom + 1)) bad.push(e.tagName + ' ' + (e.dataset.a || e.textContent.slice(0, 30)) + ' outside'); }
  for (const e of m.querySelectorAll('.b,.seg button,.tag.f,.o')) if (e.scrollWidth > e.clientWidth + 1 && !e.querySelector('.cut')) bad.push('cut: ' + e.textContent.trim());
  for (const e of document.querySelectorAll('.b,.o,nav button,.seg button,.m,.tag')) { const s = getComputedStyle(e); if (parseFloat(s.fontSize) < 12) bad.push('too small: ' + e.textContent.trim()); }
  // no word is broken in its middle, and options side by side hold one line each
  for (const e of m.querySelectorAll('.o bdi')) {
    const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), range = document.createRange();
    for (let t; t = walk.nextNode();) for (const w of t.data.matchAll(/\\S+/g)) {
      range.setStart(t, w.index); range.setEnd(t, w.index + w[0].length);
      const lines = new Set([...range.getClientRects()].filter(q => q.width > .5).map(q => Math.round(q.top / 8)));
      if (lines.size > 1) bad.push('split word: ' + w[0]);
    }
  }
  return bad; }"""


def every_question(page) -> list:
    """Draws each question of the bank as the window would, so that no one of them breaks the page."""
    bank = json.loads((ROOT / "app" / "bank" / f"{TRACK}.json").read_text(encoding="utf-8"))["questions"]
    page.evaluate("async () => { S.settings.explainEach = true; }")
    found = page.evaluate("""async ([bank, track, check]) => {
      const run = eval(check), out = [], stats = {small: 0, two: 0, scrolls: 0, both: 0};
      for (const q of bank) for (const chosen of [null, (q.answer + 1) % 4]) {
        stack = [{v: track}, {v: 'run', id: 'x', i: 0, set: {title: 'فحص', track, note: '', questions: [q, q], choices: [chosen, null], explanations: ['', '']}}];
        draw();
        const img = document.querySelector('.pic img');
        if (img && !img.complete) await new Promise(ok => { img.addEventListener('load', () => setTimeout(ok)); img.addEventListener('error', () => { out.push([q.id, ['the picture did not load']]); ok(); }); });
        const bad = run(), m = document.querySelector('#main'), qc = m.querySelector('.qc');
        if (bad.length) out.push([q.id, chosen == null ? 'before' : 'after', bad]);
        for (const c of ['small', 'two']) if (m.classList.contains(c)) stats[c]++;
        const text = m.querySelector('.passage');
        if (text && text.scrollHeight > text.clientHeight + 1) { stats.scrolls++; if (text.clientHeight < 130) out.push([q.id, chosen == null ? 'before' : 'after', ['the passage has only ' + text.clientHeight]]); }
        if (qc.scrollHeight > qc.clientHeight + 1) { stats.scrolls++; out.push([q.id, chosen == null ? 'before' : 'after', ['the question does not fit: ' + qc.clientHeight + ' of ' + qc.scrollHeight]]); }
      }
      return {out, stats}; }""", [bank, TRACK, CHECK])
    print(TRACK, len(bank), "questions", found["stats"])
    return found["out"]


def main() -> int:
    server = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).with_name("demo.py")), str(PORT)])
    problems = []
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=1).close()
                break
            except OSError:
                if server.poll() is not None:
                    raise SystemExit("the demo did not start")
                time.sleep(.25)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 460, "height": 640}, device_scale_factor=SCALE, color_scheme="dark")
            page.set_default_timeout(8000)
            page.on("pageerror", lambda e: problems.append(f"error: {e}"))
            page.on("console", lambda m: m.type == "error" and "400" not in m.text and problems.append(f"console: {m.text}"))
            page.goto(f"http://127.0.0.1:{PORT}/")
            assert page.title() == "Revisal Desktop", "another program answered"
            page.wait_for_selector("nav button")
            if TRACK:
                problems += every_question(page)
                browser.close()
                return len(problems)
            step = 0

            def shot(name, wait=None):
                nonlocal step
                if wait:
                    page.wait_for_selector(wait)
                page.wait_for_function("!document.querySelector('.spin') && [...document.images].every(i => i.complete)")
                page.wait_for_timeout(350)
                step += 1
                page.screenshot(path=str(OUT / f"{step:02}-{name}.png"))
                problems.extend(f"{name}: {x}" for x in page.evaluate(CHECK))

            def click(a, x=None, n=0):
                page.locator(f'[data-a="{a}"]' + (f'[data-x="{x}"]' if x is not None else "")).nth(n).click()

            def show(track, test):
                """Opens a review at the first bank question that passes a test written in JavaScript."""
                bank = json.loads((ROOT / "app" / "bank" / f"{track}.json").read_text(encoding="utf-8"))["questions"]
                page.evaluate("""([bank, track, test]) => { const q = bank.find(eval(test)); stack = [{v: track}, {v: 'run', id: 'x', i: 0,
                  set: {title: S.banks[track].name, track, note: '', questions: [q, q], choices: [null, null], explanations: ['', '']}}]; draw(); }""", [bank, track, test])

            shot("qudurat")
            click("tab", "tahsili")
            shot("tahsili")
            click("page", "history") if page.locator('[data-x="history"]').count() else None
            shot("history")
            for name, track, test in (("analogy", "qudurat", "q => q.skill === 'التناظر اللفظي' || / : /.test(q.text) && q.text.length < 30"), ("passage", "qudurat", "q => q.text.length > 1200"),
                                      ("comparison", "qudurat", "q => q.text.includes('القيمة الأولى:') && !q.image"), ("comparison-image", "qudurat", "q => q.text.includes('القيمة الأولى:') && q.image"),
                                      ("image", "qudurat", "q => q.image && q.text.length > 60"), ("math", "tahsili", "q => q.section === 'math' && q.text.includes('√')"), ("power", "qudurat", "q => q.text.includes('9^(x+2)')"), ("power-ar", "qudurat", "q => q.options.includes('٣^٣س')"),
                                      ("physics", "tahsili", "q => q.section === 'physics' && q.image")):
                show(track, test)
                shot("question-" + name)
            click("zoom")
            shot("zoom")
            page.keyboard.press("Escape")
            page.goto(page.url)
            page.wait_for_selector("nav button")
            many = int(page.inner_text("#n"))
            click("start")
            page.wait_for_selector(".o")
            for i in range(many):
                page.wait_for_selector(".o:enabled")
                page.keyboard.press(str(i % 4 + 1))
                page.wait_for_selector('[data-a="next"]')
                if i == 0:
                    shot("answered")
                    click("explain")
                    shot("explained", ".exp")
                page.keyboard.press("Enter")
            shot("result", ".big")
            click("reviewAll")
            click("set", "bad")
            click("step", "1")
            shot("review")
            click("back")
            click("retry")
            shot("retry", ".o:enabled")
            click("back")
            click("tab", "book")
            shot("book")
            click("start")
            shot("book-question", ".o:enabled")
            click("back")
            click("page", "bookEdit")
            shot("book-edit")
            click("editUnit")
            shot("unit")
            click("deleteUnit")
            shot("ask", "#modal form")
            click("back") if page.locator("#modal[hidden]").count() else page.keyboard.press("Escape")
            click("back")
            click("newUnit")
            shot("unit-new")
            click("back")
            click("back")
            click("addBook")
            shot("book-added", 'text=كتاب جديد')
            click("tab", "skills")
            shot("skills")
            click("set", "book")
            shot("skills-book")
            click("page", "settings")
            shot("settings")
            click("page", "ai")
            shot("ai")
            click("provider", "groq")
            shot("provider")
            page.fill("input", "no")
            click("link")
            shot("provider-refused", ".panel")
            click("back")
            click("provider", "gemini")
            shot("provider-linked")
            click("back")
            click("back")
            click("page", "about")
            shot("about")
            browser.close()
    finally:
        server.kill()
        for x in problems[:60]:
            print(x)
        print(len(problems), "problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
