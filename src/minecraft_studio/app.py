"""Application startup, logging and single-instance protection."""

from __future__ import annotations

import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from minecraft_studio.settings import ROOT, VERSION

LOG = logging.getLogger("studio")


HOME = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    / "MinecraftStudio"
)


def report(text):
    if sys.stderr:
        print(text, file=sys.stderr)
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, str(text), "Minecraft Studio", 0x10)


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        handlers=[
            RotatingFileHandler(
                HOME / "studio.log", maxBytes=1_000_000, backupCount=2, encoding="utf8"
            )
        ],
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if os.name == "nt":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "MinecraftStudio.Desktop." + VERSION
        )
        runtime = ROOT / "runtime"
        if runtime.is_dir():
            os.environ["QT_PLUGIN_PATH"] = str(runtime / "PySide6" / "plugins")
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(
                runtime / "PySide6" / "plugins" / "platforms"
            )
    from PySide6.QtCore import QLockFile, QStandardPaths
    from PySide6.QtWidgets import QApplication

    from minecraft_studio.core.store import Store
    from minecraft_studio.ui.theme import setup_app
    from minecraft_studio.ui.window import StudioWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Minecraft Studio")
    lock = QLockFile(str(HOME / "studio.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        report(
            "Minecraft Studio is already open or the queue is locked. Check the taskbar before starting another copy."
        )
        return 3
    setup_app(app)
    movies = Path(
        QStandardPaths.writableLocation(QStandardPaths.MoviesLocation)
        or Path.home() / "Videos"
    )
    window = StudioWindow(Store(HOME / "history.sqlite3"), movies / "Minecraft Studio")

    def handle(t, e, tb):
        LOG.error("Window operation failed", exc_info=(t, e, tb))
        report(f"Unable to complete this operation.\n{e}\n\nSee {HOME / 'studio.log'}")

    sys.excepthook = handle
    window.show()
    result = app.exec()
    lock.unlock()
    return result


def cli():
    """Application entry point with GUI-safe startup error reporting."""
    try:
        code = main()
    except Exception:  # noqa: BLE001 - show a startup error even in pythonw
        detail = traceback.format_exc()
        LOG.error(detail)
        report(
            "Startup failed. Extract the complete ZIP and run Diagnose.cmd.\n\n"
            + detail[-1100:]
        )
        code = 3
    return code
