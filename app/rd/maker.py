"""Makes a review from its source: a bank (drawn on this computer, no internet) or a unit of the student's book.

A unit: its text (read once and kept; scanned pages are transcribed by Gemini) -> its skills (listed once by the AI) -> the
least-asked skills -> one question per skill -> the checks of rules.clean -> a second linked provider looks at the answers,
and the faulty ones are written again -> the answer letters are balanced -> the unit remembers what was asked.
"""
from __future__ import annotations

import random

from . import bank, books, rules, skills
from .errors import AIError, UserError

WEAK = " · مهاراتي الضعيفة"


def from_bank(store, source: dict) -> dict:
    track = source["track"]
    file, section = bank.load(track), source.get("section") or ""
    pool = bank.pool(file, section)
    if not pool:
        raise UserError("القسم غير موجود")
    count, weak = min(max(source["count"], rules.MIN_COUNT), rules.BANK_MAX), frozenset()
    if source.get("weak"):
        weak = frozenset((s["place"], s["skill"]) for s in skills.of(store.history(track)) if s["weak"])
        if not weak:
            raise UserError(f"لا مهارة عندك دون {skills.PASS}٪ الآن")
    with store.lock:
        drawn, seen = bank.draw(pool, count, store.seen(track), weak)
        store.set_seen(track, seen)
        name = next((s["name"] for s in file["sections"] if s["id"] == section), "الكل")
        questions = [{k: q[k] for k in ("id", "skill", "text", "options", "answer", "section", "image") if q.get(k) is not None} for q in rules.balance(drawn)]
        return store.add_set(bank.TRACKS[track] + (WEAK if weak else f" · {name}"), {**source, "count": count}, questions)


def unit_text(store, book: dict, unit: dict, transcribe, say) -> tuple[str, str]:
    """The unit's text, read once and kept, and a note for the student when some pages could not be read. Each page Gemini
    transcribes is kept, so it is never paid for twice."""
    kept = store.checked_text(unit["id"])
    if kept:
        return kept, ""
    say("أقرأ صفحات الوحدة…")
    path, a = store.book_path(book["id"]), unit["from"]
    texts = books.pages_text(path, a, unit["to"])
    unread, todo = books.unread_pages(texts), []
    for i in unread:
        saved = store.page_text(book["id"], a + i)
        if saved is None:
            todo.append(i)
        else:
            texts[i] = saved
    left, note = list(todo), ""
    try:
        for at in range(0, len(todo), books.IMAGES_PER_CALL):
            part = todo[at:at + books.IMAGES_PER_CALL]
            numbers = [a + i for i in part]
            say(f"يقرأ Gemini الصفحات المصوّرة: {books.page_list(numbers)}…")
            reply = transcribe(books.page_images(path, numbers))
            pages = rules.split_pages(reply, len(part))
            if pages is None:
                texts[part[0]] = reply.replace(rules.PAGE_MARK, "")
            else:
                for i, page in zip(part, pages):
                    texts[i] = page
                    store.save_page_text(book["id"], a + i, page)
            left = [i for i in left if i not in part]
    except AIError as error:
        # most of the unit is missing: no questions from the little that is left
        if sum(len(books.tidy(texts[i])) < books.EMPTY_PAGE for i in left) * 2 > len(texts):
            raise
        note = f"لم تدخل في هذه الأسئلة صفحات بلا نص مقروء: {books.page_list([a + i for i in left])}. {error}"
    text = books.tidy("\n".join(texts))[:rules.MAX_TEXT]
    if len(text) < (200 if unread else 60):
        raise UserError("لم يُستخرج نص كافٍ من صفحات هذه الوحدة")
    store.save_unit_text(book["id"], unit, text, complete=not note)
    return text, note


