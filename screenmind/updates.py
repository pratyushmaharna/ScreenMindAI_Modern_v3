"""Read-only GitHub Releases update checks for the desktop client."""
import re

import requests


def _version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", str(value))
    return tuple(int(part) for part in parts[:4]) or (0,)


def latest_release(repo: str, current_version: str) -> dict | None:
    """Return release details only when GitHub has a newer published release."""
    owner_repo = str(repo or "").strip().strip("/")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", owner_repo):
        return None
    response = requests.get(
        f"https://api.github.com/repos/{owner_repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ScreenMindAI"},
        timeout=(3.0, 5.0),
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    release = response.json()
    tag = str(release.get("tag_name", "")).strip().lstrip("vV")
    if not tag or _version_tuple(tag) <= _version_tuple(current_version):
        return None
    return {
        "version": tag,
        "url": str(release.get("html_url", "")),
        "notes": str(release.get("body", ""))[:1200],
    }
