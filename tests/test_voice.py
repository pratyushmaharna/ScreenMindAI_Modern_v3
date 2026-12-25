import unittest
from unittest.mock import Mock, patch

from screenmind import voice


class VoiceOutputTests(unittest.TestCase):
    def test_completed_speech_releases_engine_for_next_utterance(self) -> None:
        engine = Mock()

        with (
            patch.object(voice, "_TTS_ENGINE", None),
            patch.object(voice, "_get_tts", return_value=engine),
        ):
            voice.speak_blocking("A test sentence.")
            self.assertIsNone(voice._TTS_ENGINE)

        engine.say.assert_called_once_with("A test sentence.")
        engine.runAndWait.assert_called_once_with()
        engine.stop.assert_called_once_with()
        self.assertEqual(voice.CURRENT_LEVEL, 0.0)

    def test_speech_errors_are_reported_and_failed_engine_is_reset(self) -> None:
        engine = Mock()
        engine.runAndWait.side_effect = OSError("audio device unavailable")

        with (
            patch.object(voice, "_TTS_ENGINE", None),
            patch.object(voice, "_get_tts", return_value=engine),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Text-to-speech playback failed: audio device unavailable",
            ):
                voice.speak_blocking("A test sentence.")

            self.assertIsNone(voice._TTS_ENGINE)

        self.assertEqual(voice.CURRENT_LEVEL, 0.0)
        engine.stop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
