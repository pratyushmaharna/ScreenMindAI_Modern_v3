"""Neo-Brutalist step-by-step screen highlight overlay (no blur)."""
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .config import HIGHLIGHT_SECONDS


class HighlightOverlay(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.steps: list[dict] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear)

    def show_steps(self, steps: list[dict]) -> None:
        self.steps = steps
        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(screen)
        self.show()
        self.update()
        self._timer.start(HIGHLIGHT_SECONDS * 1000)

    def clear(self) -> None:
        self.steps = []
        self.hide()

    def paintEvent(self, _event) -> None:
        if not self.steps:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        fills = [QColor("#ffe17c"), QColor("#b7c6c2"), QColor("#ffffff"), QColor("#171e19")]
        for idx, step in enumerate(self.steps, 1):
            nx = max(0, min(1000, int(step.get("x", 500))))
            ny = max(0, min(1000, int(step.get("y", 500))))
            cx = int((nx / 1000.0) * w)
            cy = int((ny / 1000.0) * h)
            fill = fills[(idx - 1) % len(fills)]

            # Hard 4px offset shadow
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#000000"))
            painter.drawEllipse(cx - 20, cy - 20, 48, 48)

            painter.setPen(QPen(QColor("#000000"), 2.5))
            painter.setBrush(fill)
            painter.drawEllipse(cx - 24, cy - 24, 48, 48)

            badge = QRect(cx + 16, cy - 28, 28, 24)
            painter.setBrush(QColor("#000000"))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor("#ffe17c"))
            painter.setFont(QFont("Cabinet Grotesk", 10, QFont.Weight.Bold))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(idx))