import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "Tools"
sys.path.insert(0, str(TOOLS))

from integrated_scenario_matrix import build_token
from scene_token_interpreter import interpret_scene_token
from scene_token_integrated_receiver import process as receive_integrated


class SharedInterpreterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = ROOT / "docs/fixtures/integrated-scene-scenarios-holdout-v3/cases.json"
        cls.cases = {row["case_id"]: row for row in json.loads(fixture.read_text(encoding="utf-8"))["cases"]}

    def test_h13_position_relation_generates_grounded_translation_candidate(self):
        token = build_token(self.cases["H13"], history=True, situation=True, detail=True)
        result = receive_integrated(token)
        candidate = result["support_candidate"]
        self.assertEqual(candidate["status"], "candidate")
        self.assertEqual(candidate["specificity_level"], 4)
        self.assertEqual(candidate["part_id"], "gear-R")
        self.assertEqual(candidate["suggested_position_m"], [0.329, 0.2, 0.3])
        self.assertEqual(candidate["translation_to_target_m"], [0.025, 0.0, 0.0])
        self.assertEqual(candidate["cause_status"], "unconfirmed")
        self.assertIn("H13/position-rule-13", candidate["evidence_ids"])

    def test_shared_interpreter_never_receives_gold_label_or_case_id(self):
        token = build_token(self.cases["H13"], history=True, situation=True, detail=True)
        self.assertNotIn("case_id", token)
        self.assertNotIn("answer", token)
        self.assertEqual(interpret_scene_token(token)["sequence"], token["identity"]["sequence"])

    def test_old_repeated_failure_summary_without_current_trigger_does_not_emit_support(self):
        case = self.cases["H26"]
        result = interpret_scene_token(build_token(case, history=True, situation=False, detail=False))
        self.assertEqual(result["support_candidate"]["status"], "not_needed")
        self.assertEqual(result["support_decision"], "not_needed")
        self.assertEqual(len(result["derived"]["repeated_failures"]), 1)

    def test_full_token_exposes_common_understanding_for_all_existing_scene_families(self):
        expected = {
            "restore_pose": lambda row: row["understanding"]["current_state"]["parts"],
            "wrong_selection": lambda row: row["derived"]["selection_check"],
            "position_error": lambda row: row["derived"]["position_relations"],
            "orientation_error": lambda row: row["derived"]["orientation_relations"],
            "order_check": lambda row: row["understanding"]["operation_history"]["order"],
            "failure_count": lambda row: row["derived"]["repeated_failures"],
            "stall_check": lambda row: row["derived"]["idle_duration_s"],
            "speech_target": lambda row: row["inferred_speech_target"],
            "speech_target_conflict": lambda row: row["derived"]["speech_target_relation"],
            "past_operation": lambda row: row["understanding"]["operation_history"]["detail_events"],
            "support_result": lambda row: row["derived"]["support_outcome"],
        }
        for case in self.cases.values():
            token = build_token(case, history=True, situation=True, detail=True)
            interpreted = interpret_scene_token(token)
            with self.subTest(scenario=case["scenario"]):
                self.assertIsNotNone(expected[case["query"]["kind"]](interpreted))
        ambiguous = next(case for case in self.cases.values()
                         if case["query"]["kind"] == "speech_target"
                         and case["layers"]["situation"].get("speech", {}).get("ambiguous"))
        self.assertEqual(interpret_scene_token(build_token(ambiguous))["inferred_speech_target"]["status"],
                         "abstained")


if __name__ == "__main__":
    unittest.main()
