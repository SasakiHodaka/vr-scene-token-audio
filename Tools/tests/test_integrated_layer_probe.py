import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from compare_integrated_token_layers import project_through
from scene_token_integrated_receiver import process
from scene_token_detail_protocol import (apply_detail_response, fulfill_from_archive,
                                         make_detail_request)
from scene_token_integrated import tagged

FIXTURE = REPO / "docs/fixtures/integrated-layer-probe-v1/input/integrated.json"
SOURCE = REPO / "docs/fixtures/integrated-layer-probe-v1/input/source.json"


class IntegratedLayerProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.source = json.loads(SOURCE.read_text(encoding="utf-8"))

    def test_base_and_history_only_do_not_leak_speech_context(self):
        for count in (1, 2):
            projected = project_through(self.token, count)
            result = process(projected)
            self.assertIsNone(result["interpretation"]["fact"])
            self.assertNotEqual("inferred", result["interpretation"]["inferred_speech_target"]["status"])

    def test_situation_layer_enables_evidence_grounded_level_two_candidate(self):
        projected = project_through(self.token, 3)
        result = process(projected)
        fact = result["interpretation"]["fact"]
        candidate = result["support_candidate"]
        self.assertEqual(fact["part"], "magnetic-leg")
        self.assertEqual(fact["related_failure"]["target_id"], "board-slot")
        self.assertEqual(candidate["specificity_level"], 2)
        self.assertTrue(set(fact["evidence"]).issubset(candidate["evidence_ids"]))
        self.assertTrue(result["approval_required"])

    def test_explicit_detail_request_round_trip(self):
        base = project_through(self.token, 3)
        request = make_detail_request(base, ("events", "evidence"))
        response = fulfill_from_archive(request, {
            "session_id": self.source["session_id"],
            "sequence": self.source["sequence"], "source": self.source})
        enriched = apply_detail_response(base, request, response)
        result = process(enriched)
        self.assertEqual(enriched["layers"]["on_demand_detail"]["events"]["status"], "observed")
        self.assertEqual(enriched["layers"]["on_demand_detail"]["evidence"]["status"], "observed")
        self.assertEqual(result["support_candidate"]["specificity_level"], 2)
        self.assertTrue(result["approval_required"])

    def test_detail_response_for_another_token_is_rejected(self):
        base = project_through(self.token, 3)
        request = make_detail_request(base)
        response = fulfill_from_archive(request, {
            "session_id": self.source["session_id"],
            "sequence": self.source["sequence"], "source": self.source})
        response["sequence"] += 1
        with self.assertRaisesRegex(ValueError, "does not match"):
            apply_detail_response(base, request, response)

    def test_full_observation_projection_is_still_token_only(self):
        full = json.loads(json.dumps(self.token))
        full["layers"]["on_demand_detail"]["events"] = tagged(self.source["scene"]["events"])
        full["layers"]["on_demand_detail"]["evidence"] = tagged(
            {"speech": self.source["speech"], "f2": self.source["f2"]})
        full["layers"]["on_demand_detail"]["references"] = tagged(
            {"source_schema": self.source["schema"], "source_sequence": self.source["sequence"]})
        result = process(full)
        self.assertEqual(result["support_candidate"]["specificity_level"], 2)
        self.assertEqual(result["interpretation"]["fact"]["input_basis"], "integrated-token")


if __name__ == "__main__":
    unittest.main()
