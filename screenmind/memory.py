"""Persistent memory, local file search, multi-step workflows, chat history, and privacy helpers."""
import json
import os
import re
from datetime import datetime
from pathlib import Path

_BASE_DIR = Path(__file__).resolve().parent.parent
MEMORY_FILE = _BASE_DIR / "memory_store.json"
HISTORY_FILE = _BASE_DIR / "chat_history.json"

_SECRET_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)

DEFAULT_PRIVATE_WINDOWS = (
    "1password", "bitwarden", "lastpass", "keepass",
    "inprivate", "incognito", "tor browser", "bank",
)

BUILTIN_FLOWS: dict[str, list[dict]] = {
    "morning setup": [
        {"type": "open_app", "app": "chrome"},
        {"type": "open_app", "app": "vscode"},
    ],
    "focus coding": [
        {"type": "open_app", "app": "vscode"},
        {"type": "open_app", "app": "terminal"},
    ],
    "music break": [
        {"type": "youtube_play", "query": "lofi chill beats"},
    ],
}


def redact_sensitive_text(text: str) -> str:
    """Mask common API keys, bearer tokens, and email addresses."""
    cleaned = text
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def is_private_window(window_title: str, blocked_keywords: tuple[str, ...] = DEFAULT_PRIVATE_WINDOWS) -> bool:
    low = (window_title or "").lower()
    return any(k in low for k in blocked_keywords)


class MemoryStore:
    """Lightweight JSON-backed long-term memory for user facts and preferences."""

    def __init__(self, path: Path = MEMORY_FILE) -> None:
        self.path = path
        self.items: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [x for x in data if isinstance(x, dict) and x.get("text")]
        except Exception:
            pass
        return []

    def _save(self) -> None:
        try:
            self.path.write_text(json.dumps(self.items[-100:], indent=2), encoding="utf-8")
        except Exception:
            pass

    def add(self, fact: str) -> str:
        cleaned = fact.strip()
        if not cleaned:
            return ""
        for item in self.items:
            if item["text"].lower() == cleaned.lower():
                return cleaned
        self.items.append({
            "text": cleaned,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        self._save()
        return cleaned

    def forget(self, keyword: str) -> int:
        low = keyword.strip().lower()
        before = len(self.items)
        if low in ("all", "everything", "*"):
            self.items.clear()
        else:
            self.items = [m for m in self.items if low not in m["text"].lower()]
        removed = before - len(self.items)
        if removed:
            self._save()
        return removed

    def search(self, query: str = "", limit: int = 5) -> list[str]:
        if not self.items:
            return []
        q_words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        if not q_words:
            return [m["text"] for m in self.items[-limit:]]
        scored: list[tuple[int, str]] = []
        for m in self.items:
            txt = m["text"]
            low = txt.lower()
            score = sum(1 for w in q_words if w in low)
            if score > 0:
                scored.append((score, txt))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [txt for _, txt in scored[:limit]]

    def context_block(self, query: str = "") -> str:
        relevant = self.search(query, limit=5)
        if not relevant:
            return ""
        return "Remembered user context:\n- " + "\n- ".join(relevant)


class ChatHistoryStore:
    """Persists conversation sessions for the sidebar history list."""

    def __init__(self, path: Path = HISTORY_FILE) -> None:
        self.path = path
        self.sessions: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [s for s in data if isinstance(s, dict) and s.get("id")]
        except Exception:
            pass
        return []

    def _save(self) -> None:
        try:
            self.path.write_text(json.dumps(self.sessions[:40], indent=2), encoding="utf-8")
        except Exception:
            pass

    def upsert(self, session_id: str, title: str, messages: list[tuple[str, str]]) -> None:
        if not messages:
            return
        clean_title = (title or "New Chat").strip().replace("\n", " ")[:48]
        entry = {
            "id": session_id,
            "title": clean_title,
            "updated": datetime.now().strftime("%H:%M"),
            "messages": [[r, t] for r, t in messages[-60:]],
        }
        self.sessions = [s for s in self.sessions if s.get("id") != session_id]
        self.sessions.insert(0, entry)
        self._save()

    def delete(self, session_id: str) -> None:
        self.sessions = [s for s in self.sessions if s.get("id") != session_id]
        self._save()


def search_files(query: str, root: Path | None = None, limit: int = 12) -> list[str]:
    """Fast workspace/directory filename search."""
    q = query.strip().lower()
    if not q:
        return []
    base = root or _BASE_DIR
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
    matches: list[str] = []
    for cur_root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            if q in fname.lower():
                rel = os.path.relpath(os.path.join(cur_root, fname), base)
                matches.append(rel)
                if len(matches) >= limit:
                    return matches
    return matches
