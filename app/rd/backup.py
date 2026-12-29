"""The student's data as one .revisal file (a ZIP: revisal.json, books/, texts/), and back."""
from __future__ import annotations

import json
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from .errors import UserError
from .store import readable

NOT_BACKUP = "ليس هذا ملف نسخة احتياطية من Revisal Desktop"
NAME = re.compile(r"^(revisal\.json|books/[0-9a-f]{16}\.pdf|texts/[0-9a-f-]+(\.pages|-p\d+)?\.txt)$")


def export(store, target: Path, percent=lambda n: None) -> None:
    with store.lock:
        store.save()
        record = json.dumps(store.data, ensure_ascii=False)
    files = [f for name in ("books", "texts") for f in sorted((store.folder / name).iterdir()) if NAME.match(f"{name}/{f.name}")]
    total, done = sum(f.stat().st_size for f in files) or 1, 0
    part = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("revisal.json", record)
            for f in files:
                info = zipfile.ZipInfo.from_file(f, f"{f.parent.name}/{f.name}")
                info.compress_type = zipfile.ZIP_STORED if f.suffix == ".pdf" else zipfile.ZIP_DEFLATED      # a PDF is compressed already
                with open(f, "rb") as source, z.open(info, "w", force_zip64=True) as out:
                    while piece := source.read(1 << 20):
                        out.write(piece)
                        done += len(piece)
                        percent(done * 100 // total)
        part.replace(target)
    except OSError:
        raise UserError("تعذّر حفظ النسخة الاحتياطية: تحقق من المساحة الفارغة في القرص") from None
    finally:
        part.unlink(missing_ok=True)


def restore(store, source: Path, percent=lambda n: None) -> None:
    """Replaces the student's data. Everything is written beside it first, and swapped only when that succeeded. The linked
    providers stay as they are: their keys never leave this computer."""
    fresh = store.folder / f"restore-{uuid.uuid4().hex}"
    old = store.folder / f"before-{uuid.uuid4().hex}"
    try:
        try:
            with zipfile.ZipFile(source) as z:
                files = [i for i in z.infolist() if not i.is_dir()]
                if "revisal.json" not in z.namelist() or not all(NAME.match(i.filename) for i in files):
                    raise UserError(NOT_BACKUP)
                saved = json.loads(z.read("revisal.json"))
                if not isinstance(saved, dict) or not isinstance(saved.get("books"), list):
                    raise UserError(NOT_BACKUP)
                for name in ("books", "texts"):
                    (fresh / name).mkdir(parents=True)
                total, done = sum(i.file_size for i in files) or 1, 0
                if shutil.disk_usage(store.folder).free < total + (64 << 20):
                    raise UserError("لا تكفي المساحة الفارغة في القرص لاستعادة هذه النسخة")
                for i in files:
                    if i.filename == "revisal.json":
                        continue
                    with z.open(i) as packed, open(fresh / i.filename, "wb") as out:
                        while piece := packed.read(1 << 20):
                            out.write(piece)
                            done += len(piece)
                            percent(done * 100 // total)
        except (zipfile.BadZipFile, ValueError, KeyError, EOFError, NotImplementedError):
            raise UserError(NOT_BACKUP) from None
        except OSError:
            raise UserError("تعذّرت قراءة ملف النسخة الاحتياطية، وبقيت بياناتك كما كانت") from None
        data, _ = readable(saved)
        with store.lock:
            data["ai"] = store.data["ai"]
            moved = []
            try:
                old.mkdir()
                for name in ("books", "texts"):
                    (store.folder / name).rename(old / name)
                    moved.append(name)
                    (fresh / name).rename(store.folder / name)
            except OSError:
                for name in moved:
                    if (store.folder / name).exists():
                        shutil.rmtree(store.folder / name)
                    (old / name).rename(store.folder / name)
                raise UserError("تعذّرت استعادة النسخة الاحتياطية، وبقيت بياناتك كما كانت") from None
            store.data = data
            store.save()
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
        if all((store.folder / name).exists() for name in ("books", "texts")):
            shutil.rmtree(old, ignore_errors=True)
