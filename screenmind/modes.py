"""Prompt templates, app mode detection, and guide parsing."""
import json

MODE_NAMES = [
    "Auto-detect",
    "General",
    "VS Code / Coding",
    "Excel / Data",
    "Browser / Web",
    "Writing / Editing",
]

_REPLY_STYLE = (
    "Answer the actual question first. "
    "Match the length to the task: one or two sentences for a simple question, "
    "and short steps or code when the task needs them. "
    "Use earlier turns when the user says 'that', 'it', or 'again'. "
    "Do not repeat the question, add filler, or invent details you were not given."
)

SYSTEMS = {
    "General": f"You are ScreenMind AI, a desktop assistant. {_REPLY_STYLE}",
    "VS Code / Coding": (
        "You are ScreenMind AI, a senior engineer looking at the user's code or editor. "
        "Name the bug or missing piece, then give the corrected code or the exact change. "
        f"{_REPLY_STYLE}"
    ),
    "Excel / Data": (
        "You are ScreenMind AI, an Excel and data assistant. "
        "Lead with the formula, shortcut, or result, then the steps to apply it. "
        f"{_REPLY_STYLE}"
    ),
    "Browser / Web": (
        "You are ScreenMind AI, a web assistant. "
        "Say what the page is for, then the next action the user should take. "
        f"{_REPLY_STYLE}"
    ),
    "Writing / Editing": (
        "You are ScreenMind AI, a crisp editor and writing assistant. "
        "Fix grammar, clarity, and tone while preserving the user's intent, "
        "and provide the improved version directly. "
        f"{_REPLY_STYLE}"
    ),
}

GUIDE_SYSTEM = (
    "You plan clicks on a screenshot. Return only one JSON object. "
    "Coordinates are 0-1000 on both axes and must land on the control named in the step. "
    "Each step is one visible action, in the order the user should do it."
)

PROMPTS = {
    "explain": (
        "Describe the screen in the order a person would use it: which app is open, "
        "what the current task is, and anything that looks wrong or unfinished. Skip decoration."
    ),
    "error": (
        "The screenshot shows an error. State the cause in one sentence, then the exact fix. "
        "If the OCR text disagrees with the image, trust the image.\nOCR text:\n{ocr}"
    ),
    "clip": "Summarize the copied text in a few bullets, then one sentence on why it matters:\n\n",
    "assist": (
        "Improve, correct, or complete the following text/code cleanly. "
        "Lead with the corrected result, followed by a brief 1-line note if needed:\n\n"
    ),
    "guide": (
        "Goal: {goal}\n"
        "Look at the screenshot and return only this JSON shape:\n"
        '{{"summary": "one sentence", "steps": [{{"text": "one click or key action", "x": 500, "y": 500}}]}}'
    ),
}

CODE_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".cpp", ".h",
    ".css", ".html", ".json", ".rs", ".go", ".cs", ".php", ".rb",
}


def system_for(mode_choice: str, filename: str | None = None) -> str:
    """Pick the reply prompt for a chat turn from the mode menu or a code file."""
    if mode_choice in SYSTEMS:
        return SYSTEMS[mode_choice]
    if filename and "." in filename:
        suffix = filename[filename.rfind("."):].lower()
        if suffix in CODE_SUFFIXES:
            return SYSTEMS["VS Code / Coding"]
    return SYSTEMS["General"]


def detect_mode(window_title: str) -> str:
    t = window_title.lower()
    if any(k in t for k in ("visual studio code", "vscode", ".py", ".ts", ".js", "cursor", "pycharm")):
        return "VS Code / Coding"
    if any(k in t for k in ("excel", ".xlsx", ".csv", "sheets")):
        return "Excel / Data"
    if any(k in t for k in ("chrome", "edge", "firefox", "brave", "opera")):
        return "Browser / Web"
    return "General"


def extract_json_object(raw: str) -> dict | None:
    """Read the first balanced JSON object, including one wrapped in a code fence."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    start = text.find("{")
    if start < 0:
        return None

    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    data = json.loads(text[start:index + 1])
                except json.JSONDecodeError:
                    return None
                return data if isinstance(data, dict) else None
    return None


def parse_guide(raw: str) -> tuple[str, list[dict]]:
    data = extract_json_object(raw)
    if not data:
        raise ValueError("No JSON found")
    return data.get("summary", "Follow these steps:"), data.get("steps", [])
