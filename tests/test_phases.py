import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from screenmind import voice
from screenmind.agent import DesktopAgent
from screenmind.ai_client import AIClient
from screenmind.capture import extract_error_lines
from screenmind.memory import (
    ChatHistoryStore,
    MemoryStore,
    is_private_window,
    redact_sensitive_text,
    search_files,
)
from screenmind.modes import system_for


class PhaseFeaturesTests(unittest.TestCase):
    def test_phase2_error_line_extraction(self) -> None:
        ocr = "Line 1 ok\nTraceback (most recent call last):\nValueError: bad input\nDone"
        lines = extract_error_lines(ocr)
        self.assertEqual(len(lines), 2)
        self.assertIn("ValueError: bad input", lines[1])

    def test_phase3_wake_word_matching_and_stop_speaking(self) -> None:
        matched, cmd = voice.matches_wake_word("Hey ScreenMind, open chrome")
        self.assertTrue(matched)
        self.assertEqual(cmd, "open chrome")

        no_match, raw = voice.matches_wake_word("what time is it")
        self.assertFalse(no_match)
        self.assertEqual(raw, "what time is it")

        voice.stop_speaking()
        self.assertFalse(voice.is_speaking())

    def test_phase4_confirmation_and_undo(self) -> None:
        ai = Mock()
        agent = DesktopAgent(ai)
        reply, logs = agent.run_command(
            "send hello to Pritam",
            confirm_cb=lambda _msg: False,
        )
        self.assertIn("cancelled", reply.lower())
        self.assertEqual(logs, ["Cancelled before execution"])

        agent.undo_stack.append({"type": "type_text", "text": "abc"})
        with patch("screenmind.agent.pyautogui.hotkey") as hotkey:
            undo_msg = agent.undo_last()
        hotkey.assert_called_once_with("ctrl", "z")
        self.assertIn("undo", undo_msg.lower())

        with tempfile.TemporaryDirectory() as tmp:
            with patch("pathlib.Path.home", return_value=Path(tmp)):
                (Path(tmp) / "Desktop").mkdir()
                f_reply, f_logs = agent.run_command("CREATE A FOLDER ON MY DESKTOP SCREEN")
                self.assertIn("Created folder", f_reply)
                self.assertTrue((Path(tmp) / "Desktop" / "New Folder").is_dir())
                self.assertTrue(any("Created folder:" in l for l in f_logs))

    def test_phase5_writing_mode_prompt(self) -> None:
        sys_prompt = system_for("Writing / Editing")
        self.assertIn("writing assistant", sys_prompt.lower())

    def test_phase6_memory_history_and_file_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mem = MemoryStore(Path(tmp) / "mem.json")
            mem.add("My favorite editor is VS Code")
            self.assertEqual(mem.search("editor"), ["My favorite editor is VS Code"])
            self.assertEqual(mem.forget("editor"), 1)

            hist = ChatHistoryStore(Path(tmp) / "hist.json")
            hist.upsert("s1", "First chat", [("user", "hi"), ("ai", "hello")])
            self.assertEqual(len(hist.sessions), 1)
            hist.delete("s1")
            self.assertEqual(len(hist.sessions), 0)

        hits = search_files("ai_client")
        self.assertTrue(any("ai_client.py" in h for h in hits))

    def test_phase7_routing_metrics_and_privacy(self) -> None:
        redacted = redact_sensitive_text("key sk-abcdefghijklmnopqrstuv and me@example.com")
        self.assertNotIn("sk-abcdefghijklmnopqrstuv", redacted)
        self.assertNotIn("me@example.com", redacted)
        self.assertTrue(is_private_window("1Password - Vault"))
        self.assertFalse(is_private_window("main.py - Visual Studio Code"))

        models = ["openrouter/free", "nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free"]
        vision_order = AIClient.select_models(models, "Vision", has_image=True)
        self.assertEqual(vision_order[0], "nvidia/nemotron-3.5-super-vl:free")

        client = AIClient()
        ok_resp = Mock()
        ok_resp.raise_for_status = Mock()
        ok_resp.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        client._session.post = Mock(return_value=ok_resp)
        with patch("screenmind.ai_client.MODELS", ["openrouter/free"]):
            client.ask("sys", "hello")
        metrics = client.get_metrics()
        self.assertEqual(metrics["total_requests"], 1)
        self.assertEqual(metrics["successes"], 1)
        self.assertEqual(metrics["last_model"], "openrouter/free")


if __name__ == "__main__":
    unittest.main()