def _write_round(ai, book: dict, unit: dict, wanted: list[str], text: str, have: list[dict]) -> tuple[list[dict], str]:
    """One writing call: the questions that pass the checks and are not repeats, at most one per wanted skill."""
    avoid = unit["stems"] + [rules.norm(q["text"]) for q in have]
    reply, writer = ai.chat(rules.write_messages(book["subject"], wanted, text, avoid, book["grade"]), temperature=0.7)
    raws, seen, out = rules.parse_json(reply).get("questions"), set(avoid), []
    for i, raw in enumerate(raws if isinstance(raws, list) else []):
        q = rules.clean(raw, unit["skills"], wanted[min(i, len(wanted) - 1)])
        if q and rules.norm(q["text"]) not in seen and len(out) < len(wanted):
            seen.add(rules.norm(q["text"]))
            out.append(q)
    return out, writer


def from_book(store, ai, source: dict, say) -> dict:
    book = store.need_book(source.get("bookId"))
    if not book["units"]:
        raise UserError("أضف وحدة واحدة على الأقل بصفحاتها")
    if not ai.linked:
        raise AIError("اربط مزوّد ذكاء اصطناعي من الإعدادات أولًا: Gemini مجاني ويكفي")
    count = min(max(source["count"], rules.MIN_COUNT), rules.BOOK_MAX)
    source = {**source, "count": count}
    if source.get("unitId"):
        unit = next((u for u in book["units"] if u["id"] == source["unitId"]), None)
        if not unit:
            raise UserError("الوحدة غير موجودة")
    else:
        unit = random.choice(book["units"])
        say(f"الوحدة المختارة: {unit['name']}")

    text, note = unit_text(store, book, dict(unit), lambda images: ai.gemini(
        images, "image/jpeg", rules.TRANSCRIBE, "هذه الصفحات صور لا نص فيها، ويقرؤها Gemini وحده: اربط Gemini من الإعدادات."), say)
    now = store.unit_now(book["id"], unit)
    if not now:
        raise UserError("تغيّرت الوحدة أثناء قراءتها. ابدأ من جديد.")
    unit, lang = {**now, "stems": list(now["stems"])}, rules.language(text)

    if not unit["skills"]:
        say("أستخرج أقسام الوحدة ومهاراتها…")
        reply, _ = ai.chat(rules.skills_messages(book["subject"], text, lang, book["grade"]), temperature=0.2)
        unit["skills"] = rules.parse_skills(reply) or ["فهم المحتوى" if lang == "ar" else "Understanding the content"]
        store.record_skills(book["id"], unit, unit["skills"])

    if source.get("weak"):
        wanted = skills.targets(skills.of(store.history("book", book["id"])), unit, count)
        if not wanted:
            raise UserError(f"لا مهارة دون {skills.PASS}٪ في هذه الوحدة الآن")
    else:
        wanted = rules.targets(unit["skills"], unit["asked"], count)
    items: list[dict] = []
    writer = ""
    for turn in range(3):
        need = wanted[len(items):]
        if not need:
            break
        say(f"أكتب {rules.count_word(len(need), rules.QUESTIONS)}…" if turn == 0 else "أكمل الأسئلة الناقصة…")
        more, by = _write_round(ai, book, unit, need, text, items)
        items, writer = items + more, writer or by

    if items and any(e["id"] != writer for e in ai.linked):
        say("مزوّد ثانٍ يراجع الإجابات…")
        try:
            reply, _ = ai.chat(rules.review_messages(text, items), temperature=0.1, exclude=(writer,))
            bad = rules.bad_numbers(reply, len(items))
            if bad:
                say(f"أعيد كتابة {rules.count_word(len(bad), rules.QUESTIONS)} لم تجتز المراجعة…")
                again, _ = _write_round(ai, book, unit, [items[i]["skill"] for i in bad], text, items)
                items = [q for i, q in enumerate(items) if i not in bad] + again
        except AIError:
            say("تعذّرت المراجعة الثانية، فبقيت الأسئلة كما كُتبت")
    if not items:
        raise UserError("لم يُكتب أي سؤال صالح. جرّب مرة أخرى أو مزوّدًا آخر.")
    items = rules.balance(items)
    store.record_asked(book["id"], unit, items)
    return store.add_set(f"{book['name']} · {unit['name']}" + (WEAK if source.get("weak") else ""), source, items, unit["id"], note)
