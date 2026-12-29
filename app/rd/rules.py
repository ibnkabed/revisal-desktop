"""The review writer's pure rules: the prompts, the JSON parsing, the checks on each question, which skills a review
aims at, the answer-letter balance and «اشرح لي». The steps that talk to the providers are in maker.py.

A question is a dict: id, skill, text, options (four), answer (0-3), and for the banks section and image.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
import uuid

MIN_COUNT, BOOK_MAX, BANK_MAX = 1, 10, 30       # questions per review: from a book, and from a bank
MAX_TEXT = 60000            # the unit's text sent to a provider, in characters
KEPT_STEMS, LISTED_STEMS = 400, 80      # stems kept per unit so that new reviews do not repeat them; the newest listed
MAX_SKILLS, MAX_SKILL_LENGTH = 24, 60
RETRY = " · أخطائي"
LETTERS = "أبجد"

QUESTIONS = ("سؤال واحد", "سؤالان", "أسئلة", "سؤالًا")

PAGE_MARK = "[[page]]"
TRANSCRIBE = ("Each image is one page of a book. Transcribe all the text of every page faithfully, in its original language "
              f"and reading order, in the order of the images. Before each page write a line holding only {PAGE_MARK}, even when the "
              "page has no text. Plain text only, no commentary.")

BANNED = re.compile(r"(all of the above|none of the above|both a and b|جميع ما سبق|كل ما سبق|لا شيء مما سبق|جميع الإجابات|(أ|أ\.) و ?(ب|ب\.) معًا)", re.I)
FIGURE = re.compile(
    r"(الشكل|الصورة|الرسم|الرسم البياني|المخطط|الجدول|الخريطة)\s+(التالي|التالية|الآتي|الآتية|المجاور|المجاورة|المقابل|المقابلة|أدناه|أعلاه|"
    r"السابق|السابقة|المرفق|المرفقة|الموضح|الموضحة|يوضح|توضح|يبين|تبين|يمثل|تمثل)"
    r"|^(في|من)\s+(الشكل|الصورة|الرسم)\s*[،,:]|^(من خلال|حسب|وفق)\s+(الشكل|الصورة|الرسم)(?![^\W\d_])"
    r"|\b(figure|diagram|picture|image|chart|table)\s+(below|above|shows|shown)\b|\b(in|from) the (figure|diagram|picture|image)\b", re.I)
OUTLINE = re.compile(
    r"(وفق|حسب)[ًا]*\s+ل?(ل|ال)?(فهرس|جدول\s+المحتويات|محتويات\s+(الكتاب|الوحدة|الفصل))|(ورد|جاء|ذكر|يظهر|المذكور|الوارد)\S*\s+في\s+(ال)?فهرس"
    r"|(عنوان|موضوع)\s+(هذا\s+|هذه\s+)?(الدرس|الوحدة|الفصل|الباب)(?!\w|\s+(الوطنية|العربية|الإسلامية))"
    r"|(الدرس|الوحدة|الفصل|الباب)\s+(الأولى?|الاولى?|الثانية?|الثالثة?|الرابعة?|الخامسة?|السادسة?|السابعة?|الثامنة?|التاسعة?|العاشرة?|\d+)(?!\w)\s+((في|من)\s+(الدرس|الوحدة|الفصل|الباب|الكتاب|المقرر|المنهج|الجزء)|[يت]تناول|عنوان|بعنوان)"
    r"|(اسم|[يت]تناول(ه|ها)?|[يت]تحدث\s+(عنه|عنها))\s+(الدرس|الوحدة|الفصل|الباب)\s+(الأولى?|الاولى?|الثانية?|الثالثة?|الرابعة?|الخامسة?|السادسة?|السابعة?|الثامنة?|التاسعة?|العاشرة?|\d+)(?!\w)"
    r"|عدد\s+(دروس|وحدات|فصول|أبواب)\s+(هذا\s+|هذه\s+)?(الكتاب|الوحدة|الفصل|الباب|المقرر|المنهج)(?!\w)|كم\s+درس[ًا]*\s|في\s+أي\s+(درس|صفحة)(?!\w)"
    r"|\b(according\s+to|per|listed\s+in|shown\s+in)\s+the\s+table\s+of\s+contents\b|\b(title|topic)\s+of\s+(the\s+|this\s+)?((first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+)?(unit|lesson|chapter)\b"
    r"|\bname\s+of\s+(the\s+)?((first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(unit|lesson|chapter)|(unit|lesson|chapter)\s+\d+)\b|\bwhich\s+(lesson|chapter|page)\b|\bhow\s+many\s+(lessons|chapters)\b", re.I)
NO_ANSWER = {"غير معروف", "لا أعرف", "لا يمكن التحديد", "لا يمكن تحديد ذلك", "لا يمكن تحديده", "unknown", "not sure", "cannot be determined"}


def count_word(n: int, forms: tuple[str, str, str, str]) -> str:
    """Arabic number agreement: «سؤال واحد»، «سؤالان»، «3 أسئلة»، «11 سؤالًا»."""
    if n == 1:
        return forms[0]
    if n == 2:
        return forms[1]
    return f"{n} {forms[2] if 3 <= n <= 10 else forms[3]}"


def new_id() -> str:
    return str(uuid.uuid4())


def split_pages(reply: str, count: int) -> list[str] | None:
    """The transcription of `count` page images, one text each; None when the marks do not match the pages."""
    parts = [p.strip() for p in reply.split(PAGE_MARK)[1:]]
    return parts if len(parts) == count else None


def language(text: str) -> str:
    """«ar» when Arabic letters outnumber Latin ones, else «en»."""
    arabic = sum("\u0600" <= c <= "\u06ff" for c in text)
    latin = sum("a" <= c <= "z" or "A" <= c <= "Z" for c in text)
    return "ar" if arabic >= latin else "en"


# ---------- the unit's skills ----------
def about(subject: str, grade: str) -> str:
    return ((f"المادة: {subject}.\n" if subject else "")
            + (f"الصف: {grade}. اجعل مستوى الأسئلة ومصطلحاتها مناسبًا لطالب هذا الصف.\n" if grade else ""))


def _messages(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def skills_messages(subject: str, text: str, lang: str, grade: str = "") -> list[dict]:
    """Asks for the unit's own sections, skills and question styles: every subject has its own way."""
    labels = "بالعربية" if lang == "ar" else "in the language of the content (English for an English book)"
    return _messages(
        "أنت خبير مناهج سعودي. تقرأ جزءًا من كتاب مدرسي أو ملخص له وتستخرج أقسامه ومهاراته وأساليب الأسئلة التي تقيس فهمه، "
        "بحسب طبيعة المادة نفسها: في اللغة مثلًا القواعد والمفردات والفهم القرائي والإملاء، وفي العلوم المفاهيم والتطبيق "
        f"وتفسير الظواهر، وفي الرياضيات أنواع المسائل، وهكذا. اكتب كل عنوان قصيرًا محددًا (لا يتجاوز 50 حرفًا) {labels}، "
        "من 4 إلى 20 عنوانًا تغطي الجزء كله بلا تكرار. خذها من المادة العلمية وحدها، لا من الفهرس أو الغلاف أو المقدمة أو قائمة الأهداف. "
        'أعد JSON فقط: {"skills":["...","..."]}', about(subject, grade) + "نص الصفحات:\n" + text)


