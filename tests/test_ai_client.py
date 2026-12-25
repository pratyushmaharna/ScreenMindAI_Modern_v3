import json
import unittest
from unittest.mock import Mock, patch

import requests

from screenmind.ai_client import AIClient


def make_response(status_code: int, payload: dict) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps(payload).encode("utf-8")
    response.url = "https://example.test/"
    return response


class AIClientRetryTests(unittest.TestCase):
    def test_retries_transient_worker_502_and_returns_success(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            side_effect=[
                make_response(502, {"error": "all providers unavailable"}),
                make_response(
                    200,
                    {"choices": [{"message": {"content": "Try again shortly."}}]},
                ),
            ]
        )

        with (
            patch("screenmind.ai_client.MODELS", ["openrouter/free"]),
            patch("screenmind.ai_client.time.sleep") as sleep,
        ):
            reply = client.ask("system prompt", "hello")

        self.assertEqual(reply, "Try again shortly.")
        self.assertEqual(client._session.post.call_count, 2)
        sleep.assert_called_once_with(1.0)
        self.assertEqual(client.history[-1], {
            "role": "assistant",
            "content": "Try again shortly.",
        })

    def test_does_not_retry_non_transient_client_error(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            return_value=make_response(400, {"error": "invalid request"})
        )

        with (
            patch("screenmind.ai_client.MODELS", ["openrouter/free"]),
            patch("screenmind.ai_client.time.sleep") as sleep,
        ):
            with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
                client.ask("system prompt", "hello")

        self.assertEqual(client._session.post.call_count, 1)
        sleep.assert_not_called()

    def test_does_not_repeat_wrapped_free_tier_rate_limit(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            return_value=make_response(
                502,
                {
                    "error": "All OpenRouter attempts failed",
                    "details": [
                        {
                            "status": 429,
                            "error": (
                                '{"error":{"message":"Rate limit exceeded",'
                                '"metadata":{"limit_source":'
                                '"openrouter_free_tier_per_minute"}}}'
                            ),
                        }
                    ],
                },
            )
        )

        with (
            patch(
                "screenmind.ai_client.MODELS",
                ["openrouter/free", "nvidia/nemotron-3.5-super-vl:free"],
            ),
            patch("screenmind.ai_client.time.sleep") as sleep,
        ):
            with self.assertRaisesRegex(RuntimeError, "openrouter_free_tier_per_minute"):
                client.ask("system prompt", "hello")

        self.assertEqual(client._session.post.call_count, 1)
        sleep.assert_not_called()

    def test_free_tier_quota_uses_only_explicit_paid_fallback(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            side_effect=[
                make_response(
                    429,
                    {
                        "error": "Rate limit exceeded",
                        "limit_source": "openrouter_free_tier_per_minute",
                    },
                ),
                make_response(
                    200,
                    {"choices": [{"message": {"content": "Here is the answer."}}]},
                ),
            ]
        )
        models = [
            "openrouter/free",
            "nvidia/nemotron-3.5-super-vl:free",
            "google/gemma-4-31b-it:free",
            "openai/gpt-4.1-mini",
        ]

        with patch("screenmind.ai_client.MODELS", models):
            reply = client.ask("system prompt", "hello")

        self.assertEqual(reply, "Here is the answer.")
        sent_models = [
            call.kwargs["json"]["model"]
            for call in client._session.post.call_args_list
        ]
        self.assertEqual(sent_models, ["openrouter/free", "openai/gpt-4.1-mini"])

    def test_falls_back_to_next_model_after_upstream_provider_rate_limit(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            side_effect=[
                make_response(
                    502,
                    {
                        "error": "All OpenRouter attempts failed",
                        "details": [
                            {
                                "status": 429,
                                "error": json.dumps(
                                    {
                                        "error": {
                                            "code": 429,
                                            "metadata": {
                                                "limit_source": "upstream_provider_shared_pool",
                                            },
                                        }
                                    }
                                ),
                            }
                        ],
                    },
                ),
                make_response(
                    200,
                    {"choices": [{"message": {"content": "Opened it for you."}}]},
                ),
            ]
        )
        models = ["openrouter/free", "nvidia/nemotron-3.5-super-vl:free"]

        with (
            patch("screenmind.ai_client.MODELS", models),
            patch("screenmind.ai_client.time.sleep") as sleep,
        ):
            reply = client.ask("system prompt", "open requirements.txt")

        self.assertEqual(reply, "Opened it for you.")
        sent_models = [
            call.kwargs["json"]["model"]
            for call in client._session.post.call_args_list
        ]
        self.assertEqual(sent_models, models)
        sleep.assert_not_called()

    def test_exhausted_transient_retries_preserve_provider_error(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            return_value=make_response(
                502,
                {"error": "provider returned 503: screening unavailable"},
            )
        )

        with (
            patch("screenmind.ai_client.MODELS", ["openrouter/free"]),
            patch("screenmind.ai_client.time.sleep"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "provider returned 503: screening unavailable",
            ):
                client.ask("system prompt", "hello")

        self.assertEqual(client._session.post.call_count, 2)
        self.assertEqual(client.history, [])

    def test_reads_list_content_and_sends_a_non_streaming_request(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            return_value=make_response(
                200,
                {"choices": [{"message": {"content": [
                    {"type": "text", "text": "Use the Save button."},
                ]}}]},
            )
        )

        with patch("screenmind.ai_client.MODELS", ["openrouter/free"]):
            reply = client.ask("system prompt", "where do I save?")

        self.assertEqual(reply, "Use the Save button.")
        payload = client._session.post.call_args.kwargs["json"]
        self.assertEqual(payload["temperature"], 0.4)
        self.assertFalse(payload["stream"])
        self.assertNotIn("max_tokens", payload)

    def test_memory_prompt_keeps_file_body_out_of_later_turns(self) -> None:
        client = AIClient()
        client._session.post = Mock(
            side_effect=[
                make_response(200, {"choices": [{"message": {"content": "It parses JSON."}}]}),
                make_response(200, {"choices": [{"message": {"content": "Change line 2."}}]}),
            ]
        )

        with patch("screenmind.ai_client.MODELS", ["openrouter/free"]):
            client.ask(
                "system prompt",
                "Explain this.\n\n" + ("x" * 5000),
                memory_prompt="notes.py: Explain this.",
            )
            client.ask("system prompt", "How do I change it?")

        self.assertEqual(client.history[0]["content"], "notes.py: Explain this.")
        follow_up = client._session.post.call_args_list[1].kwargs["json"]["messages"]
        self.assertEqual(
            [message["content"] for message in follow_up],
            [
                "system prompt",
                "notes.py: Explain this.",
                "It parses JSON.",
                "How do I change it?",
            ],
        )


if __name__ == "__main__":
    unittest.main()
