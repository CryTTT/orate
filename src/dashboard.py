"""Flagship Wispr-Flow-inspired dark obsidian Dashboard for Orate.

Built for Privacy — 100% local speech-to-text dashboard with:
- Home: Wispr-style stat cards, Built-for-Privacy offline banner, searchable date-grouped transcript timeline
- Models: Visual local STT engine switcher with cache status & Whisper language selector
- Settings: Hotkey presets + custom recorder, live microphone level meter, pill/audio/startup & privacy controls
"""

from __future__ import annotations

import ctypes
import datetime as dt
import os
from pathlib import Path
from typing import Optional

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .audio import SAMPLE_RATE, list_input_devices, resolve_device_index
from .config import APPDATA_DIR, HOTKEY_PRESETS, MODEL_CATALOG, WHISPER_LANGUAGES, AppConfig
from .history import HISTORY_DB_PATH, HistoryStore, TranscriptEntry
from .hotkeys import format_vks
from .injector import set_clipboard_text
from .settings_dialog import MicLevelMeter
from .startup import is_startup_enabled
from .stt_engine import is_model_cached
from .tray import make_tray_icon


# ---------------------------------------------------------------------------
# Crisp vector icon generator (high-DPI anti-aliased thin-stroke icons)
# ---------------------------------------------------------------------------

def _make_icon(kind: str, color: str = "#E4E4E7", size: int = 20) -> QIcon:
    s = size * 2  # 2x supersampled
    pm = QPixmap(s, s)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    pen = QPen(c, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "home":
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.48)
        path.lineTo(s * 0.50, s * 0.18)
        path.lineTo(s * 0.84, s * 0.48)
        p.drawPath(path)
        p.drawRoundedRect(QRectF(s * 0.25, s * 0.44, s * 0.50, s * 0.38), 3, 3)

    elif kind == "models":
        # Clean CPU / chip icon
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), 5, 5)
        p.drawRoundedRect(QRectF(s * 0.40, s * 0.40, s * 0.20, s * 0.20), 2, 2)
        for off in (0.38, 0.62):
            p.drawLine(QPointF(s * off, s * 0.14), QPointF(s * off, s * 0.24))
            p.drawLine(QPointF(s * off, s * 0.76), QPointF(s * off, s * 0.86))
            p.drawLine(QPointF(s * 0.14, s * off), QPointF(s * 0.24, s * off))
            p.drawLine(QPointF(s * 0.76, s * off), QPointF(s * 0.86, s * off))

    elif kind == "settings":
        # Sliders icon
        for y_f, cx_f in ((0.30, 0.36), (0.50, 0.66), (0.70, 0.44)):
            p.drawLine(QPointF(s * 0.16, s * y_f), QPointF(s * 0.84, s * y_f))
            p.setBrush(QColor("#0F0F13"))
            p.drawEllipse(QPointF(s * cx_f, s * y_f), s * 0.085, s * 0.085)
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif kind == "shield":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.12)
        path.lineTo(s * 0.82, s * 0.24)
        path.lineTo(s * 0.82, s * 0.50)
        path.cubicTo(s * 0.82, s * 0.72, s * 0.64, s * 0.83, s * 0.50, s * 0.88)
        path.cubicTo(s * 0.36, s * 0.83, s * 0.18, s * 0.72, s * 0.18, s * 0.50)
        path.lineTo(s * 0.18, s * 0.24)
        path.closeSubpath()
        p.drawPath(path)
        # Checkmark inside shield
        chk = QPainterPath()
        chk.moveTo(s * 0.37, s * 0.50)
        chk.lineTo(s * 0.47, s * 0.60)
        chk.lineTo(s * 0.65, s * 0.40)
        p.drawPath(chk)

    elif kind == "copy":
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
        import math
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

    elif kind == "mic":
        p.drawRoundedRect(QRectF(s * 0.37, s * 0.16, s * 0.26, s * 0.42), s * 0.13, s * 0.13)
        arc_rect = QRectF(s * 0.24, s * 0.32, s * 0.52, s * 0.38)
        p.drawArc(arc_rect, 180 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.50, s * 0.70), QPointF(s * 0.50, s * 0.84))
        p.drawLine(QPointF(s * 0.36, s * 0.84), QPointF(s * 0.64, s * 0.84))

    p.end()
    return QIcon(pm)


def _enable_win11_dark_titlebar(hwnd: int) -> None:
    """Tell Windows DWM to draw a seamless dark obsidian title bar."""
    try:
        dwmapi = ctypes.windll.dwmapi
        val = ctypes.c_int(1)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 & Win10 20H1+)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


