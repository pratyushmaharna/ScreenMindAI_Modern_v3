"""Neo-Brutalist dot-grid canvas, hard-shadow panels, push buttons, and VU meter."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPushButton, QWidget

from . import voice

YELLOW = QColor("#ffe17c")
CHARCOAL = QColor("#171e19")
SAGE = QColor("#b7c6c2")
INK = QColor("#000000")
WHITE = QColor("#ffffff")
CORAL = QColor("#ff8a5b")
SKY = QColor("#7dd3fc")
MINT = QColor("#6ee7b7")


def apply_neon_glow(widget: QWidget, color: str = "#ffe17c", blur: int = 0, enabled: bool = False) -> None:
    """No-op kept for compatibility; removes any graphics effect for crisp 0-blur edges."""
    widget.setGraphicsEffect(None)


class NeoBrutalistCanvas(QWidget):
    """Dot-grid canvas with configurable theme background and crisp registration ticks."""

    def __init__(self, parent=None, bg_color: str = "#00ffff") -> None:
        super().__init__(parent)
        self._bg = QColor(bg_color)
        self._show_dots = True

    def set_bg_color(self, color: str) -> None:
        self._bg = QColor(color)
        self.update()

    def set_show_dots(self, show: bool) -> None:
        self._show_dots = bool(show)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        painter.fillRect(self.rect(), self._bg)

        if self._show_dots:
            step = 32
            dot_color = QColor(0, 0, 0, 26)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dot_color)
            for x in range(16, w, step):
                for y in range(16, h, step):
                    painter.drawEllipse(QPointF(x, y), 1.8, 1.8)

        painter.setPen(QPen(INK, 2))
        painter.drawLine(0, 0, w, 0)
        painter.drawLine(0, h - 2, w, h - 2)


class BrutalistPanel(QFrame):
    """Hard-offset container (#ffffff or #b7c6c2 or #171e19) with 2px black border."""

    def __init__(
        self,
        parent=None,
        fill: QColor = WHITE,
        shadow_offset: int = 8,
        radius: int = 12,
    ) -> None:
        super().__init__(parent)
        self._fill = fill
        self._shadow = shadow_offset
        self._radius = radius
        self._border_width = 2.0
        self._border_color = INK
        self._christmas_decor = False
        self._twinkle_phase = 0
        self._decor_timer = QTimer(self)
        self._decor_timer.timeout.connect(self._step_decor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def _step_decor(self) -> None:
        if self.isVisible() and self._christmas_decor:
            self._twinkle_phase = (self._twinkle_phase + 1) % 4
            self.update()

    def set_style_options(self, fill: str | None = None, shadow_offset: int | None = None,
                          radius: int | None = None, border_width: int | None = None,
                          christmas_decor: bool | None = None, border_color: str | None = None) -> None:
        if fill is not None:
            self._fill = QColor(fill)
        if shadow_offset is not None:
            self._shadow = int(shadow_offset)
        if radius is not None:
            self._radius = int(radius)
        if border_width is not None:
            self._border_width = float(border_width)
        if border_color is not None:
            self._border_color = QColor(border_color)
        if christmas_decor is not None:
            self._christmas_decor = bool(christmas_decor)
            if self._christmas_decor and not self._decor_timer.isActive():
                self._decor_timer.start(550)
            elif not self._christmas_decor and self._decor_timer.isActive():
                self._decor_timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = float(self._shadow)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -(s + 1.0), -(s + 1.0))
        shadow_rect = rect.translated(s, s)

        if s > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(INK)
            painter.drawRoundedRect(shadow_rect, self._radius, self._radius)

        painter.setPen(QPen(self._border_color, self._border_width))
        painter.setBrush(self._fill)
        painter.drawRoundedRect(rect, self._radius, self._radius)

        if self._christmas_decor:
            bulbs = (
                QColor("#e63946"),
                QColor("#ffd166"),
                QColor("#2a9d8f"),
                QColor("#3a86ff"),
            )
            y_top = rect.top() + 5.0
            painter.setPen(QPen(INK, 1.3))
            painter.drawLine(QPointF(rect.left() + 14, y_top), QPointF(rect.right() - 14, y_top))
            idx = 0
            x = rect.left() + 20.0
            while x < rect.right() - 18.0:
                c = bulbs[(idx + self._twinkle_phase) % len(bulbs)]
                painter.setPen(QPen(INK, 1.0))
                painter.setBrush(c)
                painter.drawEllipse(QPointF(x, y_top + 4), 3.6, 4.5)
                x += 34.0
                idx += 1


class BrutalistPushButton(QPushButton):
    """Geometric <=12px button with 2px black border, 4px press offset, and colourful tap state."""

    def __init__(
        self,
        text: str,
        parent=None,
        bg: str = "#000000",
        fg: str = "#ffffff",
        active_bg: str = "#ff8a5b",
        active_fg: str = "#000000",
        shadow: int = 4,
    ) -> None:
        super().__init__(text, parent)
        self._bg = QColor(bg)
        self._fg = QColor(fg)
        self._active_bg = QColor(active_bg)
        self._active_fg = QColor(active_fg)
        self._shadow = float(shadow)
        self._radius = 10.0
        self._border_width = 2.0
        self._tapped = False
        self._tap_timer = QTimer(self)
        self._tap_timer.setSingleShot(True)
        self._tap_timer.timeout.connect(self._end_tap_flash)
        self.setObjectName("brutalistPush")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(42)
        self.clicked.connect(self._trigger_tap_flash)

    def _trigger_tap_flash(self) -> None:
        self._tapped = True
        self.update()
        self._tap_timer.start(320)

    def _end_tap_flash(self) -> None:
        self._tapped = False
        self.update()

    def set_colors(self, bg: str, fg: str, active_bg: str | None = None, active_fg: str | None = None) -> None:
        self._bg = QColor(bg)
        self._fg = QColor(fg)
        if active_bg is not None:
            self._active_bg = QColor(active_bg)
        if active_fg is not None:
            self._active_fg = QColor(active_fg)
        self.update()

    def set_geometry_style(self, radius: int, border_width: int) -> None:
        self._radius = float(radius)
        self._border_width = float(border_width)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self._shadow
        pressed = self.isDown() or (self.isCheckable() and self.isChecked()) or self._tapped
        hovered = self.underMouse() and self.isEnabled()

        dx = s if (pressed or hovered) else 0.0
        dy = s if (pressed or hovered) else 0.0
        rem_shadow = 0.0 if (pressed or hovered) else s

        base_rect = QRectF(self.rect()).adjusted(1.0, 1.0, -(s + 1.0), -(s + 1.0))
        if rem_shadow > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(INK)
            painter.drawRoundedRect(base_rect.translated(rem_shadow, rem_shadow), self._radius, self._radius)

        face = base_rect.translated(dx, dy)
        painter.setPen(QPen(INK, self._border_width))
        if not self.isEnabled():
            fill = QColor("#b7c6c2")
            text_color = QColor("#171e19")
        elif pressed:
            fill = self._active_bg
            text_color = self._active_fg
        else:
            fill = self._bg
            text_color = self._fg
        painter.setBrush(fill)
        painter.drawRoundedRect(face, self._radius, self._radius)

        painter.setPen(text_color)
        painter.setFont(self.font())
        painter.drawText(face, Qt.AlignmentFlag.AlignCenter, self.text())


class BrutalistAudioMeter(QWidget):
    """Hard-edged bar meter reactive to voice.CURRENT_LEVEL and speaking state."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)
        self._smooth = 0.08
        self._bars = 18
        self._pulse = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(45)

    def _animate(self) -> None:
        if not self.isVisible():
            return
        self._pulse = (self._pulse + 1) % 360
        target = max(0.08, float(voice.CURRENT_LEVEL))
        self._smooth += (target - self._smooth) * 0.35
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        speaking = voice.is_speaking()

        painter.setPen(QPen(QColor("#38bdf8") if speaking else INK, 2.0))
        painter.setBrush(CHARCOAL)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)

        pad = 6.0
        gap = 3.0
        bar_w = max(3.0, (w - pad * 2 - gap * (self._bars - 1)) / self._bars)
        active = int(round(self._smooth * self._bars))

        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(self._bars):
            frac = (i + 1) / self._bars
            bh = max(5.0, (h - 10.0) * (0.28 + 0.72 * frac))
            x = pad + i * (bar_w + gap)
            y = h - 5.0 - bh
            if i < active:
                if speaking:
                    painter.setBrush(SKY if frac > 0.6 else MINT)
                else:
                    painter.setBrush(YELLOW if frac > 0.75 else SAGE)
            else:
                painter.setBrush(QColor("#272727"))
            painter.drawRect(QRectF(x, y, bar_w, bh))