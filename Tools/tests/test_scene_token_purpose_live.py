import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scene_token_projection_increment import apply_increment, fingerprint
from scene_token_purpose_live import events, hint_projection, position_increment
from unity_observation_pipeline import deliver, produce, read_observations


class PurposeLiveTest(unittest.TestCase):
    def test_position_increment_only_adds_the_requested_part_at_the_same_boundary(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v2/observations.jsonl"
        packet = produce(read_observations(fixture), {})
        full = deliver(packet, "F", 1)
        base = hint_projection(full)
        self.assertFalse(base["delivery"]["complete"])
        self.assertFalse(any(row["kind"] == "pose" for row in events(base)))
        self.assertTrue(any(row.get("action") == "speech_transcript" for row in events(base)))
        request = {"part": "bracket", "base": fingerprint(base)}
        restored = apply_increment(base, position_increment(full, base, request))
        self.assertEqual(restored, hint_projection(full, "bracket"))
        positions = [row["object_id"] for row in events(restored) if row["kind"] == "pose"]
        self.assertEqual(positions, ["bracket"])
        with self.assertRaisesRegex(ValueError, "current projection"):
            position_increment(full, base, {**request, "base": "stale"})
