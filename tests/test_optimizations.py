import unittest
from unittest.mock import Mock, patch

from PIL import Image

from screenmind.agent import _heuristic_plan, _needs_screen_context
from screenmind.ai_client import AIClient, CONNECT_TIMEOUT_SECONDS
from screenmind.capture import to_data_url
from screenmind.config import MAX_IMAGE_SIDE, REQUEST_TIMEOUT


class OptimizationTests(unittest.TestCase):
    def test_heuristic_plan_matches_open_app_and_google_search(self) -> None:
        app_plan = _heuristic_plan("open vs code")
        self.assertIsNotNone(app_plan)
        self.assertEqual(app_plan["actions"], [{"type": "open_app", "app": "vscode"}])

        web_plan = _heuristic_plan("search google for python asyncio")
        self.assertIsNotNone(web_plan)
        self.assertEqual(
            web_plan["actions"],
            [{"type": "web_search", "query": "python asyncio"}],
        )

        weather_plan = _heuristic_plan("WHAT IS THE WEATHER IN BBSR NOW")
        self.assertIsNotNone(weather_plan)
        self.assertEqual(
            weather_plan["actions"],
            [{"type": "web_search", "query": "WHAT IS THE WEATHER IN BBSR NOW"}],
        )

    def test_to_data_url_resizes_large_image_without_mutating_source(self) -> None:
        img = Image.new("RGB", (MAX_IMAGE_SIDE * 2, MAX_IMAGE_SIDE), color=(255, 0, 0))
        url = to_data_url(img)
        self.assertTrue(url.startswith("data:image/jpeg;base64,"))
        self.assertEqual(img.size, (MAX_IMAGE_SIDE * 2, MAX_IMAGE_SIDE))

    def test_ai_client_uses_separate_connect_and_read_timeouts(self) -> None:
        client = AIClient()
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": "ok"}}]
        }
        client._session.post = Mock(return_value=response)

        with patch("screenmind.ai_client.MODELS", ["openrouter/free"]):
            reply = client.ask("sys", "hi")

        self.assertEqual(reply, "ok")
        connect_t, read_t = client._session.post.call_args.kwargs["timeout"]
        self.assertEqual(connect_t, CONNECT_TIMEOUT_SECONDS)
        self.assertGreater(read_t, 0.0)
        self.assertLessEqual(read_t, float(REQUEST_TIMEOUT))

    def test_task_model_router_prefers_free_specialists(self) -> None:
        models = [
            "openrouter/free",
            "recursive/flint-v1.1:free",
            "google/gemma-4-31b-it:free",
            "nvidia/nemotron-3.5-super-vl:free",
        ]
        coding = AIClient.select_models(models, task_text="Fix and refactor this Python code")
        vision = AIClient.select_models(models, has_image=True, task_text="What is selected?")
        general = AIClient.select_models(models, task_text="Explain what a dictionary is")

        self.assertEqual(coding[0], "recursive/flint-v1.1:free")
        self.assertEqual(vision[0], "nvidia/nemotron-3.5-super-vl:free")
        self.assertEqual(general[0], "openrouter/free")
        self.assertTrue(all(model == "openrouter/free" or model.endswith(":free") for model in coding + vision + general))

    def test_needs_screen_context_skips_general_text_queries(self) -> None:
        self.assertFalse(_needs_screen_context("WHAT IS THE WEATHER IN BBSR NOW"))
        self.assertFalse(_needs_screen_context("explain python decorators"))
        self.assertTrue(_needs_screen_context("what is on my screen"))
        self.assertTrue(_needs_screen_context("click the send button"))

    def test_ai_client_enforces_total_timeout_deadline(self) -> None:
        client = AIClient()
        client._session.post = Mock()

        with (
            patch("screenmind.ai_client.MODELS", ["openrouter/free", "google/gemma-4-31b-it:free"]),
            patch("screenmind.ai_client.TOTAL_TIMEOUT_SECONDS", 0.5),
        ):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                client.ask("sys", "hi")

        client._session.post.assert_not_called()

    def test_timeout_falls_back_immediately_to_next_model(self) -> None:
        import requests as req

        client = AIClient()
        ok_resp = Mock()
        ok_resp.raise_for_status = Mock()
        ok_resp.json.return_value = {"choices": [{"message": {"content": "fallback ok"}}]}
        client._session.post = Mock(side_effect=[req.Timeout("read timed out"), ok_resp])

        with (
            patch("screenmind.ai_client.MODELS", ["openrouter/free", "google/gemma-4-31b-it:free"]),
            patch("screenmind.ai_client.time.sleep") as sleep,
        ):
            reply = client.ask("sys", "hi")

        self.assertEqual(reply, "fallback ok")
        self.assertEqual(client._session.post.call_count, 2)
        sleep.assert_not_called()

    def test_vision_timeout_uses_larger_budget_and_falls_back(self) -> None:
        import requests as req

        client = AIClient()
        ok_resp = Mock()
        ok_resp.raise_for_status = Mock()
        ok_resp.json.return_value = {"choices": [{"message": {"content": "vision ok"}}]}
        client._session.post = Mock(side_effect=[req.Timeout("slow vision model"), ok_resp])

        with (
            patch("screenmind.ai_client.MODELS", ["model-a", "model-b"]),
            patch("screenmind.ai_client.VISION_REQUEST_TIMEOUT", 30),
            patch("screenmind.ai_client.VISION_TOTAL_TIMEOUT_SECONDS", 75),
        ):
            reply = client.ask("sys", "identify this item", image_data_url="data:image/jpeg;base64,AA==")

        self.assertEqual(reply, "vision ok")
        self.assertEqual(client._session.post.call_count, 2)
        self.assertEqual(client._session.post.call_args_list[0].kwargs["timeout"], (5.0, 30.0))

    def test_youtube_play_and_multi_step_heuristics(self) -> None:
        yt_generic = _heuristic_plan("PLAY A VIDEO ON YOUTUBE")
        self.assertIsNotNone(yt_generic)
        self.assertEqual(yt_generic["actions"][0]["type"], "youtube_play")

        yt_specific = _heuristic_plan("play lofi hip hop on youtube")
        self.assertIsNotNone(yt_specific)
        self.assertEqual(yt_specific["actions"], [{"type": "youtube_play", "query": "lofi hip hop"}])

        wa_write = _heuristic_plan("write a message to Pritam saying hello")
        self.assertIsNotNone(wa_write)
        self.assertEqual(
            wa_write["actions"],
            [{"type": "whatsapp_send", "contact": "Pritam", "message": "hello"}],
        )

        np_write = _heuristic_plan("open notepad and write hello world")
        self.assertIsNotNone(np_write)
        self.assertEqual(
            np_write["actions"],
            [{"type": "open_app", "app": "notepad"}, {"type": "type_text", "text": "hello world"}],
        )

        word_write = _heuristic_plan("open word and write meeting notes")
        self.assertIsNotNone(word_write)
        self.assertEqual(
            word_write["actions"],
            [{"type": "open_app", "app": "word"}, {"type": "type_text", "text": "meeting notes"}],
        )

        any_app = _heuristic_plan("open discord")
        self.assertIsNotNone(any_app)
        self.assertEqual(any_app["actions"], [{"type": "open_app", "app": "discord"}])


if __name__ == "__main__":
    unittest.main()
