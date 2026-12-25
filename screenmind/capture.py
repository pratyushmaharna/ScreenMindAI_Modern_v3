"""Screen capture, OCR, window detection, and base64 encoding."""
import base64
import ctypes
import io
import os
import re
import threading

import mss
from PIL import Image, ImageEnhance, ImageOps

from .config import JPEG_QUALITY, MAX_IMAGE_SIDE

_THREAD_LOCAL = threading.local()


def _get_mss() -> mss.mss:
    sct = getattr(_THREAD_LOCAL, "sct", None)
    if sct is None:
        sct = mss.mss()
        _THREAD_LOCAL.sct = sct
    return sct


def active_window_title() -> str:
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except Exception:
        return ""


def grab_screen() -> Image.Image:
    sct = _get_mss()
    mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
    raw = sct.grab(mon)
    return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")


def grab_screen_with_pointer() -> Image.Image:
    """Capture the primary display and mark the current pointer for visual questions."""
    from PIL import ImageDraw
    import pyautogui

    image = grab_screen()
    x, y = pyautogui.position()
    if 0 <= x < image.width and 0 <= y < image.height:
        draw = ImageDraw.Draw(image)
        radius = 18
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=(255, 40, 40), width=4)
        draw.line((x - 26, y, x + 26, y), fill=(255, 40, 40), width=2)
        draw.line((x, y - 26, x, y + 26), fill=(255, 40, 40), width=2)
    return image


def to_data_url(img: Image.Image) -> str:
    w, h = img.size
    if max(w, h) > MAX_IMAGE_SIDE:
        scale = MAX_IMAGE_SIDE / float(max(w, h))
        target = (max(1, int(w * scale)), max(1, int(h * scale)))
        resized = img.resize(target, Image.Resampling.BILINEAR)
    else:
        resized = img
    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=False)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def active_process_name() -> str:
    """Return the executable name of the foreground window's process, if available."""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = ctypes.c_ulong(512)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def screen_context(img: Image.Image | None = None) -> dict:
    """Collect structured foreground window, process, and resolution metadata."""
    ctx = {
        "title": active_window_title(),
        "process": active_process_name(),
    }
    if img is not None:
        ctx["size"] = f"{img.width}x{img.height}"
    return ctx


def extract_error_lines(ocr: str, limit: int = 8) -> list[str]:
    """Pull out traceback, exception, and error lines from OCR output."""
    if not ocr:
        return []
    err_re = re.compile(
        r"\b(?:error|exception|traceback|failed|fatal|syntaxerror|typeerror|"
        r"valueerror|keyerror|attributeerror|importerror|errno|exit code)\b",
        re.IGNORECASE,
    )
    hits = [line.strip() for line in ocr.splitlines() if line.strip() and err_re.search(line)]
    return hits[:limit]


def ocr_text(img: Image.Image, preprocess: bool = True) -> str:
    try:
        import pytesseract
        target = img
        if preprocess:
            gray = ImageOps.grayscale(img)
            target = ImageEnhance.Contrast(gray).enhance(1.5)
        return pytesseract.image_to_string(target)
    except Exception:
        return ""
