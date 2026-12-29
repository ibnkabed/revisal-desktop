"""The student's records in one JSON file, one lock, atomic writes; beside it books/<id>.pdf and texts/: <unit>.pages.txt
(a unit's text with every page checked), <unit>.txt (one that misses pages, for «اشرح لي» only) and <book>-p<page>.txt (a page
Gemini transcribed, kept because reading it again costs the student a call)."""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .errors import UserError
from .rules import new_id, record

log = logging.getLogger("rd.store")

KEPT_SETS = 200
UNIT_PAGES = 30         # pages per unit: enough for a unit, small enough for every provider


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def empty() -> dict:
    return {"format": 1, "books": [], "sets": [], "seen": {}, "explanations": {}, "ai": [], "settings": {"explainEach": True, "autostart": False}, "prefs": {}}


def check_range(a, b, pages: int) -> tuple[int, int]:
    try:
        a, b = int(a), int(b)
    except (TypeError, ValueError):
        raise UserError("اكتب رقم الصفحة الأولى والأخيرة") from None
    if not 1 <= a <= b <= pages:
        raise UserError(f"الصفحات من 1 إلى {pages}، والأولى قبل الأخيرة")
    if b - a + 1 > UNIT_PAGES:
        raise UserError(f"الوحدة {UNIT_PAGES} صفحة على الأكثر")
    return a, b


def _good_book(b) -> bool:
    return (isinstance(b, dict) and all(isinstance(b.get(k), str) for k in ("id", "name", "addedAt")) and isinstance(b.get("pages"), int)
            and isinstance(b.get("units"), list) and all(isinstance(u, dict) and u.get("id") and isinstance(u.get("from"), int)
                                                         and isinstance(u.get("to"), int) for u in b["units"]))


def _good_set(s) -> bool:
    return (isinstance(s, dict) and all(isinstance(s.get(k), str) for k in ("id", "title", "createdAt")) and isinstance(s.get("source"), dict)
            and isinstance(s["source"].get("track"), str) and isinstance(s.get("questions"), list) and isinstance(s.get("choices"), list)
            and len(s["questions"]) == len(s["choices"]) > 0
            and all(isinstance(q, dict) and isinstance(q.get("options"), list) and len(q["options"]) == 4 and q.get("answer") in (0, 1, 2, 3)
                    and "text" in q and "id" in q for q in s["questions"]))


def readable(saved: dict) -> tuple[dict, bool]:
    """(the records that can be read, whether some could not): one damaged record does not take the others with it."""
    data, lost = empty(), False
    for key, blank in data.items():
        if key in saved and isinstance(saved[key], type(blank)):
            data[key] = saved[key] if key != "settings" else {**blank, **saved[key]}
    for key, good in (("books", _good_book), ("sets", _good_set)):
        kept = [r for r in data[key] if good(r)]
        lost = lost or len(kept) < len(data[key]) or (key in saved and not isinstance(saved[key], list))
        data[key] = kept
    for b in data["books"]:
        b.setdefault("subject", ""), b.setdefault("grade", ""), b.setdefault("size", 0)
        for u in b["units"]:
            u.setdefault("name", ""), u.setdefault("skills", []), u.setdefault("asked", {}), u.setdefault("stems", [])
    return data, lost


