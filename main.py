"""Entry point for Orate — pure local Wispr Flow speech-to-text clone."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

ERROR_ALREADY_EXISTS = 183
IPC_SERVER_NAME = "Orate_IPC_v1"


def _setup_logging() -> None:
    try:
        log_dir = Path(os.environ.get("APPDATA", Path.home())) / "Orate"
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=str(log_dir / "orate.log"),
            filemode="w",
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
    except Exception:
        pass


def _acquire_single_instance_mutex():
    """Prevent duplicate Orate instances from colliding on the global keyboard hook."""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\Orate_SingleInstance_Mutex_v1")
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def _signal_existing_instance() -> None:
    """Ask the already-running Orate instance to bring its Dashboard window to the front."""
    try:
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtNetwork import QLocalSocket

        _app = QCoreApplication(sys.argv)
        sock = QLocalSocket()
        sock.connectToServer(IPC_SERVER_NAME)
        if sock.waitForConnected(400):
            sock.write(b"show")
            sock.waitForBytesWritten(300)
            sock.disconnectFromServer()
    except Exception:
        pass


def _set_windows_app_id() -> None:
    """Ensure Windows Taskbar displays Orate's own icon instead of grouping under Python."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Orate.LocalSpeechToText.App.1")
    except Exception:
        pass


def _load_app_icon():
    from PySide6.QtGui import QIcon
    from src.tray import make_tray_icon

    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "assets" / "orate.ico")
    candidates.append(Path(__file__).resolve().parent / "assets" / "orate.ico")
    for p in candidates:
        if p.exists():
            ic = QIcon(str(p))
            if not ic.isNull():
                return ic
    return make_tray_icon()


def main() -> int:
    _set_windows_app_id()
    # Always start silently in the system tray + floating pill; UI opens only when user clicks tray icon.
    open_ui_flag = "--show" in sys.argv

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        # If Orate is already running, clicking the tray/shortcut wakes the existing Dashboard only on --show
        if open_ui_flag:
            _signal_existing_instance()
        return 0

    _setup_logging()
    log = logging.getLogger("orate")
    log.info("Starting Orate (silent tray mode, show=%s)...", open_ui_flag)

    controller = None
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

        qt_app = QApplication(sys.argv)
        qt_app.setApplicationName("Orate")
        qt_app.setApplicationDisplayName("Orate")
        qt_app.setWindowIcon(_load_app_icon())
        qt_app.setQuitOnLastWindowClosed(False)

        from src.fonts import load_bundled_fonts
        load_bundled_fonts(qt_app)

        from src.app import OrateApp

        controller = OrateApp(qt_app, start_hidden=(not open_ui_flag))
        return qt_app.exec()
    except Exception:
        log.exception("Fatal error during Orate startup/runtime")
        raise
    finally:
        if controller is not None:
            controller.muter.restore()
            controller.hotkeys.stop()
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    raise SystemExit(main())
