"""Where Revisal Desktop keeps its files.

Program files (page, icons, fonts, the two question banks) sit beside the code, or inside the bundle when frozen. The
student's data (books, reviews, explanations) lives in %LOCALAPPDATA%\\Revisal Desktop, or
~/Library/Application Support/Revisal Desktop on a Mac. AI keys are never written here: they are in Windows Credential
Manager or the macOS Keychain.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import package

APP_NAME = "Revisal Desktop"
# The name the student sees: the copy from Microsoft Store is called Revisal there.
TITLE = "Revisal" if package.installed() else APP_NAME
VERSION = "1.0.6"
APP_ID = "IbnKabed.RevisalDesktop"
REPO = "https://github.com/ibnkabed/revisal-desktop"
# The support page, told which app, version and system it is opened from. Nothing else is sent.
SUPPORT = f"https://ibnkabed-support.pages.dev/?app=revisal-desktop&v={VERSION}&os={'mac' if sys.platform == 'darwin' else 'windows'}&lang=ar"

if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    ROOT = Path(__file__).resolve().parents[1]

if sys.platform == "darwin":
    _HOME = Path.home() / "Library" / "Application Support"
else:
    _HOME = Path(os.environ.get("LOCALAPPDATA", Path.home()))
DATA = Path(os.environ.get("REVISAL_DATA") or (_HOME / APP_NAME))
LOGS = DATA / "logs"
STATIC = ROOT / "static"
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
BANK = ROOT / "bank"


def ensure() -> None:
    for folder in (DATA, LOGS):
        folder.mkdir(parents=True, exist_ok=True)
