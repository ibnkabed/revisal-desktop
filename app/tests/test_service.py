import json
import threading
import time
import tracemalloc
import urllib.error
import urllib.request
from email.message import Message

import pytest

from rd import backup, books, keys, maker, rules, server
from rd.errors import AIError, UserError
from rd.store import Store

PAGE = "الوراثة علم يدرس انتقال الصفات من الآباء إلى الأبناء، وقد بدأ مع مندل في حديقته على نبات البازلاء. " * 4


def http(code, retry=None):
    headers = Message()
    if retry is not None:
        headers["Retry-After"] = str(retry)
    return urllib.error.HTTPError("https://x", code, "", headers, None)


def link(s, *names):
    for name in names or ("gemini",):
        s.do_ai_link({"id": name, "key": f"test-key-{name}"})


def wait(s):
    for _ in range(600):
        if not s.job.state["running"]:
            return s.job.state
        time.sleep(0.01)
    raise AssertionError("the work did not end")


def write(s, **source):
    assert s.do_start({"track": "book", "count": 4, **source}) == {"job": True}
    done = wait(s)
    assert not done["error"], done["error"]
    return s.do_set({"id": done["result"]})


# ---------- the banks ----------
def test_a_bank_review_from_start_to_result(service):
    sid = service.do_start({"track": "tahsili", "section": "math", "count": 99})["id"]
    s = service.do_set({"id": sid})
    assert len(s["questions"]) == 30 and all(q["section"] == "math" for q in s["questions"]) and s["title"] == "التحصيلي · الرياضيات"
    for i, q in enumerate(s["questions"][:-1]):
        service.do_choose({"id": sid, "index": i, "option": q["answer"] if i > 2 else (q["answer"] + 1) % 4})
    service.do_choose({"id": sid, "index": 0, "option": s["questions"][0]["answer"]})       # a choice is final
    service.do_finish({"id": sid})
    state = service.do_state({})
    assert state["sets"][0]["right"] == 26 and state["sets"][0]["done"] and state["prefs"]["tahsili"] == {"count": 99, "section": "math"}
    assert {x["id"]: x["seen"] for x in state["banks"]["tahsili"]["sections"]}["math"] == 30
    again = service.do_set(service.do_retry({"id": sid}))
    assert len(again["questions"]) == 4 and again["title"].endswith(rules.RETRY) and again["choices"] == [None] * 4
    twice = service.do_set({"id": service.do_retry({"id": service.do_retry({"id": sid})["id"]})["id"]})
    assert twice["title"].count(rules.RETRY) == 1
    more = service.do_set(service.do_refresh({"id": sid}))
    assert not {q["id"] for q in more["questions"]} & {q["id"] for q in s["questions"]}


def test_weak_review_of_a_bank(service):
    with pytest.raises(UserError):
        service.do_start({"track": "qudurat", "count": 5, "weak": True})
    sid = service.do_start({"track": "qudurat", "count": 6})["id"]
    s = service.do_set({"id": sid})
    for i, q in enumerate(s["questions"]):
        service.do_choose({"id": sid, "index": i, "option": (q["answer"] + 1) % 4})
    service.do_finish({"id": sid})
    weak = {(q["section"], q["skill"]) for q in s["questions"]}
    assert {x["skill"] for x in service.do_skills({"track": "qudurat"})["skills"]} == {k for _, k in weak}
    got = service.do_set(service.do_start({"track": "qudurat", "count": 5, "weak": True}))
    assert all((q["section"], q["skill"]) in weak for q in got["questions"]) and got["title"].endswith("مهاراتي الضعيفة")


def test_history_is_capped_and_requests_are_checked(service):
    for _ in range(205):
        service.store.data["sets"].append({**service.store.data["sets"][0], "id": rules.new_id()}) if service.store.data["sets"] else service.do_start({"track": "qudurat", "count": 1})
    service.do_start({"track": "qudurat", "count": 1})
    assert len(service.store.data["sets"]) == 200
    for bad in ({"track": "x", "count": 1}, {"track": "qudurat"}, {"track": "qudurat", "count": 3, "section": "x"}):
        with pytest.raises(UserError):
            service.do_start(bad)
    with pytest.raises(UserError):
        service.do_set({"id": "none"})


