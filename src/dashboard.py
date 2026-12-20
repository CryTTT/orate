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
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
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
from .config import APPDATA_DIR, HOTKEY_PRESETS, MODEL_CATALOG, WHISPER_LANGUAGES, AppConfig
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

    p.end()
    return QIcon(pm)


MINIMAL_QSS = f"""
QWidget {{
    font-family: "{FONT_SANS}", "Segoe UI";
    color: #F4F4F5;
}}
QWidget#scrollInner {{
    background: transparent;
}}
QLabel {{
    background: transparent;
}}
QFrame#hHairline {{
    background-color: rgba(255, 255, 255, 0.12);
    min-height: 1px;
    max-height: 1px;
}}
QFrame#rowDivider {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(255, 255, 255, 0.04),
        stop:0.15 rgba(255, 255, 255, 0.16),
        stop:0.85 rgba(255, 255, 255, 0.16),
        stop:1 rgba(255, 255, 255, 0.04));
    min-height: 1px;
    max-height: 1px;
}}
QPushButton#navText {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background: transparent;
    color: #828694;
    border: 1px solid transparent;
    border-radius: 13px;
    padding: 5px 15px;
    font-size: 9.3pt;
    font-weight: 500;
}}
QPushButton#navText:hover {{
    color: #F4F5F8;
    background-color: rgba(255, 255, 255, 0.06);
}}
QPushButton#navTextActive {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 0.22), stop:0.5 rgba(220, 226, 238, 0.10), stop:1 rgba(255, 255, 255, 0.14));
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 0.34);
    border-radius: 13px;
    padding: 5px 15px;
    font-size: 9.3pt;
    font-weight: 600;
}}
QPushButton#winCtrlBare {{
    background: transparent;
    border: none;
    border-radius: 11px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}
QPushButton#winCtrlBare:hover {{
    background-color: rgba(255, 255, 255, 0.12);
}}
QLabel#quietMetricNum {{
    font-family: "{FONT_DISPLAY}", "{FONT_SANS}";
    font-size: 16pt;
    font-weight: 700;
    color: #FAFAFA;
    letter-spacing: -0.5px;
}}
QLabel#quietMetricMeta {{
    font-family: "{FONT_MONO}", "Consolas";
    font-size: 8.1pt;
    color: #7E828E;
}}
QLabel#monoMicro {{
    font-family: "{FONT_MONO}", "Consolas";
    font-size: 7.4pt;
    font-weight: 600;
    color: #A4A9B4;
    letter-spacing: 0.9px;
}}
QLineEdit#minimalSearch {{
    background-color: rgba(255, 255, 255, 0.04);
    color: #FAFAFA;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
    padding: 8px 13px;
    font-size: 9.2pt;
}}
QLineEdit#minimalSearch:focus {{
    background-color: rgba(255, 255, 255, 0.075);
    border-color: rgba(255, 255, 255, 0.28);
}}
QPushButton#subtleIconBtn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
}}
QPushButton#subtleIconBtn:hover {{
    background-color: rgba(255, 255, 255, 0.09);
    border-color: rgba(255, 255, 255, 0.14);
}}
QPushButton#rowIcon {{
    background: transparent;
    border: none;
    border-radius: 6px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}
QPushButton#rowIcon:hover {{
    background-color: rgba(255, 255, 255, 0.12);
}}
QWidget#compactRow {{
    background: transparent;
}}
QWidget#compactRowAlt {{
    background-color: rgba(255, 255, 255, 0.028);
}}
QWidget#compactRow:hover, QWidget#compactRowAlt:hover {{
    background-color: rgba(255, 255, 255, 0.075);
}}
QLabel#rowTime {{
    font-family: "{FONT_MONO}", "Consolas";
    font-size: 8pt;
    color: #8D92A0;
}}
QLabel#rowPreview {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9.7pt;
    color: #F4F5F8;
}}
QLabel#rowExpanded {{
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9.8pt;
    color: #FFFFFF;
    line-height: 1.5;
}}
QLabel#rowSubMeta {{
    font-family: "{FONT_MONO}", "Consolas";
    font-size: 7.5pt;
    color: #848996;
}}
QPushButton#chromeAction {{
    font-family: "{FONT_SANS}", "Segoe UI";
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #FFFFFF, stop:0.52 #D7DCE4, stop:1 #ECEFF4);
    color: #09090B;
    border: 1px solid rgba(255, 255, 255, 0.92);
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 9pt;
    font-weight: 700;
}}
QPushButton#chromeAction:hover {{
    background: #FFFFFF;
}}
QPushButton#chromeAction:disabled {{
    background: transparent;
    color: #6E717C;
    border: 1px solid rgba(255, 255, 255, 0.10);
}}
QPushButton#textLink {{
    font-family: "{FONT_MONO}", "Consolas";
    background: transparent;
    color: #9CA1AE;
    border: none;
    padding: 4px 6px;
    font-size: 8pt;
    font-weight: 500;
}}
QPushButton#textLink:hover {{
    color: #FFFFFF;
}}
QComboBox {{
    background-color: rgba(255, 255, 255, 0.055);
    color: #FAFAFA;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 9px;
    padding: 7px 12px;
    min-height: 20px;
}}
QComboBox:hover {{
    background-color: rgba(255, 255, 255, 0.095);
    border-color: rgba(255, 255, 255, 0.25);
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: #141518;
    color: #F4F4F5;
    border: 1px solid rgba(255, 255, 255, 0.16);
    selection-background-color: rgba(255, 255, 255, 0.13);
    outline: 0;
}}
QMenu {{
    background-color: #15161A;
    color: #F4F4F5;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 10px;
    padding: 5px;
    font-family: "{FONT_SANS}", "Segoe UI";
    font-size: 9pt;
}}
QMenu::item {{
    padding: 6px 18px 6px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: rgba(255, 255, 255, 0.12);
}}
QMenu::separator {{
    height: 1px;
    background: rgba(255, 255, 255, 0.08);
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
    background: rgba(255, 255, 255, 0.15);
    border-radius: 2px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(255, 255, 255, 0.30);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""


class InlineHotkeyControl(QWidget):
    """Quiet inline tactile keycap pair — click to rebind immediately, right-click for presets."""

    clicked_record = Signal()
    preset_selected = Signal(dict)

    def __init__(self, label: str = "Ctrl + Win") -> None:
        super().__init__()
        self._label = label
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
            for preset in HOTKEY_PRESETS:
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


class OrateDashboard(QMainWindow):
    """Serene, button-minimal Liquid Metal & Smoked Crystal Glass Dashboard."""

    config_changed = Signal()
    request_model_select = Signal(str)
    request_start_dictation = Signal()
    request_capture_start = Signal()
    request_capture_stop = Signal()

    def __init__(self, config: AppConfig, history: HistoryStore) -> None:
        super().__init__()
        load_bundled_fonts(QApplication.instance())

        self._config = config
        self._history = history
        self._starred_only = False
        self._capturing = False
        self._model_busy = False
        self._drag_offset: Optional[QPoint] = None
        self._meter_stream: Optional[sd.InputStream] = None
        self._latest_rms = 0.0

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
        lbl_priv = QLabel("100% on-device · zero cloud")
        lbl_priv.setStyleSheet(f'font-family: "{FONT_MONO}"; font-size: 7.1pt; color: #52555F;')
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

        self._switch_tab(0)
        self.sync_from_config()
        self.refresh_history()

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
        for idx, title in enumerate(("History", "Models", "Settings")):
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
    # Page 0: History (Radically Calm — Zero Button Clutter!)
    # ------------------------------------------------------------------

    def _build_history_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 6, 28, 10)
        outer.setSpacing(14)

        # Quiet single-line status + inline clickable hotkey keycaps
        hdr = QHBoxLayout()
        hdr.setSpacing(12)

        self.lbl_words = QLabel("0 words")
        self.lbl_words.setObjectName("quietMetricNum")
        hdr.addWidget(self.lbl_words)

        self.lbl_meta = QLabel("·  — WPM  ·  local")
        self.lbl_meta.setObjectName("quietMetricMeta")
        hdr.addWidget(self.lbl_meta, 0, Qt.AlignmentFlag.AlignVCenter)

        hdr.addStretch(1)

        self.inline_hotkey = InlineHotkeyControl(self._config.ptt_label)
        self.inline_hotkey.clicked_record.connect(self._toggle_capture)
        self.inline_hotkey.preset_selected.connect(self._apply_preset)
        hdr.addWidget(self.inline_hotkey, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(hdr)

        # Single quiet search line + ONE subtle '···' overflow menu (replaces 4 noisy pills!)
        s_row = QHBoxLayout()
        s_row.setSpacing(6)

        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("minimalSearch")
        self.txt_search.setPlaceholderText("Search transcripts…")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.textChanged.connect(self.refresh_history)
        s_row.addWidget(self.txt_search, 1)

        self.btn_more = QPushButton()
        self.btn_more.setObjectName("subtleIconBtn")
        self.btn_more.setIcon(_make_icon("dots", "#9CA1AE", 16))
        self.btn_more.setIconSize(QSize(16, 16))
        self.btn_more.setToolTip("Filter, export, or clear history")
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.clicked.connect(self._open_history_menu)
        s_row.addWidget(self.btn_more)
        outer.addLayout(s_row)

        # Single distinctly elevated smoked-silver Liquid Glass chamber holding collapsible rows
        sheet = GlassCard(radius=18.0, elevated_surface=True)
        s_lay = QVBoxLayout(sheet)
        s_lay.setContentsMargins(1, 3, 1, 3)
        s_lay.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._feed_container = QWidget()
        self._feed_container.setObjectName("scrollInner")
        self._feed_lay = QVBoxLayout(self._feed_container)
        self._feed_lay.setContentsMargins(0, 2, 0, 10)
        self._feed_lay.setSpacing(0)
        scroll.setWidget(self._feed_container)
        s_lay.addWidget(scroll)

        outer.addWidget(sheet, 1)
        return page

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

        return page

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

        # Shortcut card (ONE clean inline control — no 6-button clutter!)
        hk_card = GlassCard(radius=18.0, dotted=True)
        hk_lay = QVBoxLayout(hk_card)
        hk_lay.setContentsMargins(22, 18, 22, 18)
        hk_lay.setSpacing(12)

        lbl_hk = QLabel("SHORTCUT")
        lbl_hk.setObjectName("monoMicro")
        hk_lay.addWidget(lbl_hk)

        hk_row = QHBoxLayout()
        self.settings_hotkey = InlineHotkeyControl(self._config.ptt_label)
        self.settings_hotkey.clicked_record.connect(self._toggle_capture)
        self.settings_hotkey.preset_selected.connect(self._apply_preset)
        hk_row.addWidget(self.settings_hotkey)
        hk_row.addStretch(1)

        self.btn_change_hk = QPushButton("Change")
        self.btn_change_hk.setObjectName("textLink")
        self.btn_change_hk.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_change_hk.clicked.connect(self._toggle_capture)
        hk_row.addWidget(self.btn_change_hk)
        hk_lay.addLayout(hk_row)

        hk_note = QLabel("Click keys to record any shortcut · Right-click for presets · Space locks hands-free")
        hk_note.setStyleSheet("font-size: 8.2pt; color: #747884;")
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
        left.addStretch(1)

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
        self.chk_startup = GlassSettingRow("Start with Windows")

        rows = (
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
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

        if index == 1:
            self._rebuild_model_cards()
        if index == 2:
            self._populate_mics()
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
            self.cmb_mic,
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
            self.chk_startup,
            self.cmb_dock,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            lidx = self.cmb_whisper_lang.findData(self._config.whisper_language)
            if lidx >= 0:
                self.cmb_whisper_lang.setCurrentIndex(lidx)
            self._populate_mics()
            self.chk_hide_idle.setChecked(self._config.hide_pill_when_idle)
            self.chk_mute.setChecked(self._config.mute_system_audio)
            self.chk_sounds.setChecked(self._config.enable_sounds)
            self.chk_clipboard.setChecked(self._config.restore_clipboard)
            self.chk_trailing_space.setChecked(self._config.add_trailing_space)
            self.chk_startup.setChecked(is_startup_enabled())
            didx = self.cmb_dock.findData(self._config.dock_edge)
            if didx >= 0:
                self.cmb_dock.setCurrentIndex(didx)
            self._refresh_hotkey_ui()
            self._rebuild_model_cards()
        finally:
            for w in widgets:
                w.blockSignals(False)

    # ------------------------------------------------------------------
    # History Refresh (Compact Single-Line Collapsible Rows)
    # ------------------------------------------------------------------

    def refresh_history(self) -> None:
        st = self._history.get_stats()
        self.lbl_words.setText(f"{st.total_words:,} words")
        bits = []
        if st.avg_wpm > 0:
            bits.append(f"{st.avg_wpm} WPM")
        if st.avg_latency_ms > 0:
            bits.append(f"{st.avg_latency_ms} ms")
        if self._starred_only:
            bits.append("starred")
        self.lbl_meta.setText(("·  " + "  ·  ".join(bits)) if bits else "·  ready")

        while self._feed_lay.count():
            item = self._feed_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        query = self.txt_search.text() if hasattr(self, "txt_search") else ""
        entries = self._history.list_entries(query=query, starred_only=self._starred_only, limit=200)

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

    def _on_delete_entry(self, entry_id: int) -> None:
        self._history.delete(entry_id)
        self.refresh_history()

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

    def _refresh_hotkey_ui(self) -> None:
        self.inline_hotkey.set_hotkey_label(self._config.ptt_label)
        self.settings_hotkey.set_hotkey_label(self._config.ptt_label)

    def _apply_preset(self, preset: dict) -> None:
        self._stop_capture_ui()
        self._config.ptt_vks = list(preset["vks"])
        self._config.ptt_label = preset["label"]
        self._config.save()
        self._refresh_hotkey_ui()
        self.config_changed.emit()

    def _toggle_capture(self) -> None:
        if self._capturing:
            self._stop_capture_ui()
            self.request_capture_stop.emit()
        else:
            self._capturing = True
            self.btn_change_hk.setText("Cancel (Esc)")
            self.inline_hotkey.set_capturing(True)
            self.settings_hotkey.set_capturing(True)
            self.request_capture_start.emit()

    def on_capture_preview(self, vks: list[int]) -> None:
        if self._capturing:
            txt = format_vks(vks)
            self.inline_hotkey.set_capturing(True, preview=txt)
            self.settings_hotkey.set_capturing(True, preview=txt)

    def on_capture_done(self, vks: list[int]) -> None:
        self._stop_capture_ui()
        if vks:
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
        self._config.mic_device_name = self.cmb_mic.currentData() or ""
        self._config.hide_pill_when_idle = self.chk_hide_idle.isChecked()
        self._config.mute_system_audio = self.chk_mute.isChecked()
        self._config.enable_sounds = self.chk_sounds.isChecked()
        self._config.restore_clipboard = self.chk_clipboard.isChecked()
        self._config.add_trailing_space = self.chk_trailing_space.isChecked()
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
        if self._stack.currentIndex() == 2:
            self._restart_mic_meter()
            self._meter_timer.start()

    def closeEvent(self, event) -> None:
        if self._capturing:
            self._stop_capture_ui()
            self.request_capture_stop.emit()
        self._stop_mic_meter()
        self._meter_timer.stop()
        event.ignore()
        self.hide()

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
