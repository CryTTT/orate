"""Ultra-calm Liquid Metal & Smoked Crystal Glass Dashboard for Orate.

Design philosophy — Radical Subtraction:
- Zero button soup, zero pill clutter, zero redundant chrome
- Fancy liquid-chrome Instrument Serif Italic 'Orate' wordmark
- Minimal text-only top navigation (History · Models · Settings) with thin silver active bar
- Compact, single-line collapsible transcript rows (click to expand full text, actions appear ONLY on hover)
- Inline clickable keycap shortcut right on the header line (click to record any key/combo, right-click for presets)
- Overflow '···' menu tucks away Starred filter, Export, and Clear so the canvas stays serene
"""

from __future__ import annotations

import datetime as dt
import math
import os
from pathlib import Path
from typing import Optional

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .audio import SAMPLE_RATE, list_input_devices, resolve_device_index
from .companion import LiquidCompanionStage
from .config import (
    APPDATA_DIR,
    HOTKEY_PRESETS,
    MODEL_CATALOG,
    TTS_HOTKEY_PRESETS,
    WHISPER_LANGUAGES,
    AppConfig,
)
from .dictionary import DictionaryStore
from .fonts import FONT_DISPLAY, FONT_MONO, FONT_SANS, load_bundled_fonts
from .glass import (
    GlassCard,
    GlassMicMeter,
    GlassSettingRow,
    LiquidChromeLogo,
    LiquidChromeWordmark,
    LiquidGlassShell,
    MechanicalKeycap,
    enable_win_acrylic,
)
from .history import HISTORY_DB_PATH, HistoryStore, TranscriptEntry
from .hotkeys import format_vks
from .injector import set_clipboard_text
from .startup import is_startup_enabled
from .stt_engine import is_model_cached
from .tray import make_tray_icon
from .tts_engine import TTS_SPEED_STEPS, TTS_VOICES, is_tts_model_cached


def _make_icon(kind: str, color: str = "#D4D4D8", size: int = 20) -> QIcon:
    s = size * 2
    pm = QPixmap(s, s)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    pen = QPen(c, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "copy":
        p.drawRoundedRect(QRectF(s * 0.34, s * 0.34, s * 0.46, s * 0.48), 4, 4)
        path = QPainterPath()
        path.moveTo(s * 0.62, s * 0.32)
        path.lineTo(s * 0.62, s * 0.22)
        path.lineTo(s * 0.22, s * 0.22)
        path.lineTo(s * 0.22, s * 0.66)
        path.lineTo(s * 0.32, s * 0.66)
        p.drawPath(path)

    elif kind == "check":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.52)
        path.lineTo(s * 0.42, s * 0.72)
        path.lineTo(s * 0.78, s * 0.30)
        p.drawPath(path)

    elif kind in ("star", "star_filled"):
        pts = []
        cx, cy = s * 0.5, s * 0.52
        r_out, r_in = s * 0.34, s * 0.15
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = r_out if i % 2 == 0 else r_in
            pts.append(QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang)))
        path = QPainterPath()
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        if kind == "star_filled":
            p.setBrush(c)
        p.drawPath(path)

    elif kind == "trash":
        p.drawLine(QPointF(s * 0.20, s * 0.28), QPointF(s * 0.80, s * 0.28))
        p.drawLine(QPointF(s * 0.38, s * 0.20), QPointF(s * 0.62, s * 0.20))
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.54), 4, 4)
        p.drawLine(QPointF(s * 0.43, s * 0.42), QPointF(s * 0.43, s * 0.68))
        p.drawLine(QPointF(s * 0.57, s * 0.42), QPointF(s * 0.57, s * 0.68))

    elif kind == "dots":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for xf in (0.24, 0.50, 0.76):
            p.drawEllipse(QPointF(s * xf, s * 0.50), s * 0.068, s * 0.068)

    elif kind == "search":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), s * 0.23, s * 0.23)
        p.drawLine(QPointF(s * 0.61, s * 0.61), QPointF(s * 0.80, s * 0.80))

    elif kind == "minimize":
        p.drawLine(QPointF(s * 0.26, s * 0.54), QPointF(s * 0.74, s * 0.54))

    elif kind == "close":
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))

    elif kind == "chev_up":
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.60)
        path.lineTo(s * 0.50, s * 0.34)
        path.lineTo(s * 0.76, s * 0.60)
        p.drawPath(path)

    elif kind == "chev_down":
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.38)
        path.lineTo(s * 0.50, s * 0.64)
        path.lineTo(s * 0.76, s * 0.38)
        p.drawPath(path)

    elif kind == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.32, s * 0.22)
        path.lineTo(s * 0.78, s * 0.50)
        path.lineTo(s * 0.32, s * 0.78)
        path.closeSubpath()
        p.drawPath(path)

    p.end()
    return QIcon(pm)


