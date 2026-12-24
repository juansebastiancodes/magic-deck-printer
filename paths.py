"""Separate bundled, read-only resources from persistent user data."""
import os
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
PROFILE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
HOME = Path(os.environ.get("MAGIC_PRINTER_HOME") or PROFILE / "Magic Deck Printer")


def project_root():
    if not getattr(sys, "frozen", False):
        return BUNDLE
    folder = Path(sys.executable).resolve().parent
    if folder.name == "dist" and (folder.parent / "app.py").is_file():
        return folder.parent
    return HOME


ROOT = project_root()


def resource(relative):
    file = ROOT / relative
    return file if file.is_file() else BUNDLE / relative
