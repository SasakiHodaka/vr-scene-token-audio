import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_usage_snapshot as usage


def event(sec, total, primary=2, end=12):
    return dict(type="event_msg", timestamp=f"2026-12-14T01:00:{sec:02d}Z",
                payload=dict(type="token_count", info=dict(total_token_usage=dict(
                    total_tokens=total, input_tokens=total, cached_input_tokens=0,
                    message="do not emit")), rate_limits=dict(
                        primary=dict(used_percent=primary, resets_at=end))))


class SnapshotTests(unittest.TestCase):
    def capture(self, events, since="2026-12-14T01:00:01Z"):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fake.jsonl"
            p.write_text("\n".join(json.dumps(e) for e in events) + '\n{"type":"token_count"', encoding="utf8")
            result = usage.snapshot(usage.samples(p), usage.iso(since))
            self.assertNotIn("do not emit", json.dumps(result))
            return result

    def test_delta_and_filter(self):
        report = self.capture([event(1, 10), event(2, 15, 3), event(3, 30) | {"type": "message"}])
        self.assertEqual(report["delta"]["total_token_usage"]["total_tokens"], 5)
        self.assertEqual(report["delta"]["used_percent"]["primary"], 1)
        self.assertIsNone(report["delta"]["used_percent"]["secondary"])

    def test_intermediate_reset(self):
        report = self.capture([event(1, 10, 3), event(2, 2, 1), event(3, 20, 10)])
        self.assertIsNone(report["delta"]["total_token_usage"]["total_tokens"])
        self.assertIsNone(report["delta"]["used_percent"]["primary"])

    def test_window_switch(self):
        report = self.capture([event(1, 2), event(2, 8, 4, end=20)])
        self.assertEqual(report["delta"]["total_token_usage"]["total_tokens"], 6)
        self.assertIsNone(report["delta"]["used_percent"]["primary"])

    def test_missing_baseline_or_no_new_event(self):
        for events in ([], [event(1, 5)], [event(2, 7)]):
            self.assertIsNone(self.capture(events)["delta"]["total_token_usage"]["total_tokens"])
        with self.assertRaises(ValueError):
            usage.iso("2026-01-01T01:00:00")

    def test_thread_filter(self):
        thread = "12345678-abcd-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)), patch.dict(
                os.environ, CODEX_THREAD_ID=thread):
            folder = Path(tmp)/".codex/sessions/2026/12/14"
            folder.mkdir(parents=True)
            (folder / f"rollout-first-{thread}.jsonl").write_text(json.dumps(event(1, 5)))
            (folder / "rollout-other.jsonl").write_text(json.dumps(event(1, 55)))
            report = usage.snapshot(usage.current_events())
            self.assertEqual(report["total_token_usage"]["total_tokens"], 5)