DASHBOARD_QSS = """
QMainWindow, QWidget#root {
    background-color: #0F0F13;
    color: #F4F4F6;
    font-family: "Segoe UI";
    font-size: 9.5pt;
}
QWidget#scrollInner {
    background: transparent;
}
QFrame#sidebar {
    background-color: #0B0B0E;
    border-right: 1px solid #1C1C24;
}
QLabel {
    color: #E4E4E8;
    background: transparent;
}
QLabel#brandTitle {
    font-size: 14pt;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: -0.3px;
}
QLabel#localTag {
    font-size: 7.5pt;
    font-weight: 700;
    color: #34D399;
    background-color: rgba(52, 211, 153, 0.12);
    border: 1px solid rgba(52, 211, 153, 0.28);
    border-radius: 6px;
    padding: 1px 6px;
    letter-spacing: 0.6px;
}
QPushButton#navBtn {
    text-align: left;
    background-color: transparent;
    color: #9A9AA8;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 9.8pt;
    font-weight: 500;
}
QPushButton#navBtn:hover {
    background-color: #15151B;
    color: #F4F4F6;
}
QPushButton#navBtnActive {
    text-align: left;
    background-color: #1A1A22;
    color: #FFFFFF;
    border: 1px solid #2A2A36;
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 9.8pt;
    font-weight: 600;
}
QFrame#privacySideCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #101A16, stop:1 #121319);
    border: 1px solid rgba(52, 211, 153, 0.24);
    border-radius: 12px;
}
QLabel#privacySideTitle {
    font-size: 9.5pt;
    font-weight: 700;
    color: #ECFDF5;
}
QLabel#privacySideBody {
    font-size: 8.3pt;
    color: #9CA3AF;
    line-height: 1.35;
}
QFrame#hotkeyChip {
    background-color: #15151C;
    border: 1px solid #252530;
    border-radius: 9px;
}
QLabel#pageTitle {
    font-size: 17pt;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: -0.4px;
}
QLabel#pageSubtitle {
    font-size: 9.5pt;
    color: #8E8EA0;
}
QFrame#statCard {
    background-color: #15151B;
    border: 1px solid #23232D;
    border-radius: 13px;
}
QLabel#statValue {
    font-size: 16pt;
    font-weight: 700;
    color: #FFFFFF;
}
QLabel#statLabel {
    font-size: 8.5pt;
    font-weight: 600;
    color: #8A8A9A;
}
QLabel#statSub {
    font-size: 8pt;
    color: #6B6B7B;
}
QFrame#privacyBanner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0F1C17, stop:0.65 #12171D, stop:1 #15151C);
    border: 1px solid rgba(52, 211, 153, 0.26);
    border-radius: 13px;
}
QLabel#privacyBannerTitle {
    font-size: 10pt;
    font-weight: 700;
    color: #ECFDF5;
}
QLabel#privacyBannerText {
    font-size: 8.8pt;
    color: #A7B4AE;
}
QLabel#offlinePill {
    font-size: 8pt;
    font-weight: 700;
    color: #34D399;
    background-color: rgba(52, 211, 153, 0.14);
    border: 1px solid rgba(52, 211, 153, 0.32);
    border-radius: 10px;
    padding: 3px 10px;
}
QLineEdit#searchBox {
    background-color: #15151C;
    color: #F4F4F6;
    border: 1px solid #262632;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 9.5pt;
}
QLineEdit#searchBox:focus {
    border-color: #4B4B62;
    background-color: #181820;
}
QPushButton#primaryBtn {
    background-color: #F4F4F6;
    color: #0B0B0E;
    border: none;
    border-radius: 9px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #FFFFFF;
}
QPushButton#ghostBtn {
    background-color: #16161D;
    color: #D4D4DC;
    border: 1px solid #282834;
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#ghostBtn:hover {
    background-color: #20202A;
    border-color: #3A3A4A;
    color: #FFFFFF;
}
QPushButton#dangerBtn {
    background-color: rgba(239, 68, 68, 0.10);
    color: #FCA5A5;
    border: 1px solid rgba(239, 68, 68, 0.28);
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#dangerBtn:hover {
    background-color: rgba(239, 68, 68, 0.20);
    border-color: rgba(239, 68, 68, 0.48);
}
QPushButton#filterBtn {
    background-color: transparent;
    color: #8E8EA0;
    border: 1px solid #24242F;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 500;
}
QPushButton#filterBtn:hover {
    color: #FFFFFF;
    background-color: #181820;
}
QPushButton#filterBtnActive {
    background-color: #242430;
    color: #FFFFFF;
    border: 1px solid #3C3C4E;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
}
QLabel#dateHeader {
    font-size: 8.5pt;
    font-weight: 700;
    color: #7A7A8C;
    letter-spacing: 0.7px;
    padding-top: 6px;
    padding-bottom: 2px;
}
QFrame#entryCard {
    background-color: #15151B;
    border: 1px solid #23232D;
    border-radius: 12px;
}
QFrame#entryCard:hover {
    background-color: #191921;
    border-color: #323242;
}
QLabel#entryTime {
    font-size: 8.5pt;
    font-weight: 600;
    color: #7E7E90;
}
QLabel#entryMeta {
    font-size: 8pt;
    color: #6C6C7E;
}
QLabel#entryAppPill {
    font-size: 7.8pt;
    font-weight: 600;
    color: #B4B4C6;
    background-color: #20202A;
    border: 1px solid #2E2E3C;
    border-radius: 6px;
    padding: 2px 8px;
}
QLabel#entryText {
    font-size: 10pt;
    color: #F4F4F6;
    line-height: 1.45;
}
QPushButton#iconAction {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
}
QPushButton#iconAction:hover {
    background-color: #262632;
    border-color: #363646;
}
QFrame#sectionCard {
    background-color: #15151B;
    border: 1px solid #23232D;
    border-radius: 13px;
}
QFrame#modelCard {
    background-color: #15151B;
    border: 1px solid #23232D;
    border-radius: 13px;
}
QFrame#modelCardActive {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #141E1B, stop:1 #16161E);
    border: 1px solid rgba(52, 211, 153, 0.45);
    border-radius: 13px;
}
QLabel#sectionTitle {
    font-size: 8.5pt;
    font-weight: 700;
    color: #8A8A9C;
    letter-spacing: 0.7px;
}
QComboBox {
    background-color: #1C1C24;
    color: #F4F4F6;
    border: 1px solid #2E2E3A;
    border-radius: 9px;
    padding: 7px 10px;
    min-height: 20px;
}
QComboBox:hover {
    border-color: #444456;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #191921;
    color: #F4F4F6;
    border: 1px solid #2E2E3A;
    selection-background-color: #2B2B38;
    outline: 0;
}
QPushButton#presetBtn {
    background-color: #1C1C24;
    color: #D4D4DC;
    border: 1px solid #2D2D3A;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#presetBtn:hover {
    background-color: #262632;
    color: #FFFFFF;
}
QPushButton#presetActive {
    background-color: #F4F4F6;
    color: #0B0B0E;
    border: 1px solid #FFFFFF;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 700;
}
QPushButton#captureBtn {
    background-color: #1C1C28;
    color: #C7D2FE;
    border: 1px solid #3730A3;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton#captureBtn:hover {
    background-color: #252538;
}
QPushButton#captureRecording {
    background-color: #3B1D24;
    color: #FCA5A5;
    border: 1px solid #EF4444;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QCheckBox {
    spacing: 9px;
    color: #E4E4E8;
    background: transparent;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3A3A48;
    background-color: #1C1C24;
}
QCheckBox::indicator:checked {
    background-color: #34D399;
    border-color: #34D399;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2C2C38;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #404052;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


class TranscriptCard(QFrame):
    """Single Wispr-Flow-style dictation history row."""

    copied = Signal(str)
    starred_toggled = Signal(int)
    deleted = Signal(int)

    def __init__(self, entry: TranscriptEntry) -> None:
        super().__init__()
        self.entry = entry
        self.setObjectName("entryCard")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 14, 13)
        lay.setSpacing(8)

        # Top metadata + action row
        top = QHBoxLayout()
        top.setSpacing(8)

        stamp = dt.datetime.fromtimestamp(entry.created_at).strftime("%I:%M %p").lstrip("0")
        lbl_time = QLabel(stamp)
        lbl_time.setObjectName("entryTime")
        top.addWidget(lbl_time)

        if entry.app_name:
            lbl_app = QLabel(entry.app_name)
            lbl_app.setObjectName("entryAppPill")
            lbl_app.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            top.addWidget(lbl_app)

        meta_bits = [f"{entry.word_count} {'word' if entry.word_count == 1 else 'words'}"]
        if entry.latency_ms > 0:
            meta_bits.append(f"{entry.latency_ms:.0f} ms")
        lbl_meta = QLabel(" • ".join(meta_bits))
        lbl_meta.setObjectName("entryMeta")
        top.addWidget(lbl_meta)

        top.addStretch(1)

        self.btn_copy = QPushButton()
        self.btn_copy.setObjectName("iconAction")
        self.btn_copy.setIcon(_make_icon("copy", "#A1A1B2", 16))
        self.btn_copy.setIconSize(QSize(15, 15))
        self.btn_copy.setToolTip("Copy transcript")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self._on_copy)
        top.addWidget(self.btn_copy)

        self.btn_star = QPushButton()
        self.btn_star.setObjectName("iconAction")
        self._refresh_star_icon(entry.starred)
        self.btn_star.setIconSize(QSize(15, 15))
        self.btn_star.setToolTip("Star transcript")
        self.btn_star.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_star.clicked.connect(lambda: self.starred_toggled.emit(self.entry.id))
        top.addWidget(self.btn_star)

        self.btn_del = QPushButton()
        self.btn_del.setObjectName("iconAction")
        self.btn_del.setIcon(_make_icon("trash", "#8A8A9C", 16))
        self.btn_del.setIconSize(QSize(14, 14))
        self.btn_del.setToolTip("Delete transcript")
        self.btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_del.clicked.connect(lambda: self.deleted.emit(self.entry.id))
        top.addWidget(self.btn_del)

        lay.addLayout(top)

        # Transcript body (selectable with mouse!)
        lbl_txt = QLabel(entry.text)
        lbl_txt.setObjectName("entryText")
        lbl_txt.setWordWrap(True)
        lbl_txt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(lbl_txt)

    def _refresh_star_icon(self, starred: bool) -> None:
        if starred:
            self.btn_star.setIcon(_make_icon("star_filled", "#FBBF24", 16))
        else:
            self.btn_star.setIcon(_make_icon("star", "#8A8A9C", 16))

    def _on_copy(self) -> None:
        set_clipboard_text(self.entry.text)
        self.btn_copy.setIcon(_make_icon("check", "#34D399", 16))
        self.copied.emit(self.entry.text)
        QTimer.singleShot(1100, lambda: self.btn_copy.setIcon(_make_icon("copy", "#A1A1B2", 16)))


class OrateDashboard(QMainWindow):
    """Flagship dark obsidian Orate Dashboard (Home, Models, Settings)."""

    config_changed = Signal()
    request_model_select = Signal(str)
    request_start_dictation = Signal()
    request_capture_start = Signal()
    request_capture_stop = Signal()

    def __init__(self, config: AppConfig, history: HistoryStore) -> None:
        super().__init__()
        self._config = config
        self._history = history
        self._starred_only = False
        self._capturing = False
        self._model_busy = False
        self._meter_stream: Optional[sd.InputStream] = None
        self._latest_rms = 0.0

        self.setWindowTitle("Orate — Local Speech-to-Text")
        self.setWindowIcon(make_tray_icon())
        self.resize(980, 680)
        self.setMinimumSize(820, 560)
        self.setStyleSheet(DASHBOARD_QSS)

        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)

        root_lay = QHBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # --- Left Navigation Sidebar ---
        self._sidebar = self._build_sidebar()
        root_lay.addWidget(self._sidebar)

        # --- Right Stacked Pages ---
        self._stack = QStackedWidget()
        self._page_home = self._build_home_page()
        self._page_models = self._build_models_page()
        self._page_settings = self._build_settings_page()
        self._stack.addWidget(self._page_home)
        self._stack.addWidget(self._page_models)
        self._stack.addWidget(self._page_settings)
        root_lay.addWidget(self._stack, 1)

        # Live mic level timer (active only when Settings tab is visible)
        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(40)
        self._meter_timer.timeout.connect(self._tick_meter)

        self._switch_tab(0)
        self.sync_from_config()
        self.refresh_history()

    # ------------------------------------------------------------------
    # Sidebar
    # ------------------------------------------------------------------

    def _build_sidebar(self) -> QFrame:
        sb = QFrame()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(226)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(14, 18, 14, 16)
        lay.setSpacing(6)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 4, 10)
        brand_row.setSpacing(9)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_tray_icon().pixmap(26, 26))
        title_lbl = QLabel("Orate")
        title_lbl.setObjectName("brandTitle")
        tag_lbl = QLabel("LOCAL")
        tag_lbl.setObjectName("localTag")
        brand_row.addWidget(icon_lbl)
        brand_row.addWidget(title_lbl)
        brand_row.addWidget(tag_lbl)
        brand_row.addStretch(1)
        lay.addLayout(brand_row)

        # Navigation buttons
        self._nav_btns: list[QPushButton] = []
        nav_defs = [
            ("Home", "home", 0),
            ("Models", "models", 1),
            ("Settings", "settings", 2),
        ]
        for label, icon_kind, idx in nav_defs:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("navBtn")
            btn.setIcon(_make_icon(icon_kind, "#9A9AA8", 18))
            btn.setIconSize(QSize(17, 17))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, _i=idx: self._switch_tab(_i))
            lay.addWidget(btn)
            self._nav_btns.append(btn)

        lay.addStretch(1)

        # Shortcut reminder chip
        hk_chip = QFrame()
        hk_chip.setObjectName("hotkeyChip")
        hk_lay = QHBoxLayout(hk_chip)
        hk_lay.setContentsMargins(11, 8, 11, 8)
        hk_lay.setSpacing(6)
        hk_icon = QLabel()
        hk_icon.setPixmap(_make_icon("mic", "#A1A1B2", 15).pixmap(15, 15))
        self.lbl_sidebar_hk = QLabel(f"Hold {self._config.ptt_label}")
        self.lbl_sidebar_hk.setStyleSheet("font-size: 8.5pt; font-weight: 600; color: #D4D4DC;")
        hk_lay.addWidget(hk_icon)
        hk_lay.addWidget(self.lbl_sidebar_hk, 1)
        lay.addWidget(hk_chip)

        # Built-for-Privacy trust badge card
        priv = QFrame()
        priv.setObjectName("privacySideCard")
        pl = QVBoxLayout(priv)
        pl.setContentsMargins(12, 12, 12, 12)
        pl.setSpacing(5)
        ph = QHBoxLayout()
        ph.setSpacing(7)
        sh = QLabel()
        sh.setPixmap(_make_icon("shield", "#34D399", 18).pixmap(18, 18))
        pt = QLabel("Built for Privacy")
        pt.setObjectName("privacySideTitle")
        ph.addWidget(sh)
        ph.addWidget(pt, 1)
        pl.addLayout(ph)

        pb = QLabel("100% offline speech-to-text.\nYour voice never leaves this PC.")
        pb.setObjectName("privacySideBody")
        pb.setWordWrap(True)
        pl.addWidget(pb)
        lay.addWidget(priv)

        return sb

    # ------------------------------------------------------------------
    # Page 0: Home (Stats + Privacy Banner + Transcript Timeline)
    # ------------------------------------------------------------------

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(16)

        # Header row
        hdr = QHBoxLayout()
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        lbl_t = QLabel("Home")
        lbl_t.setObjectName("pageTitle")
        lbl_s = QLabel("Pure on-device dictation — fast, accurate, and completely private")
        lbl_s.setObjectName("pageSubtitle")
        hcol.addWidget(lbl_t)
        hcol.addWidget(lbl_s)
        hdr.addLayout(hcol, 1)

        btn_dictate = QPushButton("  Start Dictating")
        btn_dictate.setObjectName("primaryBtn")
        btn_dictate.setIcon(_make_icon("mic", "#0B0B0E", 16))
        btn_dictate.setIconSize(QSize(15, 15))
        btn_dictate.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dictate.clicked.connect(self._on_click_start_dictating)
        hdr.addWidget(btn_dictate)
        outer.addLayout(hdr)

        # 4 Wispr-style stat cards
        stats_grid = QGridLayout()
        stats_grid.setSpacing(12)
        self.stat_words = self._make_stat_card("WORDS DICTATED", "0", "0 dictations total")
        self.stat_wpm = self._make_stat_card("AVG SPEED", "—", "vs ~42 WPM typing")
        self.stat_saved = self._make_stat_card("TIME SAVED", "0 min", "0 day streak")
        self.stat_lat = self._make_stat_card("LOCAL LATENCY", "—", "100% on-device CPU")
        for col, card in enumerate((self.stat_words, self.stat_wpm, self.stat_saved, self.stat_lat)):
            stats_grid.addWidget(card[0], 0, col)
        outer.addLayout(stats_grid)

        # Built-for-Privacy Banner
        banner = QFrame()
        banner.setObjectName("privacyBanner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.setSpacing(12)
        b_icon = QLabel()
        b_icon.setPixmap(_make_icon("shield", "#34D399", 24).pixmap(24, 24))
        bl.addWidget(b_icon)

        b_txt = QVBoxLayout()
        b_txt.setSpacing(2)
        bt1 = QLabel("Built for Privacy — Zero Cloud, Zero Accounts, Zero Telemetry")
        bt1.setObjectName("privacyBannerTitle")
        bt2 = QLabel("All audio is transcribed locally on your hardware and saved only in your local SQLite database.")
        bt2.setObjectName("privacyBannerText")
        bt2.setWordWrap(True)
        b_txt.addWidget(bt1)
        b_txt.addWidget(bt2)
        bl.addLayout(b_txt, 1)

        pill = QLabel("● 100% OFFLINE")
        pill.setObjectName("offlinePill")
        bl.addWidget(pill)
        outer.addWidget(banner)

        # Search + Filter + Export bar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("searchBox")
        self.txt_search.setPlaceholderText("Search past transcripts or apps…")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.textChanged.connect(self.refresh_history)
        ctrl.addWidget(self.txt_search, 1)

        self.btn_filter_all = QPushButton("All")
        self.btn_filter_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_filter_all.clicked.connect(lambda: self._set_filter(False))
        self.btn_filter_star = QPushButton("Starred")
        self.btn_filter_star.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_filter_star.clicked.connect(lambda: self._set_filter(True))
        ctrl.addWidget(self.btn_filter_all)
        ctrl.addWidget(self.btn_filter_star)

        btn_export = QPushButton("Export")
        btn_export.setObjectName("ghostBtn")
        btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_export.clicked.connect(self._export_history)
        ctrl.addWidget(btn_export)

        btn_clear = QPushButton("Clear")
        btn_clear.setObjectName("ghostBtn")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.clicked.connect(self._clear_history)
        ctrl.addWidget(btn_clear)
        outer.addLayout(ctrl)

        # Scrollable transcript feed
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._feed_container = QWidget()
        self._feed_container.setObjectName("scrollInner")
        self._feed_lay = QVBoxLayout(self._feed_container)
        self._feed_lay.setContentsMargins(0, 2, 6, 12)
        self._feed_lay.setSpacing(8)
        scroll.setWidget(self._feed_container)
        outer.addWidget(scroll, 1)

        self._update_filter_buttons()
        return page

    def _make_stat_card(self, label: str, value: str, sub: str) -> tuple[QFrame, QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("statCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 12, 15, 12)
        lay.setSpacing(3)
        l_top = QLabel(label)
        l_top.setObjectName("statLabel")
        l_val = QLabel(value)
        l_val.setObjectName("statValue")
        l_sub = QLabel(sub)
        l_sub.setObjectName("statSub")
        lay.addWidget(l_top)
        lay.addWidget(l_val)
        lay.addWidget(l_sub)
        return card, l_val, l_sub

    # ------------------------------------------------------------------
    # Page 1: Models
    # ------------------------------------------------------------------

    def _build_models_page(self) -> QWidget:
        page = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("scrollInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)

        hdr = QHBoxLayout()
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        lt = QLabel("Local Speech Models")
        lt.setObjectName("pageTitle")
        ls = QLabel("All engines run 100% locally on your CPU — switch anytime with one click")
        ls.setObjectName("pageSubtitle")
        hcol.addWidget(lt)
        hcol.addWidget(ls)
        hdr.addLayout(hcol, 1)

        self.lbl_model_status = QLabel("● Ready")
        self.lbl_model_status.setObjectName("offlinePill")
        hdr.addWidget(self.lbl_model_status, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(hdr)

        # Model cards container
        self._model_cards_lay = QVBoxLayout()
        self._model_cards_lay.setSpacing(10)
        lay.addLayout(self._model_cards_lay)

        # Whisper Language Selector Card
        self._lang_card = QFrame()
        self._lang_card.setObjectName("sectionCard")
        l_lay = QHBoxLayout(self._lang_card)
        l_lay.setContentsMargins(16, 14, 16, 14)
        l_col = QVBoxLayout()
        l_col.setSpacing(2)
        lt1 = QLabel("WHISPER LANGUAGE HINT")
        lt1.setObjectName("sectionTitle")
        lt2 = QLabel("Auto-detect handles English, Hindi, Hinglish, and 99 languages seamlessly.")
        lt2.setStyleSheet("color: #8A8A9C; font-size: 8.5pt;")
        l_col.addWidget(lt1)
        l_col.addWidget(lt2)
        l_lay.addLayout(l_col, 1)

        self.cmb_whisper_lang = QComboBox()
        self.cmb_whisper_lang.setMinimumWidth(240)
        for code, name in WHISPER_LANGUAGES:
            self.cmb_whisper_lang.addItem(name, code)
        self.cmb_whisper_lang.currentIndexChanged.connect(self._save_from_ui)
        l_lay.addWidget(self.cmb_whisper_lang)
        lay.addWidget(self._lang_card)

        # Storage transparency note
        cache_dir = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
        info_lbl = QLabel(f"Model weights are cached locally at: {cache_dir}")
        info_lbl.setStyleSheet("color: #6B6B7C; font-size: 8.3pt; padding-top: 4px;")
        info_lbl.setWordWrap(True)
        lay.addWidget(info_lbl)

        lay.addStretch(1)
        scroll.setWidget(inner)

        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        return page

    def _rebuild_model_cards(self) -> None:
        while self._model_cards_lay.count():
            item = self._model_cards_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        for m in MODEL_CATALOG:
            is_active = m["id"] == self._config.model_id
            cached = is_model_cached(m["id"])

            card = QFrame()
            card.setObjectName("modelCardActive" if is_active else "modelCard")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
            cl.setSpacing(14)

            left = QVBoxLayout()
            left.setSpacing(4)
            top_row = QHBoxLayout()
            top_row.setSpacing(8)
            lbl_n = QLabel(m["name"])
            lbl_n.setStyleSheet("font-size: 11pt; font-weight: 700; color: #FFFFFF;")
            top_row.addWidget(lbl_n)

            if is_active:
                b_act = QLabel("ACTIVE")
                b_act.setObjectName("localTag")
                top_row.addWidget(b_act)

            b_cache = QLabel("Downloaded" if cached else m["size_label"])
            b_cache.setObjectName("entryAppPill")
            top_row.addWidget(b_cache)
            top_row.addStretch(1)
            left.addLayout(top_row)

            lbl_lang = QLabel(m["languages_label"])
            lbl_lang.setStyleSheet("font-size: 8.8pt; font-weight: 600; color: #B4B4C6;")
            left.addWidget(lbl_lang)

            lbl_desc = QLabel(m["description"])
            lbl_desc.setStyleSheet("font-size: 8.8pt; color: #8A8A9C;")
            lbl_desc.setWordWrap(True)
            left.addWidget(lbl_desc)
            cl.addLayout(left, 1)

            btn = QPushButton("Active" if is_active else ("Use Model" if cached else "Download && Use"))
            btn.setObjectName("ghostBtn" if is_active else "primaryBtn")
            btn.setEnabled(not is_active and not self._model_busy)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            mid = m["id"]
            btn.clicked.connect(lambda checked=False, _m=mid: self._on_select_model_card(_m))
            cl.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

            self._model_cards_lay.addWidget(card)

        active_info = next((m for m in MODEL_CATALOG if m["id"] == self._config.model_id), MODEL_CATALOG[0])
        self._lang_card.setVisible(bool(active_info.get("supports_language_hint", False)))

    # ------------------------------------------------------------------
    # Page 2: Settings
    # ------------------------------------------------------------------

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("scrollInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)

        lt = QLabel("Settings")
        lt.setObjectName("pageTitle")
        ls = QLabel("Customize shortcuts, microphone, floating pill, and local privacy controls")
        ls.setObjectName("pageSubtitle")
        lay.addWidget(lt)
        lay.addWidget(ls)

        # Card 1: Hotkeys
        hk_card, hk_lay = self._make_section_card("DICTATION HOTKEY")
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self._preset_btns: list[tuple[dict, QPushButton]] = []
        for preset in HOTKEY_PRESETS:
            btn = QPushButton(preset["label"])
            btn.setObjectName("presetBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, p=preset: self._apply_preset(p))
            preset_row.addWidget(btn)
            self._preset_btns.append((preset, btn))
        preset_row.addStretch(1)
        hk_lay.addLayout(preset_row)

        custom_row = QHBoxLayout()
        self.lbl_active_hk = QLabel(f"Active shortcut: {self._config.ptt_label}")
        self.lbl_active_hk.setStyleSheet("font-weight: 600; color: #FFFFFF;")
        self.btn_capture = QPushButton("Record Custom Hotkey…")
        self.btn_capture.setObjectName("captureBtn")
        self.btn_capture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_capture.clicked.connect(self._toggle_capture)
        custom_row.addWidget(self.lbl_active_hk, 1)
        custom_row.addWidget(self.btn_capture)
        hk_lay.addLayout(custom_row)

        hk_hint = QLabel(
            "Hold to talk • Tap Space or Alt while holding to lock Hands-Free • Esc cancels\n"
            "Shift+Alt+Z pastes last dictation • Shift+Alt+X copies last dictation"
        )
        hk_hint.setStyleSheet("font-size: 8.5pt; color: #7C7C8E;")
        hk_lay.addWidget(hk_hint)
        lay.addWidget(hk_card)

        # Card 2: Microphone
        mic_card, mic_lay = self._make_section_card("MICROPHONE")
        mic_row = QHBoxLayout()
        self.cmb_mic = QComboBox()
        self.cmb_mic.currentIndexChanged.connect(self._on_mic_changed)
        btn_ref = QPushButton("Refresh")
        btn_ref.setObjectName("ghostBtn")
        btn_ref.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ref.clicked.connect(self._populate_mics)
        mic_row.addWidget(self.cmb_mic, 1)
        mic_row.addWidget(btn_ref)
        mic_lay.addLayout(mic_row)
        self.mic_meter = MicLevelMeter()
        mic_lay.addWidget(self.mic_meter)
        lay.addWidget(mic_card)

        # Card 3: Floating Pill & Audio
        beh_card, beh_lay = self._make_section_card("FLOATING PILL & AUDIO BEHAVIOR")
        self.chk_hide_idle = QCheckBox("Hide floating pill when idle (show only while dictating)")
        self.chk_mute = QCheckBox("Mute system audio automatically while dictating")
        self.chk_sounds = QCheckBox("Play subtle start / stop acoustic cues")
        self.chk_clipboard = QCheckBox("Restore previous clipboard after pasting")
        self.chk_trailing_space = QCheckBox("Add trailing space after each dictation")
        self.chk_startup = QCheckBox("Launch Orate automatically on Windows startup (starts silently in tray)")
        for chk in (
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
            self.chk_startup,
        ):
            chk.toggled.connect(self._save_from_ui)
            beh_lay.addWidget(chk)

        dock_row = QHBoxLayout()
        dock_row.setContentsMargins(0, 6, 0, 0)
        dock_row.addWidget(QLabel("Floating pill dock position:"))
        self.cmb_dock = QComboBox()
        self.cmb_dock.setMinimumHeight(32)
        self.cmb_dock.addItem("Bottom center (above taskbar)", "bottom")
        self.cmb_dock.addItem("Top center", "top")
        self.cmb_dock.currentIndexChanged.connect(self._save_from_ui)
        dock_row.addWidget(self.cmb_dock, 1)
        beh_lay.addLayout(dock_row)
        lay.addWidget(beh_card)

        # Card 4: Privacy & Data Ownership
        priv_card, priv_lay = self._make_section_card("PRIVACY & LOCAL DATA")
        priv_desc = QLabel(
            f"Orate stores your config and transcripts exclusively on this computer ({HISTORY_DB_PATH}).\n"
            "No audio recordings are ever saved to disk or transmitted over the internet."
        )
        priv_desc.setStyleSheet("font-size: 8.6pt; color: #9090A2;")
        priv_desc.setWordWrap(True)
        priv_lay.addWidget(priv_desc)

        priv_btns = QHBoxLayout()
        priv_btns.setSpacing(8)
        btn_open_dir = QPushButton("Open Data Folder")
        btn_open_dir.setObjectName("ghostBtn")
        btn_open_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_dir.clicked.connect(self._open_data_folder)

        btn_exp = QPushButton("Export Transcripts…")
        btn_exp.setObjectName("ghostBtn")
        btn_exp.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_exp.clicked.connect(self._export_history)

        btn_wipe = QPushButton("Delete All History")
        btn_wipe.setObjectName("dangerBtn")
        btn_wipe.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_wipe.clicked.connect(self._clear_history)

        priv_btns.addWidget(btn_open_dir)
        priv_btns.addWidget(btn_exp)
        priv_btns.addStretch(1)
        priv_btns.addWidget(btn_wipe)
        priv_lay.addLayout(priv_btns)
        lay.addWidget(priv_card)

        lay.addStretch(1)
        scroll.setWidget(inner)

        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        return page

    def _make_section_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("sectionCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 15, 18, 16)
        lay.setSpacing(10)
        sec = QLabel(title)
        sec.setObjectName("sectionTitle")
        lay.addWidget(sec)
        return card, lay

    # ------------------------------------------------------------------
    # Navigation & Public Update API
    # ------------------------------------------------------------------

    def _switch_tab(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        icon_kinds = ("home", "models", "settings")
        for i, btn in enumerate(self._nav_btns):
            active = i == index
            btn.setObjectName("navBtnActive" if active else "navBtn")
            btn.setIcon(_make_icon(icon_kinds[i], "#FFFFFF" if active else "#8E8EA0", 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if index == 1:
            self._rebuild_model_cards()
        if index == 2 and self.isVisible():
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
        self.lbl_model_status.setText(f"● {text}" if text else ("● Loading…" if busy else "● Ready"))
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
    # History & Stats Refresh
    # ------------------------------------------------------------------

    def refresh_history(self) -> None:
        # 1. Refresh stat cards
        st = self._history.get_stats()
        self.stat_words[1].setText(f"{st.total_words:,}")
        self.stat_words[2].setText(f"{st.total_dictations} {'dictation' if st.total_dictations == 1 else 'dictations'}")

        self.stat_wpm[1].setText(f"{st.avg_wpm} WPM" if st.avg_wpm > 0 else "—")
        if st.time_saved_min >= 60:
            self.stat_saved[1].setText(f"{st.time_saved_min / 60.0:.1f} hr")
        elif st.time_saved_min >= 1.0:
            self.stat_saved[1].setText(f"{st.time_saved_min:.0f} min")
        elif st.total_words > 0:
            self.stat_saved[1].setText(f"{int(round(st.time_saved_min * 60))} sec")
        else:
            self.stat_saved[1].setText("0 min")
        self.stat_saved[2].setText(
            f"{st.streak_days} day streak" if st.streak_days > 0 else "Start speaking today"
        )
        self.stat_lat[1].setText(f"{st.avg_latency_ms} ms" if st.avg_latency_ms > 0 else "—")

        # 2. Rebuild date-grouped feed
        while self._feed_lay.count():
            item = self._feed_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        query = self.txt_search.text() if hasattr(self, "txt_search") else ""
        entries = self._history.list_entries(query=query, starred_only=self._starred_only, limit=200)

        if not entries:
            empty = QFrame()
            empty.setObjectName("sectionCard")
            el = QVBoxLayout(empty)
            el.setContentsMargins(24, 38, 24, 38)
            el.setSpacing(8)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)

            e_icon = QLabel()
            e_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e_icon.setPixmap(make_tray_icon().pixmap(42, 42))
            el.addWidget(e_icon)

            if query or self._starred_only:
                e1 = QLabel("No matching transcripts")
                e2 = QLabel("Try clearing your search or filter.")
            else:
                e1 = QLabel("Your transcripts appear here")
                e2 = QLabel(
                    f"Hold {self._config.ptt_label} anywhere on Windows, speak, and release.\n"
                    "Everything is transcribed locally and never leaves your PC."
                )
            e1.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e1.setStyleSheet("font-size: 11.5pt; font-weight: 700; color: #FFFFFF;")
            e2.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e2.setStyleSheet("font-size: 9pt; color: #8A8A9C;")
            el.addWidget(e1)
            el.addWidget(e2)
            self._feed_lay.addWidget(empty)
            self._feed_lay.addStretch(1)
            return

        today = dt.date.today()
        yesterday = today - dt.timedelta(days=1)
        last_group: Optional[str] = None

        for entry in entries:
            d = dt.datetime.fromtimestamp(entry.created_at).date()
            if d == today:
                group = "TODAY"
            elif d == yesterday:
                group = "YESTERDAY"
            elif (today - d).days < 7:
                group = d.strftime("%A").upper()
            else:
                group = d.strftime("%B %d, %Y").upper()

            if group != last_group:
                hdr = QLabel(group)
                hdr.setObjectName("dateHeader")
                self._feed_lay.addWidget(hdr)
                last_group = group

            card = TranscriptCard(entry)
            card.starred_toggled.connect(self._on_toggle_star)
            card.deleted.connect(self._on_delete_entry)
            self._feed_lay.addWidget(card)

        self._feed_lay.addStretch(1)

    # ------------------------------------------------------------------
    # Actions & Handlers
    # ------------------------------------------------------------------

    def _on_click_start_dictating(self) -> None:
        self.request_start_dictation.emit()

    def _set_filter(self, starred_only: bool) -> None:
        self._starred_only = starred_only
        self._update_filter_buttons()
        self.refresh_history()

    def _update_filter_buttons(self) -> None:
        self.btn_filter_all.setObjectName("filterBtnActive" if not self._starred_only else "filterBtn")
        self.btn_filter_star.setObjectName("filterBtnActive" if self._starred_only else "filterBtn")
        for b in (self.btn_filter_all, self.btn_filter_star):
            b.style().unpolish(b)
            b.style().polish(b)

    def _on_toggle_star(self, entry_id: int) -> None:
        self._history.toggle_star(entry_id)
        self.refresh_history()

    def _on_delete_entry(self, entry_id: int) -> None:
        self._history.delete(entry_id)
        self.refresh_history()

    def _clear_history(self) -> None:
        ans = QMessageBox.question(
            self,
            "Delete All Local History",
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

    def _on_select_model_card(self, model_id: str) -> None:
        self.request_model_select.emit(model_id)

    def _refresh_hotkey_ui(self) -> None:
        self.lbl_active_hk.setText(f"Active shortcut: {self._config.ptt_label}")
        self.lbl_sidebar_hk.setText(f"Hold {self._config.ptt_label}")
        cur_set = set(self._config.ptt_vks)
        for preset, btn in self._preset_btns:
            active = set(preset["vks"]) == cur_set
            btn.setObjectName("presetActive" if active else "presetBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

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
            self.btn_capture.setText("Press keys… (Esc cancels)")
            self.btn_capture.setObjectName("captureRecording")
            self.btn_capture.style().unpolish(self.btn_capture)
            self.btn_capture.style().polish(self.btn_capture)
            self.request_capture_start.emit()

    def on_capture_preview(self, vks: list[int]) -> None:
        if self._capturing:
            self.btn_capture.setText(format_vks(vks))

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
        self.btn_capture.setText("Record Custom Hotkey…")
        self.btn_capture.setObjectName("captureBtn")
        self.btn_capture.style().unpolish(self.btn_capture)
        self.btn_capture.style().polish(self.btn_capture)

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
        _enable_win11_dark_titlebar(int(self.winId()))
        if self._stack.currentIndex() == 2:
            self._restart_mic_meter()
            self._meter_timer.start()

    def closeEvent(self, event) -> None:
        # Close hides dashboard to tray so Orate keeps running silently in background!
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
