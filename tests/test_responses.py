import unittest

from screenmind.agent import conversation_reply
from screenmind.modes import extract_json_object, parse_guide, system_for


class ResponseShapingTests(unittest.TestCase):
    def test_extracts_fenced_json_without_swallowing_later_braces(self) -> None:
        raw = """```json
{"summary": "Open the file", "steps": [{"text": "Click {src}", "x": 12, "y": 40}]}
```
Ignore {this}."""

        summary, steps = parse_guide(raw)

        self.assertEqual(summary, "Open the file")
        self.assertEqual(steps[0]["text"], "Click {src}")

    def test_broken_planner_json_is_not_shown_as_the_answer(self) -> None:
        reply = conversation_reply('{"is_action": false, "spoken_reply": ', None)
        self.assertNotIn("is_action", reply)

    def test_spoken_reply_is_preferred_over_the_raw_plan(self) -> None:
        raw = '{"is_action": false, "spoken_reply": "The button is at the top right.", "actions": []}'
        plan = extract_json_object(raw)
        self.assertEqual(
            conversation_reply(raw, plan),
            "The button is at the top right.",
        )

    def test_auto_mode_uses_a_code_prompt_for_source_files(self) -> None:
        coding = system_for("Auto-detect", "app.py")
        general = system_for("Auto-detect", "notes.txt")
        self.assertIn("senior engineer", coding)
        self.assertNotIn("senior engineer", general)


if __name__ == "__main__":
    unittest.main()
