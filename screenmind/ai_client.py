"""Fast Cloudflare Worker / OpenRouter AI Client with shared session and conversation memory."""
import json
import re
import threading
import time

import requests
from requests.adapters import HTTPAdapter

from .config import (
    APP_TOKEN,
    MODELS,
    REQUEST_TIMEOUT,
    TOTAL_TIMEOUT_SECONDS,
    VISION_REQUEST_TIMEOUT,
    VISION_TOTAL_TIMEOUT_SECONDS,
    WORKER_URL,
)
from .memory import redact_sensitive_text

CONNECT_TIMEOUT_SECONDS = 5.0
MAX_TRANSIENT_RETRIES = 1
RETRY_DELAY_SECONDS = 1.0
RETRYABLE_STATUS_CODES = {408, 425, 500, 502, 503, 504}
DEFAULT_TEMPERATURE = 0.4
HISTORY_MESSAGES = 8
MAX_STORED_USER = 1600
MAX_STORED_ASSISTANT = 2800
MAX_STORED_MESSAGES = 24
ROUTING_MODES = ("Balanced", "Fastest", "Vision", "Coding")


def _clip_text(text: str, limit: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def message_text(content) -> str:
    """Normalize provider content that may be a string or a list of parts."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                text = part.get("text") or part.get("content") or ""
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        return "\n".join(parts).strip()
    if content is None:
        return ""
    return str(content).strip()


def _is_rate_limited(response: requests.Response) -> bool:
    if response.status_code == 429:
        return True

    try:
        payload = response.json()
    except ValueError:
        return False

    details = payload.get("details", []) if isinstance(payload, dict) else []
    for failure in details:
        if not isinstance(failure, dict):
            continue
        if failure.get("status") == 429:
            return True

        error = failure.get("error")
        if not isinstance(error, str):
            continue
        try:
            nested = json.loads(error)
        except json.JSONDecodeError:
            continue
        nested_error = nested.get("error", {}) if isinstance(nested, dict) else {}
        if isinstance(nested_error, dict) and nested_error.get("code") == 429:
            return True

    return False


def _is_free_tier_quota_limited(response: requests.Response) -> bool:
    body = response.text.lower()
    return (
        "openrouter_free_tier_per_minute" in body
        or "free-models-per-min" in body
    )


class AIClient:
    def __init__(self) -> None:
        self.history: list[dict] = []
        self._lock = threading.Lock()
        self._session = requests.Session()
        adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)
        self.routing_mode: str = "Balanced"
        self.privacy_redact: bool = False
        self._metrics: dict = {
            "total_requests": 0,
            "successes": 0,
            "failures": 0,
            "fallbacks": 0,
            "last_model": "—",
            "last_latency_ms": 0.0,
            "total_latency_ms": 0.0,
        }

    def get_metrics(self) -> dict:
        with self._lock:
            total = self._metrics["total_requests"]
            succ = self._metrics["successes"]
            avg_ms = (self._metrics["total_latency_ms"] / succ) if succ else 0.0
            return {
                "total_requests": total,
                "successes": succ,
                "failures": self._metrics["failures"],
                "fallbacks": self._metrics["fallbacks"],
                "success_rate": (succ / total * 100.0) if total else 100.0,
                "last_model": self._metrics["last_model"],
                "last_latency_ms": round(self._metrics["last_latency_ms"], 1),
                "avg_latency_ms": round(avg_ms, 1),
                "routing_mode": self.routing_mode,
                "privacy_redact": self.privacy_redact,
            }

    @staticmethod
    def select_models(
        models: list[str], routing_mode: str = "Balanced", has_image: bool = False,
        task_text: str = "",
    ) -> list[str]:
        """Rank configured free models for the request, preserving the rest as fallbacks."""
        unique = list(dict.fromkeys(models))
        if not unique:
            return []
        text = task_text.lower()
        coding_task = routing_mode == "Coding" or bool(re.search(
            r"\b(code|coding|program|programming|debug|debugging|bug|syntax|"
            r"refactor|source file|software|script|compile|error free)\b", text,
        ))
        vision_task = has_image or routing_mode == "Vision"
        if vision_task:
            preferred = [
                "nvidia/nemotron-3.5-super-vl:free",
                "google/gemma-4-31b-it:free",
                "openrouter/free",
            ]
        elif coding_task:
            preferred = [
                "recursive/flint-v1.1:free",
                "google/gemma-4-31b-it:free",
                "openrouter/free",
            ]
        else:
            preferred = [
                "openrouter/free",
                "google/gemma-4-31b-it:free",
                "recursive/flint-v1.1:free",
            ]
        ranked = [model for model in preferred if model in unique]
        ranked.extend(model for model in unique if model not in ranked)
        return ranked

    def reset(self) -> None:
        with self._lock:
            self.history.clear()

    def remember(self, user_text: str, assistant_text: str) -> None:
        """Store a short turn so later replies can follow up without resending bulky context."""
        user = _clip_text(user_text, MAX_STORED_USER)
        assistant = _clip_text(assistant_text, MAX_STORED_ASSISTANT)
        if not user or not assistant:
            return
        with self._lock:
            self.history.append({"role": "user", "content": user})
            self.history.append({"role": "assistant", "content": assistant})
            if len(self.history) > MAX_STORED_MESSAGES:
                del self.history[:-MAX_STORED_MESSAGES]

    def ask(self, system: str, prompt: str, image_data_url: str | None = None,
            remember: bool = True, memory_prompt: str | None = None,
            use_history: bool = True, temperature: float | None = None,
            max_tokens: int | None = None) -> str:
        if not WORKER_URL:
            raise RuntimeError("WORKER_URL is not configured in .env")

        if self.privacy_redact:
            prompt = redact_sensitive_text(prompt)
            if memory_prompt:
                memory_prompt = redact_sensitive_text(memory_prompt)

        if image_data_url:
            user_content: list | str = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_data_url}},
            ]
        else:
            user_content = prompt

        messages = [{"role": "system", "content": system}]
        if use_history:
            with self._lock:
                messages.extend(self.history[-HISTORY_MESSAGES:])
        messages.append({"role": "user", "content": user_content})

        body: dict = {
            "messages": messages,
            "temperature": DEFAULT_TEMPERATURE if temperature is None else temperature,
            "stream": False,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens

        headers = {"Content-Type": "application/json"}
        if APP_TOKEN:
            headers["Authorization"] = f"Bearer {APP_TOKEN}"

        last_err = "Unknown error"
        free_tier_quota_exhausted = False
        req_start = time.perf_counter()
        with self._lock:
            self._metrics["total_requests"] += 1
        is_vision_request = bool(image_data_url)
        total_timeout = VISION_TOTAL_TIMEOUT_SECONDS if is_vision_request else TOTAL_TIMEOUT_SECONDS
        per_request_timeout = VISION_REQUEST_TIMEOUT if is_vision_request else REQUEST_TIMEOUT
        deadline = time.monotonic() + total_timeout
        ordered_models = self.select_models(
            MODELS,
            self.routing_mode,
            is_vision_request,
            prompt,
        )
        for model_index, model in enumerate(ordered_models):
            if model_index > 0:
                with self._lock:
                    self._metrics["fallbacks"] += 1
            if free_tier_quota_exhausted and (
                model == "openrouter/free" or model.endswith(":free")
            ):
                continue

            for attempt in range(MAX_TRANSIENT_RETRIES + 1):
                remaining = deadline - time.monotonic()
                if remaining <= 1.0:
                    with self._lock:
                        self._metrics["failures"] += 1
                        raise RuntimeError(f"AI request timed out after {int(total_timeout)}s: {last_err}")

                read_timeout = min(float(per_request_timeout), remaining)
                try:
                    resp = self._session.post(
                        WORKER_URL,
                        headers=headers,
                        json={**body, "model": model},
                        timeout=(min(CONNECT_TIMEOUT_SECONDS, read_timeout), read_timeout),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    message = data.get("choices", [{}])[0].get("message", {})
                    reply = message_text(message.get("content", "")) if isinstance(message, dict) else ""
                    if not reply and "reply" in data:
                        reply = message_text(data["reply"])
                    if reply:
                        latency_ms = (time.perf_counter() - req_start) * 1000.0
                        with self._lock:
                            self._metrics["successes"] += 1
                            self._metrics["last_model"] = model
                            self._metrics["last_latency_ms"] = latency_ms
                            self._metrics["total_latency_ms"] += latency_ms
                        if remember:
                            stored_user = memory_prompt if memory_prompt else prompt
                            self.remember(stored_user, reply)
                        return reply
                    last_err = f"{model}: response contained no reply"
                    break
                except requests.HTTPError as exc:
                    response = exc.response
                    detail = " ".join(response.text.split()) if response is not None else ""
                    if detail:
                        detail = detail[:500]
                        last_err = f"{model}: HTTP {response.status_code}: {detail}"
                    else:
                        last_err = f"{model}: {exc}"
                    status_code = response.status_code if response is not None else None
                    is_rate_limited = (
                        response is not None and _is_rate_limited(response)
                    )
                    is_free_tier_limited = (
                        response is not None
                        and _is_free_tier_quota_limited(response)
                    )
                    has_paid_fallback = any(
                        candidate != "openrouter/free"
                        and not candidate.endswith(":free")
                        for candidate in ordered_models[model_index + 1:]
                    )
                    if is_free_tier_limited and not has_paid_fallback:
                        with self._lock:
                            self._metrics["failures"] += 1
                        raise RuntimeError(f"AI request failed: {last_err}")
                    if is_free_tier_limited:
                        free_tier_quota_exhausted = True
                    if (
                        status_code in RETRYABLE_STATUS_CODES
                        and attempt < MAX_TRANSIENT_RETRIES
                        and not is_rate_limited
                    ):
                        time.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                        continue
                    break
                except requests.Timeout as exc:
                    last_err = f"{model}: {exc}"
                    break
                except requests.ConnectionError as exc:
                    last_err = f"{model}: {exc}"
                    if attempt < MAX_TRANSIENT_RETRIES and (deadline - time.monotonic()) > 4.0:
                        time.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                        continue
                    break
                except Exception as exc:
                    last_err = f"{model}: {exc}"
                    break

        with self._lock:
            self._metrics["failures"] += 1
        raise RuntimeError(f"AI request failed: {last_err}")