class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.path = self.folder / "revisal.json"
        self.lock = threading.RLock()
        self.notice = ""            # what the student must know about their data, until they close it
        self.load()

    # ---------- the file ----------
    def load(self) -> None:
        with self.lock:
            for name in ("books", "texts"):
                (self.folder / name).mkdir(parents=True, exist_ok=True)
            for leftover in (self.folder / "books").glob("*.part"):
                leftover.unlink(missing_ok=True)
            self.data = empty()
            if not self.path.exists():
                return
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(saved, dict):
                    raise ValueError("not an object")
            except (OSError, ValueError):
                log.exception("the data file cannot be read")
                saved = None
            if saved is not None:
                self.data, lost = readable(saved)
                if not lost:
                    return
            # a file that cannot be read whole is kept beside the new one, never written over
            kept = self.folder / f"revisal-damaged-{int(time.time() * 1000)}.json"
            try:
                shutil.copyfile(self.path, kept)
                copied = True
            except OSError:
                copied = False
            self.notice = ("ملف بياناتك تالف" + ("، فبدأ البرنامج ببيانات فارغة." if saved is None else " في جزء منه، فلم يُقرأ ذلك الجزء.")
                           + (" وبقيت نسخة من الملف التالف في مجلد البيانات." if copied else "")
                           + " إن كانت عندك نسخة احتياطية فاستعدها من الإعدادات.")
            if copied:
                self.save()

    def save(self) -> None:
        with self.lock:
            tmp = self.path.with_name(f"revisal.{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8", newline="\n")
                for attempt in range(12):
                    try:
                        os.replace(tmp, self.path)
                        return
                    except PermissionError:          # a virus scanner or a backup may hold the file for a moment
                        time.sleep(0.05 * (attempt + 1))
                os.replace(tmp, self.path)
            except OSError:
                log.exception("save")
                tmp.unlink(missing_ok=True)
                self.notice = "تعذّر حفظ بياناتك. تحقق من المساحة الفارغة في القرص، ثم أعد ما فعلته."

    @property
    def settings(self) -> dict:
        return self.data["settings"]

    # ---------- books and units ----------
    def book(self, bid) -> dict | None:
        return next((b for b in self.data["books"] if b["id"] == bid), None)

    def need_book(self, bid) -> dict:
        book = self.book(bid)
        if not book:
            raise UserError("الكتاب غير موجود")
        return book

    def book_path(self, bid: str) -> Path:
        return self.folder / "books" / f"{bid}.pdf"

    def add_book(self, bid: str, name: str, pages: int, size: int) -> dict:
        book = {"id": bid, "name": name, "subject": "", "grade": "", "pages": pages, "size": size, "addedAt": now_iso(), "units": []}
        if pages <= UNIT_PAGES:
            book["units"].append(self._new_unit("الملف كله", 1, pages))
        with self.lock:
            self.data["books"].insert(0, book)
            self.save()
        return book

    def update_book(self, bid: str, name: str, subject: str, grade: str) -> None:
        with self.lock:
            book = self.need_book(bid)
            book["name"] = name.strip()[:80] or book["name"]
            book["subject"], book["grade"] = subject.strip()[:60], grade.strip()[:40]
            self.save()

    def delete_book(self, bid: str) -> None:
        with self.lock:
            book = self.need_book(bid)
            for u in book["units"]:
                self._forget_text(u["id"])
            for page in (self.folder / "texts").glob(f"{bid}-p*.txt"):
                page.unlink(missing_ok=True)
            self.data["books"].remove(book)
            self.save()
            self.book_path(bid).unlink(missing_ok=True)

    @staticmethod
    def _new_unit(name: str, a: int, b: int) -> dict:
        return {"id": new_id(), "name": name, "from": a, "to": b, "skills": [], "asked": {}, "stems": []}

    def save_unit(self, bid: str, uid: str, name: str, a, b) -> str:
        """A new unit, or its new name and pages. Changed pages forget its text and skills: they belonged to the old pages."""
        with self.lock:
            book = self.need_book(bid)
            a, b = check_range(a, b, book["pages"])
            unit = next((u for u in book["units"] if u["id"] == uid), None)
            if uid and not unit:
                raise UserError("الوحدة غير موجودة")
            name = name.strip()[:60]
            if not unit:
                unit = self._new_unit(name or f"الوحدة {len(book['units']) + 1}", a, b)
                book["units"].append(unit)
            else:
                unit["name"] = name or unit["name"]
                if (unit["from"], unit["to"]) != (a, b):
                    unit.update({"from": a, "to": b, "skills": [], "asked": {}})
                    self._forget_text(uid)
            self.save()
            return unit["id"]

    def delete_unit(self, bid: str, uid: str) -> None:
        with self.lock:
            book = self.need_book(bid)
            book["units"] = [u for u in book["units"] if u["id"] != uid]
            self._forget_text(uid)
            self.save()

    def unit_now(self, bid: str, unit: dict) -> dict | None:
        """The unit as it is now; None when it was deleted, or its pages changed, since `unit` was read."""
        book = self.book(bid)
        return next((u for u in book["units"] if (u["id"], u["from"], u["to"]) == (unit["id"], unit["from"], unit["to"])), None) if book else None

    def record_skills(self, bid: str, unit: dict, skills: list[str]) -> None:
        with self.lock:
            now = self.unit_now(bid, unit)
            if now:
                now["skills"] = skills
                self.save()

    def record_asked(self, bid: str, unit: dict, questions: list[dict]) -> None:
        with self.lock:
            now = self.unit_now(bid, unit)
            if now:
                record(questions, now)
                self.save()

    # ---------- texts ----------
    def _text(self, name: str) -> Path:
        return self.folder / "texts" / name

    def _read(self, name: str) -> str | None:
        try:
            return self._text(name).read_text(encoding="utf-8")
        except (OSError, ValueError):
            return None

    def _write(self, name: str, text: str) -> None:
        try:
            self._text(name).write_text(text, encoding="utf-8", newline="\n")
        except OSError:
            log.exception("text %s", name)      # it is only read again next time

    def _forget_text(self, uid: str) -> None:
        self._text(f"{uid}.pages.txt").unlink(missing_ok=True)
        self._text(f"{uid}.txt").unlink(missing_ok=True)

    def checked_text(self, uid: str) -> str | None:
        return self._read(f"{uid}.pages.txt")

    def unit_text(self, uid: str) -> str:
        """The unit's text, for «اشرح لي»."""
        return self.checked_text(uid) or self._read(f"{uid}.txt") or ""

    def save_unit_text(self, bid: str, unit: dict, text: str, complete: bool) -> None:
        """A text that misses pages serves «اشرح لي» only, and the next review reads again."""
        with self.lock:
            now = self.unit_now(bid, unit)
            if not now:
                return
            if not complete:
                self._write(f"{unit['id']}.txt", text)
                return
            old = self._read(f"{unit['id']}.txt")
            self._write(f"{unit['id']}.pages.txt", text)
            self._text(f"{unit['id']}.txt").unlink(missing_ok=True)
            if old is not None and len(text) > len(old) * 1.2:      # skills listed from a text that missed pages are listed again
                now["skills"], now["asked"] = [], {}
                self.save()

    def page_text(self, bid: str, page: int) -> str | None:
        return self._read(f"{bid}-p{page}.txt")

    def save_page_text(self, bid: str, page: int, text: str) -> None:
        with self.lock:
            if self.book(bid):
                self._write(f"{bid}-p{page}.txt", text)

    # ---------- reviews ----------
    def set(self, sid) -> dict:
        found = next((s for s in self.data["sets"] if s["id"] == sid), None)
        if not found:
            raise UserError("الاختبار غير موجود")
        return found

    def history(self, track: str, bid: str | None = None) -> list[dict]:
        """Newest first: a track's reviews, or one book's."""
        return [s for s in reversed(self.data["sets"]) if s["source"]["track"] == track and (bid is None or s["source"].get("bookId") == bid)]

    def add_set(self, title: str, source: dict, questions: list[dict], unit_id: str = "", note: str = "") -> dict:
        made = {"id": new_id(), "title": title, "source": source, "createdAt": now_iso(), "finishedAt": "", "unitId": unit_id, "note": note,
                "questions": questions, "choices": [None] * len(questions)}
        with self.lock:
            self.data["sets"] = (self.data["sets"] + [made])[-KEPT_SETS:]
            self.save()
        return made

    def choose(self, sid: str, index, option) -> None:
        with self.lock:
            s = self.set(sid)
            if not (isinstance(index, int) and 0 <= index < len(s["choices"]) and option in (0, 1, 2, 3)):
                raise UserError("اختيار غير صالح")
            if s["choices"][index] is None and not s["finishedAt"]:
                s["choices"][index] = option
                self.save()

    def finish(self, sid: str) -> None:
        with self.lock:
            s = self.set(sid)
            if not s["finishedAt"]:
                s["finishedAt"] = now_iso()
                self.save()

    def delete_set(self, sid: str) -> None:
        with self.lock:
            self.data["sets"].remove(self.set(sid))
            self.save()

    # ---------- the banks and the explanations ----------
    def seen(self, track: str) -> set[str]:
        return set(self.data["seen"].get(track) or [])

    def set_seen(self, track: str, ids: set[str]) -> None:
        with self.lock:
            self.data["seen"][track] = sorted(ids)

    def save_explanation(self, key: str, text: str) -> None:
        with self.lock:
            self.data["explanations"][key] = text
            self.save()