# ---------- books ----------
def test_a_book_is_kept_whole_and_read_by_its_units(service, make_pdf, provider):
    path = make_pdf([PAGE] * 40)
    seen = []
    book = books.add(service.store, path, seen.append)
    assert book["pages"] == 40 and book["units"] == [] and book["name"] == "كتاب الأحياء" and seen[-1] == 100
    assert service.store.book_path(book["id"]).read_bytes() == path.read_bytes()
    assert books.add(service.store, path) is service.store.book(book["id"]) and len(service.store.data["books"]) == 1
    link(service)
    with pytest.raises(UserError):
        maker.from_book(service.store, service.ai, {"track": "book", "bookId": book["id"], "count": 3}, lambda _: None)
    for a, b in ((0, 3), (5, 4), (1, 41), (1, 31), (None, 2)):
        with pytest.raises(UserError):
            service.do_unit_save({"bookId": book["id"], "from": a, "to": b})
    uid = service.do_unit_save({"bookId": book["id"], "name": "الوراثة", "from": "٣", "to": 5})["id"]
    s = write(service, bookId=book["id"], unitId=uid)
    assert len(s["questions"]) == 4 and s["title"] == "كتاب الأحياء · الوراثة" and not s["note"]
    unit = service.store.book(book["id"])["units"][0]
    assert len(unit["skills"]) == 6 and sum(unit["asked"].values()) == 4 and "الوراثة" in service.store.checked_text(uid)
    calls = len(provider.calls)
    second = write(service, bookId=book["id"], unitId=uid)
    assert len(provider.calls) == calls + 1, "the text and the skills are not paid for twice"
    assert not {q["text"] for q in second["questions"]} & {q["text"] for q in s["questions"]}
    service.do_unit_save({"bookId": book["id"], "id": uid, "name": "", "from": 3, "to": 6})
    assert unit["name"] == "الوراثة" and unit["skills"] == [] and service.store.checked_text(uid) is None
    service.do_book_delete({"id": book["id"]})
    assert not list((service.store.folder / "books").iterdir()) and not list((service.store.folder / "texts").iterdir())
    assert len(service.do_state({})["sets"]) == 2


def test_scanned_pages(service, make_pdf, provider):
    book = books.add(service.store, make_pdf([PAGE, "", "", PAGE, ""] + [PAGE] * 20 + [""]))
    uid = book["units"][0]["id"]
    link(service, "groq")
    s = write(service, bookId=book["id"], unitId=uid)               # no Gemini: the readable pages serve, and the student is told
    assert "2–3، 5، 26" in s["note"] and "Gemini" in s["note"] and service.store.checked_text(uid) is None and service.store.unit_text(uid)
    link(service, "gemini")
    s = write(service, bookId=book["id"], unitId=uid)
    assert not s["note"] and "نص مقروء من الصورة 3" in service.store.checked_text(uid)
    sent = [b for u, b in provider.calls if ":generateContent" in u]
    assert len(sent) == 1 and len(sent[0]["contents"][0]["parts"]) == 5
    assert service.store.page_text(book["id"], 26)
    # another unit on the same pages reads what was kept
    other = service.do_unit_save({"bookId": book["id"], "from": 2, "to": 5})["id"]
    write(service, bookId=book["id"], unitId=other)
    assert sum(":generateContent" in u for u, _ in provider.calls) == 1


def test_a_book_of_pictures_without_gemini(service, make_pdf):
    book = books.add(service.store, make_pdf([""] * 12))
    link(service, "groq")
    service.do_start({"track": "book", "count": 2, "bookId": book["id"]})
    assert "اربط Gemini" in wait(service)["error"] and not service.store.data["sets"]


def test_bad_files(service, tmp_path):
    empty, text, broken = tmp_path / "a.pdf", tmp_path / "b.pdf", tmp_path / "c.pdf"
    empty.write_bytes(b""), text.write_text("hello"), broken.write_bytes(b"%PDF-1.7 nothing here")
    for path, word in ((empty, "فارغ"), (text, "ليس PDF"), (broken, "تالفًا"), (tmp_path / "none.pdf", "فتح")):
        with pytest.raises(UserError, match=word):
            books.add(service.store, path)
    assert not list((service.store.folder / "books").iterdir())


def test_a_large_book_never_enters_memory(service, make_pdf):
    path = make_pdf([PAGE])
    with open(path, "ab") as f:                 # what follows the end mark is not read as pages
        for _ in range(40):
            f.write(b"%" + b"\0" * ((1 << 20) - 1))
        f.write(b"\n" + path.read_bytes()[-40:])
    tracemalloc.start()
    try:
        books.add(service.store, path)
    except UserError:
        pass                                    # whether PDFium accepts the padding is not what is measured
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert path.stat().st_size > 40 << 20 and peak < 8 << 20, peak


