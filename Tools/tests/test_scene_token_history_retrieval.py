from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from compare_scene_token_history_retrieval import compare_request, scope_relation
from unity_observation_pipeline import load_json, produce, read_observations


FIXTURES = Path(__file__).resolve().parents[2] / "docs/fixtures"


class HistoryRetrievalTest(unittest.TestCase):
    def compare(self, fixture, request, config=False):
        folder = FIXTURES / fixture
        settings = load_json((folder / "config.json").read_bytes()) if config else {}
        packet = produce(read_observations(folder / "observations.jsonl"), settings)
        result = compare_request(packet, request, seconds=1, count=2)
        return result, {row["mode"]: row for row in result["comparisons"]}

    def test_reattachment_restores_past_events_for_the_requested_object(self):
        _, rows = self.compare("semantic-operation-history-v1", {
            "id": "reattach", "at_s": 4, "query": {"kind": "reattachments", "object": "coupler"},
            "required_ids": ["history/4", "history/5"],
        })
        self.assertEqual(rows["fixed_time"]["retained_ids"], [])
        self.assertEqual(rows["world_query"]["retained_ids"], ["history/4", "history/5"])
        self.assertEqual(rows["world_query"]["observations"], 2)
        self.assertEqual(rows["object_history"]["observations"], 4)
        self.assertEqual(rows["attachment_events"]["observations"], 3)

    def test_reference_is_scoped_to_utterance_and_retraction_is_not_active(self):
        for utterance, boundary, root, status in (("reference", 6, "fit/31", "active"),
                                                   ("withdrawn", 13, "fit/58", "retracted")):
            with self.subTest(utterance=utterance):
                _, rows = self.compare("semantic-grounding-v2", {
                    "id": utterance, "at_s": boundary, "query": {"kind": "speech_part", "speech": utterance},
                    "required_ids": [root],
                }, config=True)
                scope, = rows["world_query"]["relation_scope"]
                self.assertEqual((scope["event_id"], scope["subject_id"], scope["status_at_boundary"]),
                                 (root, utterance, status))
                self.assertEqual(scope["current_utterance_relation"], status == "active")

    def test_wrong_utterance_and_expired_relation_are_excluded_as_current(self):
        event = {"event_id": "scope/1", "relation_id": "r", "observed_at_s": 1,
                 "subject_id": "original", "relation_kind": "refers_to_part"}
        snapshot = {"relations": {"r": {"evidence_id": "scope/1", "valid_until_s": 3, "retracted": False}}}
        self.assertFalse(scope_relation(event, snapshot, 2, "another")["current_utterance_relation"])
        expired = scope_relation(event, snapshot, 3, "original")
        self.assertEqual(expired["status_at_boundary"], "expired")
        self.assertFalse(expired["current_utterance_relation"])

    def test_gap_prevents_world_model_history_claim(self):
        result, rows = self.compare("semantic-operation-history-v1", {
            "id": "gap", "at_s": 12, "query": {"kind": "history"}, "required_ids": [],
        })
        self.assertEqual(result["world_result_for_audit"]["status"], "unavailable")
        self.assertEqual(rows["world_query"]["observations"], 0)