def parse_skills(reply: str) -> list[str]:
    raw = parse_json(reply).get("skills")
    seen, out = set(), []
    for item in raw if isinstance(raw, list) else []:
        s = squash(as_text(item))
        if not s or len(s) > MAX_SKILL_LENGTH or norm(s) in seen:
            continue
        seen.add(norm(s))
        out.append(s)
        if len(out) == MAX_SKILLS:
            break
    return out


def targets(skills: list[str], asked: dict, count: int, rng=random) -> list[str]:
    """The skills a review aims at: the least asked first (ties in a random order), one question per skill, going round
    again only when the count is larger than the skills."""
    if not skills or count <= 0:
        return []
    order = sorted(rng.sample(skills, len(skills)), key=lambda s: asked.get(s, 0))
    return [order[i % len(order)] for i in range(count)]


# ---------- writing ----------
def system_prompt(lang: str) -> str:
    how = "السؤال والبدائل بالعربية الفصحى السليمة" if lang == "ar" else "the question and its options in clear correct English, as in the book"
    return ("أنت معلم سعودي خبير يكتب أسئلة مراجعة لطالب يريد التأكد من فهمه للمنهج، من الصفحات المعطاة فقط، من كتاب أو ملخص. "
            f"كل سؤال من نوع «اختر الإجابة الصحيحة»: {how}، وأربعة بدائل مختلفة ومعقولة وقصيرة، واحد منها فقط صحيح يقينًا، "
            "ولا «جميع ما سبق» ولا «لا شيء مما سبق». يقيس السؤال الفهم لا الحفظ الحرفي متى أمكن، ويُجاب من النص وحده، "
            "ولا تستعمل مصطلحًا لم يرد فيه. اسأل عن المادة العلمية نفسها لا عن الكتاب: لا تسأل عن الفهرس ولا عن أسماء الوحدات والفصول والدروس أو موضوعاتها أو ترتيبها أو عددها، ولا عن الغلاف أو المؤلفين أو قائمة الأهداف، وتجاهل هذه الأجزاء إن وردت في النص. لا يرى الطالب إلا السؤال وبدائله، فلا تشر إلى شكل أو صورة أو رسم أو جدول أو رقم صفحة، "
            "ولا تكتب بدائل مثل «صحيح» و«خطأ» و«غير معروف» و«لا يمكن التحديد». "
            "اكتب لكل سؤال المهارة التي يقيسها كما أُعطيت لك حرفيًا، ولا تكتب شرحًا: الطالب يطلبه بنفسه إن أراد. "
            "أعد JSON فقط بهذا الشكل: "
            '{"questions":[{"skill":"...","text":"...","options":["...","...","...","..."],"answer":0}]}'
            " حيث answer رقم البديل الصحيح من 0 إلى 3.")


