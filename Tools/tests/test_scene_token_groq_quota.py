import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_token_groq_quota import GroqQuota, LocalMinuteLimit
from scene_token_model_http import GROQ_MODEL, GROQ_URL, provider_options, request_json


class FakeResponse:
    status = 200
    headers = {"x-ratelimit-remaining-requests": "999", "x-ratelimit-remaining-tokens": "7000"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self, _):
        return b'{"model":"openai/gpt-oss-120b","usage":{"total_tokens":21},"choices":[{"message":{"content":"{\\"status\\":\\"ok\\"}"}}]}'


class GroqQuotaTest(unittest.TestCase):
    def test_provider_token_reset_is_waitable_but_rejection_still_blocks(self):
        with TemporaryDirectory() as folder:
            quota = GroqQuota(Path(folder) / "quota.sqlite", wait=True)
            headers = {"x-ratelimit-remaining-tokens": "5000", "x-ratelimit-reset-tokens": "18.15s"}
            with patch("scene_token_groq_quota.monotonic", return_value=100):
                quota.observe(headers, 200)
                with self.assertRaises(LocalMinuteLimit):
                    quota.reserve(6000, now=100)
            with patch("scene_token_groq_quota.monotonic", return_value=119):
                quota.reserve(6000, now=119)
                quota.observe(headers, 429)
            with patch("scene_token_groq_quota.monotonic", return_value=200):
                with self.assertRaisesRegex(ValueError, "allowance exhausted"):
                    quota.reserve(6000, now=200)

    def test_metered_responses_replace_the_reservation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "quota.sqlite"
            quota = GroqQuota(path)
            pending = quota.reserve(7000, now=100)
            quota.record_usage(pending, None)
            with self.assertRaisesRegex(ValueError, "60 seconds"):
                GroqQuota(path).reserve(6500, now=101)
            quota.record_usage(pending, 1500)
            GroqQuota(path).reserve(6500, now=102)

    def test_groq_key_is_validated_before_opening_the_quota_ledger(self):
        with TemporaryDirectory() as folder:
            ledger = Path(folder) / "quota.sqlite"
            with self.assertRaisesRegex(ValueError, "Authorization header"):
                provider_options(GROQ_URL, GROQ_MODEL, "dummy\u3000key", groq_free_ledger=ledger)
            self.assertFalse(ledger.exists())
            options = provider_options(GROQ_URL, GROQ_MODEL, "  dummy\u3000", groq_free_ledger=ledger)
            self.assertEqual(options["token"], "dummy")

    def test_reservations_survive_process_reopen_and_cover_rolling_limits(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "quota.sqlite"
            GroqQuota(path).reserve(7900, now=100.0)
            quota = GroqQuota(path)
            with self.assertRaisesRegex(ValueError, "60 seconds"):
                quota.reserve(101, now=159.0)
            quota.reserve(101, now=160.1)
            for i in range(1, 24):
                quota.reserve(8000, now=1000 + i * 61)
            with self.assertRaisesRegex(ValueError, "86400 seconds"):
                quota.reserve(8000, now=3000)

    def test_groq_and_ollama_send_their_own_parameters_and_stop_on_429(self):
        with TemporaryDirectory() as folder:
            options = provider_options(GROQ_URL, GROQ_MODEL, "dummy", groq_free_ledger=Path(folder) / "quota.sqlite")
            job = {"instruction": "Return JSON status."}
            with patch("scene_token_model_http.build_opener") as make_opener:
                opener = make_opener.return_value
                opener.open.return_value = FakeResponse()
                results = []
                self.assertEqual(request_json(job, GROQ_URL, GROQ_MODEL,
                                              record_response=results.append, **options), {"status": "ok"})
                wire = json.loads(opener.open.call_args.args[0].data)
                self.assertEqual(opener.open.call_args.args[0].get_header("User-agent"), "scene-token-research/1.0")
                self.assertEqual(wire["reasoning_effort"], "low")
                self.assertEqual(wire["max_completion_tokens"], 512)
                self.assertEqual(results[0]["usage"]["total_tokens"], 21)
                self.assertEqual(results[0]["http_request_body_bytes"], len(opener.open.call_args.args[0].data))
                self.assertEqual(results[0]["http_response_body_bytes"], len(FakeResponse().read(65537)))
                self.assertNotIn("Authorization", results[0])
                limited = HTTPError(GROQ_URL, 429, "limited", {}, None)
                self.addCleanup(limited.close)
                opener.open.side_effect = limited
                with self.assertRaises(HTTPError):
                    request_json(job, GROQ_URL, GROQ_MODEL, **options)
                with self.assertRaisesRegex(ValueError, "allowance exhausted"):
                    request_json(job, GROQ_URL, GROQ_MODEL, **options)
                self.assertEqual(opener.open.call_count, 2)
                opener.open.side_effect = None
                request_json(job, "http://127.0.0.1:11434/v1/chat/completions", "qwen3:4b",
                             token="dummy", ollama=True, max_completion_tokens=64)
                request = opener.open.call_args.args[0]
                self.assertNotIn("Authorization", request.headers)
                self.assertEqual(json.loads(request.data)["max_tokens"], 64)
