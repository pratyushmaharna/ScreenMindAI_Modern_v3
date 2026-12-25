"""ScreenMind AI - Autonomous Desktop Agent Entry Point."""
import ctypes
import sys
from pathlib import Path

import keyboard
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from screenmind.config import APP_NAME, HOTKEY
from screenmind.ui import MainWindow, apply_style

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

CONSENT_TEXT = (
    "ScreenMind AI captures your screen on demand and can execute desktop actions "
    "(mouse, keyboard, app launching, VS Code editing, WhatsApp messaging, browser search) when commanded.\n\n"
    "Do you authorize ScreenMind AI to operate on this PC?"
)


def main() -> int:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ScreenMindAI.Desktop")
    except Exception:
        pass

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    resource_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(resource_root / "assets" / "screenmind.ico")))
    app.setFont(QFont("Segoe UI Variable Text", 10))
    app.setQuitOnLastWindowClosed(False)
    apply_style(app)

    settings = QSettings("ScreenMindAI", "ScreenMindPro")
    if not settings.value("consent", False, type=bool):
        answer = QMessageBox.question(None, "Agent Authorization Required", CONSENT_TEXT)
        if answer != QMessageBox.Yes:
            return 0
        settings.setValue("consent", True)

    window = MainWindow()
    window.show()
    keyboard.add_hotkey(HOTKEY, window.hotkey_pressed.emit)
    app.aboutToQuit.connect(window.shutdown)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
