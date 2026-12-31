"""Builds the Microsoft Store package: dist/store/Revisal-Desktop-<version>.msix, unsigned (Microsoft signs it).

    python tools/build_store.py

Needs the Windows SDK (makeappx, makepri) and store/requirements.txt. The package's name and publisher are the ones
Partner Center gives when the app's name is reserved; they are in store/identity.json, where "reserved" says so.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_windows import DIST, ROOT, SRC, WORK, pack  # noqa: E402

STORE, OUT, STAGE = ROOT / "store", DIST / "store", WORK / "store"
TARGETS = (16, 20, 24, 30, 32, 36, 40, 44, 48, 60, 64, 72, 80, 96, 256)


def sdk(name: str) -> str:
    kits = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    found = sorted(kits.glob(f"10.*/x64/{name}"), key=lambda p: [int(n) for n in p.parts[-3].split(".")])
    if not found:
        raise SystemExit(f"{name} is missing: install the Windows SDK")
    return str(found[-1])


def pictures(folder: Path) -> None:
    folder.mkdir(parents=True)
    icon = Image.open(SRC / "assets" / "app.png").convert("RGBA")

    def save(name: str, box: int, size: int) -> None:
        canvas = Image.new("RGBA", (box, box), (0, 0, 0, 0))
        canvas.alpha_composite(icon.resize((size, size), Image.LANCZOS), ((box - size) // 2,) * 2)
        canvas.save(folder / name)
    for scale in (100, 125, 150, 200, 400):
        for name, side, part in (("StoreLogo", 50, 1), ("Square44x44Logo", 44, 1), ("Square150x150Logo", 150, 0.66)):
            box = round(side * scale / 100)
            save(f"{name}.scale-{scale}.png", box, round(box * part))
    for size in TARGETS:
        for form in ("", "_altform-unplated", "_altform-lightunplated"):
            save(f"Square44x44Logo.targetsize-{size}{form}.png", size, size)


def main() -> None:
    version = re.search(r'(?m)^VERSION = "([^"]+)"', (SRC / "rd" / "paths.py").read_text(encoding="utf-8"))[1]
    identity = json.loads((STORE / "identity.json").read_text(encoding="utf-8"))
    shutil.rmtree(STAGE, ignore_errors=True)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    pack("--onedir", STAGE, "--hidden-import", "winrt.windows.foundation")
    package, index = STAGE / "Revisal-Desktop", STAGE / "index"
    text = (STORE / "AppxManifest.xml").read_text(encoding="utf-8")
    for key in ("name", "publisher", "publisherDisplayName"):
        text = text.replace("{" + key + "}", escape(identity[key], {'"': "&quot;"}))
    # The fourth number belongs to the Store and stays 0.
    text = text.replace("{version}", ".".join((version.split(".") + ["0", "0"])[:3]) + ".0")
    for folder in (package, index):
        pictures(folder / "Assets")
        (folder / "AppxManifest.xml").write_text(text, encoding="utf-8")
    # The index of the pictures by size is made from the pictures alone: the program's own files are not resources.
    config = STAGE / "priconfig.xml"
    subprocess.run([sdk("makepri.exe"), "createconfig", "/cf", str(config), "/dq", "ar-SA", "/pv", "10.0.0", "/o"], check=True)
    config.write_text(re.sub(r"(?s)<packaging>.*?</packaging>", "", config.read_text(encoding="utf-8-sig")), encoding="utf-8")
    subprocess.run([sdk("makepri.exe"), "new", "/pr", str(index), "/cf", str(config), "/mn", str(index / "AppxManifest.xml"),
                    "/of", str(package / "resources.pri"), "/o"], check=True)
    target = OUT / f"Revisal-Desktop-{version}.msix"
    subprocess.run([sdk("makeappx.exe"), "pack", "/d", str(package), "/p", str(target), "/o"], check=True, stdout=subprocess.DEVNULL)
    print(target.name, target.stat().st_size, "ready for the Store" if identity["reserved"] else "TRIAL: the name is not reserved yet")


if __name__ == "__main__":
    main()