def user_prompt(subject: str, wanted: list[str], text: str, avoid: list[str], grade: str = "") -> str:
    """One question for each target skill (a skill listed twice gets two different questions)."""
    head = about(subject, grade)
    head += f"اكتب {'سؤالًا واحدًا' if len(wanted) == 1 else f'{len(wanted)} أسئلة'}، سؤالًا لكل سطر من هذه المهارات بالترتيب:\n"
    head += "\n".join(f"{i + 1}. {s}" for i, s in enumerate(wanted))
    if avoid:
        head += ("\nلا تكرر هذه الأسئلة التي سُئلها الطالب من قبل، ولا تسأل عن النقطة نفسها بصياغة أخرى:\n"
                 + "\n".join(f"- {s}" for s in avoid[-LISTED_STEMS:]))
    return head + "\n\nنص الصفحات:\n" + text


def write_messages(subject: str, wanted: list[str], text: str, avoid: list[str], grade: str = "") -> list[dict]:
    return _messages(system_prompt(language(text)), user_prompt(subject, wanted, text, avoid, grade))


def review_messages(text: str, items: list[dict]) -> list[dict]:
    """The second provider's look at the answers, listing the faulty ones by number."""
    shown = json.dumps([{"n": i + 1, "text": q["text"], "options": q["options"], "answer": q["answer"]} for i, q in enumerate(items)],
                       ensure_ascii=False)
    return _messages(
        "أنت مراجع أسئلة دقيق. افحص كل سؤال على النص: هل الإجابة المعلّمة صحيحة يقينًا؟ هل يوجد بديل آخر صحيح أيضًا؟ "
        'هل اللغة سليمة والسؤال واضح؟ هل يسأل عن المادة العلمية نفسها لا عن فهرس الكتاب أو أسماء وحداته ودروسه؟ أعد JSON فقط: {"bad":[{"n":رقم,"why":"السبب"}]} ولا تذكر السليم.',
        "الأسئلة:\n" + shown + "\n\nالنص:\n" + text)


def bad_numbers(reply: str, count: int) -> list[int]:
    """The faulty questions' places (from 0) in the second provider's reply."""
    raw, out = parse_json(reply).get("bad"), set()
    for entry in raw if isinstance(raw, list) else []:
        n = whole(entry.get("n")) if isinstance(entry, dict) else None
        if n is not None and 1 <= n <= count:
            out.add(n - 1)
    return sorted(out)


# ---------- a text longer than a provider takes ----------
TEXT_MARKS = ("نص الصفحات:\n", "\n\nالنص:\n", "في حدود مستوى الطالب:\n")      # what comes before the pages' text in a prompt
SMALLEST_TEXT, EXCERPT = 2500, 1500


def _text_start(messages: list[dict]) -> int:
    user = messages[-1]["content"] if messages else ""
    return next((user.index(m) + len(m) for m in TEXT_MARKS if m in user), -1)


def text_length(messages: list[dict]) -> int:
    start = _text_start(messages)
    return 0 if start < 0 else len(messages[-1]["content"]) - start


def shorten(messages: list[dict], limit: int, rng=random) -> list[dict]:
    """The prompt with excerpts from the whole text, at most `limit` characters, for a provider that takes no more."""
    if text_length(messages) <= limit:
        return messages
    start, user = _text_start(messages), messages[-1]["content"]
    cut = (user[:start] + "(هذه مقتطفات من النص كله لطوله، فلا تعدّ غياب معلومة عنها خطأ)\n" + excerpts(user[start:], limit, rng))
    return messages[:-1] + [{**messages[-1], "content": cut}]


