"""Bundled custom typography loader for Orate (Bricolage Grotesque, Plus Jakarta Sans, JetBrains Mono)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

FONT_DISPLAY = "Bricolage Grotesque"
FONT_BRAND = "Instrument Serif"
FONT_SANS = "Plus Jakarta Sans"
FONT_MONO = "JetBrains Mono"

_loaded = False


def _fonts_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "assets" / "fonts"
        if p.exists():
            return p
    return Path(__file__).resolve().parent.parent / "assets" / "fonts"


def load_bundled_fonts(app: QApplication | None = None) -> None:
    """Register bundled OFL fonts into Qt's font database and set clean default app font."""
    global _loaded
    if not _loaded:
        fdir = _fonts_dir()
        if fdir.exists():
            for ttf in sorted(fdir.glob("*.ttf")):
                QFontDatabase.addApplicationFont(str(ttf))
        _loaded = True

    if app is not None:
        base = QFont(FONT_SANS, 10)
        base.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        app.setFont(base)
