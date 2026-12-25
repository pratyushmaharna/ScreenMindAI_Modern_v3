"""Fast hands-free real-time voice conversation & autonomous agent loop."""
from PySide6.QtCore import QThread, Signal

from . import voice
from .agent import DesktopAgent

STOP_WORDS = ("stop", "exit voice", "goodbye", "end conversation", "stop listening")
VOICE_SYSTEM = (
    "You are ScreenMind AI in live voice. "
    "Reply in one or two sentences that can be spoken aloud. "
    "No markdown, lists, or code fences. Answer the question directly."
)


class VoiceLoop(QThread):
    status = Signal(str)
    heard = Signal(str)
    reply = Signal(str)
    action_log = Signal(str)
    error = Signal(str)

    def __init__(self, ai, screen_allowed, agent_allowed, wake_word_only=None, wake_words=None) -> None:
        super().__init__()
        self.ai = ai
        self.agent = DesktopAgent(ai)
        self.screen_allowed = screen_allowed
        self.agent_allowed = agent_allowed
        self.wake_word_only = wake_word_only or (lambda: False)
        self.wake_words = wake_words or voice.DEFAULT_WAKE_WORDS
        self._active = True

    def stop(self) -> None:
        self._active = False
        voice.stop_speaking()

    def interrupt(self) -> None:
        voice.stop_speaking()
        self.status.emit("Interrupted")

    def run(self) -> None:
        while self._active:
            try:
                self.status.emit("Listening…")
                text = voice.listen_until_silence()
                if not self._active:
                    break
                if not text:
                    continue
                low = text.lower().strip(" .!?")
                if low in STOP_WORDS:
                    self.heard.emit(text)
                    self.status.emit("Voice session ended")
                    break
                if self.wake_word_only():
                    matched, stripped = voice.matches_wake_word(text, self.wake_words)
                    if not matched:
                        continue
                    text = stripped or "Hello"
                self.heard.emit(text)

                try:
                    if self.agent_allowed():
                        answer, logs = self.agent.run_command(
                            text,
                            screen_allowed=self.screen_allowed(),
                            status_cb=self.status.emit,
                        )
                        for log in logs:
                            self.action_log.emit(log)
                    else:
                        self.status.emit("Thinking…")
                        answer = self.ai.ask(
                            VOICE_SYSTEM,
                            text,
                            temperature=0.3,
                            max_tokens=160,
                        )
                except Exception as exc:
                    self.error.emit(str(exc))
                    continue

                self.reply.emit(answer)
                self.status.emit("Speaking…")
                try:
                    voice.speak_blocking(answer)
                except Exception as exc:
                    self.error.emit(str(exc))
            except Exception as exc:
                self.error.emit(str(exc))
                break