def excerpts(text: str, limit: int, rng=random) -> str:
    """Pieces taken evenly from the whole text, each at a random place of its share, so another review sees others."""
    if len(text) <= limit:
        return text
    n = max(limit // EXCERPT, 1)
    size, share = limit // n, len(text) // n
    out = []
    for i in range(n):
        at = i * share + rng.randint(0, share - size)
        out.append(text[at:at + size])
    return "\n…\n".join(out)


# ---------- parsing and checks ----------
def as_text(v) -> str:
    """The value as text; nothing, false and zero give an empty one."""
    if v is None or v is False or (isinstance(v, (int, float)) and v == 0):
        return ""
    return str(v)


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def norm(s: str) -> str:
    """Lower-cased, every run of non-word characters made one space (for «is this the same question?»)."""
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def bare(option: str) -> str:
    """An option for telling two apart: «نعم.» is «نعم», but «−2» is not «2» and «2.5» is not «25»."""
    return re.sub(r"\s", "", option.lower()).strip(".،,؛;:!؟?")


def parse_json(reply: str) -> dict:
    """The provider's reply as a JSON object: ``` fences removed; else the outermost {...}; else empty."""
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip())
    try:
        found = json.loads(t)
        return found if isinstance(found, dict) else {}
    except ValueError:
        pass
    m = re.search(r"\{.*\}", t, re.S)
    try:
        found = json.loads(m[0]) if m else {}
        return found if isinstance(found, dict) else {}
    except ValueError:
        return {}


def needs_figure(text: str) -> bool:
    """Whether a stem points at a figure or a table: the student sees none."""
    return FIGURE.search(text) is not None


def asks_outline(text: str) -> bool:
    """Whether a stem asks about the book's outline (its contents page, the names or order of its units), not its subject."""
    return OUTLINE.search(text) is not None


def weak_options(options: list[str]) -> bool:
    """Options that ask for no understanding: «غير معروف», or «صحيح» beside «خطأ»."""
    n = {norm(o) for o in options}
    return bool(n & NO_ANSWER) or ("خطأ" in n and ("صحيح" in n or "صح" in n)) or {"true", "false"} <= n


def whole(v) -> int | None:
    """A whole number, or a string of digits in any script."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and 0 < len(v.strip()) <= 18 and all(unicodedata.category(c) == "Nd" for c in v.strip()):
        return int(v.strip())
    return None


def answer_index(v) -> int | None:
    """0-3 from a number, a digit string, or a letter A-D / أ-د."""
    n = whole(v)
    if n is None and isinstance(v, str) and len(v.strip()) == 1:
        letter = v.strip().upper()
        n = "ABCD".find(letter) if letter in "ABCD" else LETTERS.find(letter)
    return n if n is not None and 0 <= n <= 3 else None


def clean(raw, skills: list[str], fallback: str) -> dict | None:
    """One question from the provider's JSON, or None when it fails the checks: a stem of 5-300 characters that needs no
    figure; four different options of at most 120 characters, none «all of the above»; an answer. A skill that is not
    among `skills` takes `fallback`, the one it was asked for."""
    if not isinstance(raw, dict) or not isinstance(raw.get("options"), list):
        return None
    text, options = squash(as_text(raw.get("text"))), [squash("0" if o == 0 and o is not False else as_text(o)) for o in raw["options"]]
    if not 5 <= len(text) <= 300 or needs_figure(text) or asks_outline(text):
        return None
    if (len(options) != 4 or any(not bare(o) or len(o) > 120 for o in options) or len({bare(o) for o in options}) != 4
            or weak_options(options) or any(BANNED.search(o) for o in options)):
        return None
    answer = answer_index(raw.get("answer"))
    if answer is None:
        return None
    asked = norm(as_text(raw.get("skill")))
    return {"id": new_id(), "skill": next((s for s in skills if norm(s) == asked), fallback), "text": text, "options": options, "answer": answer}


# ---------- the answer letters ----------
COMPARISON = ["القيمة الأولى أكبر", "القيمة الثانية أكبر", "القيمتان متساويتان", "المعطيات غير كافية"]


def has_triple_run(letters: list[int]) -> bool:
    return any(a == b == c for a, b, c in zip(letters, letters[1:], letters[2:]))


def fixed_order(q: dict) -> bool:
    """The four comparison options of القدرات keep their printed order."""
    return any(o.startswith(COMPARISON[0]) for o in q["options"])


def balance(questions: list[dict], rng=random) -> list[dict]:
    """The questions with their options shuffled so that the right letters are spread evenly (each as often as the others,
    within one) and never three equal in a row. Questions whose options have a fixed order keep them."""
    out = list(questions)
    movable = [i for i, q in enumerate(out) if not fixed_order(q)]
    pool = [k % 4 for k in range(len(movable))]
    for _ in range(200):
        rng.shuffle(pool)
        if not has_triple_run(pool):
            break
    for i, target in zip(movable, pool):
        q = out[i]
        others = [o for k, o in enumerate(q["options"]) if k != q["answer"]]
        rng.shuffle(others)
        others.insert(target, q["options"][q["answer"]])
        out[i] = {**q, "options": others, "answer": target}
    return out


def record(questions: list[dict], unit: dict) -> None:
    """The unit after a review was written: each skill's count raised, the new stems kept (newest last)."""
    for q in questions:
        unit["asked"][q["skill"]] = unit["asked"].get(q["skill"], 0) + 1
        unit["stems"].append(norm(q["text"]))
    unit["stems"] = unit["stems"][-KEPT_STEMS:]


