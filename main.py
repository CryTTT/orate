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


def main() -> int:
    start_hidden = "--background" in sys.argv or "--minimized" in sys.argv

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        if not start_hidden:
            _signal_existing_instance()
        return 0

    _setup_logging()
    logging.getLogger("orate").info("Starting Orate (background=%s)...", start_hidden)

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("Orate")
    qt_app.setQuitOnLastWindowClosed(False)

    from src.app import OrateApp

    controller = OrateApp(qt_app, start_hidden=start_hidden)
    try:
        return qt_app.exec()
    finally:
        controller.muter.restore()
        controller.hotkeys.stop()
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    raise SystemExit(main())
