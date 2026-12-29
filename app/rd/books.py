"""A book's pages. The whole PDF is kept, whatever its size (a school book reaches 300 MB): copied piece by piece to the
disk and opened from there, never held in memory; and only a unit's own pages are ever read.

Arabic PDFs often store their text in presentation forms or in visual (reversed) order: the text is normalised, and lines
that read backwards are turned around.
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import threading
import unicodedata
import uuid
from pathlib import Path

from .errors import UserError

MIN_CHARS = 120         # a page with less has no text of its own: scanned, or drawn as shapes
EMPTY_PAGE = 40         # under this a page holds nothing to ask about: a page number, a running title
IMAGES_PER_CALL = 10    # page images sent to Gemini in one call
IMAGE_BOX = (1240, 1754)
PIECE = 1 << 20
COMMON = {"في", "من", "على", "إلى", "الى", "عن", "أن", "ان", "التي", "الذي", "هذا", "هذه", "مع", "كان", "لا", "ما", "هو", "هي"}
ARABIC = re.compile(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]+")
NO_SPACE = "لا تكفي المساحة الفارغة في القرص لحفظ الكتاب"
_pdfium = threading.RLock()         # PDFium answers one thread at a time


class _Open:
    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        import pypdfium2
        _pdfium.acquire()
        try:
            self.doc = pypdfium2.PdfDocument(str(self.path))
            return self.doc
        except Exception:  # noqa: BLE001
            _pdfium.release()
            raise UserError("تعذّر فتح ملف PDF: قد يكون تالفًا أو محميًا بكلمة مرور") from None

    def __exit__(self, *_):
        try:
            self.doc.close()
        finally:
            _pdfium.release()


def page_count(path: Path) -> int:
    with _Open(path) as doc:
        return len(doc)


def add(store, source: Path, percent=lambda n: None) -> dict:
    """Copies the whole PDF in and returns the book; the same file added twice is the same book."""
    try:
        total = source.stat().st_size
    except OSError:
        raise UserError("تعذّر فتح الملف") from None
    if total == 0:
        raise UserError("الملف فارغ")
    if shutil.disk_usage(store.folder).free < total + (64 << 20):
        raise UserError(NO_SPACE)
    part = store.folder / "books" / f"{uuid.uuid4().hex}.part"
    try:
        sha, done = hashlib.sha256(), 0
        try:
            with open(source, "rb") as original, open(part, "wb") as out:
                while piece := original.read(PIECE):
                    if not done and b"%PDF-" not in piece[:1024]:
                        raise UserError("الملف ليس PDF")
                    sha.update(piece)
                    out.write(piece)
                    done += len(piece)
                    percent(min(done * 100 // total, 100))
        except OSError as error:
            raise UserError(NO_SPACE if error.errno == 28 else "انقطعت قراءة الملف. انسخه إلى هذا الجهاز أولًا ثم أضفه.") from None
        bid = sha.hexdigest()[:16]
        if store.book(bid):
            return store.book(bid)
        pages = page_count(part)
        if pages < 1:
            raise UserError("الملف بلا صفحات")
        part.replace(store.book_path(bid))
        return store.add_book(bid, source.stem.strip()[:80] or "كتاب", pages, done)
    finally:
        part.unlink(missing_ok=True)


def _backwards(text: str) -> bool:
    """Lines stored in visual order: the reversed common words clearly outnumber the forward ones."""
    words = ARABIC.findall(text)
    forward, backward = sum(w in COMMON for w in words), sum(w[::-1] in COMMON for w in words)
    return backward > forward * 2 and backward >= 3


def fix_arabic(pages: list[str]) -> list[str]:
    """Presentation forms become letters, and lines stored backwards are turned around. All the pages come from one PDF, so
    they are judged together: a page with few words follows the others."""
    pages = [unicodedata.normalize("NFKC", p) if ARABIC.search(p) else p for p in (q.replace("\r\n", "\n").replace("\r", "\n") for q in pages)]
    if not _backwards("\n".join(pages)):
        return pages
    return ["\n".join(line[::-1] for line in p.split("\n")) for p in pages]


def tidy(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


def pages_text(path: Path, a: int, b: int) -> list[str]:
    """The text of each of the pages a to b (from 1), its Arabic put right; empty for a page that has none."""
    out = []
    with _Open(path) as doc:
        for i in range(a - 1, b):
            page = doc[i]
            text = page.get_textpage()
            out.append(text.get_text_bounded())
            text.close()
            page.close()
    return fix_arabic(out)


def page_images(path: Path, pages: list[int]) -> list[bytes]:
    """The pages as JPEG images, for Gemini: a known small size, however heavy the pages are in the book."""
    out = []
    with _Open(path) as doc:
        for p in pages:
            page = doc[p - 1]
            scale = min(IMAGE_BOX[0] / page.get_width(), IMAGE_BOX[1] / page.get_height())
            image = page.render(scale=scale).to_pil().convert("RGB")
            page.close()
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=80)
            out.append(buffer.getvalue())
    return out


def unread_pages(pages: list[str]) -> list[int]:
    """Which of the pages (by place) have almost no text of their own. Judged page by page, because one full page would hide
    many empty ones in a unit's total."""
    return [i for i, p in enumerate(pages) if len(tidy(p)) < MIN_CHARS]


def page_list(pages: list[int]) -> str:
    """Page numbers as the student reads them: «20–23، 27»."""
    runs: list[list[int]] = []
    for p in sorted(pages):
        if runs and runs[-1][1] == p - 1:
            runs[-1][1] = p
        else:
            runs.append([p, p])
    return "، ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)
