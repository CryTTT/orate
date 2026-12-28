"""System tray icon & quick context menu for Orate."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .audio import list_input_devices
from .config import MODEL_CATALOG, AppConfig, get_model_info


def make_tray_icon(recording: bool = False, loading: bool = False) -> QIcon:
    """Render a crisp, high-DPI minimal waveform icon matching Wispr Flow's tray aesthetic."""
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Dark rounded tile with subtle border so it pops cleanly on both light & dark taskbars
    p.setPen(QColor(255, 255, 255, 42))
    p.setBrush(QColor(18, 18, 22, 245))
    p.drawRoundedRect(QRectF(4, 4, size - 8, size - 8), 14, 14)

    # 5 crisp vertical waveform bars inside
    bar_heights = [14, 26, 36, 26, 14]
    bar_w = 5.2
    gap = 4.2
    total_w = len(bar_heights) * bar_w + (len(bar_heights) - 1) * gap
    start_x = (size - total_w) / 2.0
    cy = size / 2.0

    bar_color = QColor(248, 113, 113) if recording else (QColor(165, 180, 252) if loading else QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bar_color)
    for i, h in enumerate(bar_heights):
        x = start_x + i * (bar_w + gap)
        y = cy - h / 2.0
        p.drawRoundedRect(QRectF(x, y, bar_w, h), bar_w / 2.0, bar_w / 2.0)

    # Tiny red live dot in corner while recording
    if recording:
        p.setBrush(QColor(239, 68, 68))
        p.drawEllipse(QRectF(size - 18, 6, 12, 12))

    p.end()
    return QIcon(pm)


MENU_STYLESHEET = """
QMenu {
    background-color: #16161A;
    color: #EDEDEF;
    border: 1px solid #2A2A32;
    border-radius: 10px;
    padding: 6px;
    font-family: "Segoe UI";
    font-size: 9.5pt;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background-color: #26262E;
}
QMenu::item:disabled {
    color: #71717A;
}
QMenu::separator {
    height: 1px;
    background: #27272F;
    margin: 5px 8px;
}
QMenu::indicator {
    width: 14px;
    height: 14px;
    margin-left: 4px;
}
"""


