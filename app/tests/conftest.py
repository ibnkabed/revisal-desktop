import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["REVISAL_KEYS"] = "memory"
os.environ.setdefault("REVISAL_DATA", tempfile.mkdtemp(prefix="revisal-tests-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest  # noqa: E402

from rd import ai as ai_module, keys  # noqa: E402
from rd.paths import FONTS  # noqa: E402
from rd.service import Service  # noqa: E402
from rd.store import Store  # noqa: E402

SKILLS = [f"مهارة {i}" for i in range(1, 7)]


def written(n: int, skill: str) -> dict:
    return {"skill": skill, "text": f"ما وظيفة الجزء رقم {n} من الخلية؟", "options": [f"صواب {n}", f"خطأ أول {n}", f"خطأ ثان {n}", f"خطأ ثالث {n}"], "answer": 0}


class FakeProvider:
    """Answers like the real providers, without any network. `fail` maps part of an address to the errors it gives first."""

    def __init__(self):
        self.calls, self.n, self.bad, self.fail, self.pages = [], 0, [], {}, {}

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, body))
        for part, errors in self.fail.items():
            if part in url and errors:
                raise errors.pop(0)
        if url.endswith("/models"):
            return {"data": [{"id": "models/gemini-3.5-flash"}, {"id": "models/gemini-3.8-flash"}, {"id": "gemini-3.9-flash-lite"}, {"id": "gpt-oss-120b"}]}
        if ":generateContent" in url:
            parts = body["contents"][0]["parts"]
            if "Transcribe" in parts[-1]["text"]:
                text = "".join(f"[[page]]\nنص مقروء من الصورة {i}. " + "كلام عن الوراثة في هذه الصفحة. " * 8 + "\n" for i in range(len(parts) - 1))
            else:
                text = "**الشرح** من الشكل."
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "خبير مناهج" in system:
            return self.reply({"skills": SKILLS})
        if "مراجع أسئلة" in system:
            return self.reply({"bad": self.bad})
        if "يُعطى لك سؤال" in system:
            return {"choices": [{"message": {"content": "شرح واضح."}}]}
        asked = [line.split(". ", 1)[1] for line in user.split("\n\nنص الصفحات:")[0].splitlines() if line[:1].isdigit()]
        out = []
        for skill in asked:
            self.n += 1
            out.append(written(self.n, skill))
        return self.reply({"questions": out})

    @staticmethod
    def reply(data):
        return {"choices": [{"message": {"content": "```json\n" + json.dumps(data, ensure_ascii=False) + "\n```"}}]}


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
def service(tmp_path, provider):
    keys._memory.clear()
    store = Store(tmp_path / "data")
    waits = []
    s = Service(store, ai_module.AI(store, provider, waits.append))
    s.waits = waits
    return s


@pytest.fixture
def make_pdf(tmp_path):
    """A PDF whose pages have text, or none (as a scanned page has)."""
    def make(texts, name="كتاب الأحياء.pdf"):
        from fpdf import FPDF
        pdf = FPDF()
        pdf.add_font("Plex", fname=str(FONTS / "IBMPlexSansArabic-Regular.ttf"))
        pdf.set_font("Plex", size=12)
        for text in texts:
            pdf.add_page()
            if text:
                pdf.multi_cell(0, 8, text)
        path = tmp_path / name
        pdf.output(str(path))
        return path
    return make