# ---------- the providers ----------
def test_linking(service, provider):
    assert service.do_ai_link({"id": "gemini", "key": " good-key-12345 "})["model"] == "gemini-3.8-flash"
    assert "good-key" not in json.dumps(service.do_state({})) and "good-key" not in service.store.path.read_text(encoding="utf-8")
    for bad in ("short", "has a space inside", "مفتاح-عربي-طويل"):
        with pytest.raises(AIError):
            service.do_ai_link({"id": "groq", "key": bad})
    provider.fail["groq"] = [http(401)]
    with pytest.raises(AIError, match="غير صحيح"):
        service.do_ai_link({"id": "groq", "key": "wrong-key-123"})
    service.do_ai_unlink({"id": "gemini"})
    assert not service.ai.linked and keys.get("gemini") == ""


def test_a_busy_provider_is_asked_again_then_the_next(service, provider):
    link(service, "groq", "mistral")
    ask = [{"role": "system", "content": "يُعطى لك سؤال"}, {"role": "user", "content": "x"}]
    provider.fail["groq.com"] = [http(503), http(429, 7)]
    assert service.ai.chat(ask)[1] == "groq" and service.waits == [4.0, 8.0]
    provider.fail["groq.com"] = [http(429, 600)]
    assert service.ai.chat(ask)[1] == "mistral" and len(service.waits) == 2
    assert "الحصة" in next(p for p in service.ai.view() if p["id"] == "groq")["error"]
    provider.fail["groq.com"] = [http(400)]             # no JSON mode
    assert service.ai.chat(ask)[1] == "groq" and "response_format" not in provider.calls[-1][1]
    provider.fail["groq.com"], provider.fail["mistral.ai"] = [OSError()], [http(402)]
    with pytest.raises(AIError, match="Groq: .*الإنترنت.*Mistral: .*الرصيد"):
        service.ai.chat(ask)


def test_a_text_too_long_for_a_provider_is_cut(service, provider):
    link(service, "groq")
    messages = rules.write_messages("", ["أ"], "كلمة " * 8000, [])
    provider.fail["groq.com"] = [http(413), http(413)]
    service.ai.chat(messages)
    assert rules.text_length(provider.calls[-1][1]["messages"]) < 10_200 and service.ai.limits == {"groq": 10_000}


def test_a_second_provider_checks_the_answers(service, make_pdf, provider):
    book = books.add(service.store, make_pdf([PAGE]))
    link(service, "gemini", "groq")
    provider.bad = [{"n": 2, "why": "خطأ"}, {"n": 99}, "x"]
    s = write(service, bookId=book["id"])
    assert len(s["questions"]) == 4 and {q["text"].split()[4] for q in s["questions"]} == {"1", "3", "4", "5"}
    provider.fail["groq.com"] = [http(401)]
    assert len(write(service, bookId=book["id"])["questions"]) == 4


def test_explain(service, provider):
    sid = service.do_start({"track": "qudurat", "count": 30})["id"]
    s = service.store.set(sid)
    plain = next(i for i, q in enumerate(s["questions"]) if not q.get("image"))
    s["questions"][0 if plain else 1] = {**s["questions"][plain], "id": "pic", "image": "none.webp"}
    service.do_choose({"id": sid, "index": plain, "option": (s["questions"][plain]["answer"] + 1) % 4})
    with pytest.raises(UserError, match="اربط"):
        service.do_explain({"id": sid, "index": plain})
    link(service, "groq")
    assert service.do_explain({"id": sid, "index": plain})["text"] == "شرح واضح."
    calls = len(provider.calls)
    assert service.do_explain({"id": sid, "index": plain}) and len(provider.calls) == calls
    assert service.do_set({"id": sid})["explanations"][plain] == "شرح واضح."
    from rd import bank
    q = next(q for q in bank.load("qudurat")["questions"] if q.get("image"))
    pic = service.store.add_set("t", {"track": "qudurat", "count": 1}, [q])["id"]
    with pytest.raises(AIError, match="Gemini"):
        service.do_explain({"id": pic, "index": 0})
    link(service, "gemini")
    assert service.do_explain({"id": pic, "index": 0})["text"] == "الشرح من الشكل."
    assert provider.calls[-1][1]["contents"][0]["parts"][0]["inline_data"]["mime_type"] == "image/webp"


