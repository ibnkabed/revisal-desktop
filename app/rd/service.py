"""What the window can ask for: every do_<command> takes the page's JSON and returns JSON."""
from __future__ import annotations

import logging
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from . import ai as ai_module, backup, bank, books, maker, rules, skills
from .errors import Cancelled, UserError
from .paths import BANK, REPO, SUPPORT, TITLE, VERSION

log = logging.getLogger("rd.service")

UNEXPECTED = "خطأ غير متوقع. أعد المحاولة."
MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg"}
TRACKS = ("qudurat", "tahsili", "book")


class Job:
    """The one long piece of work at a time: writing questions, copying a book, a backup."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"kind": "", "running": False, "line": "", "percent": None, "error": "", "result": "", "n": 0}
        self.cancelled = False

    def start(self, kind: str, line: str, work) -> None:
        with self.lock:
            if self.state["running"]:
                raise UserError("عمل آخر يجري الآن، انتظر انتهاءه")
            self.cancelled = False
            self.state = {"kind": kind, "running": True, "line": line, "percent": None, "error": "", "result": "", "n": self.state["n"] + 1}
        threading.Thread(target=self._run, args=(work,), name="job", daemon=True).start()

    def _run(self, work) -> None:
        error, result = "", ""
        try:
            result = work() or ""
        except UserError as e:
            error = str(e)
        except Cancelled:
            error = ""
        except Exception:  # noqa: BLE001
            log.exception("job %s", self.state["kind"])
            error = UNEXPECTED
        self.state = {**self.state, "running": False, "error": error, "result": result}

    def say(self, line: str) -> None:
        if self.cancelled:
            raise Cancelled
        self.state["line"] = line

    def percent(self, n: int) -> None:
        if self.cancelled:
            raise Cancelled
        self.state["percent"] = n


class Service:
    def __init__(self, store, ai=None):
        self.store = store
        self.ai = ai or ai_module.AI(store)
        self.job = Job()
        self.window = None                          # the flyout, or the Mac window
        self.autostart = None                       # writes the start with Windows; None where there is none
        self.open_url = webbrowser.open

    # ---------- the window ----------
    def do_show(self, _):
        if self.window:
            self.window.show()
        return {"ok": True}

    def do_hide(self, _):
        if self.window:
            self.window.hide()
        return {"ok": True}

    def do_quit(self, _):
        if self.window:
            threading.Timer(0.2, self.window.quit).start()
        return {"ok": True}

    def do_open(self, body):
        """Only this app's own addresses are opened: a provider's key page, the support page and the project's page."""
        p = ai_module.provider(body.get("provider"))
        self.open_url(p["keyUrl"] if p else SUPPORT if body.get("what") == "support" else REPO)
        return {"ok": True}

    def do_state(self, _):
        s = self.store
        with s.lock:
            tracks = {}
            for track, name in bank.TRACKS.items():
                file, seen = bank.load(track), s.seen(track)
                sections = []
                for section in file["sections"]:
                    ids = [q["id"] for q in file["questions"] if q["section"] == section["id"]]
                    sections.append({**section, "total": len(ids), "seen": sum(i in seen for i in ids)})
                tracks[track] = {"name": name, "total": len(file["questions"]), "sections": sections}
            return {
                "version": VERSION, "title": TITLE, "banks": tracks, "settings": s.settings, "prefs": s.data["prefs"], "notice": s.notice,
                "canAutostart": self.autostart is not None, "job": self.job.state, "ai": self.ai.view(),
                "limits": {"bank": rules.BANK_MAX, "book": rules.BOOK_MAX, "unit": 30, "pass": skills.PASS},
                "books": [{**{k: b[k] for k in ("id", "name", "subject", "grade", "pages", "size")},
                           "units": [{k: u[k] for k in ("id", "name", "from", "to", "skills", "asked")} for u in b["units"]]} for b in s.data["books"]],
                "sets": [self._brief(x) for x in reversed(s.data["sets"])],
            }

    @staticmethod
    def _brief(s: dict) -> dict:
        return {"id": s["id"], "title": s["title"], "track": s["source"]["track"], "bookId": s["source"].get("bookId") or "", "createdAt": s["createdAt"],
                "done": bool(s.get("finishedAt")), "count": len(s["questions"]), "answered": sum(c is not None for c in s["choices"]),
                "right": sum(c == q["answer"] for c, q in zip(s["choices"], s["questions"]))}

    def do_notice(self, _):
        self.store.notice = ""
        return {"ok": True}

    def do_job(self, _):
        return {**self.job.state, "notice": self.store.notice}

    def do_job_stop(self, _):
        self.job.cancelled = True
        return {"ok": True}

    # ---------- reviews ----------
    def _source(self, body: dict) -> dict:
        track, count = body.get("track"), rules.whole(body.get("count"))
        if track not in TRACKS or count is None:
            raise UserError("طلب غير صالح")
        source = {"track": track, "count": count, "weak": bool(body.get("weak"))}
        if track == "book":
            source.update(bookId=str(body.get("bookId") or ""), unitId=str(body.get("unitId") or ""))
        else:
            source["section"] = str(body.get("section") or "")
        return source

    def _start(self, source: dict) -> dict:
        if source["track"] != "book":
            return {"id": maker.from_bank(self.store, source)["id"]}
        self.job.start("write", "أبدأ…", lambda: maker.from_book(self.store, self.ai, source, self.job.say)["id"])
        return {"job": True}

    def do_start(self, body):
        source = self._source(body)
        with self.store.lock:
            self.store.data["prefs"][source["track"]] = {k: source[k] for k in ("count", "section", "bookId", "unitId") if k in source}
            self.store.save()
        return self._start(source)

    def do_refresh(self, body):
        """New questions from the same place as this review's."""
        return self._start(dict(self.store.set(body.get("id"))["source"]))

    def do_set(self, body):
        s = self.store.set(body.get("id"))
        minutes = None
        if s.get("finishedAt"):
            try:
                spent = datetime.fromisoformat(s["finishedAt"].replace("Z", "+00:00")) - datetime.fromisoformat(s["createdAt"].replace("Z", "+00:00"))
                minutes = max(1, round(spent.total_seconds() / 60))
            except ValueError:
                pass
        said = self.store.data["explanations"]
        return {**{k: s.get(k) for k in ("id", "title", "choices", "note", "questions")}, "track": s["source"]["track"], "done": bool(s.get("finishedAt")),
                "minutes": minutes if minutes is not None and minutes <= 180 else None,         # longer: it was left and taken up again
                "explanations": [said.get(rules.explanation_key(q, c), "") if c is not None or s.get("finishedAt") else ""
                                 for q, c in zip(s["questions"], s["choices"])]}

    def do_choose(self, body):
        self.store.choose(body.get("id"), body.get("index"), body.get("option"))
        return {"ok": True}

    def do_finish(self, body):
        self.store.finish(body.get("id"))
        return {"ok": True}

    def do_retry(self, body):
        """The missed questions again, with their options in a new order."""
        s = self.store.set(body.get("id"))
        missed = [q for q, c in zip(s["questions"], s["choices"]) if c != q["answer"]]
        if not missed:
            raise UserError("لا أخطاء في هذا الاختبار")
        title = s["title"] if s["title"].endswith(rules.RETRY) else s["title"] + rules.RETRY
        return {"id": self.store.add_set(title, dict(s["source"]), rules.balance(missed), s.get("unitId") or "", s.get("note") or "")["id"]}

    def do_delete_set(self, body):
        self.store.delete_set(body.get("id"))
        return {"ok": True}

    def do_explain(self, body):
        s, index = self.store.set(body.get("id")), body.get("index")
        if not isinstance(index, int) or not 0 <= index < len(s["questions"]):
            raise UserError("طلب غير صالح")
        q, chosen = s["questions"][index], s["choices"][index]
        key = rules.explanation_key(q, chosen)
        saved = self.store.data["explanations"].get(key)
        if saved:
            return {"text": saved}
        if not self.ai.linked:
            raise UserError("الشرح يكتبه الذكاء الاصطناعي بمفتاحك المجاني: اربط مزوّدًا من الإعدادات، وGemini يكفي.")
        picture = BANK / "images" / Path(q["image"]).name if q.get("image") else None
        picture = picture if picture and picture.exists() else None
        messages = rules.explain_messages(q, chosen, s["source"]["track"], picture is not None,
                                          self.store.unit_text(s["unitId"]) if s.get("unitId") else "")
        if picture:
            reply = self.ai.gemini([picture.read_bytes()], MIME.get(picture.suffix.lower(), "image/jpeg"), "\n\n".join(m["content"] for m in messages),
                                   "في هذا السؤال شكل يراه Gemini وحده: اربط Gemini من الإعدادات ليشرحه.")
        else:
            reply, _ = self.ai.chat(messages, json_mode=False, temperature=0.3)
        text = rules.clean_explanation(reply)
        if not text:
            raise UserError("لم يصل شرح. جرّب مرة أخرى.")
        self.store.save_explanation(key, text)
        return {"text": text}

    def do_skills(self, body):
        track, bid = body.get("track"), body.get("bookId") or None
        if track not in TRACKS:
            raise UserError("طلب غير صالح")
        stats = skills.of(self.store.history(track, bid if track == "book" else None))
        if track == "book":
            book = self.store.book(bid) or {"units": []}
            places = {u["id"]: u["name"] for u in book["units"]}
            still = {(u["id"], s) for u in book["units"] for s in u["skills"]}
            for s in stats:
                s["canReview"] = s["weak"] and (s["place"], s["skill"]) in still
        else:
            places = {s["id"]: s["name"] for s in bank.load(track)["sections"]}
        return {"skills": [{**s, "placeName": places.get(s["place"], "وحدة محذوفة" if track == "book" else "")} for s in stats]}

    # ---------- books ----------
    def do_book_add(self, _):
        picked = self.window.pick("pdf") if self.window else None
        if not picked:
            return {"job": False}
        self.job.start("copy", "أنسخ الملف كاملًا…", lambda: books.add(self.store, Path(picked), self.job.percent)["id"])
        return {"job": True}

    def do_book_save(self, body):
        self.store.update_book(body.get("id"), *(str(body.get(k) or "") for k in ("name", "subject", "grade")))
        return {"ok": True}

    def do_book_delete(self, body):
        self._idle()
        self.store.delete_book(body.get("id"))
        return {"ok": True}

    def do_unit_save(self, body):
        return {"id": self.store.save_unit(body.get("bookId"), str(body.get("id") or ""), str(body.get("name") or ""),
                                           rules.whole(body.get("from")), rules.whole(body.get("to")))}

    def do_unit_delete(self, body):
        self._idle()
        self.store.delete_unit(body.get("bookId"), body.get("id"))
        return {"ok": True}

    def _idle(self) -> None:
        if self.job.state["running"]:
            raise UserError("عمل آخر يجري الآن، انتظر انتهاءه")

    # ---------- settings ----------
    def do_settings(self, body):
        with self.store.lock:
            for key in ("explainEach", "autostart"):
                if isinstance(body.get(key), bool):
                    self.store.settings[key] = body[key]
            self.store.save()
        if self.autostart and "autostart" in body:
            wanted = self.store.settings["autostart"]
            if self.autostart(wanted) is False and wanted:
                with self.store.lock:
                    self.store.settings["autostart"] = False
                    self.store.save()
                raise UserError("أوقفته من إعدادات Windows. شغّله من هناك: التطبيقات، ثم بدء التشغيل")
        return {"ok": True}

    def do_ai_link(self, body):
        return {"model": self.ai.link(body.get("id"), body.get("key"))}

    def do_ai_unlink(self, body):
        self.ai.unlink(body.get("id"))
        return {"ok": True}

    def do_backup(self, _):
        target = self.window.save(f"Revisal-Desktop-{time.strftime('%Y-%m-%d')}.revisal") if self.window else None
        if not target:
            return {"job": False}

        def work():
            backup.export(self.store, Path(target), self.job.percent)
            return "حُفظت النسخة الاحتياطية"
        self.job.start("backup", "أحفظ نسخة من بياناتك…", work)
        return {"job": True}

    def do_restore(self, _):
        picked = self.window.pick("backup") if self.window else None
        if not picked:
            return {"job": False}

        def work():
            backup.restore(self.store, Path(picked), self.job.percent)
            return "استُعيدت النسخة الاحتياطية"
        self.job.start("restore", "أستعيد النسخة الاحتياطية…", work)
        return {"job": True}
