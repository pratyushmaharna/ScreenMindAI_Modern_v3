"""Fast voice input (STT), brisk voice output (TTS), and live mic level telemetry."""
import logging
import re
import threading
from collections import deque

from .config import MIC_THRESHOLD

RATE = 16000
CURRENT_LEVEL = 0.0
_TTS_LOCK = threading.Lock()
_TTS_ENGINE = None
_RECOGNIZER = None
_SPEAKING = False
_LOGGER = logging.getLogger(__name__)
DEFAULT_WAKE_WORDS = ("hey screenmind", "screenmind", "hey mind")


def is_speaking() -> bool:
    return _SPEAKING


def stop_speaking() -> None:
    """Immediately interrupt active TTS playback."""
    global _SPEAKING, CURRENT_LEVEL
    _SPEAKING = False
    engine = _TTS_ENGINE
    if engine is not None:
        try:
            engine.stop()
        except Exception:
            _LOGGER.debug("Ignoring TTS stop error", exc_info=True)
    CURRENT_LEVEL = 0.0


def matches_wake_word(text: str, wake_words: tuple[str, ...] = DEFAULT_WAKE_WORDS) -> tuple[bool, str]:
    """Return (matched, stripped_command) if text begins with a wake word."""
    cleaned = (text or "").strip()
    low = cleaned.lower()
    for wake in wake_words:
        w = wake.strip().lower()
        if not w:
            continue
        if low == w:
            return True, ""
        if low.startswith(w):
            rest = cleaned[len(w):].lstrip(" ,:;-!?")
            return True, rest
    return False, cleaned


def _get_tts():
    global _TTS_ENGINE
    if _TTS_ENGINE is None:
        import pyttsx3
        _TTS_ENGINE = pyttsx3.init()
    return _TTS_ENGINE


def _transcribe(pcm: bytes) -> str:
    global _RECOGNIZER
    import speech_recognition as sr
    if _RECOGNIZER is None:
        _RECOGNIZER = sr.Recognizer()
    try:
        return _RECOGNIZER.recognize_google(sr.AudioData(pcm, RATE, 2))
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as exc:
        raise RuntimeError(f"Speech recognition failed: {exc}") from exc


def listen(seconds: int = 4) -> str:
    import numpy as np
    import sounddevice as sd

    global CURRENT_LEVEL
    frames = []
    block = int(RATE * 0.1)
    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=block) as stream:
        for _ in range(max(1, round(seconds / 0.1))):
            data, _ = stream.read(block)
            CURRENT_LEVEL = min(1.0, float(np.abs(data).mean()) / 2500.0)
            frames.append(data.copy())
    CURRENT_LEVEL = 0.0
    return _transcribe(np.concatenate(frames).tobytes())


def listen_until_silence(max_seconds: float = 12, wait_seconds: float = 6,
                         silence_seconds: float = 0.65) -> str:
    import numpy as np
    import sounddevice as sd

    global CURRENT_LEVEL
    block = int(RATE * 0.1)
    preroll = deque(maxlen=4)
    frames, started, quiet, waited = [], False, 0, 0
    max_blocks = max(1, round(max_seconds / 0.1))
    wait_blocks = max(1, round(wait_seconds / 0.1))
    silence_blocks = max(1, round(silence_seconds / 0.1))
    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=block) as stream:
        for _ in range(max_blocks):
            data, _overflow = stream.read(block)
            amp = float(np.abs(data).mean())
            CURRENT_LEVEL = min(1.0, amp / 2500.0)
            loud = int(amp) > MIC_THRESHOLD
            if loud and not started:
                started = True
                frames.extend(preroll)
            if started:
                frames.append(data.copy())
                quiet = 0 if loud else quiet + 1
                if quiet >= silence_blocks:
                    break
            else:
                preroll.append(data.copy())
                waited += 1
                if waited >= wait_blocks:
                    CURRENT_LEVEL = 0.0
                    return ""
    CURRENT_LEVEL = 0.0
    if not frames:
        return ""
    return _transcribe(np.concatenate(frames).tobytes())


def _clean(text: str) -> str:
    return re.sub(r"[*_`#>|-]+", " ", text)[:450]


def speak_blocking(text: str) -> None:
    global CURRENT_LEVEL, _TTS_ENGINE, _SPEAKING
    with _TTS_LOCK:
        engine = None
        try:
            engine = _get_tts()
            _SPEAKING = True
            CURRENT_LEVEL = 0.55
            engine.setProperty("rate", 175)
            engine.say(_clean(text))
            engine.runAndWait()
        except Exception as exc:
            _TTS_ENGINE = None
            if engine is not None:
                try:
                    engine.stop()
                except Exception:
                    _LOGGER.warning("Unable to reset the failed text-to-speech engine", exc_info=True)
            raise RuntimeError(f"Text-to-speech playback failed: {exc}") from exc
        else:
            _TTS_ENGINE = None
            try:
                engine.stop()
            except Exception:
                _LOGGER.warning("Unable to release the text-to-speech engine", exc_info=True)
        finally:
            _SPEAKING = False
            CURRENT_LEVEL = 0.0


def _speak_async(text: str) -> None:
    try:
        speak_blocking(text)
    except Exception:
        _LOGGER.exception("Asynchronous text-to-speech playback failed")


def speak(text: str) -> None:
    threading.Thread(target=_speak_async, args=(text,), daemon=True).start()
