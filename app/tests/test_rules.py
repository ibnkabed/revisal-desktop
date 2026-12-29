"""The rules, on the same cases as the phone app's own check."""
import random

import pytest

from rd import books, rules


def q(i=0, options=None, answer=0, skill="s", **more):
    return {"id": f"q{i}", "skill": skill, "text": f"q{i}", "options": options or [f"r{i}", "w1", "w2", "w3"], "answer": answer, **more}


GOOD = {"skill": "المبني للمجهول", "text": "ما الفعل المبني للمجهول في الجملة؟", "options": ["كُتب", "كتب", "يكتب", "اكتب"], "answer": 0, "explanation": "شرح"}


def passes(text="سؤال صالح تمامًا؟", options=("أ1", "ب1", "ج1", "د1"), answer=0):
    return rules.clean({"skill": "x", "text": text, "options": list(options), "answer": answer}, ["x"], "x") is not None


def test_clean():
    made = rules.clean(GOOD, ["المبني للمجهول", "الفاعل"], "الفاعل")
    assert made["answer"] == 0 and made["skill"] == "المبني للمجهول" and "explanation" not in made
    letter = rules.clean({**GOOD, "skill": "غير مذكورة", "answer": "ب"}, ["Reading"], "Reading")
    assert letter["answer"] == 1 and letter["skill"] == "Reading"
    assert not passes(options=("أ", "ب", "ج", "جميع ما سبق"))
    assert not passes(options=("1", "2", "3"))
    assert not passes(options=("نعم", "نعم.", "لا", "ربما"))
    assert passes(options=(0, 1, 2, 3)) and passes(options=("−2", "2", "2.5", "25"))
    assert not passes(options=("صحيح", "خطأ", "ربما", "أحيانًا")) and not passes(options=("True", "False", "a", "b"))
    assert not passes(options=("1", "2", "3", "غير معروف")) and not passes(answer=4) and not passes(answer=True) and not passes(text="ما؟")
    assert rules.clean("text", [], "x") is None


@pytest.mark.parametrize("v, n", [(2, 2), ("3", 3), ("٣", 3), ("A", 0), ("d", 3), ("ج", 2), (4, None), ("", None), (None, None), (1.0, None), ("AB", None)])
def test_answer_index(v, n):
    assert rules.answer_index(v) == n


def test_a_question_that_needs_a_figure_is_refused():
    for t in ("الشكل يوضح خلية نباتية، ما الجزء المشار إليه؟", "ما الذي يبينه الرسم التالي؟", "في الشكل، ما اسم العضية؟", "What does the figure below show?"):
        assert not passes(t), t
    for t in ("في الشكل الرباعي، ما مجموع قياسات الزوايا؟", "فيم تتشابه الخليتان من حيث الشكل؟", "ما موقع الهيليوم في الجدول الدوري؟", "ما صفات الصورة في المرآة المستوية؟"):
        assert passes(t), t


def test_a_question_about_the_books_outline_is_refused():
    for t in ("ما هو موضوع الدرس الثاني في الفصل الثاني وفق الفهرس؟", "ما عنوان الوحدة الأولى؟", "ما اسم الوحدة الثالثة؟", "كم عدد دروس هذه الوحدة؟",
              "وفقًا للفهرس، ماذا يأتي بعد الخلية؟", "في أي درس نتعلم انقسام الخلايا؟", "What is the title of the second lesson?", "Which chapter is about cells?"):
        assert not passes(t), t
    for t in ("ما وحدة قياس القوة؟", "ما اسم الوحدة البنائية للبروتين؟", "في أي فصل تتساقط أوراق الأشجار؟", "ما الدرس المستفاد من القصة؟",
              "ما وظيفة الفهرس في قاعدة البيانات؟", "كم عدد فصول السنة؟", "What is the name of the unit of force?"):
        assert passes(t), t


def test_skills_and_targets():
    assert rules.parse_skills('```json\n{"skills":["القواعد","المفردات","القواعد ","","الفهم القرائي"]}\n```') == ["القواعد", "المفردات", "الفهم القرائي"]
    rng = random.Random(7)
    assert set(rules.targets(list("abcdef"), {"a": 2, "b": 2, "c": 0, "d": 1, "e": 0, "f": 1}, 2, rng)) == {"c", "e"}
    seven = rules.targets(["a", "b", "c"], {}, 7, rng)
    assert len(seven) == 7 and set(seven) == {"a", "b", "c"}
    unit = {"skills": [f"s{i}" for i in range(12)], "asked": {}, "stems": []}
    covered = set()
    for _ in range(3):
        t = rules.targets(unit["skills"], unit["asked"], 4, rng)
        covered |= set(t)
        rules.record([{"skill": s, "text": "q " + s} for s in t], unit)
    assert len(covered) == 12
    unit["stems"] = [f"old {i}" for i in range(rules.KEPT_STEMS)]
    rules.record([{"skill": "k", "text": "New?"}], unit)
    assert len(unit["stems"]) == rules.KEPT_STEMS and unit["stems"][-1] == "new" and unit["asked"]["k"] == 1