# ---------- «اشرح لي» ----------
MAX_EXPLANATION, MAX_REFERENCE = 900, 20000


def explanation_key(q: dict, chosen: int | None) -> str:
    """Where the explanation of this choice is kept. Options are named by their text, never by a letter: «أعد أخطائي»
    gives them a new order. No choice counts as the right one."""
    return q["id"] + "|" + q["options"][q["answer"] if chosen is None else chosen]


def explain_messages(q: dict, chosen: int | None, track: str, has_image: bool, reference: str = "") -> list[dict]:
    exam = {"qudurat": "اختبار القدرات العامة", "tahsili": "الاختبار التحصيلي"}.get(track, "مراجعة المنهج")
    wrong = q["options"][chosen] if chosen is not None and chosen != q["answer"] else None
    start = ("خطأه، ابدأ باختياره: لماذا يبدو صحيحًا، وأين يخطئ بالضبط. ثم بيّن لماذا الإجابة المعتمدة صحيحة: " if wrong
             else "لماذا هذه الإجابة صحيحة: ")
    end = ". " if wrong else "، ثم لماذا أقرب بديل خاطئ خطأ. "
    system = (f"أنت معلم سعودي خبير في {exam}. يُعطى لك سؤال «اختر الإجابة الصحيحة» وبدائله الأربعة والإجابة الصحيحة "
              f"المعتمدة. اشرح للطالب بالعربية الفصحى المبسطة {start}خطوات الحل باختصار في المسائل، "
              f"والمعنى أو العلاقة في الأسئلة اللفظية{end}لا تغيّر الإجابة المعتمدة ولا تشكك فيها. "
              "اذكر أي بديل بنصه، ولا تشر إليه بحرف أو رقم أو ترتيب، لأن ترتيب البدائل يتغير. "
              f"نص عادي بلا عناوين ولا رموز Markdown، في {MAX_EXPLANATION // 2} حرف تقريبًا ولا يتجاوز {MAX_EXPLANATION}.")
    user = (f"المهارة: {q['skill']}\n" if q.get("skill") else "") + f"السؤال: {q['text']}\n"
    if has_image:
        user += "(مع السؤال شكل في الصورة المرفقة)\n"
    user += "البدائل:\n" + "".join(f"- {o}\n" for o in q["options"]) + f"الإجابة الصحيحة: {q['options'][q['answer']]}"
    if wrong:
        user += f"\nاختيار الطالب، وهو خطأ: {wrong}"
    if reference:
        # a summary is often bare points: the text is the reference, and the model fills in where it is too brief
        user += ("\n\nالسؤال مكتوب من هذا النص، وقد يكون ملخصًا مختصرًا بلا شرح. اعتمد عليه أولًا ولا تخالفه، "
                 "وإن لم يكفِ لبيان السبب فاشرح من معرفتك بالمادة في حدود مستوى الطالب:\n" + reference[:MAX_REFERENCE])
    return _messages(system, user)


def clean_explanation(reply: str) -> str:
    """The reply as plain text: code fences, Markdown marks and extra blank lines removed, capped in length."""
    s = re.sub(r"```[a-zA-Z]*", "", reply)
    s = re.sub(r"\*\*|__", "", s)
    s = re.sub(r"^#+ ?", "", s, flags=re.M)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s if len(s) <= MAX_EXPLANATION else s[:MAX_EXPLANATION].strip() + "…"
