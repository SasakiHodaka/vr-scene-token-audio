from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluate_scene_token_retrieval import causal_inputs, run_case
from compare_matched_history_encodings import compare
from unity_observation_pipeline import load_json, read_observations


class RetrievalEvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-retrieval-holdout-v2"
        cls.records = read_observations(fixture / "observations.jsonl")
        cls.config = load_json((fixture / "config.json").read_bytes())
        cls.requests = {row["utterance_id"]: row for row in load_json((fixture / "requests.json").read_bytes())}
        cls.labels = {row["utterance_id"]: row for row in load_json((fixture / "labels.json").read_bytes())}

    def test_world_retrieval_uses_past_operations_without_exposing_labels(self):
        utterance = "past-rework"
        request, label = self.requests[utterance], self.labels[utterance]
        observed_inputs = []

        def model(job, log):
            log({})
            observed_inputs.append(job)
            observed = job["scene_token"]["observations"]
            self.assertTrue(all(row["observed_at_s"] <= 6.6 for row in observed))
            self.assertNotIn("required_root_groups", job)
            part = next(iter({row["object_id"] for row in observed if row.get("action") == "detach"}))
            return {"intent": "ask_operation_history", "part_id": part,
                    "evidence_ids": [job["transcript_evidence_id"], *(row["event_id"] for row in observed
                                      if row.get("action") in {"detach", "attach"})]}

        result = run_case(self.records, self.config, request, label, "world_query", model)
        self.assertTrue(result["scores"][0]["satisfies_annotated_root_groups"])
        altered = {**label, "target": "other", "required_root_groups": [["made-up"]]}
        run_case(self.records, self.config, request, altered, "world_query", model)
        self.assertEqual(*observed_inputs)

    def test_a_retracted_relation_cannot_ground_a_target(self):
        utterance = "new-reference"
        request, label = self.requests[utterance], self.labels[utterance]

        def model(job, log):
            log({})
            old = next(row for row in job["scene_token"]["relation_scope"] if row["status_at_boundary"] == "historical")
            return {"intent": "ask_orientation", "part_id": "drain-cap",
                    "evidence_ids": [job["transcript_evidence_id"], old["event_id"]]}

        result = run_case(self.records, self.config, request, label, "relation_index", model)
        self.assertEqual(result["scores"][0]["model_reason"], "invalid_model_evidence")
        self.assertTrue(result["measured_model_calls"][0]["rejected_relation_citation"])

    def test_rejects_question_marks_instead_of_japanese_before_model_calls(self):
        utterance = "past-rework"
        rows = [{**row, "evidence_note": "????"} if row.get("utterance_id") == utterance
                and row.get("action") == "speech_transcript" else row for row in self.records]
        with self.assertRaisesRegex(ValueError, "encoding"):
            causal_inputs(rows, self.requests[utterance])

    def test_stage_metrics_keep_audit_and_rules_separate(self):
        request, label = self.requests["past-rework"], self.labels["past-rework"]

        def audit(job, record):
            record({"audit_only": True})
            return {"intent": None, "part_id": None, "evidence_ids": []}

        measured = run_case(self.records, self.config, request, label, "fixed_count", audit)["stages"]
        self.assertEqual(measured["source"]["groups_present_in_capture"], 3)
        self.assertEqual(measured["composition"]["groups_supplied"], 1)
        self.assertIsNone(measured["interpretation"]["intent_matches"])
        self.assertFalse(measured["application"]["measured"])

        rules = run_case(self.records, self.config, request, label, "world_query", None)["stages"]
        self.assertEqual(rules["composition"]["groups_visible_to_judge"], 3)
        self.assertTrue(rules["interpretation"]["measured"])
        self.assertEqual(rules["interpretation"]["target_outcome"], "information_hold")

    def test_crossed_layouts_preserve_matched_evidence_and_scoring(self):
        request = self.requests["past-rework"]
        label = self.labels["past-rework"]
        comparisons = compare(self.records, [request], {(label["speaker_id"], label["utterance_id"]): label},
                              self.config, 4096)["rows"]
        for selection in ("unrestricted_archive", "world_query"):
            flat, windowed = [row for row in comparisons if row["selection"] == selection]
            self.assertEqual(flat["observations"], windowed["observations"])
            self.assertEqual(flat["groups_present"], windowed["groups_present"])
            self.assertEqual(flat["rules_score"], windowed["rules_score"])
        self.assertLess(comparisons[2]["observations"], comparisons[0]["observations"])
