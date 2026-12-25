"""Reliable Autonomous PC Action Engine: WhatsApp messaging, VS Code code fixing, Chrome/YouTube search & OS control."""
import ctypes
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

import pyautogui
import pyperclip
import requests

from .capture import active_window_title, grab_screen, grab_screen_with_pointer, to_data_url
from .memory import BUILTIN_FLOWS, MemoryStore, search_files
from .modes import extract_json_object

SENSITIVE_ACTION_TYPES = {"whatsapp_send", "instagram_dm", "vscode_fix", "vscode_write", "vscode_new_file"}

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05

AGENT_PLANNER_SYSTEM = """You are ScreenMind Nexus, an autonomous Windows PC AI Agent.
Given a user command and the active window/screen, decide whether to execute desktop actions or answer directly.

Return ONLY valid JSON (no markdown fences) using this exact schema:
{
  "is_action": true or false,
  "spoken_reply": "Short 1-sentence confirmation or answer.",
  "actions": [
    {"type": "whatsapp_send", "contact": "Person Name", "message": "Message text"},
    {"type": "instagram_dm", "contact": "Username", "message": "Message text"},
    {"type": "vscode_fix", "instruction": "What to fix, debug, refactor, or make error-free in VS Code"},
    {"type": "vscode_new_file", "language": "python", "instruction": "Program to write in a new VS Code file"},
    {"type": "vscode_write", "code": "Complete code to insert into the active VS Code editor"},
    {"type": "open_url", "url": "https://www.youtube.com/results?search_query=..."},
    {"type": "youtube_play", "query": "video or song title to play on YouTube"},
    {"type": "focus_search_bar"},
    {"type": "type_in_search_bar", "text": "query to type", "press_enter": true},
    {"type": "open_app", "app": "any Windows app name (e.g. whatsapp, vscode, chrome, notepad, word, excel, discord, spotify, paint, calculator)"},
    {"type": "web_search", "query": "search terms"},
    {"type": "type_text", "text": "text to type"},
    {"type": "press_keys", "keys": ["ctrl", "s"]},
    {"type": "create_folder", "name": "New Folder", "location": "desktop"},
    {"type": "create_file", "name": "notes.txt", "location": "desktop", "content": ""},
    {"type": "open_folder", "location": "desktop"},
    {"type": "open_file", "path": "C:/path/to/file"},
    {"type": "media_key", "key": "volumemute | volumeup | volumedown | playpause | nexttrack | prevtrack"},
    {"type": "screenshot"},
    {"type": "wait", "seconds": 1.0}
  ]
}

Strict Execution Rules:
1. WHATSAPP: Whenever the user says "send <msg> to <person>", "message <person> <msg>", "open WhatsApp and send <msg> to <person>", or after opening WhatsApp says "send hi message to Pritam":
   - Emit ONLY {"type": "whatsapp_send", "contact": "<person>", "message": "<msg>"}. Do NOT emit a separate open_app first because whatsapp_send handles focusing/opening WhatsApp and selecting the chat automatically.
2. INSTAGRAM: Whenever the user says "DM <person> <msg>", "send <msg> to <person> on Instagram", or "message <person> <msg> on IG":
   - Emit ONLY {"type": "instagram_dm", "contact": "<person>", "message": "<msg>"}.
3. VS CODE:
   - Whenever the user says "fix the code", "error free this file", "debug", or "correct this code": emit {"type": "vscode_fix", "instruction": "<full user request>"}.
   - Whenever the user says "open vs code and in a new file write a <language> program ...": emit {"type": "vscode_new_file", "language": "<language>", "instruction": "<full user request>"}.
4. BROWSER / YOUTUBE: For YouTube or web search commands, emit open_url or type_in_search_bar.
5. If the user is asking a question rather than requesting a desktop action, set is_action to false, leave actions empty, and put the full answer in spoken_reply.
6. If is_action is true, spoken_reply is one short confirmation of what you are about to do.
7. For questions about a mouse-selected, highlighted, pointed-at, or current screen item, use the provided screenshot to identify that item and answer directly. The red crosshair marks the mouse pointer; nearby highlighted content may be the selection.
"""

CODE_FIXER_SYSTEM = """You are an elite senior software engineer.
Fix all syntax errors, runtime bugs, logic issues, or complete the requested feature in the provided code.
Return ONLY the complete, clean, working code—NO markdown fences (```), NO explanations, NO comments outside code.
Your entire output will be pasted directly into the user's active VS Code editor.
"""