@pytest.mark.parametrize("seed", range(20))
def test_balance(seed):
    items = rules.balance([q(i) for i in range(10)], random.Random(seed))
    letters = [x["answer"] for x in items]
    counts = [letters.count(k) for k in range(4)]
    assert max(counts) - min(counts) <= 1 and not rules.has_triple_run(letters)
    assert all(x["options"][x["answer"]] == f"r{i}" for i, x in enumerate(items))
    mixed = [q(i) for i in range(8)]
    mixed.insert(3, q(9, list(rules.COMPARISON), 2))
    out = rules.balance(mixed, random.Random(seed))
    assert out[3] == mixed[3] and len({x["answer"] for x in out}) > 1


BANK_Q = {"id": "b", "skill": "التناظر", "text": "قلم : كتابة", "options": ["كتاب : مكتبة", "مقص : قص", "ورق : شجر", "معلم : طالب"], "answer": 1}


def test_explain():
    right = rules.explain_messages(BANK_Q, 1, "qudurat", True)
    wrong = rules.explain_messages(BANK_Q, 3, "qudurat", False)
    unit = rules.explain_messages(BANK_Q, None, "book", False, "نص الوحدة")
    assert "الإجابة الصحيحة: مقص : قص" in right[1]["content"] and "الصورة" in right[1]["content"] and "القدرات" in right[0]["content"]
    assert "اختيار الطالب" not in right[1]["content"] and "ابدأ باختياره" not in right[0]["content"]
    assert "اختيار الطالب، وهو خطأ: معلم : طالب" in wrong[1]["content"] and "ابدأ باختياره" in wrong[0]["content"] and "لا تغيّر الإجابة المعتمدة" in wrong[0]["content"]
    assert unit[1]["content"].endswith("نص الوحدة") and "الصورة" not in unit[1]["content"]
    turned = {**BANK_Q, "options": BANK_Q["options"][::-1], "answer": 2}
    key = rules.explanation_key
    assert key(BANK_Q, 3) == key(turned, 0) != key(BANK_Q, 0) and key(BANK_Q, None) == key(turned, 2)
    assert rules.clean_explanation("```\n## الحل\n**المقص** أداة للقص.\n\n\n\nكما القلم للكتابة.\n```") == "الحل\nالمقص أداة للقص.\n\nكما القلم للكتابة."
    assert rules.clean_explanation("  \n ") == "" and len(rules.clean_explanation("ا" * 2000)) == rules.MAX_EXPLANATION + 1


def test_long_texts():
    text = " ".join(f"كلمة{i}" for i in range(4000))
    messages = rules.write_messages("العلوم", ["أ"], text, ["قديم"], "السادس")
    assert rules.text_length(messages) == len(text)
    short = rules.shorten(messages, 6000, random.Random(1))[1]["content"]
    assert len(short) < 7000 and "1. أ" in short and "- قديم" in short and "مقتطفات" in short and "الصف: السادس" in short and "كلمة3" in short[-1500:]
    assert rules.shorten(messages, 100_000) == messages


def test_pages():
    pages = [str(i) if i != 25 else "نص " * 700 for i in range(28)]
    assert books.unread_pages(pages) == [i for i in range(28) if i != 25]
    assert books.page_list([20, 21, 22, 25, 27, 28]) == "20–22، 25، 27–28"
    assert rules.split_pages("[[page]]\nأ\n[[page]]\n[[page]]\nج", 3) == ["أ", "", "ج"] and rules.split_pages("بلا علامات", 2) is None
    line = "هذا كتاب من المدرسة في الصف على الطاولة"
    assert books.fix_arabic([line[::-1] + "\r\n" + line[::-1], "مل ةحفص"]) == [line + "\n" + line, "صفحة لم"] and books.fix_arabic([line]) == [line]
    assert books.fix_arabic(["\ufee3\ufeb6"]) == ["مش"] and books.tidy(" a \t b\n\n\n\nc ") == "a b\n\nc"
    assert rules.language("هذا نص عربي about") == "ar" and rules.language("This is English نص") == "en"
    assert [rules.count_word(n, rules.QUESTIONS) for n in (1, 2, 3, 11)] == ["سؤال واحد", "سؤالان", "3 أسئلة", "11 سؤالًا"]
