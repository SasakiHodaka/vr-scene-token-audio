import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_quest_video_observations import evaluate


class QuestVideoObservationTest(unittest.TestCase):
    def setUp(self):
        self.records = [
            {"kind": "session_start", "session_id": "session", "clock_id": "clock",
             "execution_mode": "unity_runtime_unverified", "observed_at_s": 0},
            {"kind": "operation", "action": "grab", "object_id": "part", "observed_at_s": 3.01, "event_id": "grab"},
            {"kind": "operation", "action": "grab", "object_id": "part", "observed_at_s": 3.02, "event_id": "duplicate"},
            {"kind": "operation", "action": "detach", "object_id": "part", "observed_at_s": 8, "event_id": "out-of-scope"},
            {"kind": "session_end", "observed_at_s": 10},
        ]
        self.reference = {
            "schema": "quest-video-operations/1", "review_status": "reviewed", "blinded_to_token_outputs": True,
            "reviewer_id": "reviewer", "session_id": "session", "clock_id": "clock",
            "capture_minus_video_s": 1, "tolerance_s": .05, "alignment_basis": "fixture time marker",
            "review_windows": [{"start_video_s": 1, "end_video_s": 4}],
            "operations": [
                {"id": "a", "action": "grab", "object_id": "part", "video_s": 2},
                {"id": "b", "action": "release", "object_id": "part", "video_s": 3},
            ],
        }

    def test_matching_distinguishes_missing_unmatched_and_unreviewed_observations(self):
        result = evaluate(self.records, self.reference)
        self.assertEqual(result["matched"][0]["observation_id"], "grab")
        self.assertEqual(result["missing_annotation_ids"], ["b"])
        self.assertEqual(result["unmatched_observation_ids"], ["duplicate"])
        self.assertEqual(result["coverage"], .5)

    def test_unreviewed_or_wrong_clock_cannot_produce_a_score(self):
        for change in ({"review_status": "pending"}, {"clock_id": "other"}):
            with self.assertRaises(ValueError):
                evaluate(self.records, {**self.reference, **change})

    def test_runtime_label_does_not_override_a_persona_actor(self):
        self.records[1]["actor_id"] = "persona-learner"
        with self.assertRaises(ValueError):
            evaluate(self.records, self.reference)

    def test_clock_anchors_correct_drift(self):
        self.reference.update(capture_minus_video_s=None, tolerance_s=.005, clock_anchors=[
            {"video_s": 1, "capture_s": 2.005},
            {"video_s": 4, "capture_s": 5.020},
        ])
        result = evaluate(self.records, self.reference)
        self.assertEqual(result["matched"][0]["observation_id"], "grab")
        self.assertAlmostEqual(result["matched"][0]["delta_s"], 0)
        self.assertAlmostEqual(result["alignment"]["capture_seconds_per_video_second"], 1.005)

    def test_clock_anchors_reject_extrapolation_and_inconsistent_reference(self):
        self.reference.update(capture_minus_video_s=None, clock_anchors=[
            {"video_s": 1, "capture_s": 2},
            {"video_s": 3, "capture_s": 4},
        ])
        with self.assertRaises(ValueError):
            evaluate(self.records, self.reference)
        self.reference["clock_anchors"].extend([
            {"video_s": 3.5, "capture_s": 4.75},
            {"video_s": 4, "capture_s": 5},
        ])
        with self.assertRaises(ValueError):
            evaluate(self.records, self.reference)