_ENUM_WINDOWS_PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def _bring_window_to_front(keywords: tuple[str, ...]) -> bool:
    """Use Win32 EnumWindows + AttachThreadInput + SetForegroundWindow for reliable focus on Windows."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    matched_hwnd = []

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.lower()
        if any(k in title for k in keywords) and "screenmind" not in title:
            matched_hwnd.append(hwnd)
            return False
        return True

    user32.EnumWindows(_ENUM_WINDOWS_PROC(callback), 0)
    if not matched_hwnd:
        return False

    hwnd = matched_hwnd[0]
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        fg_hwnd = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
        target_tid = user32.GetWindowThreadProcessId(hwnd, None)
        cur_tid = kernel32.GetCurrentThreadId()

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, True)

        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, False)
        return True
    except Exception:
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
            return bool(shell.AppActivate(keywords[0]))
        except Exception:
            return False


def _wait_for_window(keywords: tuple[str, ...], max_wait: float = 3.2, interval: float = 0.2) -> bool:
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        time.sleep(interval)
        if _bring_window_to_front(keywords):
            return True
    return False


def _launch_app(app_name: str) -> str:
    app = app_name.lower().strip()
    if "whatsapp" in app:
        if not _bring_window_to_front(("whatsapp",)):
            try:
                os.startfile("whatsapp:")
            except Exception:
                subprocess.Popen(["cmd", "/c", "start", "whatsapp:"], shell=False)
            if _wait_for_window(("whatsapp",), max_wait=4.5):
                time.sleep(1.5)  # Allow cold-started WhatsApp UI to finish initializing
        else:
            time.sleep(0.15)
        return "Focused WhatsApp"

    if any(k in app for k in ("vscode", "vs code", "visual studio code", "code")):
        if not _bring_window_to_front(("visual studio code",)):
            subprocess.Popen(["cmd", "/c", "start", "code"], shell=False)
            _wait_for_window(("visual studio code",), max_wait=3.5)
        time.sleep(0.15)
        return "Focused VS Code"

    if "chrome" in app or "browser" in app:
        if not _bring_window_to_front(("google chrome", "chrome")):
            subprocess.Popen(["cmd", "/c", "start", "chrome"], shell=False)
            _wait_for_window(("google chrome", "chrome"), max_wait=2.5)
        return "Focused Chrome"

    if "notepad" in app:
        if not _bring_window_to_front(("notepad",)):
            subprocess.Popen(["notepad.exe"])
            _wait_for_window(("notepad",), max_wait=2.5)
        time.sleep(0.2)
        return "Opened Notepad"

    if "calc" in app:
        subprocess.Popen(["calc.exe"])
        time.sleep(0.8)
        return "Opened Calculator"

    if "terminal" in app or "cmd" in app or "powershell" in app:
        subprocess.Popen(["cmd", "/c", "start", "wt"], shell=False)
        time.sleep(1.0)
        return "Opened Terminal"

    if "explorer" in app or "files" in app:
        subprocess.Popen(["explorer.exe"])
        time.sleep(0.8)
        return "Opened File Explorer"

    if "spotify" in app:
        if not _bring_window_to_front(("spotify",)):
            try:
                os.startfile("spotify:")
            except Exception:
                subprocess.Popen(["cmd", "/c", "start", "spotify:"], shell=False)
            time.sleep(1.6)
        return "Opened Spotify"

    if "instagram" in app:
        if not _bring_window_to_front(("instagram",)):
            return _open_url_in_chrome("https://www.instagram.com/direct/inbox/")
        return "Focused Instagram"

    if _bring_window_to_front((app,)):
        time.sleep(0.15)
        return f"Focused {app_name}"

    pyautogui.press("win")
    time.sleep(0.35)
    pyperclip.copy(app_name.strip())
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.45)
    pyautogui.press("enter")
    if _wait_for_window((app,), max_wait=4.0):
        time.sleep(0.5)
    else:
        time.sleep(1.5)
    return f"Launched {app_name}"


def _open_url_in_chrome(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    launched = False
    for cp in chrome_paths:
        if os.path.exists(cp):
            subprocess.Popen([cp, url], shell=False)
            launched = True
            break
    if not launched:
        webbrowser.open(url)
    time.sleep(1.2)
    _bring_window_to_front(("google chrome", "chrome"))
    return f"Opened {url}"


def _youtube_play(query: str) -> str:
    search_q = (query or "").strip() or "trending music video"
    video_id = None
    try:
        resp = requests.get(
            "https://www.youtube.com/results",
            params={"search_query": search_q},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=5.0,
        )
        if resp.ok:
            match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', resp.text)
            if match:
                video_id = match.group(1)
    except Exception:
        video_id = None

    if video_id:
        url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
        _open_url_in_chrome(url)
        return f"Playing YouTube video for '{search_q}'"

    encoded = urllib.parse.quote_plus(search_q)
    _open_url_in_chrome(f"https://www.youtube.com/results?search_query={encoded}")
    return f"Opened YouTube search for '{search_q}'"


def _focus_search_bar() -> str:
    title = active_window_title().lower()
    if not any(k in title for k in ("chrome", "edge", "firefox", "brave")):
        _bring_window_to_front(("google chrome", "chrome", "edge"))
        time.sleep(0.25)
        title = active_window_title().lower()
    if "youtube" in title:
        pyautogui.press("/")
        time.sleep(0.2)
        return "Focused YouTube search bar"
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.2)
    return "Focused browser address/search bar"


def _type_in_search_bar(text: str, press_enter: bool = True) -> str:
    _focus_search_bar()
    if text:
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.2)
        if press_enter:
            pyautogui.press("enter")
        return f"Typed in search bar: '{text}'"
    return "Focused search bar"


def _whatsapp_send(contact: str, message: str) -> str:
    _launch_app("whatsapp")
    time.sleep(0.15)

    # Clear any active overlay / dialog and focus the chat search box
    pyautogui.press("esc")
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "f")
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.08)
    pyautogui.press("backspace")
    time.sleep(0.1)

    pyperclip.copy(contact.strip())
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.9)

    # Select first matching chat in WhatsApp Desktop (Down -> Enter, fallback Enter)
    pyautogui.press("down")
    time.sleep(0.15)
    pyautogui.press("enter")
    time.sleep(0.35)

    # Paste message into the chat composer and send
    pyperclip.copy(message.strip())
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.15)
    pyautogui.press("enter")
    return f"Sent WhatsApp message to {contact}: '{message}'"


def _instagram_dm(contact: str, message: str) -> str:
    _launch_app("instagram")
    time.sleep(5.0)

    # Close any popups
    pyautogui.press("esc")
    time.sleep(0.5)

    # Navigate to search in Direct (often reachable by tabbing)
    pyautogui.press("tab")
    time.sleep(0.3)

    pyperclip.copy(contact.strip())
    pyautogui.hotkey("ctrl", "v")
    time.sleep(2.5)

    # Select first result
    pyautogui.press("down")
    time.sleep(0.4)
    pyautogui.press("enter")
    time.sleep(1.5)

    # Paste and send
    pyperclip.copy(message.strip())
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.5)
    pyautogui.press("enter")
    return f"Sent Instagram DM to {contact}: '{message}'"


def _strip_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _vscode_fix(ai, instruction: str, screen_url: str | None) -> str:
    _launch_app("vscode")
    time.sleep(0.45)

    # Ensure editor pane has focus (Escape closes Find/QuickOpen popups)
    pyautogui.press("esc")
    time.sleep(0.15)

    sentinel = "__SCREENMIND_EMPTY_SENTINEL__"
    pyperclip.copy(sentinel)
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "c")
    time.sleep(0.25)
    copied = pyperclip.paste()

    existing_code = "" if copied == sentinel else copied

    # If clipboard copy didn't capture anything (e.g. terminal/sidebar had focus), try Ctrl+1 to focus first editor group
    if not existing_code.strip():
        pyautogui.hotkey("ctrl", "1")
        time.sleep(0.2)
        pyperclip.copy(sentinel)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.15)
        pyautogui.hotkey("ctrl", "c")
        time.sleep(0.25)
        copied = pyperclip.paste()
        existing_code = "" if copied == sentinel else copied

    prompt = f"Task: {instruction}\n\n"
    if existing_code.strip():
        prompt += f"Current code in VS Code editor:\n{existing_code}"
    else:
        prompt += "The active VS Code editor is empty. Write the complete requested code cleanly."

    fixed_code = _strip_fences(ai.ask(
        CODE_FIXER_SYSTEM,
        prompt,
        screen_url,
        remember=False,
        temperature=0.2,
    ))
    if not fixed_code:
        return "Could not generate code fix."

    _bring_window_to_front(("visual studio code",))
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.15)
    pyperclip.copy(fixed_code)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "s")
    return "Fixed and saved code in VS Code"


def _vscode_write(code: str) -> str:
    _launch_app("vscode")
    time.sleep(0.4)
    pyautogui.hotkey("ctrl", "1")
    time.sleep(0.15)
    clean_code = _strip_fences(code)
    pyperclip.copy(clean_code)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "s")
    return "Wrote code into VS Code"


def _vscode_new_file(ai, language: str, instruction: str, name: str = "") -> str:
    """Generate a complete program, save it as a real file, then open it in VS Code."""
    language = (language or "text").strip().lower()
    suffixes = {
        "python": ".py", "py": ".py", "javascript": ".js", "js": ".js",
        "typescript": ".ts", "ts": ".ts", "java": ".java", "c++": ".cpp",
        "cpp": ".cpp", "c": ".c", "c#": ".cs", "csharp": ".cs",
        "html": ".html", "css": ".css", "json": ".json", "rust": ".rs",
        "go": ".go", "ruby": ".rb", "php": ".php", "text": ".txt",
    }
    suffix = suffixes.get(language, ".txt")
    filename = Path(str(name or "").strip().strip("\"'")).name
    if not filename:
        filename = f"program{suffix}"
    elif not Path(filename).suffix:
        filename += suffix
    prompt = (
        f"Write a complete, runnable {language} program for this request. "
        "Return only source code, without markdown fences or commentary.\n\n"
        f"Request: {instruction}"
    )
    code = _strip_fences(ai.ask(CODE_FIXER_SYSTEM, prompt, None, remember=False, temperature=0.2))
    if not code:
        raise RuntimeError("The code generator returned an empty program")
    target = Path.home() / "Documents" / "ScreenMindAI" / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        stem, ext = target.stem, target.suffix
        number = 2
        while target.exists():
            target = target.with_name(f"{stem}-{number}{ext}")
            number += 1
    target.write_text(code.rstrip() + "\n", encoding="utf-8")
    subprocess.Popen(["code", "--reuse-window", str(target)], shell=False)
    _wait_for_window(("visual studio code",), max_wait=4.0)
    return f"Created and opened {target} in VS Code"


def _known_location(location: str) -> Path:
    """Resolve common Windows locations, accepting an explicit filesystem path too."""
    normalized = str(location or "desktop").strip().lower()
    known = {
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "downloads": Path.home() / "Downloads",
        "pictures": Path.home() / "Pictures",
        "music": Path.home() / "Music",
        "videos": Path.home() / "Videos",
        "home": Path.home(),
        "this pc": Path.home(),
    }
    return known.get(normalized, Path(location).expanduser())


def conversation_reply(raw: str, plan: dict | None) -> str:
    """Prefer a spoken answer over a raw planner payload."""
    if plan:
        spoken = str(plan.get("spoken_reply") or "").strip()
        if spoken:
            return spoken
    text = (raw or "").strip()
    if not text or text.startswith("{") or text.startswith("```"):
        return "I didn't get a clear answer. Try asking that another way."
    return text


def _heuristic_plan(user_text: str) -> dict | None:
    raw = user_text.strip()
    low = raw.lower()

    # 1. WhatsApp direct patterns (works whether WhatsApp is already open or closed)
    # e.g. "open whatsapp and send hii message to pritam", "send hi to pritam", "send message to pritam saying hello"
    wa_patterns = [
        r"(?:open\s+whatsapp\s+(?:and\s+)?)?(?:send|write)\s+(?:a\s+)?(?:whatsapp\s+)?(?:message\s+)?to\s+([a-zA-Z0-9 _.-]+?)\s+(?:saying|that|:|-)\s+(.+)$",
        r"(?:open\s+whatsapp\s+(?:and\s+)?)?send\s+(?!a\s+message\b)(?!message\b)(.+?)\s+(?:message\s+)?to\s+([a-zA-Z0-9 _.-]+?)(?:\s+on\s+whatsapp)?$",
        r"(?:open\s+whatsapp\s+(?:and\s+)?)?(?:message|text|whatsapp)\s+([a-zA-Z0-9 _.-]+?)\s+(?:saying|that|:|-)\s+(.+)$",
        r"open\s+whatsapp\s+(?:and\s+)?(?:message|text)\s+([a-zA-Z0-9._-]+)\s+(.+)$",
    ]
    for idx, pat in enumerate(wa_patterns):
        m = re.search(pat, raw, re.IGNORECASE)
        if m:
            if idx == 1:
                msg, contact = m.group(1).strip().strip('"\''), m.group(2).strip()
            else:
                contact, msg = m.group(1).strip(), m.group(2).strip().strip('"\'')
            # Clean trailing/leading filler words on message like "message"
            msg = re.sub(r"\s+message$", "", msg, flags=re.IGNORECASE).strip()
            if contact and msg:
                return {
                    "is_action": True,
                    "spoken_reply": f"Sending {msg} to {contact} on WhatsApp.",
                    "actions": [{"type": "whatsapp_send", "contact": contact, "message": msg}],
                }

    # 1.5 Instagram direct patterns
    ig_patterns = [
        r"(?:open\s+instagram\s+(?:and\s+)?)?send\s+(?:a\s+)?(?:ig\s+|instagram\s+)?(?:dm|message)\s+to\s+([a-zA-Z0-9 _.-]+?)\s+(?:saying|that|:|-)\s+(.+)$",
        r"(?:open\s+instagram\s+(?:and\s+)?)?dm\s+([a-zA-Z0-9 _.-]+?)\s+(?:saying|that|:|-)\s+(.+)$",
    ]
    for pat in ig_patterns:
        m = re.search(pat, raw, re.IGNORECASE)
        if m:
            contact, msg = m.group(1).strip(), m.group(2).strip().strip('"\'')
            if contact and msg:
                return {
                    "is_action": True,
                    "spoken_reply": f"Sending Instagram DM to {contact}.",
                    "actions": [{"type": "instagram_dm", "contact": contact, "message": msg}],
                }

    # 2. VS Code direct fix / write patterns
    m_new_code = re.search(r"(?:open|launch|start)\s+(?:vs\s*code|vscode|visual studio code).*?(?:new\s+file|file).*?(?:write|create|make)", raw, re.IGNORECASE)
    if m_new_code:
        lang_match = re.search(r"\b(python|javascript|typescript|java|c\+\+|cpp|c#|csharp|html|css|json|rust|go|ruby|php)\b", raw, re.IGNORECASE)
        language = lang_match.group(1).lower() if lang_match else "python"
        name_match = re.search(r"\b(?:named|called)\s+([\w.-]+)", raw, re.IGNORECASE)
        filename = name_match.group(1) if name_match else ""
        return {
            "is_action": True,
            "spoken_reply": f"Creating a {language} program in VS Code.",
            "actions": [{"type": "vscode_new_file", "language": language, "instruction": raw, "name": filename}],
        }

    if any(k in low for k in (
        "fix the code", "fix code", "fix my code", "fix this code",
        "correct the code", "correct this code", "debug the code", "debug my code",
        "fix error in vs code", "fix errors in vs code", "fix the error in code",
        "error free this file", "error-free this file", "make this file error free",
        "make this file error-free", "remove errors from this file",
    )):
        return {
            "is_action": True,
            "spoken_reply": "Fixing the code in VS Code now.",
            "actions": [{"type": "vscode_fix", "instruction": raw}],
        }

    # 2.5 Create folder on Desktop / Documents / Downloads
    m_folder = re.match(
        r"^(?:create|make)\s+(?:a\s+)?(?:new\s+)?folder"
        r"(?:\s+(?:named|called)\s+([a-zA-Z0-9 _.-]+?))?"
        r"(?:\s+(?:on|in)\s+(?:my\s+)?(desktop|documents|downloads)(?:\s+screen)?)?"
        r"(?:\s+(?:named|called)\s+([a-zA-Z0-9 _.-]+?))?$",
        raw,
        re.IGNORECASE,
    )
    if m_folder:
        folder_name = (m_folder.group(1) or m_folder.group(3) or "New Folder").strip().strip('"\'')
        location = (m_folder.group(2) or "desktop").lower()
        return {
            "is_action": True,
            "spoken_reply": f"Created folder '{folder_name}' on {location.title()}.",
            "actions": [{"type": "create_folder", "name": folder_name, "location": location}],
        }

    m_create_file = re.match(
        r"^(?:create|make)\s+(?:a\s+)?(?:new\s+)?file\s+(?:named|called)\s+(.+?)"
        r"(?:\s+(?:on|in)\s+(?:my\s+)?(desktop|documents|downloads))?$",
        raw, re.IGNORECASE,
    )
    if m_create_file:
        name = m_create_file.group(1).strip().strip("\"'")
        location = (m_create_file.group(2) or "desktop").lower()
        return {"is_action": True, "spoken_reply": f"Creating {name} in {location}.",
                "actions": [{"type": "create_file", "name": name, "location": location, "content": ""}]}

    m_open_folder = re.match(r"^(?:open|show)\s+(?:the\s+)?(desktop|documents|downloads|pictures|music|videos)(?:\s+folder)?$", raw, re.IGNORECASE)
    if m_open_folder:
        location = m_open_folder.group(1).lower()
        return {"is_action": True, "spoken_reply": f"Opening {location}.",
                "actions": [{"type": "open_folder", "location": location}]}

    # 3. YouTube play & search patterns
    m_yt_play = re.match(
        r"^(?:open\s+(?:chrome|browser|youtube)\s+(?:and\s+)?)?play\s+(?:a\s+)?(?:video\s+(?:on\s+youtube)?|(.+?)\s+on\s+youtube|(.+?)\s+video(?:\s+on\s+youtube)?)$",
        low,
    )
    if m_yt_play:
        q = (m_yt_play.group(1) or m_yt_play.group(2) or "trending music video").strip()
        return {
            "is_action": True,
            "spoken_reply": f"Playing {q} on YouTube.",
            "actions": [{"type": "youtube_play", "query": q}],
        }

    m_np = re.match(
        r"^(?:open\s+notepad\s+(?:and\s+)?(?:write|type)|(?:write|type)\s+(.+?)\s+(?:in|on)\s+notepad)$",
        raw,
        re.IGNORECASE,
    )
    if m_np and m_np.group(1):
        txt = m_np.group(1).strip().strip('"\'')
        return {
            "is_action": True,
            "spoken_reply": "Writing in Notepad.",
            "actions": [
                {"type": "open_app", "app": "notepad"},
                {"type": "type_text", "text": txt},
            ],
        }
    m_open_write = re.match(
        r"^(?:open|launch|start)\s+([a-zA-Z0-9 .-]+?)\s+(?:and\s+)?(?:write|type)\s+(.+)$",
        raw,
        re.IGNORECASE,
    )
    if m_open_write:
        app_target = m_open_write.group(1).strip()
        txt = m_open_write.group(2).strip().strip('"\'')
        if app_target and txt and "whatsapp" not in app_target.lower() and "instagram" not in app_target.lower():
            return {
                "is_action": True,
                "spoken_reply": f"Opening {app_target} and writing text.",
                "actions": [
                    {"type": "open_app", "app": app_target},
                    {"type": "type_text", "text": txt},
                ],
            }

    m = re.match(r"^(?:open\s+(?:chrome|browser)\s+(?:and\s+)?)?(?:search\s+youtube(?:\s+for)?|go\s+to\s+youtube\s+and\s+search(?:\s+for)?)\s+(.+)$", low)
    if m:
        q = m.group(1).strip()
        encoded = urllib.parse.quote_plus(q)
        return {
            "is_action": True,
            "spoken_reply": f"Searching YouTube for {q}.",
            "actions": [{"type": "open_url", "url": f"https://www.youtube.com/results?search_query={encoded}"}],
        }
    if any(k in low for k in ("open chrome and search youtube", "open youtube and search", "search youtube")):
        return {
            "is_action": True,
            "spoken_reply": "Opening YouTube and focusing the search bar.",
            "actions": [
                {"type": "open_url", "url": "https://www.youtube.com"},
                {"type": "wait", "seconds": 1.2},
                {"type": "focus_search_bar"},
            ],
        }

    # 4. Search bar typing patterns
    m_type = re.match(r"^(?:type|enter|write)\s+(.+?)\s+(?:in(?:to)?\s+(?:the\s+)?search\s*bar)$", low)
    if m_type:
        txt = m_type.group(1).strip().strip('"')
        return {
            "is_action": True,
            "spoken_reply": f"Typing {txt} in the search bar.",
            "actions": [{"type": "type_in_search_bar", "text": txt, "press_enter": True}],
        }
    if low in ("type in the search bar", "click the search bar", "focus search bar", "select search bar"):
        return {
            "is_action": True,
            "spoken_reply": "Focusing the search bar.",
            "actions": [{"type": "focus_search_bar"}],
        }

    # 5. Direct Google / web search patterns (including live weather/news queries)
    m_web = re.match(r"^(?:google|search\s+(?:google|the\s+web|web)(?:\s+for)?)\s+(.+)$", raw, re.IGNORECASE)
    if m_web:
        query = m_web.group(1).strip()
        if query:
            return {
                "is_action": True,
                "spoken_reply": f"Searching Google for {query}.",
                "actions": [{"type": "web_search", "query": query}],
            }

    if re.search(r"\b(?:weather|forecast|temperature|stock price|news|live score)\b", low):
        return {
            "is_action": True,
            "spoken_reply": f"Opening a live search for {raw}.",
            "actions": [{"type": "web_search", "query": raw}],
        }

    # 6. Direct app launch patterns
    known_apps = {
        "whatsapp": "whatsapp",
        "vs code": "vscode",
        "vscode": "vscode",
        "visual studio code": "vscode",
        "chrome": "chrome",
        "google chrome": "chrome",
        "browser": "chrome",
        "notepad": "notepad",
        "calculator": "calculator",
        "calc": "calculator",
        "explorer": "explorer",
        "file explorer": "explorer",
        "terminal": "terminal",
        "powershell": "terminal",
        "cmd": "terminal",
        "spotify": "spotify",
        "instagram": "instagram",
    }
    m_app = re.match(r"^(?:open|launch|start|focus)\s+([a-zA-Z0-9 .-]+?)$", low)
    if m_app:
        target = m_app.group(1).strip()
        if target and " and " not in target:
            app_id = known_apps.get(target, target)
            return {
                "is_action": True,
                "spoken_reply": f"Opening {target}.",
                "actions": [{"type": "open_app", "app": app_id}],
            }
    return None


_SCREEN_HINT_RE = re.compile(
    r"\b(?:screen|display|window|tab|page|ui|button|icon|menu|click|press|"
    r"select|this|that|here|there|error|bug|issue|fix|code|editor|"
    r"looking at|on my|what'?s on|show me|read|highlight|guide)\b",
    re.IGNORECASE,
)


def _needs_screen_context(user_text: str) -> bool:
    return bool(_SCREEN_HINT_RE.search(user_text))


def _asks_about_selection(user_text: str) -> bool:
    text = user_text.lower()
    selection_terms = ("selected", "selection", "highlighted", "pointing at", "pointed at", "under my mouse")
    return any(term in text for term in selection_terms) or bool(
        re.search(r"\bwhat(?:'s| is) this\b", text)
    )


class DesktopAgent:
    def __init__(self, ai, memory: MemoryStore | None = None) -> None:
        self.ai = ai
        self.memory = memory or MemoryStore()
        self.undo_stack: list[dict] = []

    def undo_last(self) -> str:
        if not self.undo_stack:
            return "Nothing to undo."
        last = self.undo_stack.pop()
        atype = last.get("type", "")
        if atype in ("type_text", "vscode_fix", "vscode_write"):
            pyautogui.hotkey("ctrl", "z")
            return f"Sent Ctrl+Z to undo {atype}."
        if atype in ("open_app", "open_url", "youtube_play", "web_search"):
            pyautogui.hotkey("alt", "tab")
            return f"Switched back from {atype}."
        return f"Undid {atype}."

    def _local_assistant_command(self, user_text: str) -> tuple[str, list[str]] | None:
        raw = user_text.strip()
        low = raw.lower().strip(" .!?")

        if low in ("undo", "undo last", "undo that", "undo last action"):
            msg = self.undo_last()
            return msg, [msg]

        m_rem = re.match(r"^remember\s+(?:that\s+)?(.+)$", raw, re.IGNORECASE)
        if m_rem:
            fact = self.memory.add(m_rem.group(1))
            return f"I'll remember: {fact}", [f"Saved memory: {fact}"]

        if low in ("what do you remember", "show memory", "list memory", "my memory"):
            facts = self.memory.search(limit=8)
            if not facts:
                return "I haven't saved any memories yet.", []
            return "Here is what I remember:\n- " + "\n- ".join(facts), []

        m_forget = re.match(r"^forget\s+(.+)$", raw, re.IGNORECASE)
        if m_forget:
            removed = self.memory.forget(m_forget.group(1))
            return f"Removed {removed} memory item(s).", [f"Cleared {removed} memory item(s)"]

        m_find = re.match(r"^(?:find|search|locate)\s+(?:file|files)\s+(.+)$", raw, re.IGNORECASE)
        if m_find:
            q = m_find.group(1).strip().strip('"\'')
            hits = search_files(q, limit=10)
            if not hits:
                return f"No workspace files matched '{q}'.", []
            return "Matching files:\n- " + "\n- ".join(hits), [f"Found {len(hits)} file(s)"]

        return None

    def run_command(self, user_text: str, screen_allowed: bool = False,
                    status_cb=None, confirm_cb=None) -> tuple[str, list[str]]:
        local_res = self._local_assistant_command(user_text)
        if local_res is not None:
            reply, logs = local_res
            self.ai.remember(user_text, reply)
            return reply, logs

        low = user_text.strip().lower()
        flow_key = low.replace("run ", "").replace(" flow", "").strip()
        if flow_key in BUILTIN_FLOWS:
            plan = {
                "is_action": True,
                "spoken_reply": f"Running {flow_key} workflow.",
                "actions": BUILTIN_FLOWS[flow_key],
            }
        else:
            fast = _heuristic_plan(user_text)
            if fast:
                plan = fast
            else:
                if status_cb:
                    status_cb("Agent: planning…")

                screen_url = None
                win_title = active_window_title()
                if screen_allowed and _needs_screen_context(user_text):
                    try:
                        if _asks_about_selection(user_text):
                            time.sleep(0.25)  # Let the chat window finish hiding before capture.
                            img = grab_screen_with_pointer()
                            win_title = active_window_title()
                        else:
                            img = grab_screen()
                        screen_url = to_data_url(img)
                    except Exception:
                        screen_url = None

                mem_ctx = self.memory.context_block(user_text)
                planner_prompt = (
                    f"Active window: {win_title or 'Unknown'}\n"
                    f"{mem_ctx + chr(10) if mem_ctx else ''}"
                    f"User command: {user_text}"
                )
                raw_plan = self.ai.ask(
                    AGENT_PLANNER_SYSTEM,
                    planner_prompt,
                    screen_url,
                    remember=False,
                    temperature=0.1,
                    max_tokens=400,
                )
                plan = self._parse_plan(raw_plan)
                if not plan or not plan.get("is_action"):
                    reply = conversation_reply(raw_plan, plan)
                    self.ai.remember(user_text, reply)
                    return reply, []

        spoken = str(plan.get("spoken_reply") or "Done.")
        actions = plan.get("actions", [])
        if confirm_cb is not None and any(step.get("type") in SENSITIVE_ACTION_TYPES for step in actions):
            summary = ", ".join(str(step.get("type")) for step in actions)
            if not confirm_cb(f"Confirm action ({summary}): {spoken}"):
                return "Action cancelled by user.", ["Cancelled before execution"]

        logs: list[str] = []

        action_errors: list[str] = []
        for step in actions:
            atype = step.get("type", "")
            if status_cb:
                status_cb(f"Executing: {atype}…")
            try:
                if atype == "open_app":
                    logs.append(_launch_app(step.get("app", "")))
                elif atype == "open_url":
                    logs.append(_open_url_in_chrome(step.get("url", "https://www.youtube.com")))
                elif atype == "youtube_play":
                    logs.append(_youtube_play(step.get("query", "")))
                elif atype == "focus_search_bar":
                    logs.append(_focus_search_bar())
                elif atype == "type_in_search_bar":
                    logs.append(_type_in_search_bar(
                        step.get("text", ""),
                        bool(step.get("press_enter", True)),
                    ))
                elif atype == "whatsapp_send":
                    logs.append(_whatsapp_send(step.get("contact", ""), step.get("message", "")))
                elif atype == "instagram_dm":
                    logs.append(_instagram_dm(step.get("contact", ""), step.get("message", "")))
                elif atype == "vscode_fix":
                    logs.append(_vscode_fix(self.ai, step.get("instruction", user_text), None))
                elif atype == "vscode_new_file":
                    logs.append(_vscode_new_file(
                        self.ai, step.get("language", "python"),
                        step.get("instruction", user_text), step.get("name", ""),
                    ))
                elif atype == "vscode_write":
                    logs.append(_vscode_write(step.get("code", "")))
                elif atype == "web_search":
                    q = urllib.parse.quote_plus(step.get("query", ""))
                    logs.append(_open_url_in_chrome(f"https://www.google.com/search?q={q}"))
                elif atype == "type_text":
                    pyperclip.copy(step.get("text", ""))
                    pyautogui.hotkey("ctrl", "v")
                    logs.append("Typed text")
                elif atype == "press_keys":
                    keys = step.get("keys", [])
                    if keys:
                        pyautogui.hotkey(*keys)
                        logs.append(f"Pressed {'+'.join(keys)}")
                elif atype == "create_folder":
                    loc = str(step.get("location", "desktop"))
                    base_dir = _known_location(loc)
                    raw_name = str(step.get("name", "New Folder")).strip() or "New Folder"
                    safe_name = re.sub(r'[<>:"/\\|?*]', "_", Path(raw_name).name).strip(" .") or "New Folder"
                    target = base_dir / safe_name
                    target.mkdir(parents=True, exist_ok=True)
                    logs.append(f"Created folder: {target}")
                elif atype == "create_file":
                    loc = str(step.get("location", "desktop"))
                    base_dir = _known_location(loc)
                    raw_name = str(step.get("name", "untitled.txt")).strip()
                    safe_name = re.sub(r'[<>:"/\\|?*]', "_", Path(raw_name).name).strip(" .") or "untitled.txt"
                    target = base_dir / safe_name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        raise FileExistsError(f"Refusing to overwrite existing file: {target}")
                    target.write_text(str(step.get("content", "")), encoding="utf-8")
                    logs.append(f"Created file: {target}")
                elif atype == "open_folder":
                    target = _known_location(str(step.get("location", "desktop")))
                    target.mkdir(parents=True, exist_ok=True)
                    subprocess.Popen(["explorer.exe", str(target)], shell=False)
                    logs.append(f"Opened folder: {target}")
                elif atype == "open_file":
                    target = Path(str(step.get("path", ""))).expanduser()
                    if not target.is_file():
                        raise FileNotFoundError(f"File does not exist: {target}")
                    os.startfile(str(target))
                    logs.append(f"Opened file: {target}")
                elif atype == "media_key":
                    key = str(step.get("key", "")).lower()
                    if key not in {"volumemute", "volumeup", "volumedown", "playpause", "nexttrack", "prevtrack"}:
                        raise ValueError(f"Unsupported media key: {key}")
                    pyautogui.press(key)
                    logs.append(f"Pressed media key: {key}")
                elif atype == "screenshot":
                    target = Path.home() / "Pictures" / "ScreenMind"
                    target.mkdir(parents=True, exist_ok=True)
                    stamp = time.strftime("%Y%m%d-%H%M%S")
                    image_path = target / f"screenshot-{stamp}.png"
                    grab_screen().save(image_path)
                    logs.append(f"Saved screenshot: {image_path}")
                elif atype == "wait":
                    time.sleep(min(4.0, float(step.get("seconds", 1.0))))
                else:
                    raise ValueError(f"Unsupported desktop action: {atype or '(missing type)'}")
                self.undo_stack.append(step)
            except Exception as exc:
                message = f"Action error ({atype}): {exc}"
                logs.append(message)
                action_errors.append(message)

        if action_errors:
            result = f"Completed {len(actions) - len(action_errors)} of {len(actions)} requested action(s). " + " ".join(action_errors)
            self.ai.remember(user_text, result)
            return result, logs
        self.ai.remember(user_text, spoken)
        return spoken, logs

    @staticmethod
    def _parse_plan(raw: str) -> dict | None:
        return extract_json_object(raw)
