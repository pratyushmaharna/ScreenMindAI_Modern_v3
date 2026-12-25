"""Neo-Brutalist UI for ScreenMind AI (#ffe17c, #171e19, #b7c6c2)."""
from datetime import datetime
import html
import re
import time
import uuid
import webbrowser
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFontDatabase, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import voice
from .agent import DesktopAgent, _asks_about_selection
from .ai_client import AIClient, ROUTING_MODES
from .capture import active_window_title, extract_error_lines, grab_screen, ocr_text, screen_context, to_data_url
from .config import APP_NAME, HOTKEY, UPDATE_REPOSITORY, VERSION
from .cyber_widgets import (
    BrutalistAudioMeter,
    BrutalistPanel,
    BrutalistPushButton,
    NeoBrutalistCanvas,
    SAGE,
    WHITE,
    apply_neon_glow,
)
from .files import load_attachment
from .memory import BUILTIN_FLOWS, ChatHistoryStore, MemoryStore, is_private_window
from .modes import GUIDE_SYSTEM, MODE_NAMES, PROMPTS, SYSTEMS, detect_mode, parse_guide, system_for
from .overlay import HighlightOverlay
from .voice_chat import VoiceLoop
from .updates import latest_release

STYLE = """
QMainWindow {
    background: #ffe17c;
}
QWidget {
    color: #000000;
    font-family: "Satoshi", "Inter", "Segoe UI", sans-serif;
    font-size: 10pt;
    font-weight: 500;
}
QFrame#topBar {
    background: #ffe17c;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#railCard {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#charcoalCard {
    background: #171e19;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#sageCard {
    background: #b7c6c2;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#yellowCard {
    background: #ffe17c;
    border: 2px solid #000000;
    border-radius: 12px;
}
QPushButton#copyBtn {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 7.5pt;
    font-weight: 800;
    color: #000000;
}
QPushButton#copyBtn:hover {
    background: #ffe17c;
}
QPushButton#copyBtn:pressed {
    background: #6ee7b7;
}
QFrame#bubbleUser {
    background: #ffe17c;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#bubbleAi {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#bubbleAction {
    background: #b7c6c2;
    border: 2px solid #000000;
    border-radius: 12px;
}
QFrame#bubbleNote {
    background: #171e19;
    border: 2px solid #000000;
    border-radius: 12px;
}
QScrollArea#streamScroll {
    background: transparent;
    border: none;
}
QScrollArea#streamScroll > QWidget > QWidget {
    background: transparent;
}
QLineEdit {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 10px;
    padding: 9px 12px;
    color: #000000;
    font-weight: 600;
}
QLineEdit:focus {
    background: #ffe17c;
}
QComboBox {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 10px;
    padding: 7px 12px;
    color: #000000;
    font-weight: 700;
}
QComboBox::drop-down {
    width: 24px;
    border: none;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    color: #000000;
    border: 2px solid #000000;
    selection-background-color: #ffe17c;
    selection-color: #000000;
}
QPushButton {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 10px;
    padding: 8px 13px;
    color: #000000;
    font-family: "Cabinet Grotesk", "Satoshi", sans-serif;
    font-weight: 800;
}
QPushButton:hover {
    background: #b7c6c2;
}
QPushButton:pressed {
    background: #ff8a5b;
    color: #000000;
}
QPushButton:checked {
    background: #171e19;
    color: #ffe17c;
}
QPushButton#brutalistPush {
    background: transparent;
    border: none;
}
QCheckBox {
    spacing: 8px;
    color: #000000;
    font-weight: 700;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 2px solid #000000;
    border-radius: 4px;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    background: #000000;
}
QLabel#displayTitle {
    font-family: "Cabinet Grotesk", "Satoshi", sans-serif;
    font-size: 28pt;
    font-weight: 800;
    color: #000000;
    letter-spacing: -0.5px;
}
QLabel#sectionHeading {
    font-family: "Cabinet Grotesk", "Satoshi", sans-serif;
    font-size: 15pt;
    font-weight: 800;
    color: #000000;
}
QLabel#tagPill {
    background: #ffffff;
    border: 2px solid #000000;
    border-radius: 12px;
    padding: 4px 10px;
    font-family: "Cabinet Grotesk", "Satoshi", sans-serif;
    font-size: 8.5pt;
    font-weight: 800;
    color: #000000;
}
"""

GREETING_PATTERN = re.compile(
    r"(?:hi+|hey+|hello+|yo+)(?:\s+there)?"
    r"(?:\s*,?\s*(?:how are you|what'?s up))?",
    re.IGNORECASE,
)
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")

_FONT_FILES = (
    "CabinetGrotesk-Extrabold.ttf",
    "Satoshi-Medium.ttf",
    "Satoshi-Bold.ttf",
)
_FONTS_LOADED = False


_THEMES = {
    "Cyan & Yellow": {
        "canvas": "#00ffff",
        "rail": "#ffff00",
        "stage": "#ffffff",
        "bubble_user": "#ffe17c",
        "bubble_ai": "#ffffff",
        "bg": "#000000",
        "fg": "#ffe17c",
        "tap_bg": "#ff8a5b",
        "voice_bg": "#171e19",
        "voice_fg": "#ffe17c",
        "voice_tap": "#6ee7b7",
    },
    "Light Clean": {
        "canvas": "#f1f5f9",
        "rail": "#e2e8f0",
        "stage": "#ffffff",
        "bubble_user": "#dbeafe",
        "bubble_ai": "#f8fafc",
        "bg": "#0f172a",
        "fg": "#ffffff",
        "tap_bg": "#38bdf8",
        "voice_bg": "#0f172a",
        "voice_fg": "#38bdf8",
        "voice_tap": "#6ee7b7",
    },
    "Warm Coral": {
        "canvas": "#ffd6ba",
        "rail": "#f3e5d8",
        "stage": "#ffffff",
        "bubble_user": "#ffd6ba",
        "bubble_ai": "#ffffff",
        "bg": "#171e19",
        "fg": "#ffffff",
        "tap_bg": "#ff8a5b",
        "voice_bg": "#000000",
        "voice_fg": "#ffe17c",
        "voice_tap": "#7dd3fc",
    },
    "Sage Mint": {
        "canvas": "#b7c6c2",
        "rail": "#e4ece9",
        "stage": "#ffffff",
        "bubble_user": "#d8f3dc",
        "bubble_ai": "#ffffff",
        "bg": "#171e19",
        "fg": "#ffffff",
        "tap_bg": "#6ee7b7",
        "voice_bg": "#000000",
        "voice_fg": "#ffe17c",
        "voice_tap": "#ff8a5b",
    },
    "Sky & Lemon": {
        "canvas": "#bae6fd",
        "rail": "#fef08a",
        "stage": "#ffffff",
        "bubble_user": "#e0f2fe",
        "bubble_ai": "#ffffff",
        "bg": "#0f172a",
        "fg": "#fef08a",
        "tap_bg": "#fb923c",
        "voice_bg": "#171e19",
        "voice_fg": "#bae6fd",
        "voice_tap": "#6ee7b7",
    },
    "Lavender & Peach": {
        "canvas": "#e9d5ff",
        "rail": "#fed7aa",
        "stage": "#ffffff",
        "bubble_user": "#f3e8ff",
        "bubble_ai": "#ffffff",
        "bg": "#1e1b4b",
        "fg": "#ffffff",
        "tap_bg": "#f472b6",
        "voice_bg": "#1e1b4b",
        "voice_fg": "#fed7aa",
        "voice_tap": "#6ee7b7",
    },
    "Rose & Cream": {
        "canvas": "#fecdd3",
        "rail": "#fef3c7",
        "stage": "#ffffff",
        "bubble_user": "#ffe4e6",
        "bubble_ai": "#ffffff",
        "bg": "#171e19",
        "fg": "#ffffff",
        "tap_bg": "#fb7185",
        "voice_bg": "#000000",
        "voice_fg": "#fef3c7",
        "voice_tap": "#7dd3fc",
    },
    "Aqua & Lime": {
        "canvas": "#a5f3fc",
        "rail": "#d9f99d",
        "stage": "#ffffff",
        "bubble_user": "#ecfccb",
        "bubble_ai": "#ffffff",
        "bg": "#0f172a",
        "fg": "#d9f99d",
        "tap_bg": "#2dd4bf",
        "voice_bg": "#171e19",
        "voice_fg": "#a5f3fc",
        "voice_tap": "#fde047",
    },
}


def _contrast_fg(bg_hex: str) -> str:
    return "#f8fafc" if QColor(bg_hex).lightness() < 120 else "#000000"


