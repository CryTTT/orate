"""Ultra-minimal obsidian dark Settings dialog for Orate."""

from __future__ import annotations

from typing import Optional

import numpy as np
import sounddevice as sd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .audio import SAMPLE_RATE, list_input_devices, resolve_device_index
from .config import HOTKEY_PRESETS, MODEL_CATALOG, WHISPER_LANGUAGES, AppConfig, get_model_info
from .hotkeys import format_vks
from .startup import is_startup_enabled
from .stt_engine import is_model_cached
from .tray import make_tray_icon


DIALOG_QSS = """
QDialog {
    background-color: #0F0F12;
    color: #F4F4F6;
    font-family: "Segoe UI";
    font-size: 9.5pt;
}
QLabel {
    color: #E4E4E7;
    background: transparent;
}
QLabel#title {
    font-size: 13pt;
    font-weight: 600;
    color: #FFFFFF;
}
QLabel#subtitle {
    font-size: 8.5pt;
    color: #8E8E99;
}
QLabel#section {
    font-size: 8.5pt;
    font-weight: 600;
    color: #8E8E99;
    letter-spacing: 0.6px;
}
QLabel#hint {
    font-size: 8.5pt;
    color: #7E7E8A;
}
QLabel#badgeReady {
    font-size: 8.5pt;
    font-weight: 600;
    color: #4ADE80;
    background-color: rgba(74, 222, 128, 0.12);
    border: 1px solid rgba(74, 222, 128, 0.25);
    border-radius: 10px;
    padding: 2px 10px;
}
QLabel#badgeBusy {
    font-size: 8.5pt;
    font-weight: 600;
    color: #A5B4FC;
    background-color: rgba(165, 180, 252, 0.12);
    border: 1px solid rgba(165, 180, 252, 0.25);
    border-radius: 10px;
    padding: 2px 10px;
}
QFrame#card {
    background-color: #16161B;
    border: 1px solid #26262E;
    border-radius: 12px;
}
QComboBox {
    background-color: #1E1E25;
    color: #F4F4F6;
    border: 1px solid #2E2E38;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}
QComboBox:hover {
    border-color: #444452;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #1A1A20;
    color: #F4F4F6;
    border: 1px solid #2E2E38;
    selection-background-color: #2E2E3A;
    outline: 0;
}
QPushButton {
    background-color: #1E1E25;
    color: #E4E4E7;
    border: 1px solid #2E2E38;
    border-radius: 8px;
    padding: 6px 10px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #282832;
    border-color: #3E3E4C;
}
QPushButton#presetActive {
    background-color: #F4F4F6;
    color: #0F0F12;
    border: 1px solid #FFFFFF;
    font-weight: 600;
}
QPushButton#captureBtn {
    background-color: #1E1E25;
    color: #C7D2FE;
    border: 1px solid #3730A3;
}
QPushButton#captureBtn:hover {
    background-color: #26263A;
}
QPushButton#captureRecording {
    background-color: #3B1D24;
    color: #FCA5A5;
    border: 1px solid #EF4444;
    font-weight: 600;
}
QPushButton#primaryBtn {
    background-color: #F4F4F6;
    color: #0F0F12;
    border: none;
    font-weight: 600;
    padding: 7px 18px;
}
QPushButton#primaryBtn:hover {
    background-color: #FFFFFF;
}
QCheckBox {
    spacing: 8px;
    color: #E4E4E7;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid #3A3A46;
    background-color: #1C1C22;
}
QCheckBox::indicator:checked {
    background-color: #22C55E;
    border-color: #22C55E;
}
"""


