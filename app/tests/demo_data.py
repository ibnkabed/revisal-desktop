"""Invented reviews, a book and explanations: for the pictures of the window and the cloud checks. No provider is called."""
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rd import books, rules
from rd.paths import FONTS

SKILLS = ["تركيب الخلية", "الانقسام المتساوي", "الانقسام المنصف", "الوراثة المندلية", "الطفرات"]
BOOK = [
    ("تركيب الخلية", "أي عضية تنتج معظم الطاقة التي تحتاجها الخلية؟", ["الميتوكندريا", "الرايبوسوم", "جهاز جولجي", "الليسوسوم"]),
    ("الانقسام المتساوي", "في أي طور تصطف الكروموسومات على خط استواء الخلية؟", ["الطور الاستوائي", "الطور التمهيدي", "الطور الانفصالي", "الطور النهائي"]),
    ("الانقسام المنصف", "كم خلية تنتج من انقسام منصف لخلية واحدة؟", ["أربع خلايا", "خليتان", "ثماني خلايا", "ثلاث خلايا"]),
    ("الوراثة المندلية", "ما نسبة الصفة السائدة في الجيل الثاني عند تزاوج فردين هجينين لصفة واحدة؟", ["3 إلى 1", "1 إلى 1", "9 إلى 1", "2 إلى 1"]),
    ("الطفرات", "ماذا تسمى إضافة قاعدة نيتروجينية تغيّر قراءة كل ما بعدها؟", ["طفرة إزاحة", "طفرة صامتة", "طفرة استبدال", "طفرة كروموسومية"]),
]
EXPLAINED = "qd-1b035b9658"
EXPLANATION = "الفكرة: العلاقة هي أداة يحملها صاحبها ويستعملها في عمله.\n\nالقاضي يستعمل المطرقة في مجلسه، والراعي يستعمل العصا في رعيه، فالعلاقة نفسها.\n\nأما التاج فيلبسه الملك رمزًا لمكانته، ولا يعمل به."


def pdf(path: Path, pages: int = 24) -> Path:
    from fpdf import FPDF
    doc = FPDF()
    doc.add_font("Plex", fname=str(FONTS / "IBMPlexSansArabic-Regular.ttf"))
    doc.set_font("Plex", size=13)
    for i in range(pages):
        doc.add_page()
        doc.multi_cell(0, 9, f"صفحة {i + 1}\n" + "الخلية هي الوحدة الأساسية في بناء الكائنات الحية، وتنقسم لتنمو الأنسجة وتتجدد. " * 8)
    doc.output(str(path))
    return path


def fill(service, folder: Path) -> None:
    rng, store, now = random.Random(4), service.store, datetime.now(timezone.utc)
    ids = []
    for track, section, count, good, days in (("qudurat", "verbal", 20, .55, 12), ("tahsili", "physics", 10, .5, 9), ("tahsili", "", 30, .7, 6), ("qudurat", "", 30, .74, 4),
                                              ("tahsili", "chemistry", 20, .85, 2), ("qudurat", "quant", 15, .87, 1)):
        ids.append((service.do_start({"track": track, "section": section, "count": count})["id"], good, days))
    biology = books.add(store, pdf(folder / "الأحياء 3.pdf"))
    store.update_book(biology["id"], "الأحياء 3", "الأحياء", "الثالث الثانوي")
    biology["units"].clear()
    uid = store.save_unit(biology["id"], "", "الخلية والوراثة", 1, 14)
    unit = next(u for u in biology["units"] if u["id"] == uid)
    store.save_unit(biology["id"], "", "التنوع", 15, 24)
    store.record_skills(biology["id"], unit, SKILLS)
    chemistry = books.add(store, pdf(folder / "ملخص الكيمياء.pdf", 9))
    biology["size"], biology["pages"], chemistry["size"] = 298_400_000, 412, 3_900_000        # what the page shows, not what is on the disk
    questions = rules.balance([{"id": rules.new_id(), "skill": s, "text": t, "options": o, "answer": 0} for s, t, o in BOOK], rng)
    source = {"track": "book", "bookId": biology["id"], "unitId": uid, "count": 5, "weak": False}
    ids.append((store.add_set("الأحياء 3 · الخلية والوراثة", source, questions, uid)["id"], .8, 0))
    store.record_asked(biology["id"], unit, questions)
    for sid, good, days in ids:
        s = store.set(sid)
        s["choices"] = [q["answer"] if rng.random() < good else (q["answer"] + rng.randint(1, 3)) % 4 for q in s["questions"]]
        begun = now - timedelta(days=days, minutes=rng.randint(9, 24))
        s["createdAt"], s["finishedAt"] = begun.isoformat(), (begun + timedelta(minutes=rng.randint(6, 9))).isoformat()
    store.save()