def _build_stylesheet(
    canvas: str = "#000000",
    rail: str = "#0a0f14",
    stage: str = "#000000",
    bubble_user: str = "#1b263b",
    bubble_ai: str = "#0d131a",
    tap_bg: str = "#e63946",
    font_family: str = "Satoshi",
    font_size: int = 10,
    radius: int = 12,
    border_width: int = 2,
) -> str:
    btn_radius = max(4, radius - 2)
    is_dark = QColor(stage).lightness() < 80
    border_col = "#ffffff" if is_dark else "#000000"
    top_bg = canvas
    top_fg = _contrast_fg(canvas)
    rail_fg = _contrast_fg(rail)
    stage_fg = "#ffffff" if is_dark else "#000000"
    input_bg = "#14181d" if is_dark else "#ffffff"
    input_fg = "#ffffff" if is_dark else "#000000"
    input_focus = "#1f2937" if is_dark else canvas
    btn_bg = "#14181d" if is_dark else "#ffffff"
    btn_fg = "#ffffff" if is_dark else "#000000"
    btn_hover = "#27303f" if is_dark else "#b7c6c2"

    return f"""
QMainWindow {{
    background: {canvas};
}}
QWidget {{
    color: {stage_fg};
    font-family: "{font_family}", "Inter", "Segoe UI", sans-serif;
    font-size: {font_size}pt;
    font-weight: 500;
}}
QFrame#topBar {{
    background: {top_bg};
    border: {border_width}px solid #000000;
    border-radius: {radius}px;
}}
QFrame#topBar QLabel {{
    color: {top_fg};
}}
QFrame#railCard {{
    background: {rail};
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#charcoalCard {{
    background: #0a0f14;
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#sageCard {{
    background: #b7c6c2;
    border: {border_width}px solid #000000;
    border-radius: {radius}px;
}}
QFrame#yellowCard {{
    background: {top_bg};
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#bubbleUser {{
    background: {bubble_user};
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#bubbleAi {{
    background: {bubble_ai};
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#bubbleAction {{
    background: #142130;
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
}}
QFrame#bubbleNote {{
    background: #171e19;
    border: {border_width}px solid #ffd166;
    border-radius: {radius}px;
}}
QScrollArea#streamScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#streamScroll > QWidget > QWidget {{
    background: transparent;
}}
QLineEdit {{
    background: {input_bg};
    border: {border_width}px solid {border_col};
    border-radius: {btn_radius}px;
    padding: 11px 12px 9px 12px;
    color: {input_fg};
    font-weight: 600;
}}
QLineEdit:focus {{
    background: {input_focus};
}}
QComboBox {{
    background: {btn_bg};
    border: {border_width}px solid {border_col};
    border-radius: {btn_radius}px;
    padding: 7px 12px;
    color: {btn_fg};
    font-weight: 700;
}}
QComboBox::drop-down {{
    width: 24px;
    border: none;
}}
QComboBox QAbstractItemView {{
    background: {btn_bg};
    color: {btn_fg};
    border: {border_width}px solid {border_col};
    selection-background-color: {tap_bg};
    selection-color: #ffffff;
}}
QPushButton {{
    background: {btn_bg};
    border: {border_width}px solid {border_col};
    border-radius: {btn_radius}px;
    padding: 8px 13px;
    color: {btn_fg};
    font-family: "Cabinet Grotesk", "{font_family}", sans-serif;
    font-weight: 800;
}}
QPushButton:hover {{
    background: {btn_hover};
}}
QPushButton:pressed {{
    background: {tap_bg};
    color: #ffffff;
}}
QPushButton:checked {{
    background: #e63946;
    color: #ffffff;
}}
QPushButton#brutalistPush {{
    background: transparent;
    border: none;
}}
QPushButton#copyBtn {{
    background: {btn_bg};
    border: {border_width}px solid {border_col};
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 7.5pt;
    font-weight: 800;
    color: {btn_fg};
}}
QPushButton#copyBtn:hover {{
    background: {btn_hover};
}}
QPushButton#copyBtn:pressed {{
    background: {tap_bg};
}}
QCheckBox {{
    spacing: 8px;
    color: {rail_fg};
    font-weight: 700;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: {border_width}px solid {border_col};
    border-radius: 4px;
    background: {btn_bg};
}}
QCheckBox::indicator:checked {{
    background: #2ec4b6;
}}
QLabel#displayTitle {{
    font-family: "Cabinet Grotesk", "{font_family}", sans-serif;
    font-size: 30pt;
    font-weight: 800;
    color: {stage_fg};
    letter-spacing: -0.5px;
}}
QLabel#sectionHeading {{
    font-family: "Cabinet Grotesk", "{font_family}", sans-serif;
    font-size: 15pt;
    font-weight: 800;
    color: {stage_fg};
}}
QLabel#tagPill {{
    background: {btn_bg};
    border: {border_width}px solid {border_col};
    border-radius: {radius}px;
    padding: 4px 10px;
    font-family: "Cabinet Grotesk", "{font_family}", sans-serif;
    font-size: 8.5pt;
    font-weight: 800;
    color: {btn_fg};
}}
"""


def _time_greeting(name: str = "") -> str:
    hour = datetime.now().hour
    if 5 <= hour < 12:
        greet = "GOOD MORNING"
    elif 12 <= hour < 17:
        greet = "GOOD AFTERNOON"
    elif 17 <= hour < 22:
        greet = "GOOD EVENING"
    else:
        greet = "GOOD NIGHT"
    cleaned = name.strip()
    return f"{greet}, {cleaned.upper()}" if cleaned else greet


class _ColorButton(QPushButton):
    """Swatch button opening QColorDialog for live color picking."""

    def __init__(self, color_hex: str, parent=None) -> None:
        super().__init__(color_hex.upper(), parent)
        self._color = color_hex
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh()
        self.clicked.connect(self._pick)

    def color(self) -> str:
        return self._color

    def set_color(self, color_hex: str) -> None:
        self._color = color_hex
        self._refresh()

    def _refresh(self) -> None:
        c = QColor(self._color)
        fg = "#ffffff" if c.lightness() < 120 else "#000000"
        self.setText(self._color.upper())
        self.setStyleSheet(
            f"background:{self._color}; color:{fg}; border:2px solid #000000; border-radius:8px; font-weight:800;"
        )

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color), self, "Choose Color")
        if chosen.isValid():
            self.set_color(chosen.name())