class MicLevelMeter(QWidget):
    """Minimal horizontal live microphone level bar."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(6)
        self._level = 0.0

    def set_level(self, lvl: float) -> None:
        self._level = max(0.0, min(1.0, lvl))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        bg = QPainterPath()
        bg.addRoundedRect(0, 0, w, h, h / 2.0, h / 2.0)
        p.fillPath(bg, QColor(34, 34, 42))

        fill_w = max(0.0, w * self._level)
        if fill_w > 1.0:
            fg = QPainterPath()
            fg.addRoundedRect(0, 0, fill_w, h, h / 2.0, h / 2.0)
            color = QColor(74, 222, 128) if self._level < 0.85 else QColor(248, 113, 113)
            p.fillPath(fg, color)
        p.end()


class SettingsDialog(QDialog):
    """Compact dark settings window for Orate."""

    config_changed = Signal()
    request_capture_start = Signal()
    request_capture_stop = Signal()

    def __init__(self, config: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._config = config
        self._capturing = False
        self._meter_stream: Optional[sd.InputStream] = None
        self._latest_rms = 0.0

        self.setWindowTitle("Orate Settings")
        self.setWindowIcon(make_tray_icon())
        self.setFixedWidth(488)
        self.setStyleSheet(DIALOG_QSS)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("Orate")
        lbl_title.setObjectName("title")
        lbl_sub = QLabel("100% local speech-to-text • Zero cloud, zero rewriting")
        lbl_sub.setObjectName("subtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        hdr.addLayout(title_col, 1)

        self.lbl_badge = QLabel("Ready")
        self.lbl_badge.setObjectName("badgeReady")
        hdr.addWidget(self.lbl_badge, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(hdr)

        # --- Card 1: Hotkey ---
        hk_card, hk_lay = self._make_card("DICTATION HOTKEY")
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self._preset_btns: list[tuple[dict, QPushButton]] = []
        for preset in HOTKEY_PRESETS:
            btn = QPushButton(preset["label"])
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, p=preset: self._apply_preset(p))
            preset_row.addWidget(btn)
            self._preset_btns.append((preset, btn))
        hk_lay.addLayout(preset_row)

        custom_row = QHBoxLayout()
        self.lbl_active_hk = QLabel(f"Active: {self._config.ptt_label}")
        self.lbl_active_hk.setStyleSheet("font-weight: 600; color: #FFFFFF;")
        self.btn_capture = QPushButton("Record Custom…")
        self.btn_capture.setObjectName("captureBtn")
        self.btn_capture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_capture.clicked.connect(self._toggle_capture)
        custom_row.addWidget(self.lbl_active_hk, 1)
        custom_row.addWidget(self.btn_capture)
        hk_lay.addLayout(custom_row)

        hk_hint = QLabel(
            "Hold to talk • Tap Space or Alt while holding to lock hands-free • Esc cancels\n"
            "Shift+Alt+Z pastes last dictation • Shift+Alt+X copies last dictation"
        )
        hk_hint.setObjectName("hint")
        hk_hint.setWordWrap(True)
        hk_lay.addWidget(hk_hint)
        root.addWidget(hk_card)

        # --- Card 2: Local Model ---
        m_card, m_lay = self._make_card("LOCAL SPEECH MODEL")
        self.cmb_model = QComboBox()
        self._populate_models()
        self.cmb_model.currentIndexChanged.connect(self._on_model_ui_changed)
        m_lay.addWidget(self.cmb_model)

        self.lbl_model_desc = QLabel("")
        self.lbl_model_desc.setObjectName("hint")
        self.lbl_model_desc.setWordWrap(True)
        m_lay.addWidget(self.lbl_model_desc)

        self.lang_row_widget = QWidget()
        lang_row = QHBoxLayout(self.lang_row_widget)
        lang_row.setContentsMargins(0, 4, 0, 0)
        lang_lbl = QLabel("Language:")
        self.cmb_lang = QComboBox()
        for code, name in WHISPER_LANGUAGES:
            self.cmb_lang.addItem(name, code)
        self.cmb_lang.currentIndexChanged.connect(self._save_from_ui)
        lang_row.addWidget(lang_lbl)
        lang_row.addWidget(self.cmb_lang, 1)
        m_lay.addWidget(self.lang_row_widget)
        root.addWidget(m_card)

        # --- Card 3: Microphone ---
        mic_card, mic_lay = self._make_card("MICROPHONE")
        mic_row = QHBoxLayout()
        self.cmb_mic = QComboBox()
        self.cmb_mic.currentIndexChanged.connect(self._on_mic_changed)
        btn_refresh = QPushButton("Refresh")
        btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_refresh.clicked.connect(self._populate_mics)
        mic_row.addWidget(self.cmb_mic, 1)
        mic_row.addWidget(btn_refresh)
        mic_lay.addLayout(mic_row)

        self.mic_meter = MicLevelMeter()
        mic_lay.addWidget(self.mic_meter)
        root.addWidget(mic_card)

        # --- Card 4: Pill & System Behavior ---
        beh_card, beh_lay = self._make_card("PILL & BEHAVIOR")

        self.chk_hide_idle = QCheckBox("Hide floating pill when idle (show only while dictating)")
        self.chk_mute = QCheckBox("Mute system audio while dictating")
        self.chk_sounds = QCheckBox("Play subtle start / stop sound cues")
        self.chk_clipboard = QCheckBox("Restore previous clipboard after pasting")
        self.chk_trailing_space = QCheckBox("Add trailing space after each dictation")
        self.chk_startup = QCheckBox("Launch Orate automatically on Windows startup")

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
        dock_row.setContentsMargins(0, 4, 0, 2)
        dock_row.addWidget(QLabel("Pill dock position:"))
        self.cmb_dock = QComboBox()
        self.cmb_dock.setMinimumHeight(32)
        self.cmb_dock.addItem("Bottom center (above taskbar)", "bottom")
        self.cmb_dock.addItem("Top center", "top")
        self.cmb_dock.currentIndexChanged.connect(self._save_from_ui)
        dock_row.addWidget(self.cmb_dock, 1)
        beh_lay.addLayout(dock_row)
        beh_lay.setContentsMargins(14, 12, 14, 14)
        root.addWidget(beh_card)

        # Footer
        foot = QHBoxLayout()
        self.lbl_stats = QLabel("Session: 0 dictations")
        self.lbl_stats.setObjectName("hint")
        foot.addWidget(self.lbl_stats, 1)
        btn_done = QPushButton("Done")
        btn_done.setObjectName("primaryBtn")
        btn_done.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_done.clicked.connect(self.close)
        foot.addWidget(btn_done)
        root.addLayout(foot)

        # Live mic meter timer (runs only while dialog is visible)
        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(40)
        self._meter_timer.timeout.connect(self._tick_meter)

        self._sync_ui_from_config()

    def _make_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        sec = QLabel(title)
        sec.setObjectName("section")
        lay.addWidget(sec)
        return card, lay

    def set_model_status(self, text: str, busy: bool) -> None:
        self.lbl_badge.setText(text or ("Loading…" if busy else "Ready"))
        self.lbl_badge.setObjectName("badgeBusy" if busy else "badgeReady")
        self.lbl_badge.style().unpolish(self.lbl_badge)
        self.lbl_badge.style().polish(self.lbl_badge)
        if not busy:
            self._populate_models()

    def set_session_stats(self, count: int, avg_wait_ms: float) -> None:
        if count <= 0:
            self.lbl_stats.setText("Session: 0 dictations")
        else:
            self.lbl_stats.setText(f"Session: {count} dictation{'s' if count != 1 else ''} • Avg wait {avg_wait_ms:.0f} ms")

    def _populate_models(self) -> None:
        self.cmb_model.blockSignals(True)
        try:
            self.cmb_model.clear()
            for m in MODEL_CATALOG:
                cached_tag = "Downloaded" if is_model_cached(m["id"]) else m["size_label"]
                self.cmb_model.addItem(f"{m['name']}  •  {cached_tag}", m["id"])
            idx = self.cmb_model.findData(self._config.model_id)
            if idx >= 0:
                self.cmb_model.setCurrentIndex(idx)
        finally:
            self.cmb_model.blockSignals(False)

    def sync_from_config(self) -> None:
        self._sync_ui_from_config()

    def _sync_ui_from_config(self) -> None:
        self._block_signals(True)
        try:
            # Model
            self._populate_models()
            self._refresh_model_info()

            # Whisper language
            lidx = self.cmb_lang.findData(self._config.whisper_language)
            if lidx >= 0:
                self.cmb_lang.setCurrentIndex(lidx)

            # Mics
            self._populate_mics()

            # Checkboxes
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
        finally:
            self._block_signals(False)

    def _block_signals(self, block: bool) -> None:
        for w in (
            self.cmb_model,
            self.cmb_lang,
            self.cmb_mic,
            self.chk_hide_idle,
            self.chk_mute,
            self.chk_sounds,
            self.chk_clipboard,
            self.chk_trailing_space,
            self.chk_startup,
            self.cmb_dock,
        ):
            w.blockSignals(block)

    def _refresh_model_info(self) -> None:
        info = get_model_info(self.cmb_model.currentData() or self._config.model_id)
        self.lbl_model_desc.setText(f"{info['languages_label']} — {info['description']}")
        self.lang_row_widget.setVisible(bool(info.get("supports_language_hint", False)))

    def _refresh_hotkey_ui(self) -> None:
        self.lbl_active_hk.setText(f"Active: {self._config.ptt_label}")
        cur_set = set(self._config.ptt_vks)
        for preset, btn in self._preset_btns:
            active = set(preset["vks"]) == cur_set
            btn.setObjectName("presetActive" if active else "")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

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
        self.btn_capture.setText("Record Custom…")
        self.btn_capture.setObjectName("captureBtn")
        self.btn_capture.style().unpolish(self.btn_capture)
        self.btn_capture.style().polish(self.btn_capture)

    def _on_model_ui_changed(self) -> None:
        self._refresh_model_info()
        self._save_from_ui()

    def _on_mic_changed(self) -> None:
        self._save_from_ui()
        if self.isVisible():
            self._restart_mic_meter()

    def _save_from_ui(self) -> None:
        self._config.model_id = self.cmb_model.currentData() or self._config.model_id
        self._config.whisper_language = self.cmb_lang.currentData() or "auto"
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

    # --- Live Mic Level Preview ---

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_ui_from_config()
        self._restart_mic_meter()
        self._meter_timer.start()

    def closeEvent(self, event) -> None:
        if self._capturing:
            self._stop_capture_ui()
            self.request_capture_stop.emit()
        self._stop_mic_meter()
        self._meter_timer.stop()
        super().closeEvent(event)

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