class TrayController(QObject):
    toggle_dictation = Signal()
    read_selected = Signal()
    select_model = Signal(str)
    select_mic = Signal(str)
    toggle_hide_idle = Signal(bool)
    toggle_mute_audio = Signal(bool)
    toggle_sounds = Signal(bool)
    paste_last = Signal()
    copy_last = Signal()
    open_dashboard = Signal()
    open_settings = Signal()
    quit_app = Signal()

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._state = "idle"
        self._model_ready = False

        self._icon_idle = make_tray_icon(recording=False, loading=False)
        self._icon_rec = make_tray_icon(recording=True, loading=False)
        self._icon_load = make_tray_icon(recording=False, loading=True)

        self.tray = QSystemTrayIcon()
        self.tray.setIcon(self._icon_load)
        self.tray.setToolTip("Orate — Loading local speech model…")

        self.menu = QMenu()
        self.menu.setStyleSheet(MENU_STYLESHEET)
        self.menu.aboutToShow.connect(self._rebuild_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)

        self._rebuild_menu()
        self.tray.show()

    def show_menu_at(self, global_pos: QPoint) -> None:
        self._rebuild_menu()
        self.menu.popup(global_pos)

    def update_state(self, state: str, model_ready: bool = True) -> None:
        self._state = state
        self._model_ready = model_ready
        model_name = get_model_info(self._config.model_id)["name"]
        if state in ("ptt", "hands_free"):
            self.tray.setIcon(self._icon_rec)
            self.tray.setToolTip(f"Orate — Listening… ({model_name})")
        elif not model_ready or state == "status":
            self.tray.setIcon(self._icon_load)
            self.tray.setToolTip(f"Orate — Loading {model_name}…")
        else:
            self.tray.setIcon(self._icon_idle)
            self.tray.setToolTip(f"Orate — Ready ({self._config.ptt_label}) • {model_name}")

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.open_dashboard.emit()

    def _rebuild_menu(self) -> None:
        self.menu.clear()

        # Header status
        model_info = get_model_info(self._config.model_id)
        hdr = QAction(f"Orate  •  {self._config.ptt_label}", self.menu)
        hdr.setEnabled(False)
        self.menu.addAction(hdr)

        act_dash = QAction("Open Orate Dashboard", self.menu)
        act_dash.triggered.connect(self.open_dashboard.emit)
        self.menu.addAction(act_dash)

        self.menu.addSeparator()

        # Start / Stop Hands-Free
        is_rec = self._state in ("ptt", "hands_free")
        act_rec = QAction("Stop Dictation" if is_rec else "Start Hands-Free Dictation", self.menu)
        act_rec.triggered.connect(self.toggle_dictation.emit)
        self.menu.addAction(act_rec)

        is_tts = self._state in ("reading", "paused", "loading")
        act_tts = QAction(
            "Stop Reading Aloud" if is_tts else f"Read Selected Text   ({self._config.tts_label})",
            self.menu,
        )
        act_tts.triggered.connect(self.read_selected.emit)
        self.menu.addAction(act_tts)

        # Replay last
        has_last = bool(self._config.last_transcript)
        act_paste = QAction("Paste Last Dictation   (Shift+Alt+Z)", self.menu)
        act_paste.setEnabled(has_last)
        act_paste.triggered.connect(self.paste_last.emit)
        self.menu.addAction(act_paste)

        act_copy = QAction("Copy Last Dictation    (Shift+Alt+X)", self.menu)
        act_copy.setEnabled(has_last)
        act_copy.triggered.connect(self.copy_last.emit)
        self.menu.addAction(act_copy)

        self.menu.addSeparator()

        # Model switcher submenu
        model_menu = QMenu(f"Model: {model_info['name'].split('(')[0].strip()}", self.menu)
        model_menu.setStyleSheet(MENU_STYLESHEET)
        m_group = QActionGroup(model_menu)
        m_group.setExclusive(True)
        for m in MODEL_CATALOG:
            act = QAction(f"{m['name']}  ({m['size_label']})", model_menu)
            act.setCheckable(True)
            act.setChecked(m["id"] == self._config.model_id)
            mid = m["id"]
            act.triggered.connect(lambda checked=False, _mid=mid: self.select_model.emit(_mid))
            m_group.addAction(act)
            model_menu.addAction(act)
        self.menu.addMenu(model_menu)

        # Microphone switcher submenu
        mic_menu = QMenu("Microphone", self.menu)
        mic_menu.setStyleSheet(MENU_STYLESHEET)
        mic_group = QActionGroup(mic_menu)
        mic_group.setExclusive(True)

        act_def = QAction("System Default", mic_menu)
        act_def.setCheckable(True)
        act_def.setChecked(not self._config.mic_device_name)
        act_def.triggered.connect(lambda checked=False: self.select_mic.emit(""))
        mic_group.addAction(act_def)
        mic_menu.addAction(act_def)

        for dev in list_input_devices():
            label = f"{dev.name} (Default)" if dev.is_default else dev.name
            act = QAction(label, mic_menu)
            act.setCheckable(True)
            act.setChecked(self._config.mic_device_name == dev.name)
            dname = dev.name
            act.triggered.connect(lambda checked=False, _dn=dname: self.select_mic.emit(_dn))
            mic_group.addAction(act)
            mic_menu.addAction(act)
        self.menu.addMenu(mic_menu)

        self.menu.addSeparator()

        # Quick behavior toggles
        act_hide = QAction("Hide Pill When Idle", self.menu)
        act_hide.setCheckable(True)
        act_hide.setChecked(self._config.hide_pill_when_idle)
        act_hide.toggled.connect(self.toggle_hide_idle.emit)
        self.menu.addAction(act_hide)

        act_mute = QAction("Mute System Audio While Dictating", self.menu)
        act_mute.setCheckable(True)
        act_mute.setChecked(self._config.mute_system_audio)
        act_mute.toggled.connect(self.toggle_mute_audio.emit)
        self.menu.addAction(act_mute)

        act_snd = QAction("Sound Effects", self.menu)
        act_snd.setCheckable(True)
        act_snd.setChecked(self._config.enable_sounds)
        act_snd.toggled.connect(self.toggle_sounds.emit)
        self.menu.addAction(act_snd)

        self.menu.addSeparator()

        act_settings = QAction("Settings…", self.menu)
        act_settings.triggered.connect(self.open_settings.emit)
        self.menu.addAction(act_settings)

        act_quit = QAction("Quit Orate", self.menu)
        act_quit.triggered.connect(self.quit_app.emit)
        self.menu.addAction(act_quit)