def test_one_piece_of_work_at_a_time_and_it_can_be_stopped(service, make_pdf, provider):
    book = books.add(service.store, make_pdf([PAGE]))
    link(service)
    gate, real = threading.Event(), service.ai.request
    service.ai.request = lambda *a: (gate.wait(5), real(*a))[1]
    service.do_start({"track": "book", "count": 2, "bookId": book["id"]})
    for call in (lambda: service.do_start({"track": "book", "count": 2, "bookId": book["id"]}), lambda: service.do_book_delete({"id": book["id"]})):
        with pytest.raises(UserError):
            call()
    service.do_job_stop({})
    gate.set()
    done = wait(service)
    assert not done["error"] and not done["result"] and not service.store.data["sets"]


# ---------- the data ----------
def test_a_damaged_file_is_kept_and_the_rest_is_read(tmp_path):
    s = Store(tmp_path)
    s.add_set("t", {"track": "qudurat", "count": 1}, [{"id": "a", "skill": "x", "text": "t", "options": list("abcd"), "answer": 0}])
    s.data["sets"].append({"id": 5})
    s.save()
    t = Store(tmp_path)
    assert len(t.data["sets"]) == 1 and "تالف" in t.notice and len(list(tmp_path.glob("revisal-damaged-*"))) == 1
    assert not Store(tmp_path).notice
    s.path.write_text("{broken", encoding="utf-8")
    t = Store(tmp_path)
    assert t.data["sets"] == [] and "فارغة" in t.notice and any(p.read_text(encoding="utf-8") == "{broken" for p in tmp_path.glob("revisal-damaged-*"))


def test_backup(service, make_pdf, tmp_path):
    book = books.add(service.store, make_pdf([PAGE]))
    link(service)
    write(service, bookId=book["id"])
    target = tmp_path / "copy.revisal"
    backup.export(service.store, target)
    other = Store(tmp_path / "other")
    other.data["ai"] = [{"id": "groq", "model": "m"}]
    backup.restore(other, target)
    assert other.data["books"] == service.store.data["books"] and other.data["ai"] == [{"id": "groq", "model": "m"}]
    assert other.book_path(book["id"]).read_bytes() == service.store.book_path(book["id"]).read_bytes()
    assert other.checked_text(book["units"][0]["id"]) and sorted(p.name for p in other.folder.iterdir()) == ["books", "revisal.json", "texts"]
    import zipfile
    for name, content in (("revisal.json", "{}"), ("x.txt", "x"), ("books/../../evil.pdf", "x")):
        with zipfile.ZipFile(target, "w") as z:
            z.writestr(name, content)
            if name != "revisal.json":
                z.writestr("revisal.json", '{"books": []}')
        with pytest.raises(UserError, match="ليس هذا"):
            backup.restore(other, target)
    target.write_text("no")
    with pytest.raises(UserError):
        backup.restore(other, target)
    assert len(other.data["books"]) == 1


# ---------- the local server ----------
def test_the_server_answers_its_own_page_only(service):
    web = server.build(service, "secret", 0)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{web.server_address[1]}"

    def ask(path, data=None, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, data, {k.replace("_", "-"): v for k, v in headers.items()}), timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    try:
        assert ask("/")[0] == 200 and b"secret" in ask("/")[1]
        assert ask("/", Host="evil.example")[0] == 403
        assert ask("/api/state", b"{}")[0] == 403 and ask("/api/state", b"{}", x_rd="wrong")[0] == 403
        assert json.loads(ask("/api/state", b"{}", x_rd="secret")[1])["banks"]["qudurat"]["total"] == 4007
        assert ask("/api/nothing", b"{}", x_rd="secret")[0] == 404 and ask("/api/start", b"{}", x_rd="secret")[0] == 400
        assert ask("/static/logo.png")[0] == 200
        for path in ("/static/../rd/keys.py", "/static/..%2f..%2fmain.py", "/bank/qudurat.json", "/rd/keys.py", "/static/"):
            assert ask(path)[0] == 404, path
    finally:
        web.shutdown()
        web.server_close()


def test_support_opens_the_page_in_the_browser(service):
    from rd.paths import REPO, VERSION
    opened = []
    service.open_url = opened.append
    service.do_open({"what": "support"})
    service.do_open({})
    assert opened[0].startswith(f"https://ibnkabed-support.pages.dev/?app=revisal-desktop&v={VERSION}&os=") and opened[1] == REPO
