import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_composition_contract import pipeline
from compare_scene_selection import pack_frames, synthetic_observation
from import_scene_review import reconcile


class CompositionContractTests(unittest.TestCase):
    def test_prior_table_supplies_a_second_policy_and_rejects_obsolete_fetch(self):
        request = dict(purpose="recover", work="inspection", role="novice", phase="during",
                       version=2, root_required=False, joining=False, deadline=2, reference_budget=1)
        token = pack_frames([synthetic_observation("test", {"operation": "attach", "process_state": "completed"})], {})[0]
        fetch = {"available": True, "ticks": 1}
        self.assertEqual(pipeline(token, request, "B", "trace_A", fetch)[0], "hold")
        self.assertEqual(pipeline(token, request, "B", "contract", fetch)[0], "verify")
        self.assertEqual(pipeline(token, request, "B", "contract", dict(fetch, old=True))[0], "hold")

    def test_empty_review_and_returned_mismatch_are_distinguished(self):
        key = [{"review_id": "x", "expected": "[1, 2]"}]
        self.assertEqual(reconcile([{"review_id": "x", "annotator": None}], key)["submitted"], 0)
        answer = {"review_id": "x", "annotator": "test", "expected_value": "[1, 3]",
                  "candidate_correct": "no", "hold_appropriate": "na"}
        result = reconcile([answer], key)
        self.assertEqual(result["comparable"], 1)
        self.assertEqual(len(result["disagreements"]), 1)