MINIMAL_QSS = f"""
QWidget {{
    font-family: "{FONT_SANS}", "Segoe UI";
    color: #F7F2EC;
}}
QWidget#scrollInner {{
    background: transparent;
}}
QLabel {{
    background: transparent;
}}
QFrame#hHairline {{
    background-color: rgba(255, 248, 240, 0.10);
    min-height: 1px;
    max-height: 1px;
}}
QFrame#rowDivider {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(255, 248, 240, 0.03),
        stop:0.15 rgba(255, 248, 240, 0.12),
        stop:0.85 rgba(255, 248, 240, 0.12),
        stop:1 rgba(255, 248, 240, 0.03));
    min-height: 1px;
    max-height: 1px;
}}
QPushButton#navText {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background: transparent;
    color: #9E96A4;
    border: 1px solid transparent;
    border-radius: 14px;
    padding: 5px 16px;
    font-size: 9.3pt;
    font-weight: 500;
}}
QPushButton#navText:hover {{
    color: #FAF5EF;
    background-color: rgba(255, 248, 240, 0.06);
}}
QPushButton#navTextActive {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background-color: rgba(255, 248, 240, 0.12);
    color: #FFFDF9;
    border: 1px solid rgba(255, 248, 240, 0.22);
    border-radius: 14px;
    padding: 5px 16px;
    font-size: 9.3pt;
    font-weight: 600;
}}
QPushButton#winCtrlBare {{
    background: transparent;
    border: none;
    border-radius: 12px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}
QPushButton#winCtrlBare:hover {{
    background-color: rgba(255, 248, 240, 0.10);
}}
QLabel#quietMetricNum {{
    font-family: "{FONT_DISPLAY}", "{FONT_SANS}";
    font-size: 16pt;
    font-weight: 700;
    color: #FAF5EF;
    letter-spacing: -0.5px;
}}
QLabel#quietMetricMeta {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 8.6pt;
    color: #9A92A0;
}}
QLabel#monoMicro {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 8pt;
    font-weight: 600;
    color: #C4BCC8;
    letter-spacing: 0.4px;
}}
QLineEdit#minimalSearch {{
    background-color: rgba(255, 248, 240, 0.055);
    color: #FAF5EF;
    border: 1px solid rgba(255, 248, 240, 0.10);
    border-radius: 13px;
    padding: 8px 14px;
    font-size: 9.2pt;
}}
QLineEdit#minimalSearch:focus {{
    background-color: rgba(255, 248, 240, 0.09);
    border-color: rgba(255, 248, 240, 0.26);
}}
QPushButton#subtleIconBtn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
}}
QPushButton#subtleIconBtn:hover {{
    background-color: rgba(255, 248, 240, 0.08);
    border-color: rgba(255, 248, 240, 0.14);
}}
QPushButton#rowIcon {{
    background: transparent;
    border: none;
    border-radius: 8px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}
QPushButton#rowIcon:hover {{
    background-color: rgba(255, 248, 240, 0.12);
}}
QWidget#compactRow {{
    background: transparent;
}}
QWidget#compactRowAlt {{
    background-color: rgba(255, 248, 240, 0.025);
}}
QWidget#compactRow:hover, QWidget#compactRowAlt:hover {{
    background-color: rgba(255, 248, 240, 0.065);
}}
QLabel#rowTime {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 8.2pt;
    color: #9E96A4;
}}
QLabel#rowPreview {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9.6pt;
    color: #F7F2EC;
}}
QLabel#rowExpanded {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9.8pt;
    color: #FFFDF9;
    line-height: 1.5;
}}
QLabel#rowSubMeta {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 7.8pt;
    color: #98909E;
}}
QPushButton#chromeAction {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background-color: #F6EFE6;
    color: #211E26;
    border: 1px solid rgba(255, 250, 244, 0.90);
    border-radius: 13px;
    padding: 8px 18px;
    font-size: 9pt;
    font-weight: 600;
}}
QPushButton#chromeAction:hover {{
    background-color: #FFFDF9;
}}
QPushButton#chromeAction:disabled {{
    background: rgba(255, 248, 240, 0.05);
    color: #8D8594;
    border: 1px solid rgba(255, 248, 240, 0.10);
}}
QPushButton#textLink {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background: transparent;
    color: #B4ACB8;
    border: none;
    padding: 4px 8px;
    font-size: 8.4pt;
    font-weight: 500;
}}
QPushButton#textLink:hover {{
    color: #FFFDF9;
}}
QComboBox {{
    background-color: rgba(255, 248, 240, 0.06);
    color: #FAF5EF;
    border: 1px solid rgba(255, 248, 240, 0.12);
    border-radius: 11px;
    padding: 7px 12px;
    min-height: 20px;
}}
QComboBox:hover {{
    background-color: rgba(255, 248, 240, 0.10);
    border-color: rgba(255, 248, 240, 0.24);
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: #25222B;
    color: #F7F2EC;
    border: 1px solid rgba(255, 248, 240, 0.16);
    selection-background-color: rgba(255, 248, 240, 0.14);
    outline: 0;
}}
QMenu {{
    background-color: #26232C;
    color: #F7F2EC;
    border: 1px solid rgba(255, 248, 240, 0.14);
    border-radius: 14px;
    padding: 6px;
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9pt;
}}
QMenu::item {{
    padding: 6px 18px 6px 12px;
    border-radius: 8px;
}}
QMenu::item:selected {{
    background-color: rgba(255, 248, 240, 0.12);
}}
QMenu::separator {{
    height: 1px;
    background: rgba(255, 248, 240, 0.08);
    margin: 4px 6px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 5px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: rgba(255, 248, 240, 0.16);
    border-radius: 2px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(255, 248, 240, 0.30);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""


class InlineHotkeyControl(QWidget):
    """Quiet inline tactile keycap pair — click to rebind immediately, right-click for presets."""

    clicked_record = Signal()
    preset_selected = Signal(dict)

    def __init__(self, label: str = "Ctrl + Win", presets: Optional[list[dict]] = None) -> None:
        super().__init__()
        self._label = label
        self._presets = presets if presets is not None else HOTKEY_PRESETS
        self._capturing = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to override hotkey · Right-click for presets")

        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)
        self.set_hotkey_label(label)

    def set_hotkey_label(self, label: str) -> None:
        self._label = label or "Ctrl + Win"
        if not self._capturing:
            self._rebuild(self._label, False)

    def set_capturing(self, capturing: bool, preview: str = "") -> None:
        self._capturing = capturing
        if capturing:
            self._rebuild(preview or "Press any key…", True)
        else:
            self._rebuild(self._label, False)

    def _rebuild(self, text: str, listening: bool) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        if listening:
            lbl = QLabel(text)
            lbl.setStyleSheet(
                f'font-family: "{FONT_MONO}"; font-size: 8.5pt; font-weight: 600; '
                "color: #FFFFFF; background: rgba(255,255,255,0.14); "
                "border: 1px solid rgba(255,255,255,0.45); border-radius: 7px; padding: 4px 10px;"
            )
            self._lay.addWidget(lbl)
            return

        parts = [p.strip() for p in text.split("+") if p.strip()]
        for i, part in enumerate(parts):
            self._lay.addWidget(MechanicalKeycap(part, large=False))
            if i < len(parts) - 1:
                plus = QLabel("+")
                plus.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 8pt; color: #5C606B;')
                self._lay.addWidget(plus)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            for preset in self._presets:
                act = QAction(preset["label"], menu)
                act.triggered.connect(lambda checked=False, p=preset: self.preset_selected.emit(p))
                menu.addAction(act)
            menu.addSeparator()
            act_c = QAction("Record custom key…", menu)
            act_c.triggered.connect(self.clicked_record.emit)
            menu.addAction(act_c)
            menu.exec(event.globalPosition().toPoint())
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked_record.emit()
            return
        super().mousePressEvent(event)


class CompactTranscriptRow(QWidget):
    """Serene, single-line collapsible transcript row with HOVER-ONLY actions (zero buttons at rest!)."""

    copied = Signal(str)
    speak_requested = Signal(str)
    starred_toggled = Signal(int)
    deleted = Signal(int)

    def __init__(self, entry: TranscriptEntry, alt: bool = False) -> None:
        super().__init__()
        self.entry = entry
        self._expanded = False
        self._hovered = False
        self.setObjectName("compactRowAlt" if alt else "compactRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 11, 16, 11)
        outer.setSpacing(6)

        # Compact single-line header row
        top = QHBoxLayout()
        top.setSpacing(14)

        stamp = dt.datetime.fromtimestamp(entry.created_at).strftime("%H:%M")
        self._lbl_time = QLabel(stamp)
        self._lbl_time.setObjectName("rowTime")
        self._lbl_time.setFixedWidth(42)
        top.addWidget(self._lbl_time, 0, Qt.AlignmentFlag.AlignVCenter)

        self._lbl_preview = QLabel()
        self._lbl_preview.setObjectName("rowPreview")
        self._lbl_preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        top.addWidget(self._lbl_preview, 1)

        # Star indicator (tiny subtle dot/star only if already starred)
        self._star_dot = QLabel("★")
        self._star_dot.setStyleSheet("font-size: 8.5pt; color: #D4D8E2;")
        self._star_dot.setVisible(entry.starred)
        top.addWidget(self._star_dot)

        # Hover-only action strip (completely hidden at rest!)
        self._actions_box = QWidget()
        al = QHBoxLayout(self._actions_box)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(2)

        self.btn_speak = QPushButton()
        self.btn_speak.setObjectName("rowIcon")
        self.btn_speak.setIcon(_make_icon("play", "#C4BCC8", 14))
        self.btn_speak.setIconSize(QSize(12, 12))
        self.btn_speak.setToolTip("Read aloud")
        self.btn_speak.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_speak.clicked.connect(lambda: self.speak_requested.emit(self.entry.text))
        al.addWidget(self.btn_speak)

        self.btn_copy = QPushButton()
        self.btn_copy.setObjectName("rowIcon")
        self.btn_copy.setIcon(_make_icon("copy", "#C4C8D2", 14))
        self.btn_copy.setIconSize(QSize(13, 13))
        self.btn_copy.setToolTip("Copy")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self._on_copy)
        al.addWidget(self.btn_copy)

        self.btn_star = QPushButton()
        self.btn_star.setObjectName("rowIcon")
        self.btn_star.setIcon(
            _make_icon("star_filled", "#FFFFFF", 14) if entry.starred else _make_icon("star", "#8E93A0", 14)
        )
        self.btn_star.setIconSize(QSize(13, 13))
        self.btn_star.setToolTip("Star")
        self.btn_star.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_star.clicked.connect(lambda: self.starred_toggled.emit(self.entry.id))
        al.addWidget(self.btn_star)

        self.btn_del = QPushButton()
        self.btn_del.setObjectName("rowIcon")
        self.btn_del.setIcon(_make_icon("trash", "#8E93A0", 14))
        self.btn_del.setIconSize(QSize(12, 12))
        self.btn_del.setToolTip("Delete")
        self.btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_del.clicked.connect(lambda: self.deleted.emit(self.entry.id))
        al.addWidget(self.btn_del)

        self._actions_box.setVisible(False)
        top.addWidget(self._actions_box)
        outer.addLayout(top)

        # Collapsible expanded view (hidden by default — click row to reveal!)
        self._expanded_box = QWidget()
        el = QVBoxLayout(self._expanded_box)
        el.setContentsMargins(56, 2, 12, 4)
        el.setSpacing(6)

        self._lbl_full = QLabel(entry.text)
        self._lbl_full.setObjectName("rowExpanded")
        self._lbl_full.setWordWrap(True)
        self._lbl_full.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        el.addWidget(self._lbl_full)

        meta = []
        if entry.app_name:
            meta.append(entry.app_name)
        meta.append(f"{entry.word_count} {'word' if entry.word_count == 1 else 'words'}")
        if entry.latency_ms > 0:
            meta.append(f"{entry.latency_ms:.0f} ms")
        lbl_meta = QLabel(" · ".join(meta))
        lbl_meta.setObjectName("rowSubMeta")
        el.addWidget(lbl_meta)

        self._expanded_box.setVisible(False)
        outer.addWidget(self._expanded_box)

        self._update_elided_preview()

    def _update_elided_preview(self) -> None:
        avail = max(180, self._lbl_preview.width() - 6)
        fm = QFontMetrics(self._lbl_preview.font())
        single = " ".join(self.entry.text.splitlines())
        self._lbl_preview.setText(fm.elidedText(single, Qt.TextElideMode.ElideRight, avail))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._expanded:
            self._update_elided_preview()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._star_dot.setVisible(False)
        self._actions_box.setVisible(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._actions_box.setVisible(False)
        self._star_dot.setVisible(self.entry.starred)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._expanded = not self._expanded
            self._lbl_preview.setVisible(not self._expanded)
            self._expanded_box.setVisible(self._expanded)
            if not self._expanded:
                self._update_elided_preview()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_copy()
            return
        super().mouseDoubleClickEvent(event)

    def _on_copy(self) -> None:
        set_clipboard_text(self.entry.text)
        self.btn_copy.setIcon(_make_icon("check", "#FFFFFF", 14))
        self.copied.emit(self.entry.text)
        QTimer.singleShot(1000, lambda: self.btn_copy.setIcon(_make_icon("copy", "#C4C8D2", 14)))


class TranscriptDrawer(QWidget):
    """Collapsible smoked-crystal pull-up Transcript Drawer docked at the bottom of the Stage.

    Supports both click-to-toggle and smooth vertical drag on the machined chrome handle bar.
    """

    toggle_requested = Signal()
    drag_delta = Signal(int)
    drag_finished = Signal()

    COLLAPSED_HEIGHT = 54

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._expanded = False
        self._dragging = False
        self._drag_moved = False
        self._drag_last_gy = 0
        self._preview_full = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(0)

        # Machined pull-up handle bar (always visible)
        self._handle = QWidget()
        self._handle.setFixedHeight(self.COLLAPSED_HEIGHT - 4)
        self._handle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._handle.setMouseTracking(True)
        self._handle.installEventFilter(self)

        hl = QVBoxLayout(self._handle)
        hl.setContentsMargins(20, 7, 16, 6)
        hl.setSpacing(5)

        # Centered soft pearl grab pill
        pill_row = QHBoxLayout()
        pill_row.setContentsMargins(0, 0, 0, 0)
        pill_row.addStretch(1)
        pill = QFrame()
        pill.setFixedSize(38, 4)
        pill.setStyleSheet(
            "background-color: rgba(255, 248, 240, 0.28); border-radius: 2px;"
        )
        pill_row.addWidget(pill)
        pill_row.addStretch(1)
        hl.addLayout(pill_row)

        # Compact friendly title + count + faint latest preview + chevron
        info = QHBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(10)

        self._lbl_title = QLabel("Transcripts")
        self._lbl_title.setStyleSheet(
            f'font-family: "{FONT_SANS}"; font-size: 9pt; font-weight: 600; color: #EFE8DF;'
        )
        info.addWidget(self._lbl_title)

        self._lbl_count = QLabel("0")
        self._lbl_count.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._lbl_count.setStyleSheet(
            f'font-family: "{FONT_SANS}"; font-size: 7.8pt; font-weight: 600; color: #C2B8C4; '
            "background: rgba(255,248,240,0.09); border-radius: 10px; padding: 2px 9px;"
        )
        info.addWidget(self._lbl_count)

        self._lbl_preview = QLabel("")
        self._lbl_preview.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 8.7pt; color: #A69EA8;')
        self._lbl_preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        info.addWidget(self._lbl_preview, 1)

        self._chev = QLabel()
        self._chev.setFixedSize(16, 16)
        self._chev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._chev.setPixmap(_make_icon("chev_up", "#B6BCCB", 14).pixmap(14, 14))
        info.addWidget(self._chev)

        hl.addLayout(info)
        root.addWidget(self._handle)

        # Expandable body (search + overflow + scrollable transcripts)
        self.body = QWidget()
        self.body.setVisible(False)
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(16, 4, 16, 10)
        bl.setSpacing(10)

        self._body_lay = bl
        root.addWidget(self.body, 1)

    def body_layout(self) -> QVBoxLayout:
        return self._body_lay

    def set_summary(self, count: int, latest_text: str) -> None:
        self._lbl_count.setText(str(count))
        self._preview_full = " ".join(latest_text.splitlines()).strip() if latest_text else ""
        self._update_preview_elide()

    def set_expanded_visual(self, expanded: bool, show_body: bool) -> None:
        self._expanded = expanded
        self._chev.setPixmap(_make_icon("chev_down" if expanded else "chev_up", "#D4D8E4", 14).pixmap(14, 14))
        self.body.setVisible(show_body)
        if expanded:
            self._lbl_preview.setText("")
        else:
            self._update_preview_elide()

    def _update_preview_elide(self) -> None:
        if not self._preview_full:
            self._lbl_preview.setText("Pull up to browse history")
            return
        avail = max(120, self._lbl_preview.width() - 8)
        fm = QFontMetrics(self._lbl_preview.font())
        self._lbl_preview.setText(fm.elidedText(self._preview_full, Qt.TextElideMode.ElideRight, avail))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._expanded:
            self._update_preview_elide()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._handle:
            et = event.type()
            if et == event.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._dragging = True
                self._drag_moved = False
                self._drag_last_gy = int(event.globalPosition().y())
                return True
            if et == event.Type.MouseMove and self._dragging:
                gy = int(event.globalPosition().y())
                dy = self._drag_last_gy - gy  # positive = dragging upward
                if abs(dy) >= 2:
                    self._drag_moved = True
                    self._drag_last_gy = gy
                    self.drag_delta.emit(dy)
                return True
            if et == event.Type.MouseButtonRelease and self._dragging:
                self._dragging = False
                if self._drag_moved:
                    self.drag_finished.emit()
                else:
                    self.toggle_requested.emit()
                return True
        return super().eventFilter(obj, event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        rect = QRectF(0.8, 0.8, w - 1.6, h - 1.6)
        r = 22.0

        path = QPainterPath()
        path.addRoundedRect(rect, r, r)
        p.save()
        p.setClipPath(path)

        # Soft warm frosted twilight-silk drawer
        bg = QLinearGradient(0, 0, 0, h)
        if self._expanded:
            bg.setColorAt(0.0, QColor(54, 50, 62, 246))
            bg.setColorAt(0.20, QColor(42, 39, 48, 248))
            bg.setColorAt(1.0, QColor(34, 31, 39, 250))
        else:
            bg.setColorAt(0.0, QColor(58, 53, 66, 226))
            bg.setColorAt(1.0, QColor(44, 40, 50, 232))
        p.fillPath(path, bg)

        # Gentle warm ivory mist highlight at top rim
        meniscus = QLinearGradient(0, 0, 0, min(54.0, h * 0.45))
        meniscus.setColorAt(0.0, QColor(255, 248, 240, 28))
        meniscus.setColorAt(1.0, QColor(255, 248, 240, 0))
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), min(54.0, h * 0.45)), meniscus)
        p.restore()

        # Whisper-soft frosted pearl rim
        p.setPen(QPen(QColor(255, 248, 240, 64), 1.1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class VoiceStagePage(QWidget):
    """Main Voice Stage housing the living Liquid-Metal Companion + collapsible Transcript Drawer."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._drawer_expanded = False
        self._drawer_h = TranscriptDrawer.COLLAPSED_HEIGHT

        # Background stage layer (leaves space at bottom for the minimized drawer dock)
        self._stage_host = QWidget(self)
        self._stage_host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.stage_layout = QVBoxLayout(self._stage_host)
        self.stage_layout.setContentsMargins(28, 4, 28, TranscriptDrawer.COLLAPSED_HEIGHT + 16)
        self.stage_layout.setSpacing(6)

        # Overlay collapsible Transcript Drawer anchored cleanly to the bottom
        self.drawer = TranscriptDrawer(self)
        self.drawer.toggle_requested.connect(self.toggle_drawer)
        self.drawer.drag_delta.connect(self._on_drawer_drag)
        self.drawer.drag_finished.connect(self._on_drawer_drag_finished)
        self.drawer.raise_()

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(280)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._apply_drawer_height)

        self._companion_ref: Optional[LiquidCompanionStage] = None

    def bind_companion(self, companion: LiquidCompanionStage) -> None:
        self._companion_ref = companion

    def _max_drawer_h(self) -> int:
        return max(260, int(self.height() * 0.72))

    def set_drawer_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._drawer_expanded = expanded
        target = self._max_drawer_h() if expanded else TranscriptDrawer.COLLAPSED_HEIGHT
        self._anim.stop()
        if animate and self.height() > 0:
            self._anim.setStartValue(self._drawer_h)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._apply_drawer_height(target)

    def toggle_drawer(self) -> None:
        self.set_drawer_expanded(not self._drawer_expanded, animate=True)

    def is_drawer_expanded(self) -> bool:
        return self._drawer_expanded

    def _on_drawer_drag(self, dy: int) -> None:
        self._anim.stop()
        new_h = max(TranscriptDrawer.COLLAPSED_HEIGHT, min(self._max_drawer_h(), self._drawer_h + dy))
        self._apply_drawer_height(new_h)

    def _on_drawer_drag_finished(self) -> None:
        mid = TranscriptDrawer.COLLAPSED_HEIGHT + (self._max_drawer_h() - TranscriptDrawer.COLLAPSED_HEIGHT) * 0.34
        self.set_drawer_expanded(self._drawer_h >= mid, animate=True)

    def _apply_drawer_height(self, val) -> None:
        h = int(val)
        self._drawer_h = max(TranscriptDrawer.COLLAPSED_HEIGHT, h)
        self._layout_children()

        max_h = self._max_drawer_h()
        span = max(1, max_h - TranscriptDrawer.COLLAPSED_HEIGHT)
        ratio = max(0.0, min(1.0, (self._drawer_h - TranscriptDrawer.COLLAPSED_HEIGHT) / span))
        self.drawer.set_expanded_visual(ratio > 0.25, show_body=(self._drawer_h > TranscriptDrawer.COLLAPSED_HEIGHT + 24))
        if self._companion_ref is not None:
            self._companion_ref.set_drawer_ratio(ratio)

    def _layout_children(self) -> None:
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        self._stage_host.setGeometry(0, 0, w, h)
        dh = min(self._drawer_h, max(TranscriptDrawer.COLLAPSED_HEIGHT, h - 18))
        margin_x = 28
        margin_b = 6
        self.drawer.setGeometry(margin_x, h - dh - margin_b, max(100, w - margin_x * 2), dh)
        self.drawer.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._drawer_expanded and self._anim.state() != QVariantAnimation.State.Running:
            self._drawer_h = self._max_drawer_h()
        self._layout_children()


