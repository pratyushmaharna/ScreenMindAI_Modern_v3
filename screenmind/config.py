"""Application settings loaded from the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

APP_NAME = "ScreenMind AI"
VERSION = "3.0.0"

WORKER_URL = os.getenv("WORKER_URL", "https://screenmind-ai.maharnapratyush.workers.dev").rstrip("/")
APP_TOKEN = os.getenv("APP_TOKEN", "")
UPDATE_REPOSITORY = os.getenv("UPDATE_REPOSITORY", "").strip()
_FREE_FALLBACK_MODELS = (
    "recursive/flint-v1.1:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
)
_configured_models = list(dict.fromkeys(
    model.strip()
    for model in os.getenv("MODELS", "openrouter/free").split(",")
    if model.strip()
))
MODELS = [model for model in _configured_models if model == "openrouter/free" or model.endswith(":free")]
if not MODELS:
    MODELS = ["openrouter/free"]
if "openrouter/free" in MODELS:
    MODELS.extend(
        model for model in _FREE_FALLBACK_MODELS
        if model not in MODELS
    )
HOTKEY = os.getenv("HOTKEY", "ctrl+alt+s")

MAX_IMAGE_SIDE = 960
JPEG_QUALITY = 68
REQUEST_TIMEOUT = 15
TOTAL_TIMEOUT_SECONDS = 32.0
VISION_REQUEST_TIMEOUT = max(5, int(os.getenv("VISION_REQUEST_TIMEOUT", "30")))
VISION_TOTAL_TIMEOUT_SECONDS = max(
    float(VISION_REQUEST_TIMEOUT),
    float(os.getenv("VISION_TOTAL_TIMEOUT_SECONDS", "75")),
)
HIGHLIGHT_SECONDS = 20
MIC_THRESHOLD = int(os.getenv("MIC_THRESHOLD", "350"))
