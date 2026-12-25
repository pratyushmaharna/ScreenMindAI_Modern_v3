import unittest
from unittest.mock import patch

from screenmind.voice_chat import VoiceLoop


class FailingThenSuccessAI:
    def __init__(self) -> None:
        self.calls = 0

    def ask(self, _system: str, _prompt: str, **_kwargs) -> str:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("AI request failed: upstream unavailable")
        return "The follow-up reply."


class SuccessfulAI:
    def ask(self, _system: str, _prompt: str, **_kwargs) -> str:
        return "A spoken reply."


class VoiceLoopRecoveryTests(unittest.TestCase):
    def test_request_failure_does_not_end_live_voice_session(self) -> None:
        ai = FailingThenSuccessAI()
        loop = VoiceLoop(ai, lambda: True, lambda: False)
        errors: list[str] = []
        replies: list[str] = []
        loop.error.connect(errors.append)
        loop.reply.connect(replies.append)

        with (
            patch(
                "screenmind.voice_chat.voice.listen_until_silence",
                side_effect=["first question", "follow-up", "stop"],
            ) as listen,
            patch("screenmind.voice_chat.voice.speak_blocking"),
        ):
            loop.run()

        self.assertEqual(errors, ["AI request failed: upstream unavailable"])
        self.assertEqual(replies, ["The follow-up reply."])
        self.assertEqual(listen.call_count, 3)

    def test_playback_failure_is_reported_without_ending_voice_session(self) -> None:
        loop = VoiceLoop(SuccessfulAI(), lambda: True, lambda: False)
        errors: list[str] = []
        replies: list[str] = []
        loop.error.connect(errors.append)
        loop.reply.connect(replies.append)

        with (
            patch(
                "screenmind.voice_chat.voice.listen_until_silence",
                side_effect=["first question", "follow-up", "stop"],
            ) as listen,
            patch(
                "screenmind.voice_chat.voice.speak_blocking",
                side_effect=[RuntimeError("audio device unavailable"), None],
            ),
        ):
            loop.run()

        self.assertEqual(replies, ["A spoken reply.", "A spoken reply."])
        self.assertEqual(
            errors,
            ["audio device unavailable"],
        )
        self.assertEqual(listen.call_count, 3)


if __name__ == "__main__":
    unittest.main()
