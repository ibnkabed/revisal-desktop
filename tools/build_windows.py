"""Builds Revisal Desktop as one exe: dist/Revisal-Desktop.exe, with its SHA-256 beside it.

    python tools/build_windows.py
"""
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, DIST, WORK = ROOT / "app", ROOT / "dist", ROOT / "build"
LEAVE_OUT = ("pytest", "IPython", "tkinter", "numpy", "cv2", "matplotlib", "playwright", "pandas", "scipy", "fpdf", "certifi")


def pack(shape: str, dist: Path, *more: str) -> None:
    """One file for the Release (--onefile), or a folder for the Store package (--onedir)."""
    subprocess.run([sys.executable, str(ROOT / "ci" / "version_guard.py"), "build", "Desktop"], check=True)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", shape, "--windowed", "--name", "Revisal-Desktop",
        "--icon", str(SRC / "assets" / "app.ico"), "--version-file", str(ROOT / "tools" / "version_info.txt"),
        "--add-data", f"{SRC / 'static'};static", "--add-data", f"{SRC / 'assets'};assets", "--add-data", f"{SRC / 'bank'};bank",
        "--hidden-import", "pystray._win32", "--hidden-import", "keyring.backends.Windows", "--copy-metadata", "keyring", *more,
        *(x for name in LEAVE_OUT for x in ("--exclude-module", name)),
        "--distpath", str(dist), "--workpath", str(WORK), "--specpath", str(WORK), str(SRC / "main.py"),
    ], check=True, cwd=SRC)


def main() -> None:
    pack("--onefile", DIST)
    exe = DIST / "Revisal-Desktop.exe"
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    exe.with_suffix(".exe.sha256").write_text(f"{digest}  {exe.name}\n", encoding="utf-8")
    print(exe.name, exe.stat().st_size, digest)


if __name__ == "__main__":
    main()
