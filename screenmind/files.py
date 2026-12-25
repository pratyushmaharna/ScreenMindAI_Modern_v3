"""Load user-supplied files (images, PDFs, text/code) for analysis."""
from pathlib import Path

from PIL import Image

from .capture import to_data_url

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
MAX_CHARS = 8000
MAX_MB = 15


def _clip(text: str) -> str:
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n...[truncated]"


def load_attachment(path: str) -> dict:
    p = Path(path)
    if not p.is_file():
        raise ValueError("File not found.")
    if p.stat().st_size > MAX_MB * 1024 * 1024:
        raise ValueError(f"File is larger than {MAX_MB} MB.")

    ext = p.suffix.lower()
    if ext in IMAGE_EXT:
        return {"name": p.name, "kind": "image",
                "data": to_data_url(Image.open(p).convert("RGB"))}

    if ext == ".pdf":
        from pypdf import PdfReader
        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
        if not text.strip():
            raise ValueError("No readable text in this PDF (scanned PDFs are not supported).")
        return {"name": p.name, "kind": "pdf", "data": _clip(text)}

    text = p.read_text(encoding="utf-8", errors="ignore")
    if "\x00" in text[:2000]:
        raise ValueError("Unsupported binary file. Attach an image, PDF or text/code file.")
    return {"name": p.name, "kind": "text", "data": _clip(text)}