class SettingsDialog(QDialog):
    """Comprehensive UI, dark/light mode, voice, safety, routing, privacy & performance dialog."""

    def __init__(self, settings: QSettings, ai_client: AIClient | None = None, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.ai_client = ai_client
        self.setWindowTitle("ScreenMind AI · Settings, Privacy & Performance")
        self.setMinimumSize(640, 560)
        self.setStyleSheet(
            "QDialog { background: #ffe17c; }"
            "QTabWidget::pane { background: #ffffff; border: 2px solid #000000; border-radius: 10px; padding: 10px; }"
            "QTabBar::tab { background: #b7c6c2; border: 2px solid #000000; border-radius: 8px; padding: 7px 12px; margin-right: 4px; font-weight: 800; color: #000000; }"
            "QTabBar::tab:selected { background: #ffe17c; color: #000000; }"
            "QPlainTextEdit { background: #ffffff; border: 2px solid #000000; border-radius: 8px; padding: 6px; font-weight: 600; color: #000000; }"
            "QLabel { color: #000000; }"
            "QCheckBox { color: #000000; }"
        )

        root = QVBoxLayout(self)
        root.setSpacing(12)
        tabs = QTabWidget()

        # --- 1. Profile Tab ---
        profile_tab = QWidget()
        p_form = QFormLayout(profile_tab)
        p_form.setSpacing(10)
        self.name_edit = QLineEdit(str(settings.value("profile/name", "")))
        self.name_edit.setPlaceholderText("Your name (shown in greeting)")
        self.role_edit = QLineEdit(str(settings.value("profile/role", "Builder")))
        self.role_edit.setPlaceholderText("e.g. Developer, Designer, Student")
        self.headline_edit = QLineEdit(str(settings.value("profile/headline", "ARE YOU READY....")))
        self.headline_edit.setPlaceholderText("Hero subtitle below greeting")
        self.default_mode = QComboBox()
        self.default_mode.addItems(MODE_NAMES)
        saved_mode = str(settings.value("profile/default_mode", "Auto-detect"))
        if saved_mode in MODE_NAMES:
            self.default_mode.setCurrentText(saved_mode)
        self.custom_prompt = QPlainTextEdit(str(settings.value("profile/custom_prompt", "")))
        self.custom_prompt.setPlaceholderText("Optional custom instructions added to every AI reply...")
        self.custom_prompt.setFixedHeight(92)
        p_form.addRow("Display Name:", self.name_edit)
        p_form.addRow("Profile Role:", self.role_edit)
        p_form.addRow("Hero Headline:", self.headline_edit)
        p_form.addRow("Default Mode:", self.default_mode)
        p_form.addRow("Custom Prompt:", self.custom_prompt)
        tabs.addTab(profile_tab, "PROFILE")

        # --- 2. Colors & Light Presets Tab ---
        color_tab = QWidget()
        c_form = QFormLayout(color_tab)
        c_form.setSpacing(10)
        self.theme_box = QComboBox()
        self.theme_box.addItems([*list(_THEMES.keys()), "Custom"])
        saved_theme = str(settings.value("appearance/theme", "Cyan & Yellow"))
        if saved_theme in _THEMES or saved_theme == "Custom":
            self.theme_box.setCurrentText(saved_theme)
        self.theme_box.currentTextChanged.connect(self._on_preset_changed)

        base = _THEMES.get(saved_theme, _THEMES["Cyan & Yellow"])
        self.col_canvas = _ColorButton(str(settings.value("colors/canvas", base["canvas"])))
        self.col_rail = _ColorButton(str(settings.value("colors/rail", base["rail"])))
        self.col_stage = _ColorButton(str(settings.value("colors/stage", base["stage"])))
        self.col_user = _ColorButton(str(settings.value("colors/bubble_user", base["bubble_user"])))
        self.col_ai = _ColorButton(str(settings.value("colors/bubble_ai", base["bubble_ai"])))
        self.col_tap = _ColorButton(str(settings.value("colors/tap_bg", base["tap_bg"])))
        for btn in (self.col_canvas, self.col_rail, self.col_stage, self.col_user, self.col_ai, self.col_tap):
            btn.clicked.connect(lambda: self.theme_box.setCurrentText("Custom"))

        c_form.addRow("Light Color Preset:", self.theme_box)
        c_form.addRow("Canvas Background:", self.col_canvas)
        c_form.addRow("Control Deck Rail:", self.col_rail)
        c_form.addRow("Chat Stage Panel:", self.col_stage)
        c_form.addRow("Your Message Bubble:", self.col_user)
        c_form.addRow("AI Message Bubble:", self.col_ai)
        c_form.addRow("Button Tap Color:", self.col_tap)
        tabs.addTab(color_tab, "COLORS")

        # --- 3. Layout & Animations Tab ---
        lay_tab = QWidget()
        l_form = QFormLayout(lay_tab)
        l_form.setSpacing(8)
        self.font_family_box = QComboBox()
        self.font_family_box.addItems(["Satoshi", "Inter", "Segoe UI", "Space Grotesk", "Consolas"])
        self.font_family_box.setCurrentText(str(settings.value("layout/font_family", "Satoshi")))

        self.font_box = QComboBox()
        self.font_box.addItems(["Compact (9pt)", "Standard (10pt)", "Large (11pt)", "Extra Large (12pt)"])
        self.font_box.setCurrentText(str(settings.value("appearance/font_size", "Standard (10pt)")))

        self.radius_box = QComboBox()
        self.radius_box.addItems(["Sharp (4px)", "Balanced (12px)", "Rounded (18px)"])
        self.radius_box.setCurrentText(str(settings.value("layout/radius", "Balanced (12px)")))

        self.border_box = QComboBox()
        self.border_box.addItems(["Thin (1px)", "Standard (2px)", "Thick (3px)"])
        self.border_box.setCurrentText(str(settings.value("layout/border", "Standard (2px)")))

        self.shadow_box = QComboBox()
        self.shadow_box.addItems(["Flat (0px)", "Subtle (4px)", "Bold (8px)"])
        self.shadow_box.setCurrentText(str(settings.value("layout/shadow", "Bold (8px)")))

        self.animations_cb = QCheckBox("Enable smooth UI animations")
        self.animations_cb.setChecked(settings.value("layout/animations", True, type=bool))
        self.show_dots_cb = QCheckBox("Show dot-grid background pattern")
        self.show_dots_cb.setChecked(settings.value("layout/show_dots", True, type=bool))
        self.christmas_cb = QCheckBox("Decorative Christmas lights")
        self.christmas_cb.setChecked(settings.value("layout/christmas_decor", False, type=bool))
        self.show_strip_cb = QCheckBox("Show top telemetry strip")
        self.show_strip_cb.setChecked(settings.value("layout/show_strip", True, type=bool))
        self.show_rail_cb = QCheckBox("Show left Control Deck")
        self.show_rail_cb.setChecked(settings.value("layout/show_rail", True, type=bool))
        self.show_sidebar_cb = QCheckBox("Show Chat History Sidebar on startup")
        self.show_sidebar_cb.setChecked(settings.value("layout/show_sidebar", False, type=bool))
        self.show_meter_cb = QCheckBox("Show live audio meter")
        self.show_meter_cb.setChecked(settings.value("layout/show_meter", True, type=bool))
        self.compact_chat_cb = QCheckBox("Compact message bubbles")
        self.compact_chat_cb.setChecked(settings.value("layout/compact_chat", False, type=bool))

        l_form.addRow("Font Family:", self.font_family_box)
        l_form.addRow("Text Size:", self.font_box)
        l_form.addRow("Corner Radius:", self.radius_box)
        l_form.addRow("Border Width:", self.border_box)
        l_form.addRow("Panel Shadow:", self.shadow_box)
        l_form.addRow(self.animations_cb)
        l_form.addRow(self.show_dots_cb)
        l_form.addRow(self.christmas_cb)
        l_form.addRow(self.show_strip_cb)
        l_form.addRow(self.show_rail_cb)
        l_form.addRow(self.show_sidebar_cb)
        l_form.addRow(self.show_meter_cb)
        l_form.addRow(self.compact_chat_cb)
        tabs.addTab(lay_tab, "LAYOUT")

        # --- 4. Behavior, Voice & Safety Tab ---
        beh_tab = QWidget()
        b_form = QFormLayout(beh_tab)
        b_form.setSpacing(10)
        self.agent_default_cb = QCheckBox("Autonomous PC control on startup")
        self.agent_default_cb.setChecked(settings.value("behavior/agent_default", True, type=bool))
        self.confirm_actions_cb = QCheckBox("Confirm before sending messages or editing code")
        self.confirm_actions_cb.setChecked(settings.value("behavior/confirm_actions", False, type=bool))
        self.speak_default_cb = QCheckBox("Spoken replies on startup")
        self.speak_default_cb.setChecked(settings.value("behavior/speak_default", True, type=bool))
        self.wake_word_cb = QCheckBox("Require wake word in Live Voice")
        self.wake_word_cb.setChecked(settings.value("voice/wake_word_only", False, type=bool))
        self.wake_words_edit = QLineEdit(str(settings.value("voice/wake_words", "hey screenmind, screenmind, hey mind")))
        self.show_timer_cb = QCheckBox("Show response time on messages")
        self.show_timer_cb.setChecked(settings.value("behavior/show_timer", True, type=bool))
        self.show_copy_cb = QCheckBox("Show Copy button on messages")
        self.show_copy_cb.setChecked(settings.value("behavior/show_copy", True, type=bool))
        hotkey_lbl = QLabel(HOTKEY.upper())
        hotkey_lbl.setObjectName("tagPill")
        b_form.addRow("PC Control:", self.agent_default_cb)
        b_form.addRow("Safety Prompt:", self.confirm_actions_cb)
        b_form.addRow("Voice Output:", self.speak_default_cb)
        b_form.addRow("Wake Word:", self.wake_word_cb)
        b_form.addRow("Wake Phrases:", self.wake_words_edit)
        b_form.addRow("Message Timer:", self.show_timer_cb)
        b_form.addRow("Message Copy:", self.show_copy_cb)
        b_form.addRow("Global Hotkey:", hotkey_lbl)
        tabs.addTab(beh_tab, "VOICE & SAFETY")

        # --- 5. Routing, Privacy & Performance Tab ---
        perf_tab = QWidget()
        pf_form = QFormLayout(perf_tab)
        pf_form.setSpacing(10)
        self.routing_box = QComboBox()
        self.routing_box.addItems(list(ROUTING_MODES))
        self.routing_box.setCurrentText(str(settings.value("routing/mode", "Balanced")))

        self.privacy_redact_cb = QCheckBox("Redact API keys, tokens & emails before AI calls")
        self.privacy_redact_cb.setChecked(settings.value("privacy/redact", True, type=bool))
        self.privacy_block_cb = QCheckBox("Block screen capture on private/password windows")
        self.privacy_block_cb.setChecked(settings.value("privacy/block_private", True, type=bool))
        self.privacy_keywords_edit = QLineEdit(str(settings.value("privacy/blocked_keywords", "")))
        self.privacy_keywords_edit.setPlaceholderText("Extra blocked window titles (comma-separated)")

        self.metrics_label = QLabel()
        self.metrics_label.setWordWrap(True)
        self.metrics_label.setStyleSheet(
            "background:#f8fafc; border:2px solid #000000; border-radius:8px; padding:10px; font-weight:700;"
        )
        refresh_btn = QPushButton("REFRESH STATS")
        refresh_btn.clicked.connect(self._refresh_metrics)
        self._refresh_metrics()

        pf_form.addRow("Model Routing:", self.routing_box)
        pf_form.addRow("Secret Redaction:", self.privacy_redact_cb)
        pf_form.addRow("Private Windows:", self.privacy_block_cb)
        pf_form.addRow("Blocked Titles:", self.privacy_keywords_edit)
        pf_form.addRow("Performance:", self.metrics_label)
        pf_form.addRow("", refresh_btn)
        tabs.addTab(perf_tab, "ROUTING & STATS")

        root.addWidget(tabs, 1)

        btn_row = QHBoxLayout()
        reset_btn = QPushButton("RESET DEFAULTS")
        reset_btn.clicked.connect(self._reset_defaults)
        cancel_btn = QPushButton("CANCEL")
        cancel_btn.clicked.connect(self.reject)
        save_btn = BrutalistPushButton(
            "SAVE & APPLY", bg="#000000", fg="#ffe17c", active_bg="#6ee7b7", active_fg="#000000", shadow=4
        )
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

    def _refresh_metrics(self) -> None:
        if self.ai_client is None:
            self.metrics_label.setText("No active AI telemetry yet.")
            return
        m = self.ai_client.get_metrics()
        self.metrics_label.setText(
            f"Requests: {m['total_requests']}  |  Success: {m['successes']}  |  "
            f"Failures: {m['failures']}  |  Fallbacks: {m['fallbacks']}\n"
            f"Success Rate: {m['success_rate']:.1f}%  |  "
            f"Avg Latency: {m['avg_latency_ms']} ms  |  Last: {m['last_latency_ms']} ms\n"
            f"Last Model: {m['last_model']}  |  Routing: {m['routing_mode']}"
        )

    def _on_preset_changed(self, name: str) -> None:
        preset = _THEMES.get(name)
        if not preset:
            return
        self.col_canvas.set_color(preset["canvas"])
        self.col_rail.set_color(preset["rail"])
        self.col_stage.set_color(preset["stage"])
        self.col_user.set_color(preset["bubble_user"])
        self.col_ai.set_color(preset["bubble_ai"])
        self.col_tap.set_color(preset["tap_bg"])

    def _reset_defaults(self) -> None:
        self.name_edit.clear()
        self.role_edit.setText("Builder")
        self.headline_edit.setText("ARE YOU READY....")
        self.default_mode.setCurrentText("Auto-detect")
        self.custom_prompt.clear()
        self.theme_box.setCurrentText("Cyan & Yellow")
        self._on_preset_changed("Cyan & Yellow")
        self.font_family_box.setCurrentText("Satoshi")
        self.font_box.setCurrentText("Standard (10pt)")
        self.radius_box.setCurrentText("Balanced (12px)")
        self.border_box.setCurrentText("Standard (2px)")
        self.shadow_box.setCurrentText("Bold (8px)")
        self.animations_cb.setChecked(True)
        self.show_dots_cb.setChecked(True)
        self.christmas_cb.setChecked(False)
        self.show_strip_cb.setChecked(True)
        self.show_rail_cb.setChecked(True)
        self.show_sidebar_cb.setChecked(False)
        self.show_meter_cb.setChecked(True)
        self.compact_chat_cb.setChecked(False)
        self.agent_default_cb.setChecked(True)
        self.confirm_actions_cb.setChecked(False)
        self.speak_default_cb.setChecked(True)
        self.wake_word_cb.setChecked(False)
        self.wake_words_edit.setText("hey screenmind, screenmind, hey mind")
        self.show_timer_cb.setChecked(True)
        self.show_copy_cb.setChecked(True)
        self.routing_box.setCurrentText("Balanced")
        self.privacy_redact_cb.setChecked(True)
        self.privacy_block_cb.setChecked(True)
        self.privacy_keywords_edit.clear()

    def _save(self) -> None:
        self.settings.setValue("profile/name", self.name_edit.text().strip())
        self.settings.setValue("profile/role", self.role_edit.text().strip() or "Builder")
        self.settings.setValue("profile/headline", self.headline_edit.text().strip() or "ARE YOU READY....")
        self.settings.setValue("profile/default_mode", self.default_mode.currentText())
        self.settings.setValue("profile/custom_prompt", self.custom_prompt.toPlainText().strip())
        self.settings.setValue("appearance/theme", self.theme_box.currentText())
        self.settings.setValue("colors/canvas", self.col_canvas.color())
        self.settings.setValue("colors/rail", self.col_rail.color())
        self.settings.setValue("colors/stage", self.col_stage.color())
        self.settings.setValue("colors/bubble_user", self.col_user.color())
        self.settings.setValue("colors/bubble_ai", self.col_ai.color())
        self.settings.setValue("colors/tap_bg", self.col_tap.color())
        self.settings.setValue("layout/font_family", self.font_family_box.currentText())
        self.settings.setValue("appearance/font_size", self.font_box.currentText())
        self.settings.setValue("layout/radius", self.radius_box.currentText())
        self.settings.setValue("layout/border", self.border_box.currentText())
        self.settings.setValue("layout/shadow", self.shadow_box.currentText())
        self.settings.setValue("layout/animations", self.animations_cb.isChecked())
        self.settings.setValue("layout/show_dots", self.show_dots_cb.isChecked())
        self.settings.setValue("layout/christmas_decor", self.christmas_cb.isChecked())
        self.settings.setValue("layout/show_strip", self.show_strip_cb.isChecked())
        self.settings.setValue("layout/show_rail", self.show_rail_cb.isChecked())
        self.settings.setValue("layout/show_sidebar", self.show_sidebar_cb.isChecked())
        self.settings.setValue("layout/show_meter", self.show_meter_cb.isChecked())
        self.settings.setValue("layout/compact_chat", self.compact_chat_cb.isChecked())
        self.settings.setValue("behavior/agent_default", self.agent_default_cb.isChecked())
        self.settings.setValue("behavior/confirm_actions", self.confirm_actions_cb.isChecked())
        self.settings.setValue("behavior/speak_default", self.speak_default_cb.isChecked())
        self.settings.setValue("voice/wake_word_only", self.wake_word_cb.isChecked())
        self.settings.setValue("voice/wake_words", self.wake_words_edit.text().strip())
        self.settings.setValue("behavior/show_timer", self.show_timer_cb.isChecked())
        self.settings.setValue("behavior/show_copy", self.show_copy_cb.isChecked())
        self.settings.setValue("routing/mode", self.routing_box.currentText())
        self.settings.setValue("privacy/redact", self.privacy_redact_cb.isChecked())
        self.settings.setValue("privacy/block_private", self.privacy_block_cb.isChecked())
        self.settings.setValue("privacy/blocked_keywords", self.privacy_keywords_edit.text().strip())
        self.accept()


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn) -> None:
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            self.done.emit(self.fn())
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    hotkey_pressed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} · Neo-Brutalist v{VERSION}")
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "assets" / "screenmind.ico")))
        self.resize(1240, 840)
        self.setMinimumSize(940, 680)
        self.settings = QSettings(
            str(Path(__file__).resolve().parent.parent / "ui_settings.ini"),
            QSettings.Format.IniFormat,
        )
        self.ai = AIClient()
        self.memory = MemoryStore()
        self.history_store = ChatHistoryStore()
        self.agent = DesktopAgent(self.ai, memory=self.memory)
        self.overlay = HighlightOverlay()
        self.session_id = uuid.uuid4().hex[:10]
        self.messages: list[tuple[str, str]] = []
        self._tasks: set[Task] = set()
        self._request_id = 0
        self._sidebar_open = False
        self._sidebar_anim = None
        self._bubble_anims: list[QPropertyAnimation] = []
        self._pending = ("explain", "")
        self._start_time = 0.0
        self._status_base = "READY"
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(100)
        self._status_timer.timeout.connect(self._update_status_timer)
        self.attachment = None
        self.voice_loop = None
        self.setAcceptDrops(True)
        self._build_ui()
        self._build_tray()
        self._apply_preferences(initial=True)
        self.hotkey_pressed.connect(self._on_hotkey)
        self._sync_stage()
        if UPDATE_REPOSITORY:
            QTimer.singleShot(1800, self._check_for_update)

    def _check_for_update(self) -> None:
        task = Task(lambda: latest_release(UPDATE_REPOSITORY, VERSION))
        self._tasks.add(task)
        task.done.connect(self._show_update_notice)
        task.failed.connect(lambda _error: None)
        task.finished.connect(lambda t=task: self._tasks.discard(t))
        task.finished.connect(task.deleteLater)
        task.start()

    def _show_update_notice(self, release: dict | None) -> None:
        if not release or not release.get("url"):
            return
        text = f"ScreenMind AI {release['version']} is available. Open the GitHub release page?"
        if release.get("notes"):
            text += "\n\n" + release["notes"]
        answer = QMessageBox.question(self, "ScreenMind AI Update Available", text)
        if answer == QMessageBox.StandardButton.Yes:
            webbrowser.open(release["url"])

    def _on_hotkey(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.voice_btn.toggle()

    def _build_ui(self) -> None:
        self.canvas = NeoBrutalistCanvas()
        self.setCentralWidget(self.canvas)
        root = QVBoxLayout(self.canvas)
        root.setContentsMargins(22, 18, 22, 22)
        root.setSpacing(16)

        # Fixed-style Neo-Brutalist Header
        self.header_frame = QFrame()
        self.header_frame.setObjectName("topBar")
        h_lay = QHBoxLayout(self.header_frame)
        h_lay.setContentsMargins(16, 10, 16, 10)
        h_lay.setSpacing(12)

        bolt_box = QLabel()
        bolt_box.setFixedSize(36, 36)
        bolt_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo = QPixmap(str(Path(__file__).resolve().parent.parent / "assets" / "screenmind-logo.png"))
        if not logo.isNull():
            bolt_box.setPixmap(logo.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

        brand = QLabel("SCREENMIND AI")
        brand.setObjectName("sectionHeading")

        self.mode = QComboBox()
        self.mode.addItems(MODE_NAMES)
        self.mode.setToolTip("Analysis profile")

        self.mode_label = QLabel("[AUTO]")
        self.mode_label.setObjectName("tagPill")

        self.meter = BrutalistAudioMeter()
        self.meter.setFixedWidth(150)

        self.status = QLabel("READY")
        self.status.setObjectName("tagPill")

        self.sidebar_btn = QPushButton("HISTORY")
        self.sidebar_btn.setToolTip("Show or hide Chat History on the left")
        self.sidebar_btn.clicked.connect(self._toggle_sidebar)

        self.settings_btn = QPushButton("SETTINGS")
        self.settings_btn.setToolTip("Customize profile, light color themes, privacy & performance")
        self.settings_btn.clicked.connect(self._open_settings)

        self.interrupt_btn = QPushButton("STOP TTS")
        self.interrupt_btn.setToolTip("Interrupt speaking immediately")
        self.interrupt_btn.clicked.connect(self._interrupt_voice)
        self.interrupt_btn.hide()

        self.voice_btn = BrutalistPushButton(
            "LIVE VOICE", bg="#171e19", fg="#ffe17c", active_bg="#6ee7b7", active_fg="#000000", shadow=4
        )
        self.voice_btn.setCheckable(True)
        self.voice_btn.toggled.connect(self._toggle_voice_chat)

        h_lay.addWidget(self.sidebar_btn)
        h_lay.addWidget(bolt_box)
        h_lay.addWidget(brand)
        h_lay.addSpacing(8)
        h_lay.addWidget(self.mode)
        h_lay.addWidget(self.mode_label)
        h_lay.addStretch()
        h_lay.addWidget(self.meter)
        h_lay.addWidget(self.status)
        h_lay.addWidget(self.settings_btn)
        h_lay.addWidget(self.interrupt_btn)
        h_lay.addWidget(self.voice_btn)
        root.addWidget(self.header_frame)

        # Quick Flows Strip (#171e19 Charcoal)
        self.strip = QFrame()
        self.strip.setObjectName("charcoalCard")
        s_lay = QHBoxLayout(self.strip)
        s_lay.setContentsMargins(16, 8, 16, 8)
        s_lay.setSpacing(10)
        flow_tag = QLabel("QUICK FLOWS:")
        flow_tag.setStyleSheet("color:#ffe17c; font-weight:800; font-size:8.5pt; letter-spacing:1.2px;")
        s_lay.addWidget(flow_tag)
        for flow_name in BUILTIN_FLOWS:
            fb = QPushButton(flow_name.upper())
            fb.setStyleSheet(
                "QPushButton { background:#ffffff; color:#000000; border:2px solid #000000; border-radius:8px; padding:5px 12px; font-weight:800; font-size:8.5pt; }"
                "QPushButton:hover { background:#ffe17c; }"
                "QPushButton:pressed { background:#ff8a5b; }"
            )
            fb.clicked.connect(lambda _c=False, fn=flow_name: self._run_flow(fn))
            s_lay.addWidget(fb)
        s_lay.addStretch()
        new_sess = QPushButton("NEW SESSION")
        new_sess.clicked.connect(self._new_chat)
        s_lay.addWidget(new_sess)
        root.addWidget(self.strip)

        # Main Split: Left #b7c6c2 Sage Rail + Right Hard-Shadow Stage
        body = QHBoxLayout()
        body.setSpacing(16)

        self.rail_panel = BrutalistPanel(fill=SAGE, shadow_offset=8, radius=12)
        self.rail_panel.setFixedWidth(260)
        r_lay = QVBoxLayout(self.rail_panel)
        r_lay.setContentsMargins(18, 18, 26, 26)
        r_lay.setSpacing(10)

        r_title = QLabel("CONTROL DECK")
        r_title.setObjectName("sectionHeading")
        r_lay.addWidget(r_title)

        self.agent_cb = QCheckBox("Autonomous PC control")
        self.agent_cb.setChecked(True)
        self.speak_cb = QCheckBox("Spoken replies")
        self.speak_cb.setChecked(True)
        self.pause_cb = QCheckBox("Pause screen capture")
        self.pause_cb.toggled.connect(self._on_pause)
        for cb in (self.agent_cb, self.speak_cb, self.pause_cb):
            r_lay.addWidget(cb)

        r_lay.addSpacing(8)
        r_lay.addWidget(QLabel("QUICK ACTIONS"))

        self.btn_explain = BrutalistPushButton(
            "ANALYZE SCREEN", bg="#000000", fg="#ffffff", active_bg="#ff8a5b", active_fg="#000000", shadow=4
        )
        self.btn_error = QPushButton("EXPLAIN ERROR")
        self.btn_clip = QPushButton("SUMMARIZE CLIPBOARD")
        self.btn_assist = QPushButton("FIX / IMPROVE TEXT")
        self.btn_undo = QPushButton("UNDO LAST ACTION")

        self.btn_explain.clicked.connect(lambda: self.trigger("explain"))
        self.btn_error.clicked.connect(lambda: self.trigger("error"))
        self.btn_clip.clicked.connect(lambda: self.trigger("clip"))
        self.btn_assist.clicked.connect(self._assist_clipboard)
        self.btn_undo.clicked.connect(self._undo_action)

        for b in (self.btn_explain, self.btn_error, self.btn_clip, self.btn_assist, self.btn_undo):
            r_lay.addWidget(b)

        r_lay.addStretch()
        foot_note = QLabel("ON-DEMAND VISION ONLY")
        foot_note.setStyleSheet("color:#171e19; font-weight:800; font-size:8pt;")
        r_lay.addWidget(foot_note)

        # Collapsible Left History Drawer (hidden by default; open via HISTORY button)
        self.sidebar_panel = BrutalistPanel(fill=WHITE, shadow_offset=8, radius=12)
        self.sidebar_panel.setMaximumWidth(0)
        self.sidebar_panel.setMinimumWidth(0)
        sb_lay = QVBoxLayout(self.sidebar_panel)
        sb_lay.setContentsMargins(14, 14, 22, 22)
        sb_lay.setSpacing(8)

        sb_hdr = QHBoxLayout()
        sb_title = QLabel("CHAT HISTORY")
        sb_title.setObjectName("sectionHeading")
        sb_new = QPushButton("+ NEW")
        sb_new.setFixedHeight(30)
        sb_new.clicked.connect(self._new_chat)
        sb_hdr.addWidget(sb_title)
        sb_hdr.addStretch()
        sb_hdr.addWidget(sb_new)
        sb_lay.addLayout(sb_hdr)

        self.history_list = QListWidget()
        self.history_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; font-weight: 700; }"
            "QListWidget::item { padding: 6px 8px; border: 1px solid #94a3b8; border-radius: 6px; margin-bottom: 4px; }"
            "QListWidget::item:selected { background: #ffe17c; color: #000000; border: 2px solid #000000; }"
        )
        self.history_list.itemClicked.connect(self._load_history_item)
        sb_lay.addWidget(self.history_list, 1)

        del_hist = QPushButton("DELETE SELECTED")
        del_hist.clicked.connect(self._delete_selected_history)
        sb_lay.addWidget(del_hist)

        self.stage_panel = BrutalistPanel(fill=WHITE, shadow_offset=8, radius=12)
        sp_lay = QVBoxLayout(self.stage_panel)
        sp_lay.setContentsMargins(18, 18, 26, 26)
        sp_lay.setSpacing(12)

        self.stage = QStackedWidget()
        self.stage.addWidget(self._build_hero_stage())
        self.stage.addWidget(self._build_stream_stage())
        sp_lay.addWidget(self.stage, 1)

        # Attachment Chip
        self.chip = QFrame()
        self.chip.setObjectName("yellowCard")
        c_lay = QHBoxLayout(self.chip)
        c_lay.setContentsMargins(12, 6, 8, 6)
        self.chip_label = QLabel()
        self.chip_label.setStyleSheet("font-weight:800;")
        rem = QPushButton("REMOVE")
        rem.clicked.connect(self._clear_attachment)
        c_lay.addWidget(self.chip_label)
        c_lay.addStretch()
        c_lay.addWidget(rem)
        self.chip.hide()
        sp_lay.addWidget(self.chip)

        # Composer Bar
        comp = QHBoxLayout()
        comp.setSpacing(8)
        self.attach = QPushButton("+")
        self.attach.setFixedSize(42, 42)
        self.attach.setToolTip("Attach image, PDF, or code file")
        self.attach.clicked.connect(self._pick_file)

        self.input = QLineEdit()
        self.input.setMinimumHeight(42)
        self.input.setPlaceholderText("Ask anything, inspect screen, or command WhatsApp / VS Code…")
        self.input.returnPressed.connect(lambda: self.trigger("ask"))

        self.paste_btn = QPushButton("PASTE")
        self.paste_btn.setFixedHeight(42)
        self.paste_btn.setToolTip("Paste from clipboard into input")
        self.paste_btn.clicked.connect(self._paste_into_input)

        self.send_btn = BrutalistPushButton(
            "SEND", bg="#000000", fg="#ffe17c", active_bg="#6ee7b7", active_fg="#000000", shadow=4
        )
        self.send_btn.setMinimumWidth(96)
        self.send_btn.clicked.connect(lambda: self.trigger("ask"))

        self.cancel_btn = QPushButton("CANCEL")
        self.cancel_btn.setFixedHeight(42)
        self.cancel_btn.setStyleSheet("background:#ffe17c; color:#000000; font-weight:800;")
        self.cancel_btn.clicked.connect(self._cancel_request)
        self.cancel_btn.hide()

        comp.addWidget(self.attach)
        comp.addWidget(self.input, 1)
        comp.addWidget(self.paste_btn)
        comp.addWidget(self.send_btn)
        comp.addWidget(self.cancel_btn)
        sp_lay.addLayout(comp)

        body.addWidget(self.sidebar_panel)
        body.addWidget(self.rail_panel)
        body.addWidget(self.stage_panel, 1)
        root.addLayout(body, 1)

        self.buttons = {
            "explain": self.btn_explain,
            "error": self.btn_error,
            "clip": self.btn_clip,
            "assist": self.btn_assist,
        }
        self.actions = [*self.buttons.values(), self.btn_undo, self.send_btn, self.paste_btn, self.attach]
        self._refresh_history_list()

    def _build_hero_stage(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 24, 16, 16)
        lay.setSpacing(14)
        lay.addStretch()

        self.hero_title = QLabel(f"{_time_greeting()}\nARE YOU READY....")
        self.hero_title.setObjectName("displayTitle")
        self.hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lay.addWidget(self.hero_title, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addStretch()
        return page

    def _build_stream_stage(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("SESSION STREAM")
        lbl.setObjectName("sectionHeading")
        top.addWidget(lbl)
        top.addStretch()
        lay.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("streamScroll")
        self.scroll.setWidgetResizable(True)
        self.stream_host = QWidget()
        self.stream_lay = QVBoxLayout(self.stream_host)
        self.stream_lay.setSpacing(10)
        self.stream_lay.addStretch()
        self.scroll.setWidget(self.stream_host)
        lay.addWidget(self.scroll, 1)
        return page

    def _sync_stage(self) -> None:
        self.stage.setCurrentIndex(1 if self.messages else 0)

    def _build_tray(self) -> None:
        icon = self.windowIcon()
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        show = QAction("Open ScreenMind AI", self)
        show.triggered.connect(self.showNormal)
        quit_ = QAction("Quit", self)
        quit_.triggered.connect(QApplication.quit)
        menu.addAction(show)
        menu.addAction(quit_)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda _r: self.showNormal())
        self.tray.show()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
        self.tray.showMessage(APP_NAME, f"Running in tray. Press {HOTKEY.upper()} for Live Voice.")

    def _add(self, role: str, text: str, duration: float = 0.0, save_history: bool = True) -> None:
        self.messages.append((role, text))
        self._sync_stage()
        if save_history:
            first_user = next((m[1] for m in self.messages if m[0] == "user"), text)
            self.history_store.upsert(self.session_id, first_user, self.messages)
            self._refresh_history_list()

        user_fg = _contrast_fg(getattr(self, "_bubble_user_col", "#ffe17c"))
        ai_fg = _contrast_fg(getattr(self, "_bubble_ai_col", "#ffffff"))
        cfg = {
            "user": ("YOU", "bubbleUser", user_fg, Qt.AlignmentFlag.AlignRight),
            "ai": ("SCREENMIND AI", "bubbleAi", ai_fg, Qt.AlignmentFlag.AlignLeft),
            "action": ("PC ACTION", "bubbleAction", "#ffffff", Qt.AlignmentFlag.AlignLeft),
            "note": ("SYSTEM", "bubbleNote", "#ffe17c", Qt.AlignmentFlag.AlignCenter),
        }
        tag, obj, fg, align = cfg.get(role, ("AI", "bubbleAi", "#000000", Qt.AlignmentFlag.AlignLeft))

        row = QHBoxLayout()
        if align in (Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignCenter):
            row.addStretch()

        bubble = QFrame()
        bubble.setObjectName(obj)
        bubble.setMaximumWidth(760)
        bl = QVBoxLayout(bubble)
        pad_v = 6 if getattr(self, "_compact_chat", False) else 10
        bl.setContentsMargins(14, pad_v, 14, pad_v)
        bl.setSpacing(4)

        hdr_row = QHBoxLayout()
        hdr = QLabel(tag)
        hdr.setStyleSheet(f"color:{fg}; font-family:'Cabinet Grotesk'; font-weight:800; font-size:8.5pt;")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()

        if duration > 0 and getattr(self, "_show_timer", True):
            ts = QLabel(f"{duration:.1f}s")
            ts.setStyleSheet(f"color:{fg}; font-family:'Space Grotesk'; font-weight:700; font-size:7pt; opacity:0.75;")
            hdr_row.addWidget(ts)

        if getattr(self, "_show_copy", True):
            copy_btn = QPushButton("COPY")
            copy_btn.setObjectName("copyBtn")
            copy_btn.setFixedHeight(22)
            copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            copy_btn.clicked.connect(lambda _checked=False, t=text, b=copy_btn: self._copy_message(t, b))
            hdr_row.addWidget(copy_btn)
        
        body = QLabel()
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        formatted = html.escape(text).replace("\n", "<br>")
        formatted = _CODE_SPAN_RE.sub(r"<b>\1</b>", formatted)
        body.setStyleSheet(f"color:{fg};")
        body.setText(formatted)

        bl.addLayout(hdr_row)
        bl.addWidget(body)
        row.addWidget(bubble)

        if align in (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignCenter):
            row.addStretch()

        self.stream_lay.insertLayout(max(0, self.stream_lay.count() - 1), row)
        if getattr(self, "_animations_on", True):
            eff = QGraphicsOpacityEffect(bubble)
            bubble.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(180)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda b=bubble, a=anim: (b.setGraphicsEffect(None), self._bubble_anims.remove(a) if a in self._bubble_anims else None))
            self._bubble_anims.append(anim)
            anim.start()
        QTimer.singleShot(
            20,
            lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()),
        )

    @staticmethod
    def _copy_message(text: str, btn: QPushButton) -> None:
        QApplication.clipboard().setText(text)
        btn.setText("COPIED!")
        QTimer.singleShot(1200, lambda b=btn: b.setText("COPY"))

    def _paste_into_input(self) -> None:
        clip = QApplication.clipboard().text()
        if not clip:
            self._add("note", "CLIPBOARD IS EMPTY.")
            return
        self.input.insert(clip)
        self.input.setFocus()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self.ai, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._apply_preferences(initial=False)

    def _toggle_sidebar(self) -> None:
        self._sidebar_open = not self._sidebar_open
        target_w = 250 if self._sidebar_open else 0
        if getattr(self, "_animations_on", True):
            anim = QPropertyAnimation(self.sidebar_panel, b"maximumWidth", self)
            anim.setDuration(220)
            anim.setStartValue(self.sidebar_panel.width())
            anim.setEndValue(target_w)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._sidebar_anim = anim
            anim.start()
        else:
            self.sidebar_panel.setMaximumWidth(target_w)

    def _refresh_history_list(self) -> None:
        self.history_list.clear()
        for sess in self.history_store.sessions:
            title = sess.get("title", "Chat")
            updated = sess.get("updated", "")
            item = QListWidgetItem(f"{title}  ({updated})")
            item.setData(Qt.ItemDataRole.UserRole, sess["id"])
            self.history_list.addItem(item)

    def _load_history_item(self, item: QListWidgetItem) -> None:
        sid = item.data(Qt.ItemDataRole.UserRole)
        sess = next((s for s in self.history_store.sessions if s["id"] == sid), None)
        if not sess:
            return
        self._clear_stream_widgets()
        self.ai.reset()
        self.session_id = sid
        for role, text in sess.get("messages", []):
            self._add(role, text, save_history=False)
            if role == "user":
                self._last_user_tmp = text
            elif role == "ai" and hasattr(self, "_last_user_tmp"):
                self.ai.remember(self._last_user_tmp, text)
        self._sync_stage()

    def _delete_selected_history(self) -> None:
        item = self.history_list.currentItem()
        if not item:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        self.history_store.delete(sid)
        self._refresh_history_list()
        if sid == self.session_id:
            self._new_chat()

    def _run_flow(self, flow_name: str) -> None:
        self._execute_agent_command(f"run {flow_name} flow")

    def _assist_clipboard(self) -> None:
        text = QApplication.clipboard().text().strip() or self.input.text().strip()
        if not text:
            return self._add("note", "COPY OR TYPE TEXT FIRST TO FIX/IMPROVE.")
        self.input.clear()
        self._add("user", f"Fix / improve:\n{text[:300]}")
        self._busy(True, "ASSISTING")
        system = self._with_custom_prompt(SYSTEMS["Writing / Editing"])
        self._start(
            lambda: self.ai.ask(system, PROMPTS["assist"] + text[:6000], memory_prompt="Fix/improve text"),
            self._reply,
        )

    def _undo_action(self) -> None:
        msg = self.agent.undo_last()
        self._add("action", msg)

    def _interrupt_voice(self) -> None:
        if self.voice_loop and self.voice_loop.isRunning():
            self.voice_loop.interrupt()
        else:
            voice.stop_speaking()
            self._add("note", "SPEECH INTERRUPTED.")

    def _apply_preferences(self, initial: bool = False) -> None:
        name = str(self.settings.value("profile/name", "")).strip()
        headline = str(self.settings.value("profile/headline", "ARE YOU READY....")).strip() or "ARE YOU READY...."
        self._custom_prompt = str(self.settings.value("profile/custom_prompt", "")).strip()
        self._show_timer = self.settings.value("behavior/show_timer", True, type=bool)
        self._show_copy = self.settings.value("behavior/show_copy", True, type=bool)
        self._compact_chat = self.settings.value("layout/compact_chat", False, type=bool)
        self._animations_on = self.settings.value("layout/animations", True, type=bool)
        self._confirm_actions = self.settings.value("behavior/confirm_actions", False, type=bool)
        self._block_private = self.settings.value("privacy/block_private", True, type=bool)
        extra_kw = str(self.settings.value("privacy/blocked_keywords", ""))
        self._extra_blocked_kw = tuple(k.strip().lower() for k in extra_kw.split(",") if k.strip())
        self.ai.routing_mode = str(self.settings.value("routing/mode", "Balanced"))
        self.ai.privacy_redact = self.settings.value("privacy/redact", True, type=bool)

        self.hero_title.setText(f"{_time_greeting(name)}\n{headline.upper()}")

        if initial:
            default_mode = str(self.settings.value("profile/default_mode", "Auto-detect"))
            if default_mode in MODE_NAMES:
                self.mode.setCurrentText(default_mode)
            self.agent_cb.setChecked(self.settings.value("behavior/agent_default", True, type=bool))
            self.speak_cb.setChecked(self.settings.value("behavior/speak_default", True, type=bool))
            self._sidebar_open = self.settings.value("layout/show_sidebar", False, type=bool)
            self.sidebar_panel.setMaximumWidth(250 if self._sidebar_open else 0)

        theme_name = str(self.settings.value("appearance/theme", "Cyan & Yellow"))
        theme = _THEMES.get(theme_name, _THEMES["Cyan & Yellow"])

        canvas_col = str(self.settings.value("colors/canvas", theme["canvas"]))
        rail_col = str(self.settings.value("colors/rail", theme["rail"]))
        stage_col = str(self.settings.value("colors/stage", theme["stage"]))
        user_col = str(self.settings.value("colors/bubble_user", theme["bubble_user"]))
        ai_col = str(self.settings.value("colors/bubble_ai", theme["bubble_ai"]))
        tap_col = str(self.settings.value("colors/tap_bg", theme["tap_bg"]))
        self._bubble_user_col = user_col
        self._bubble_ai_col = ai_col

        font_family = str(self.settings.value("layout/font_family", "Satoshi"))
        font_choice = str(self.settings.value("appearance/font_size", "Standard (10pt)"))
        pt = 9 if "9pt" in font_choice else (11 if "11pt" in font_choice else (12 if "12pt" in font_choice else 10))

        radius_choice = str(self.settings.value("layout/radius", "Balanced (12px)"))
        radius = 4 if "4px" in radius_choice else (18 if "18px" in radius_choice else 12)

        border_choice = str(self.settings.value("layout/border", "Standard (2px)"))
        border_w = 1 if "1px" in border_choice else (3 if "3px" in border_choice else 2)

        shadow_choice = str(self.settings.value("layout/shadow", "Bold (8px)"))
        shadow = 0 if "0px" in shadow_choice else (4 if "4px" in shadow_choice else 8)

        self.canvas.set_bg_color(canvas_col)
        self.canvas.set_show_dots(self.settings.value("layout/show_dots", True, type=bool))
        self.strip.setVisible(self.settings.value("layout/show_strip", True, type=bool))
        self.rail_panel.setVisible(self.settings.value("layout/show_rail", True, type=bool))
        self.meter.setVisible(self.settings.value("layout/show_meter", True, type=bool))

        xmas_on = self.settings.value("layout/christmas_decor", False, type=bool)
        self.rail_panel.set_style_options(
            fill=rail_col, shadow_offset=shadow, radius=radius, border_width=border_w,
            christmas_decor=xmas_on, border_color="#000000",
        )
        self.sidebar_panel.set_style_options(
            fill=stage_col, shadow_offset=shadow, radius=radius, border_width=border_w,
            christmas_decor=False, border_color="#000000",
        )
        self.stage_panel.set_style_options(
            fill=stage_col, shadow_offset=shadow, radius=radius, border_width=border_w,
            christmas_decor=xmas_on, border_color="#000000",
        )

        btn_radius = max(4, radius - 2)
        for btn in (self.btn_explain, self.voice_btn, self.send_btn):
            btn.set_geometry_style(btn_radius, border_w)

        self.btn_explain.set_colors(theme["bg"], theme["fg"], tap_col, "#000000")
        self.voice_btn.set_colors(theme["voice_bg"], theme["voice_fg"], theme["voice_tap"], "#000000")
        self.send_btn.set_colors(theme["bg"], theme["fg"], tap_col, "#000000")

        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(
                _build_stylesheet(
                    canvas=canvas_col,
                    rail=rail_col,
                    stage=stage_col,
                    bubble_user=user_col,
                    bubble_ai=ai_col,
                    tap_bg=tap_col,
                    font_family=font_family,
                    font_size=pt,
                    radius=radius,
                    border_width=border_w,
                )
            )
            f = app.font()
            f.setFamily(font_family)
            f.setPointSize(pt)
            app.setFont(f)

    def _with_custom_prompt(self, system: str) -> str:
        extra = getattr(self, "_custom_prompt", "")
        return f"{system}\n\nUser profile instructions: {extra}" if extra else system

    def _busy(self, busy: bool, text: str = "") -> None:
        for w in self.actions:
            w.setEnabled(not busy)
        self.cancel_btn.setVisible(busy)
        if busy:
            self._status_base = text.upper()
            self.status.setText(self._status_base)
            self.status.setStyleSheet(
                "background:#000000; color:#ffe17c; border:2px solid #000000;"
                "border-radius:12px; padding:4px 10px; font-weight:800; font-size:8.5pt;"
            )
            self._status_timer.start()
        else:
            self._status_timer.stop()
            self._on_pause(self.pause_cb.isChecked())

    def _cancel_request(self) -> None:
        self._request_id += 1
        self._busy(False)
        self._add("note", "REQUEST CANCELLED.")

    def _update_status_timer(self) -> None:
        elapsed = time.perf_counter() - self._start_time
        self.status.setText(f"{self._status_base} [{elapsed:.1f}S]")

    def _on_pause(self, paused: bool) -> None:
        if paused:
            self.status.setText("PAUSED")
            self.status.setStyleSheet(
                "background:#b7c6c2; color:#000000; border:2px solid #000000;"
                "border-radius:12px; padding:4px 10px; font-weight:800; font-size:8.5pt;"
            )
        else:
            self.status.setText("READY")
            self.status.setStyleSheet(
                "background:#ffffff; color:#000000; border:2px solid #000000;"
                "border-radius:12px; padding:4px 10px; font-weight:800; font-size:8.5pt;"
            )

    def _clear_stream_widgets(self) -> None:
        self.messages.clear()
        while self.stream_lay.count() > 1:
            item = self.stream_lay.takeAt(0)
            if item.layout():
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()
            elif item.widget():
                item.widget().deleteLater()

    def _new_chat(self) -> None:
        self.ai.reset()
        self.session_id = uuid.uuid4().hex[:10]
        self._clear_stream_widgets()
        self._sync_stage()

    def _start(self, fn, on_done) -> None:
        self._request_id += 1
        req_id = self._request_id
        self._start_time = time.perf_counter()
        task = Task(fn)
        self._tasks.add(task)
        task.done.connect(lambda res, rid=req_id: on_done(res) if rid == self._request_id else None)
        task.failed.connect(lambda msg, rid=req_id: self._fail(msg) if rid == self._request_id else None)
        task.finished.connect(lambda t=task: self._tasks.discard(t))
        task.finished.connect(task.deleteLater)
        task.start()

    def _fail(self, message: str) -> None:
        if getattr(self, "_restore_after_selection", False):
            self._restore_after_selection = False
            self.showNormal()
        elapsed = time.perf_counter() - self._start_time
        self._busy(False)
        self._add("note", f"ERR: {message}", elapsed)

    def _reply(self, text: str) -> None:
        elapsed = time.perf_counter() - self._start_time
        self._busy(False)
        self._add("ai", text, elapsed)
        if self.speak_cb.isChecked():
            voice.speak(text)

    def _pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Attach a file",
            "",
            "Supported files (*.png *.jpg *.jpeg *.webp *.bmp *.pdf *.txt *.md *.py *.js "
            "*.ts *.tsx *.json *.csv *.log *.html *.css *.java *.c *.cpp);;All files (*)",
        )
        if path:
            self._attach(path)

    def _attach(self, path: str) -> None:
        try:
            self.attachment = load_attachment(path)
        except Exception as exc:
            self._add("note", f"ERR: {exc}")
            return
        self.chip_label.setText(f"{self.attachment['name']} ({self.attachment['kind']})")
        self.chip.show()
        self.input.setFocus()

    def _clear_attachment(self) -> None:
        self.attachment = None
        self.chip.hide()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            self._attach(urls[0].toLocalFile())

    def _ask_file(self) -> None:
        att = self.attachment
        question = self.input.text().strip() or "Explain this file and summarize the key points."
        self.input.clear()
        self._clear_attachment()
        self._add("user", f"{att['name']}\n{question}")
        self._busy(True, "READING")

        system = self._with_custom_prompt(system_for(self.mode.currentText(), att["name"]))
        memory = f"{att['name']}: {question}"

        def job():
            if att["kind"] == "image":
                return self.ai.ask(system, question, att["data"], memory_prompt=memory)
            return self.ai.ask(
                system,
                f"{question}\n\nFile: {att['name']}\n\n{att['data']}",
                memory_prompt=memory,
            )

        self._start(job, self._reply)

    def _ask_text(self, prompt: str) -> None:
        self._add("user", prompt)
        self._busy(True, "THINKING")
        system = self._with_custom_prompt(system_for(self.mode.currentText()))
        self._start(lambda: self.ai.ask(system, prompt), self._reply)

    def _toggle_voice_chat(self, on: bool) -> None:
        if on:
            self.voice_btn.setText("STOP VOICE")
            self.interrupt_btn.show()
            wake_raw = str(self.settings.value("voice/wake_words", "hey screenmind, screenmind, hey mind"))
            wake_words = tuple(w.strip().lower() for w in wake_raw.split(",") if w.strip()) or voice.DEFAULT_WAKE_WORDS
            loop = VoiceLoop(
                self.ai,
                lambda: not self.pause_cb.isChecked(),
                lambda: self.agent_cb.isChecked(),
                wake_word_only=lambda: self.settings.value("voice/wake_word_only", False, type=bool),
                wake_words=wake_words,
            )
            loop.status.connect(self._voice_status)
            loop.heard.connect(lambda t: self._add("user", t))
            loop.action_log.connect(lambda log: self._add("action", log))
            loop.reply.connect(lambda t: self._add("ai", t))
            loop.error.connect(lambda m: self._add("note", m))
            loop.finished.connect(lambda: (self.voice_btn.setChecked(False), self.interrupt_btn.hide()))
            self.voice_loop = loop
            loop.start()
            self._add("note", "LIVE VOICE ACTIVE — SAY STOP TO END.")
        else:
            self.voice_btn.setText("LIVE VOICE")
            self.interrupt_btn.hide()
            if self.voice_loop:
                self.voice_loop.stop()
            self._on_pause(self.pause_cb.isChecked())

    def _voice_status(self, text: str) -> None:
        self.status.setText(text.upper())

    def shutdown(self) -> None:
        self._status_timer.stop()
        if self.voice_loop and self.voice_loop.isRunning():
            self.voice_loop.stop()
            self.voice_loop.wait(3000)
        for task in list(self._tasks):
            if task.isRunning():
                task.wait(1500)

    def _confirm_on_ui(self, prompt: str) -> bool:
        ans = QMessageBox.question(self, "Confirm Action", prompt)
        return ans == QMessageBox.StandardButton.Yes

    def _execute_agent_command(self, command: str) -> None:
        self._add("user", command)
        self._busy(True, "EXECUTING")
        selection_question = _asks_about_selection(command) and not self.pause_cb.isChecked()
        self._restore_after_selection = selection_question
        if selection_question:
            self.hide()

        confirm_cb = None
        if getattr(self, "_confirm_actions", False):
            # Evaluate safety confirmation on UI thread if needed via blocking invoke
            def _ask_confirm(msg: str) -> bool:
                res = {"ok": False}
                from PySide6.QtCore import QMetaObject
                # Simple thread-safe check: allow non-blocking unless UI thread
                if QThread.currentThread() == self.thread():
                    res["ok"] = self._confirm_on_ui(msg)
                else:
                    res["ok"] = True
                return res["ok"]
            confirm_cb = _ask_confirm

        def job():
            return self.agent.run_command(
                command,
                screen_allowed=not self.pause_cb.isChecked(),
                confirm_cb=confirm_cb,
            )

        def done(res):
            if self._restore_after_selection:
                self._restore_after_selection = False
                self.showNormal()
            elapsed = time.perf_counter() - self._start_time
            reply, logs = res
            for log in logs:
                self._add("action", log)
            self._add("ai", reply, elapsed)
            self._busy(False)
            if self.speak_cb.isChecked():
                voice.speak(reply)

        self._start(job, done)

    def trigger(self, kind: str) -> None:
        if kind == "clip":
            return self._clipboard()
        if kind == "ask" and self.attachment:
            return self._ask_file()

        goal = self.input.text().strip()
        if kind == "ask" and goal and GREETING_PATTERN.fullmatch(goal.strip(" .!?")):
            self.input.clear()
            self._add("user", goal)
            reply = "Hello! How can I help you today?"
            self.ai.remember(goal, reply)
            self._add("ai", reply)
            if self.speak_cb.isChecked():
                voice.speak(reply)
            return
        if kind == "ask" and goal and self.agent_cb.isChecked():
            self.input.clear()
            return self._execute_agent_command(goal)
        if self.pause_cb.isChecked():
            return self._add("note", "SCREEN ACCESS IS PAUSED.")
        if kind in ("guide", "ask") and not goal:
            return self._add("note", "TYPE A GOAL OR COMMAND FIRST.")

        self.input.clear()
        self._pending = (kind, goal)
        self.overlay.clear()
        self.hide()
        QTimer.singleShot(150, self._capture)

    def _capture(self) -> None:
        kind, goal = self._pending
        title = active_window_title()
        if getattr(self, "_block_private", True):
            from .memory import DEFAULT_PRIVATE_WINDOWS
            blocked = DEFAULT_PRIVATE_WINDOWS + getattr(self, "_extra_blocked_kw", ())
            if is_private_window(title, blocked):
                self.showNormal()
                return self._add("note", f"PRIVACY BLOCKED CAPTURE FOR: {title}")

        img = grab_screen()
        ctx = screen_context(img)
        self.showNormal()

        choice = self.mode.currentText()
        mode = detect_mode(title) if choice == "Auto-detect" else choice
        self.mode_label.setText(f"[{mode.split()[0].upper()}]")
        system = self._with_custom_prompt(SYSTEMS[mode])

        labels = {
            "explain": "Explain my screen",
            "error": "Explain the error on my screen",
            "guide": f"Guide me: {goal}",
            "ask": goal,
        }
        self._add("user", labels[kind])
        self._busy(True, "ANALYZING")

        def job():
            url = to_data_url(img)
            ctx_line = f"[Window: {ctx.get('title') or 'Unknown'} | App: {ctx.get('process') or 'Unknown'} | Size: {ctx.get('size', '')}]\n"
            mem_ctx = self.memory.context_block(goal or title)
            extra = f"{ctx_line}{mem_ctx + chr(10) if mem_ctx else ''}"
            if kind == "explain":
                return self.ai.ask(
                    system,
                    extra + PROMPTS["explain"],
                    url,
                    memory_prompt="Explain what is on my screen.",
                )
            if kind == "error":
                ocr = ocr_text(img)[:1800]
                err_lines = extract_error_lines(ocr)
                err_summary = ("Detected error lines:\n" + "\n".join(err_lines) + "\n\n") if err_lines else ""
                memory = "Explain the error on my screen."
                if ocr.strip():
                    memory = f"{memory}\n{ocr[:500]}"
                return self.ai.ask(
                    system,
                    extra + err_summary + PROMPTS["error"].format(ocr=ocr),
                    url,
                    memory_prompt=memory,
                )
            if kind == "guide":
                return self.ai.ask(
                    GUIDE_SYSTEM,
                    extra + PROMPTS["guide"].format(goal=goal),
                    url,
                    remember=False,
                    use_history=False,
                    temperature=0.1,
                )
            return self.ai.ask(system, extra + goal, url)

        self._start(job, lambda text, k=kind: self._finish(k, text))

    def _finish(self, kind: str, text: str) -> None:
        if kind != "guide":
            return self._reply(text)
        try:
            summary, steps = parse_guide(text)
            lines = [summary, ""] + [f"{i}. {s['text']}" for i, s in enumerate(steps, 1)]
            self._reply("\n".join(lines))
            self.overlay.show_steps(steps)
        except (ValueError, KeyError, AttributeError):
            self._reply(text)

    def _clipboard(self) -> None:
        text = QApplication.clipboard().text().strip()
        if not text:
            return self._add("note", "CLIPBOARD IS EMPTY.")
        self._add("user", "Summarize my clipboard")
        self._busy(True, "SUMMARIZING")
        self._start(
            lambda: self.ai.ask(
                self._with_custom_prompt(system_for(self.mode.currentText())),
                PROMPTS["clip"] + text[:6000],
                memory_prompt="Summarize clipboard:\n" + text[:400],
            ),
            self._reply,
        )


def apply_style(app: QApplication) -> None:
    global _FONTS_LOADED
    if not _FONTS_LOADED:
        font_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
        for fname in _FONT_FILES:
            p = font_dir / fname
            if p.is_file():
                QFontDatabase.addApplicationFont(str(p))
        _FONTS_LOADED = True
    app.setStyleSheet(STYLE)