class OrateDashboard(QMainWindow):
    """Serene, button-minimal Liquid Metal & Smoked Crystal Glass Dashboard."""

    config_changed = Signal()
    request_model_select = Signal(str)
    request_start_dictation = Signal()
    request_speak_text = Signal(str)
    request_stop_tts = Signal()
    request_capture_start = Signal()
    request_capture_stop = Signal()

    def __init__(
        self,
        config: AppConfig,
        history: HistoryStore,
        dictionary: Optional[DictionaryStore] = None,
    ) -> None:
        super().__init__()
        load_bundled_fonts(QApplication.instance())

        self._config = config
        self._history = history
        self._dictionary = dictionary if dictionary is not None else DictionaryStore()
        self._starred_only = False
        self._capturing = False
        self._capture_target = "ptt"  # "ptt" | "tts"
        self._model_busy = False
        self._drag_offset: Optional[QPoint] = None
        self._meter_stream: Optional[sd.InputStream] = None
        self._latest_rms = 0.0
        self._live_state = "idle"
        self._latest_quote_text = ""
        self._ambient_ear_enabled = False
        self._ambient_stream: Optional[sd.InputStream] = None
        self._ambient_bars: list[float] = [0.0] * 11

        self.setWindowTitle("Orate")
        app_icon = QApplication.windowIcon()
        self.setWindowIcon(app_icon if not app_icon.isNull() else make_tray_icon())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(900, 620)
        self.setMinimumSize(760, 500)
        self.setStyleSheet(MINIMAL_QSS)

        self._shell = LiquidGlassShell()
        self.setCentralWidget(self._shell)

        root = QVBoxLayout(self._shell)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(0)

        root.addWidget(self._build_topbar())

        self._stack = QStackedWidget()
        self._page_home = self._build_history_page()
        self._page_models = self._build_models_page()
        self._page_settings = self._build_settings_page()
        self._stack.addWidget(self._page_home)
        self._stack.addWidget(self._page_models)
        self._stack.addWidget(self._page_settings)
        root.addWidget(self._stack, 1)

        # Whisper-quiet bottom resize corner
        foot = QHBoxLayout()
        foot.setContentsMargins(28, 0, 10, 8)
        lbl_priv = QLabel("Private & local on your PC")
        lbl_priv.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 7.8pt; color: #7C7484;')
        foot.addWidget(lbl_priv)
        foot.addStretch(1)
        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)
        grip.setStyleSheet("background: transparent;")
        foot.addWidget(grip)
        root.addLayout(foot)

        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(38)
        self._meter_timer.timeout.connect(self._tick_meter)

        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(33)
        self._ambient_timer.timeout.connect(self._tick_ambient_ear)

        self._switch_tab(0)
        self.sync_from_config()
        self.refresh_history()
        self.refresh_dictionary()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and hasattr(self, "_voice_stage"):
            if self._voice_stage.is_drawer_expanded():
                self._voice_stage.set_drawer_expanded(False, animate=True)
                event.accept()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # Frameless Dragging
    # ------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 62:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # Clean Top Bar (Liquid Chrome Wordmark + Minimal Text Tabs)
    # ------------------------------------------------------------------

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(64)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(28, 12, 20, 6)
        lay.setSpacing(12)

        # Left: Machined liquid-chrome Orate icon + Instrument Serif Italic chrome wordmark
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = LiquidChromeLogo(size=30)
        word = LiquidChromeWordmark("Orate")
        brand_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        brand_row.addWidget(word, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(brand_row)

        lay.addStretch(1)

        # Center: Minimal tabs (only active tab gets frosted liquid-metal capsule)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(10)
        self._nav_btns: list[QPushButton] = []
        for idx, title in enumerate(("Voice", "Models", "Settings")):
            b = QPushButton(title)
            b.setObjectName("navText")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, _i=idx: self._switch_tab(_i))
            nav_row.addWidget(b)
            self._nav_btns.append(b)
        lay.addLayout(nav_row)

        lay.addStretch(1)

        # Right: bare minimal window icons
        btn_min = QPushButton()
        btn_min.setObjectName("winCtrlBare")
        btn_min.setIcon(_make_icon("minimize", "#8E93A0", 14))
        btn_min.setIconSize(QSize(13, 13))
        btn_min.setToolTip("Minimize")
        btn_min.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_min.clicked.connect(self.showMinimized)
        lay.addWidget(btn_min)

        btn_close = QPushButton()
        btn_close.setObjectName("winCtrlBare")
        btn_close.setIcon(_make_icon("close", "#B4B8C4", 14))
        btn_close.setIconSize(QSize(12, 12))
        btn_close.setToolTip("Hide to tray")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.clicked.connect(self.close)
        lay.addWidget(btn_close)

        return bar

    # ------------------------------------------------------------------
    # Page 0: Living Voice Stage + Collapsible Pull-Up Transcript Drawer
    # ------------------------------------------------------------------

    def _build_history_page(self) -> QWidget:
        stage = VoiceStagePage()
        self._voice_stage = stage
        outer = stage.stage_layout

        # Quiet gentle word whisper + soft frosted hotkey chip (zero benchmark telemetry!)
        hdr = QHBoxLayout()
        hdr.setSpacing(10)

        self.lbl_words = QLabel("Ready to listen")
        self.lbl_words.setStyleSheet(
            f'font-family: "{FONT_SANS}"; font-size: 9pt; font-weight: 500; color: #B8AFB9;'
        )
        hdr.addWidget(self.lbl_words, 0, Qt.AlignmentFlag.AlignVCenter)

        self.lbl_meta = QLabel("")
        self.lbl_meta.setObjectName("quietMetricMeta")
        self.lbl_meta.setVisible(False)
        hdr.addWidget(self.lbl_meta, 0, Qt.AlignmentFlag.AlignVCenter)

        hdr.addStretch(1)

        self.inline_hotkey = InlineHotkeyControl(self._config.ptt_label)
        self.inline_hotkey.clicked_record.connect(self._toggle_capture)
        self.inline_hotkey.preset_selected.connect(self._apply_preset)
        hdr.addWidget(self.inline_hotkey, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(hdr)

        # Centerpiece: Living, Interactive 60fps Liquid-Metal Companion Avatar
        self.companion = LiquidCompanionStage()
        self.companion.clicked_dictate.connect(self.request_start_dictation.emit)
        self.companion.toggled_ambient_ear.connect(self._set_ambient_ear)
        stage.bind_companion(self.companion)
        outer.addWidget(self.companion, 1)

        # Whisper-quiet live quote / state line directly beneath the companion
        self.btn_whisper = QPushButton("Double-click companion or hold Ctrl + Win to speak")
        self.btn_whisper.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_whisper.setFlat(True)
        self.btn_whisper.setStyleSheet(
            f'QPushButton {{ font-family: "{FONT_SANS}"; font-size: 9.4pt; color: #A6ACB8; '
            "background: transparent; border: none; padding: 4px 18px; }}"
            "QPushButton:hover { color: #FFFFFF; }"
        )
        self.btn_whisper.clicked.connect(self._on_whisper_clicked)
        outer.addWidget(self.btn_whisper, 0, Qt.AlignmentFlag.AlignHCenter)

        # Inside the collapsible bottom Transcript Drawer: search + overflow + transcript rows
        d_lay = stage.drawer.body_layout()

        s_row = QHBoxLayout()
        s_row.setSpacing(6)

        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("minimalSearch")
        self.txt_search.setPlaceholderText("Search transcripts…")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.textChanged.connect(self._on_search_changed)
        s_row.addWidget(self.txt_search, 1)

        self.btn_more = QPushButton()
        self.btn_more.setObjectName("subtleIconBtn")
        self.btn_more.setIcon(_make_icon("dots", "#9CA1AE", 16))
        self.btn_more.setIconSize(QSize(16, 16))
        self.btn_more.setToolTip("Filter, export, or clear history")
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.clicked.connect(self._open_history_menu)
        s_row.addWidget(self.btn_more)
        d_lay.addLayout(s_row)

        div = QFrame()
        div.setObjectName("rowDivider")
        d_lay.addWidget(div)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._feed_container = QWidget()
        self._feed_container.setObjectName("scrollInner")
        self._feed_lay = QVBoxLayout(self._feed_container)
        self._feed_lay.setContentsMargins(0, 2, 0, 10)
        self._feed_lay.setSpacing(0)
        scroll.setWidget(self._feed_container)
        d_lay.addWidget(scroll, 1)

        return stage

    def _on_whisper_clicked(self) -> None:
        if self._live_state in ("reading", "paused"):
            self.request_stop_tts.emit()
            return
        self.request_start_dictation.emit()

    def _update_whisper_quote(self) -> None:
        if not hasattr(self, "btn_whisper"):
            return
        if self._live_state in ("ptt", "hands_free"):
            self.btn_whisper.setText("Listening…  click to finish")
            self.btn_whisper.setToolTip("Click to stop recording")
            return
        if self._live_state == "reading":
            self.btn_whisper.setText("Reading aloud…  click or press Esc to stop")
            self.btn_whisper.setToolTip("Click to stop reading aloud")
            return
        if self._live_state == "paused":
            self.btn_whisper.setText("Paused  ·  click or press Esc to stop")
            self.btn_whisper.setToolTip("Click to stop reading aloud")
            return
        if self._live_state == "transcribing":
            self.btn_whisper.setText("Thinking…")
            self.btn_whisper.setToolTip("")
            return
        self.btn_whisper.setText(
            f"Hold {self._config.ptt_label} to dictate  ·  {self._config.tts_label} reads selected text"
        )
        self.btn_whisper.setToolTip("Click to start hands-free dictation · Right-click bird to ruffle feathers")

    def _on_search_changed(self, _text: str) -> None:
        self.refresh_history()
        if hasattr(self, "companion") and self.isVisible():
            self.companion.react_to_event("search")

    def set_transcript_drawer_expanded(self, expanded: bool, animate: bool = True) -> None:
        if hasattr(self, "_voice_stage"):
            self._voice_stage.set_drawer_expanded(expanded, animate=animate)

    def set_live_state(self, state: str) -> None:
        self._live_state = state
        if state != "idle":
            self._stop_ambient_ear()
        elif self._ambient_ear_enabled and self.isVisible() and self._stack.currentIndex() == 0:
            self._start_ambient_ear()
        if hasattr(self, "companion"):
            self.companion.set_live_state(state)
        self._update_whisper_quote()

    def update_live_levels(self, bars: list[float]) -> None:
        if hasattr(self, "companion") and self.isVisible():
            self.companion.update_live_levels(bars)

    def on_dictation_completed(self, text: str) -> None:
        self._latest_quote_text = text.strip()
        self._update_whisper_quote()
        if hasattr(self, "companion"):
            self.companion.trigger_happy()

    def on_word_learned(self, word: str) -> None:
        if hasattr(self, "companion"):
            self.companion.trigger_learned(word)

    def _open_history_menu(self) -> None:
        menu = QMenu(self)
        act_star = QAction("✓ Show starred only" if self._starred_only else "Show starred only", menu)
        act_star.triggered.connect(self._toggle_starred_filter)
        menu.addAction(act_star)

        act_dict = QAction("Start hands-free dictation", menu)
        act_dict.triggered.connect(self.request_start_dictation.emit)
        menu.addAction(act_dict)

        menu.addSeparator()

        act_exp = QAction("Export transcripts…", menu)
        act_exp.triggered.connect(self._export_history)
        menu.addAction(act_exp)

        act_clr = QAction("Clear all history…", menu)
        act_clr.triggered.connect(self._clear_history)
        menu.addAction(act_clr)

        pos = self.btn_more.mapToGlobal(QPoint(self.btn_more.width() - menu.sizeHint().width(), self.btn_more.height() + 4))
        menu.exec(pos)

    def _toggle_starred_filter(self) -> None:
        self._starred_only = not self._starred_only
        self.txt_search.setPlaceholderText("Search starred transcripts…" if self._starred_only else "Search transcripts…")
        self.refresh_history()

    # ------------------------------------------------------------------
    # Page 1: Models (Clean 3-Column Liquid Metal Cards)
    # ------------------------------------------------------------------

    def _build_models_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 10, 28, 12)
        outer.setSpacing(14)

        self._model_cards_lay = QHBoxLayout()
        self._model_cards_lay.setSpacing(14)
        outer.addLayout(self._model_cards_lay, 1)

        # Whisper Language row (shown only when Whisper is selected)
        self._lang_card = GlassCard(radius=15.0)
        l_lay = QHBoxLayout(self._lang_card)
        l_lay.setContentsMargins(20, 13, 20, 13)
        lbl_l = QLabel("Whisper language")
        lbl_l.setStyleSheet("font-size: 9.4pt; font-weight: 500; color: #E4E4E7;")
        l_lay.addWidget(lbl_l, 1)

        self.cmb_whisper_lang = QComboBox()
        self.cmb_whisper_lang.setMinimumWidth(240)
        for code, name in WHISPER_LANGUAGES:
            self.cmb_whisper_lang.addItem(name, code)
        self.cmb_whisper_lang.currentIndexChanged.connect(self._save_from_ui)
        l_lay.addWidget(self.cmb_whisper_lang)
        outer.addWidget(self._lang_card)

        # Local Read-Aloud Voice card (Kokoro-82M INT8 ONNX — 100% local, Apache 2.0)
        tts_card = GlassCard(radius=18.0)
        t_lay = QHBoxLayout(tts_card)
        t_lay.setContentsMargins(20, 14, 20, 14)
        t_lay.setSpacing(12)

        t_info = QVBoxLayout()
        t_info.setSpacing(2)
        t_title = QLabel("Read Aloud · Kokoro-82M")
        t_title.setStyleSheet(
            f'font-family: "{FONT_DISPLAY}", "{FONT_SANS}"; font-size: 11.5pt; font-weight: 700; color: #FAF5EF;'
        )
        t_info.addWidget(t_title)
        self._lbl_tts_status = QLabel("100% local ONNX voice")
        self._lbl_tts_status.setStyleSheet("font-size: 8.1pt; color: #A69EA8;")
        t_info.addWidget(self._lbl_tts_status)
        t_lay.addLayout(t_info, 1)

        self.cmb_tts_voice = QComboBox()
        self.cmb_tts_voice.setMinimumWidth(220)
        for vid, label, _lang in TTS_VOICES:
            self.cmb_tts_voice.addItem(label, vid)
        self.cmb_tts_voice.currentIndexChanged.connect(self._save_from_ui)
        t_lay.addWidget(self.cmb_tts_voice)

        self.cmb_tts_speed = QComboBox()
        self.cmb_tts_speed.setFixedWidth(84)
        for sp in TTS_SPEED_STEPS:
            txt = f"{sp:.2f}".rstrip("0").rstrip(".") + "×"
            self.cmb_tts_speed.addItem(txt, sp)
        self.cmb_tts_speed.currentIndexChanged.connect(self._save_from_ui)
        t_lay.addWidget(self.cmb_tts_speed)

        self.btn_tts_preview = QPushButton("Preview")
        self.btn_tts_preview.setObjectName("chromeAction")
        self.btn_tts_preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tts_preview.clicked.connect(self._preview_tts_voice)
        t_lay.addWidget(self.btn_tts_preview)

        outer.addWidget(tts_card)
        self.refresh_tts_status()

        return page

    def _preview_tts_voice(self) -> None:
        self.request_speak_text.emit(
            "Hello! Orate reads your highlighted text aloud privately, right on your laptop."
        )

    def refresh_tts_status(self) -> None:
        if not hasattr(self, "_lbl_tts_status"):
            return
        if is_tts_model_cached():
            self._lbl_tts_status.setText(f"Ready locally · Highlight text & press {self._config.tts_label}")
        else:
            self._lbl_tts_status.setText(f"Downloads once on first use (~115 MB) · {self._config.tts_label}")

    def _rebuild_model_cards(self) -> None:
        while self._model_cards_lay.count():
            item = self._model_cards_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        meta = {
            "parakeet-tdt-0.6b-v3": ("ONNX INT8", "Parakeet TDT v3", "~21x real-time", "25 European"),
            "whisper-large-v3-turbo": ("CTRANSLATE2", "Whisper v3 Turbo", "High accuracy", "99 languages"),
            "whisper-small": ("CTRANSLATE2", "Whisper Small", "Lightweight", "99 languages"),
        }

        for m in MODEL_CATALOG:
            is_active = m["id"] == self._config.model_id
            cached = is_model_cached(m["id"])
            eng_tag, short_title, speed_txt, lang_txt = meta.get(m["id"], ("LOCAL", m["name"], "CPU", m["languages_label"]))

            card = GlassCard(radius=18.0, emphasized=is_active, hoverable=not is_active, dotted=is_active)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(22, 20, 22, 20)
            cl.setSpacing(10)

            lbl_eng = QLabel(eng_tag)
            lbl_eng.setObjectName("monoMicro")
            cl.addWidget(lbl_eng)

            lbl_title = QLabel(short_title)
            lbl_title.setStyleSheet(
                f'font-family: "{FONT_DISPLAY}", "{FONT_SANS}"; font-size: 16pt; font-weight: 700; color: #FAFAFA; letter-spacing: -0.5px;'
            )
            cl.addWidget(lbl_title)

            lbl_desc = QLabel(m["description"])
            lbl_desc.setStyleSheet("font-size: 8.7pt; color: #8B909C; line-height: 1.45;")
            lbl_desc.setWordWrap(True)
            cl.addWidget(lbl_desc)

            for k, v in (("Speed", speed_txt), ("Languages", lang_txt)):
                sep = QFrame()
                sep.setObjectName("hHairline")
                cl.addWidget(sep)
                r = QHBoxLayout()
                lk = QLabel(k)
                lk.setStyleSheet("font-size: 8.4pt; color: #7C808C;")
                lv = QLabel(v)
                lv.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 8pt; color: #E4E7EE;')
                r.addWidget(lk)
                r.addStretch(1)
                r.addWidget(lv)
                cl.addLayout(r)

            cl.addStretch(1)

            if is_active:
                btn = QPushButton("Active")
                btn.setObjectName("chromeAction")
                btn.setEnabled(False)
            else:
                btn = QPushButton("Use" if cached else f"Download ({m['size_label']})")
                btn.setObjectName("chromeAction")
                btn.setEnabled(not self._model_busy)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            mid = m["id"]
            btn.clicked.connect(lambda checked=False, _m=mid: self.request_model_select.emit(_m))
            cl.addWidget(btn)

            self._model_cards_lay.addWidget(card, 1)

        active_info = next((m for m in MODEL_CATALOG if m["id"] == self._config.model_id), MODEL_CATALOG[0])
        self._lang_card.setVisible(bool(active_info.get("supports_language_hint", False)))

    # ------------------------------------------------------------------
    # Page 2: Settings (Calm, Uncluttered, Zero Button Clutter)
    # ------------------------------------------------------------------

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 10, 28, 10)
        outer.setSpacing(14)

        bento = QHBoxLayout()
        bento.setSpacing(14)

        # Left column: Shortcut + Microphone + Quiet Data Links
        left = QVBoxLayout()
        left.setSpacing(14)

        # Shortcuts card (Dictate + Read Aloud — clean two-row inline controls)
        hk_card = GlassCard(radius=18.0)
        hk_lay = QVBoxLayout(hk_card)
        hk_lay.setContentsMargins(20, 15, 20, 14)
        hk_lay.setSpacing(10)

        lbl_hk = QLabel("SHORTCUTS")
        lbl_hk.setObjectName("monoMicro")
        hk_lay.addWidget(lbl_hk)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(10)
        lbl_ptt_t = QLabel("Dictate")
        lbl_ptt_t.setFixedWidth(74)
        lbl_ptt_t.setStyleSheet("font-size: 9pt; color: #C4BCC8;")
        hk_row.addWidget(lbl_ptt_t)
        self.settings_hotkey = InlineHotkeyControl(self._config.ptt_label, presets=HOTKEY_PRESETS)
        self.settings_hotkey.clicked_record.connect(lambda: self._toggle_capture("ptt"))
        self.settings_hotkey.preset_selected.connect(self._apply_preset)
        hk_row.addWidget(self.settings_hotkey)
        hk_row.addStretch(1)

        self.btn_change_hk = QPushButton("Change")
        self.btn_change_hk.setObjectName("textLink")
        self.btn_change_hk.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_change_hk.clicked.connect(lambda: self._toggle_capture("ptt"))
        hk_row.addWidget(self.btn_change_hk)
        hk_lay.addLayout(hk_row)

        tts_hk_row = QHBoxLayout()
        tts_hk_row.setSpacing(10)
        lbl_tts_t = QLabel("Read aloud")
        lbl_tts_t.setFixedWidth(74)
        lbl_tts_t.setStyleSheet("font-size: 9pt; color: #C4BCC8;")
        tts_hk_row.addWidget(lbl_tts_t)
        self.settings_tts_hotkey = InlineHotkeyControl(self._config.tts_label, presets=TTS_HOTKEY_PRESETS)
        self.settings_tts_hotkey.clicked_record.connect(lambda: self._toggle_capture("tts"))
        self.settings_tts_hotkey.preset_selected.connect(self._apply_tts_preset)
        tts_hk_row.addWidget(self.settings_tts_hotkey)
        tts_hk_row.addStretch(1)

        self.btn_change_tts_hk = QPushButton("Change")
        self.btn_change_tts_hk.setObjectName("textLink")
        self.btn_change_tts_hk.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_change_tts_hk.clicked.connect(lambda: self._toggle_capture("tts"))
        tts_hk_row.addWidget(self.btn_change_tts_hk)
        hk_lay.addLayout(tts_hk_row)

        hk_note = QLabel("Click any shortcut to record custom keys · Right-click for presets")
        hk_note.setStyleSheet("font-size: 8pt; color: #8E8696;")
        hk_note.setWordWrap(True)
        hk_lay.addWidget(hk_note)
        left.addWidget(hk_card)

        # Audio input card (no redundant Refresh button — auto-refreshes when opening Settings!)
        mic_card = GlassCard(radius=18.0)
        mic_lay = QVBoxLayout(mic_card)
        mic_lay.setContentsMargins(22, 18, 22, 18)
        mic_lay.setSpacing(12)

        lbl_m = QLabel("MICROPHONE")
        lbl_m.setObjectName("monoMicro")
        mic_lay.addWidget(lbl_m)

        self.cmb_mic = QComboBox()
        self.cmb_mic.currentIndexChanged.connect(self._on_mic_changed)
        mic_lay.addWidget(self.cmb_mic)

        self.mic_meter = GlassMicMeter()
        mic_lay.addWidget(self.mic_meter)
        left.addWidget(mic_card)

        # Compact Adaptive Dictionary card (press Enter to add 'wrong -> right' or custom word)
        dict_card = GlassCard(radius=18.0)
        d_lay = QVBoxLayout(dict_card)
        d_lay.setContentsMargins(20, 15, 20, 14)
        d_lay.setSpacing(8)

        d_hdr = QHBoxLayout()
        lbl_d = QLabel("DICTIONARY")
        lbl_d.setObjectName("monoMicro")
        d_hdr.addWidget(lbl_d, 1)
        self._lbl_dict_cnt = QLabel("0 entries")
        self._lbl_dict_cnt.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 7.3pt; color: #7C808C;')
        d_hdr.addWidget(self._lbl_dict_cnt)
        d_lay.addLayout(d_hdr)

        self.txt_dict_add = QLineEdit()
        self.txt_dict_add.setObjectName("minimalSearch")
        self.txt_dict_add.setPlaceholderText("Add word or 'orange -> Orate' (Enter)")
        self.txt_dict_add.returnPressed.connect(self._on_add_dictionary_entry)
        d_lay.addWidget(self.txt_dict_add)

        dict_scroll = QScrollArea()
        dict_scroll.setWidgetResizable(True)
        dict_scroll.setMaximumHeight(112)
        self._dict_container = QWidget()
        self._dict_container.setObjectName("scrollInner")
        self._dict_lay = QVBoxLayout(self._dict_container)
        self._dict_lay.setContentsMargins(0, 0, 2, 0)
        self._dict_lay.setSpacing(2)
        dict_scroll.setWidget(self._dict_container)
        d_lay.addWidget(dict_scroll)
        left.addWidget(dict_card, 1)

        # Quiet data links row (no chunky buttons!)
        data_row = QHBoxLayout()
        data_row.setContentsMargins(4, 2, 4, 0)
        data_row.setSpacing(14)
        for text, slot in (
            ("Open data folder", self._open_data_folder),
            ("Export transcripts", self._export_history),
            ("Wipe history", self._clear_history),
        ):
            lnk = QPushButton(text)
            lnk.setObjectName("textLink")
            lnk.setCursor(Qt.CursorShape.PointingHandCursor)
            lnk.clicked.connect(slot)
            data_row.addWidget(lnk)
        data_row.addStretch(1)
        left.addLayout(data_row)

        # Right column: Calm Toggle List
        beh_card = GlassCard(radius=18.0)
        beh_lay = QVBoxLayout(beh_card)
        beh_lay.setContentsMargins(22, 18, 22, 18)
        beh_lay.setSpacing(10)

        lbl_b = QLabel("BEHAVIOR")
        lbl_b.setObjectName("monoMicro")
        beh_lay.addWidget(lbl_b)

        self.chk_hide_idle = GlassSettingRow("Hide pill when idle")
        self.chk_mute = GlassSettingRow("Mute audio while dictating")
        self.chk_sounds = GlassSettingRow("Acoustic chimes")
        self.chk_clipboard = GlassSettingRow("Restore clipboard after paste")
        self.chk_trailing_space = GlassSettingRow("Add trailing space")
        self.chk_auto_learn = GlassSettingRow("Auto-learn from edits")
        self.chk_startup = GlassSettingRow("Start with Windows")

        rows = (
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
            self.chk_auto_learn,
            self.chk_startup,
        )
        for idx, row in enumerate(rows):
            row.toggled.connect(self._save_from_ui)
            beh_lay.addWidget(row)
            if idx < len(rows) - 1:
                sep = QFrame()
                sep.setObjectName("hHairline")
                beh_lay.addWidget(sep)

        sep_d = QFrame()
        sep_d.setObjectName("hHairline")
        beh_lay.addWidget(sep_d)

        dock_row = QHBoxLayout()
        dock_row.setContentsMargins(0, 4, 0, 0)
        dock_lbl = QLabel("Pill position")
        dock_lbl.setStyleSheet("font-size: 9.4pt; font-weight: 500; color: #F4F4F5;")
        dock_row.addWidget(dock_lbl)
        self.cmb_dock = QComboBox()
        self.cmb_dock.setMinimumHeight(32)
        self.cmb_dock.addItem("Bottom center", "bottom")
        self.cmb_dock.addItem("Top center", "top")
        self.cmb_dock.currentIndexChanged.connect(self._save_from_ui)
        dock_row.addWidget(self.cmb_dock, 1)
        beh_lay.addLayout(dock_row)
        beh_lay.addStretch(1)

        bento.addLayout(left, 50)
        bento.addWidget(beh_card, 50)
        outer.addLayout(bento, 1)
        return page

    # ------------------------------------------------------------------
    # Navigation & Sync
    # ------------------------------------------------------------------

    def _switch_tab(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_btns):
            btn.setObjectName("navTextActive" if i == index else "navText")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if index == 0:
            if self.isVisible() and hasattr(self, "companion"):
                self.companion.react_to_event("greet")
            if self._ambient_ear_enabled and self.isVisible() and self._live_state == "idle":
                self._start_ambient_ear()
        else:
            self._stop_ambient_ear()

        if index == 1:
            self._rebuild_model_cards()
        if index == 2:
            self._populate_mics()
            self.refresh_dictionary()
            if self.isVisible():
                self._restart_mic_meter()
                self._meter_timer.start()
        else:
            self._stop_mic_meter()
            self._meter_timer.stop()

    def open_page(self, tab_index: int = 0) -> None:
        self.sync_from_config()
        self.refresh_history()
        self._switch_tab(tab_index)
        self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.raise_()
        self.activateWindow()

    def set_model_status(self, text: str, busy: bool) -> None:
        self._model_busy = busy
        self._rebuild_model_cards()

    def sync_from_config(self) -> None:
        widgets = (
            self.cmb_whisper_lang,
            self.cmb_tts_voice,
            self.cmb_tts_speed,
            self.cmb_mic,
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
            self.chk_auto_learn,
            self.chk_startup,
            self.cmb_dock,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            lidx = self.cmb_whisper_lang.findData(self._config.whisper_language)
            if lidx >= 0:
                self.cmb_whisper_lang.setCurrentIndex(lidx)
            vidx = self.cmb_tts_voice.findData(self._config.tts_voice)
            if vidx >= 0:
                self.cmb_tts_voice.setCurrentIndex(vidx)
            sidx = self.cmb_tts_speed.findData(self._config.tts_speed)
            if sidx >= 0:
                self.cmb_tts_speed.setCurrentIndex(sidx)
            self._populate_mics()
            self.chk_hide_idle.setChecked(self._config.hide_pill_when_idle)
            self.chk_mute.setChecked(self._config.mute_system_audio)
            self.chk_sounds.setChecked(self._config.enable_sounds)
            self.chk_clipboard.setChecked(self._config.restore_clipboard)
            self.chk_trailing_space.setChecked(self._config.add_trailing_space)
            self.chk_auto_learn.setChecked(self._config.auto_learn_edits)
            self.chk_startup.setChecked(is_startup_enabled())
            didx = self.cmb_dock.findData(self._config.dock_edge)
            if didx >= 0:
                self.cmb_dock.setCurrentIndex(didx)
            self._refresh_hotkey_ui()
            self._rebuild_model_cards()
            self.refresh_tts_status()
            if hasattr(self, "companion"):
                tag_map = {
                    "parakeet-tdt-0.6b-v3": "PARAKEET v3",
                    "whisper-large-v3-turbo": "WHISPER TURBO",
                    "whisper-small": "WHISPER SMALL",
                }
                self.companion.set_model_tag(tag_map.get(self._config.model_id, "LOCAL STT"))
            self._update_whisper_quote()
        finally:
            for w in widgets:
                w.blockSignals(False)

    # ------------------------------------------------------------------
    # History Refresh (Compact Single-Line Collapsible Rows)
    # ------------------------------------------------------------------

    def refresh_history(self) -> None:
        st = self._history.get_stats()
        if st.total_words > 0:
            self.lbl_words.setText(f"{st.total_words:,} words spoken")
        else:
            self.lbl_words.setText("Ready to listen")
        self.lbl_meta.setText("starred" if self._starred_only else "")
        self.lbl_meta.setVisible(self._starred_only)

        while self._feed_lay.count():
            item = self._feed_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        query = self.txt_search.text() if hasattr(self, "txt_search") else ""
        entries = self._history.list_entries(query=query, starred_only=self._starred_only, limit=200)

        # Keep collapsed drawer summary & stage whisper quote synced with latest transcript
        all_latest = entries if (not query and not self._starred_only) else self._history.list_entries(limit=1)
        latest_txt = all_latest[0].text if all_latest else ""
        self._latest_quote_text = latest_txt
        if hasattr(self, "_voice_stage"):
            self._voice_stage.drawer.set_summary(st.total_dictations, latest_txt)
        self._update_whisper_quote()

        if not entries:
            box = QWidget()
            el = QVBoxLayout(box)
            el.setContentsMargins(24, 72, 24, 72)
            el.setSpacing(6)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e1 = QLabel("No matching transcripts" if (query or self._starred_only) else "Nothing dictated yet")
            e2 = QLabel(
                "Try clearing your filter."
                if (query or self._starred_only)
                else f"Hold {self._config.ptt_label} anywhere and speak."
            )
            e1.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e1.setStyleSheet(
                f'font-family: "{FONT_DISPLAY}", "{FONT_SANS}"; font-size: 13.5pt; font-weight: 700; color: #D4D8E2;'
            )
            e2.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e2.setStyleSheet("font-size: 8.8pt; color: #717580;")
            el.addWidget(e1)
            el.addWidget(e2)
            self._feed_lay.addWidget(box)
            self._feed_lay.addStretch(1)
            return

        today = dt.date.today()
        yesterday = today - dt.timedelta(days=1)
        last_group: Optional[str] = None
        row_in_group = 0

        for entry in entries:
            d = dt.datetime.fromtimestamp(entry.created_at).date()
            if d == today:
                group = "TODAY"
            elif d == yesterday:
                group = "YESTERDAY"
            elif (today - d).days < 7:
                group = d.strftime("%A").upper()
            else:
                group = d.strftime("%b %d").upper()

            if group != last_group:
                if last_group is not None:
                    sep = QFrame()
                    sep.setObjectName("rowDivider")
                    self._feed_lay.addWidget(sep)
                hdr = QLabel(group)
                hdr.setObjectName("monoMicro")
                hdr.setContentsMargins(20, 14, 20, 6)
                self._feed_lay.addWidget(hdr)
                hdr_div = QFrame()
                hdr_div.setObjectName("rowDivider")
                self._feed_lay.addWidget(hdr_div)
                last_group = group
                row_in_group = 0

            if row_in_group > 0:
                sep = QFrame()
                sep.setObjectName("rowDivider")
                self._feed_lay.addWidget(sep)

            row = CompactTranscriptRow(entry, alt=(row_in_group % 2 == 1))
            row.speak_requested.connect(self.request_speak_text.emit)
            row.copied.connect(lambda _t: self.companion.react_to_event("copy") if hasattr(self, "companion") else None)
            row.starred_toggled.connect(self._on_toggle_star)
            row.deleted.connect(self._on_delete_entry)
            self._feed_lay.addWidget(row)
            row_in_group += 1

        self._feed_lay.addStretch(1)

    # ------------------------------------------------------------------
    # Actions & Hotkey Capture
    # ------------------------------------------------------------------

    def _on_toggle_star(self, entry_id: int) -> None:
        self._history.toggle_star(entry_id)
        self.refresh_history()
        if hasattr(self, "companion"):
            self.companion.react_to_event("star")

    def _on_delete_entry(self, entry_id: int) -> None:
        self._history.delete(entry_id)
        self.refresh_history()
        if hasattr(self, "companion"):
            self.companion.react_to_event("delete")

    def _clear_history(self) -> None:
        ans = QMessageBox.question(
            self,
            "Clear History",
            "Permanently delete all saved transcripts from this PC?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._history.clear_all()
            self.refresh_history()

    def _export_history(self) -> None:
        path_str, filt = QFileDialog.getSaveFileName(
            self,
            "Export Orate Transcripts",
            str(Path.home() / "orate-transcripts.txt"),
            "Text file (*.txt);;JSON file (*.json)",
        )
        if not path_str:
            return
        out = Path(path_str)
        if out.suffix.lower() == ".json" or "JSON" in filt:
            count = self._history.export_json(out)
        else:
            count = self._history.export_txt(out)
        QMessageBox.information(self, "Export Complete", f"Exported {count} transcripts to:\n{out}")

    def _open_data_folder(self) -> None:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(APPDATA_DIR))

    def _on_add_dictionary_entry(self) -> None:
        raw = self.txt_dict_add.text().strip()
        if not raw:
            return
        if "->" in raw:
            left, right = raw.split("->", 1)
            self._dictionary.add_rule(left.strip(), right.strip(), source="manual")
        elif "→" in raw:
            left, right = raw.split("→", 1)
            self._dictionary.add_rule(left.strip(), right.strip(), source="manual")
        else:
            self._dictionary.add_word(raw)
        self.txt_dict_add.clear()
        self.refresh_dictionary()

    def refresh_dictionary(self) -> None:
        if not hasattr(self, "_dict_lay"):
            return
        while self._dict_lay.count():
            item = self._dict_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        rules = self._dictionary.list_rules()
        rule_targets = {r.right.lower() for r in rules}
        standalone = [w for w in self._dictionary.list_words() if w.lower() not in rule_targets]
        total = len(rules) + len(standalone)
        self._lbl_dict_cnt.setText(f"{total} {'entry' if total == 1 else 'entries'}")

        if total == 0:
            lbl = QLabel("Edits you make after pasting appear here automatically.")
            lbl.setStyleSheet("font-size: 8.1pt; color: #6E727E; padding: 4px 2px;")
            lbl.setWordWrap(True)
            self._dict_lay.addWidget(lbl)
            return

        for r in rules[:30]:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(4, 3, 2, 3)
            rl.setSpacing(6)
            tag = "auto" if r.source == "auto" else "manual"
            lbl = QLabel(f"{r.wrong}  →  {r.right}")
            lbl.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 8pt; color: #E4E7EE;')
            rl.addWidget(lbl, 1)
            src_lbl = QLabel(tag)
            src_lbl.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 7pt; color: #6B6F7C;')
            rl.addWidget(src_lbl)
            btn_x = QPushButton()
            btn_x.setObjectName("rowIcon")
            btn_x.setIcon(_make_icon("close", "#8E93A0", 11))
            btn_x.setIconSize(QSize(10, 10))
            btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
            wrong_k = r.wrong
            btn_x.clicked.connect(lambda checked=False, _w=wrong_k: self._remove_dict_rule(_w))
            rl.addWidget(btn_x)
            self._dict_lay.addWidget(row)

        for w_term in standalone[:30]:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(4, 3, 2, 3)
            rl.setSpacing(6)
            lbl = QLabel(w_term)
            lbl.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 8pt; color: #E4E7EE;')
            rl.addWidget(lbl, 1)
            btn_x = QPushButton()
            btn_x.setObjectName("rowIcon")
            btn_x.setIcon(_make_icon("close", "#8E93A0", 11))
            btn_x.setIconSize(QSize(10, 10))
            btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
            term_k = w_term
            btn_x.clicked.connect(lambda checked=False, _t=term_k: self._remove_dict_word(_t))
            rl.addWidget(btn_x)
            self._dict_lay.addWidget(row)

    def _remove_dict_rule(self, wrong: str) -> None:
        self._dictionary.remove_rule(wrong)
        self.refresh_dictionary()

    def _remove_dict_word(self, word: str) -> None:
        self._dictionary.remove_word(word)
        self.refresh_dictionary()

    def _refresh_hotkey_ui(self) -> None:
        self.inline_hotkey.set_hotkey_label(self._config.ptt_label)
        self.settings_hotkey.set_hotkey_label(self._config.ptt_label)
        if hasattr(self, "settings_tts_hotkey"):
            self.settings_tts_hotkey.set_hotkey_label(self._config.tts_label)
        self.refresh_tts_status()
        self._update_whisper_quote()

    def _apply_preset(self, preset: dict) -> None:
        self._stop_capture_ui()
        self._config.ptt_vks = list(preset["vks"])
        self._config.ptt_label = preset["label"]
        self._config.save()
        self._refresh_hotkey_ui()
        self.config_changed.emit()
        if hasattr(self, "companion"):
            self.companion.react_to_event("config")

    def _apply_tts_preset(self, preset: dict) -> None:
        self._stop_capture_ui()
        self._config.tts_vks = list(preset["vks"])
        self._config.tts_label = preset["label"]
        self._config.save()
        self._refresh_hotkey_ui()
        self.config_changed.emit()
        if hasattr(self, "companion"):
            self.companion.react_to_event("config")

    def _toggle_capture(self, target: str = "ptt") -> None:
        if self._capturing:
            prev = self._capture_target
            self._stop_capture_ui()
            self.request_capture_stop.emit()
            if prev == target:
                return
        self._capturing = True
        self._capture_target = target
        if target == "tts":
            self.btn_change_tts_hk.setText("Cancel (Esc)")
            self.settings_tts_hotkey.set_capturing(True)
        else:
            self.btn_change_hk.setText("Cancel (Esc)")
            self.inline_hotkey.set_capturing(True)
            self.settings_hotkey.set_capturing(True)
        self.request_capture_start.emit()

    def on_capture_preview(self, vks: list[int]) -> None:
        if self._capturing:
            txt = format_vks(vks)
            if self._capture_target == "tts":
                self.settings_tts_hotkey.set_capturing(True, preview=txt)
            else:
                self.inline_hotkey.set_capturing(True, preview=txt)
                self.settings_hotkey.set_capturing(True, preview=txt)

    def on_capture_done(self, vks: list[int]) -> None:
        target = self._capture_target
        self._stop_capture_ui()
        if vks:
            if target == "tts":
                self._config.tts_vks = vks
                self._config.tts_label = format_vks(vks)
            else:
                self._config.ptt_vks = vks
                self._config.ptt_label = format_vks(vks)
            self._config.save()
            self._refresh_hotkey_ui()
            self.config_changed.emit()

    def on_capture_cancelled(self) -> None:
        self._stop_capture_ui()

    def _stop_capture_ui(self) -> None:
        self._capturing = False
        self.btn_change_hk.setText("Change")
        self.inline_hotkey.set_capturing(False)
        self.settings_hotkey.set_capturing(False)
        if hasattr(self, "btn_change_tts_hk"):
            self.btn_change_tts_hk.setText("Change")
            self.settings_tts_hotkey.set_capturing(False)

    def _populate_mics(self) -> None:
        self.cmb_mic.blockSignals(True)
        try:
            self.cmb_mic.clear()
            self.cmb_mic.addItem("System Default", "")
            selected_idx = 0
            for dev in list_input_devices():
                label = f"{dev.name} (Default)" if dev.is_default else dev.name
                self.cmb_mic.addItem(label, dev.name)
                if dev.name == self._config.mic_device_name:
                    selected_idx = self.cmb_mic.count() - 1
            self.cmb_mic.setCurrentIndex(selected_idx)
        finally:
            self.cmb_mic.blockSignals(False)

    def _on_mic_changed(self) -> None:
        self._save_from_ui()
        if self.isVisible() and self._stack.currentIndex() == 2:
            self._restart_mic_meter()

    def _save_from_ui(self) -> None:
        self._config.whisper_language = self.cmb_whisper_lang.currentData() or "auto"
        self._config.tts_voice = self.cmb_tts_voice.currentData() or "af_heart"
        self._config.tts_speed = float(self.cmb_tts_speed.currentData() or 1.0)
        self._config.mic_device_name = self.cmb_mic.currentData() or ""
        self._config.hide_pill_when_idle = self.chk_hide_idle.isChecked()
        self._config.mute_system_audio = self.chk_mute.isChecked()
        self._config.enable_sounds = self.chk_sounds.isChecked()
        self._config.restore_clipboard = self.chk_clipboard.isChecked()
        self._config.add_trailing_space = self.chk_trailing_space.isChecked()
        self._config.auto_learn_edits = self.chk_auto_learn.isChecked()
        self._config.dock_edge = self.cmb_dock.currentData() or "bottom"
        self._config.launch_at_startup = self.chk_startup.isChecked()
        self._config.save()
        self.config_changed.emit()

    # ------------------------------------------------------------------
    # Window Lifecycle & Live Mic Meter
    # ------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        enable_win_acrylic(int(self.winId()))
        if self._stack.currentIndex() == 0 and self._ambient_ear_enabled and self._live_state == "idle":
            self._start_ambient_ear()
        if self._stack.currentIndex() == 2:
            self._restart_mic_meter()
            self._meter_timer.start()

    def closeEvent(self, event) -> None:
        if self._capturing:
            self._stop_capture_ui()
            self.request_capture_stop.emit()
        self._stop_ambient_ear()
        self._stop_mic_meter()
        self._meter_timer.stop()
        event.ignore()
        self.hide()

    def _set_ambient_ear(self, enabled: bool) -> None:
        self._ambient_ear_enabled = bool(enabled)
        if enabled and self.isVisible() and self._stack.currentIndex() == 0 and self._live_state == "idle":
            self._start_ambient_ear()
        else:
            self._stop_ambient_ear()

    def _start_ambient_ear(self) -> None:
        self._stop_ambient_ear()
        try:
            dev_idx = resolve_device_index(self._config.mic_device_name)

            def _cb(indata, frames, time_info, status):
                mono = indata[:, 0]
                if mono.size < 64:
                    return
                win = mono * np.hanning(mono.size)
                spec = np.abs(np.fft.rfft(win))
                edges = np.geomspace(2, max(12, spec.size - 1), 12).astype(int)
                bars = []
                for i in range(11):
                    lo = edges[i]
                    hi = max(lo + 1, edges[i + 1])
                    mag = float(np.mean(spec[lo:hi]))
                    val = min(1.0, max(0.0, (mag - 0.14) / 2.6)) ** 0.72
                    bars.append(val)
                self._ambient_bars = bars

            self._ambient_stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                blocksize=512,
                device=dev_idx,
                callback=_cb,
            )
            self._ambient_stream.start()
            self._ambient_timer.start()
        except Exception:
            self._ambient_stream = None
            self._ambient_bars = [0.0] * 11

    def _stop_ambient_ear(self) -> None:
        if hasattr(self, "_ambient_timer"):
            self._ambient_timer.stop()
        if self._ambient_stream is not None:
            try:
                self._ambient_stream.stop()
                self._ambient_stream.close()
            except Exception:
                pass
            self._ambient_stream = None
        self._ambient_bars = [0.0] * 11

    def _tick_ambient_ear(self) -> None:
        if hasattr(self, "companion") and self._live_state == "idle":
            self.companion.update_live_levels(self._ambient_bars)

    def _restart_mic_meter(self) -> None:
        self._stop_mic_meter()
        try:
            dev_idx = resolve_device_index(self._config.mic_device_name)

            def _cb(indata, frames, time_info, status):
                mono = indata[:, 0]
                self._latest_rms = float(np.sqrt(np.mean(mono * mono) + 1e-12))

            self._meter_stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                blocksize=512,
                device=dev_idx,
                callback=_cb,
            )
            self._meter_stream.start()
        except Exception:
            self._meter_stream = None
            self._latest_rms = 0.0

    def _stop_mic_meter(self) -> None:
        if self._meter_stream is not None:
            try:
                self._meter_stream.stop()
                self._meter_stream.close()
            except Exception:
                pass
            self._meter_stream = None
        self._latest_rms = 0.0
        self.mic_meter.set_level(0.0)

    def _tick_meter(self) -> None:
        lvl = min(1.0, max(0.0, (self._latest_rms - 0.002) / 0.10)) ** 0.7
        self.mic_meter.set_level(lvl)
