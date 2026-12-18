import json
from pathlib import Path
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from integrated_scenario_matrix import (build_legacy, build_token, evaluate,
                                         solve, _unpack)
from scene_token_detail_protocol import (apply_detail_response, fulfill_from_archive,
                                         make_detail_request)
from scene_token_integrated import validate_integrated

FIXTURE = ROOT / "docs/fixtures/integrated-scene-scenarios-dev-v3"


class IntegratedScenarioMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case_doc = json.loads((FIXTURE / "cases.json").read_text(encoding="utf-8"))
        cls.answers = json.loads((FIXTURE / "answers.json").read_text(encoding="utf-8"))
        cls.cases = {case["case_id"]: case for case in cls.case_doc["cases"]}

    def test_twelve_scenarios_are_covered_and_separate_from_gold(self):
        self.assertEqual(len(self.cases), 12)
        self.assertNotIn("answers", self.case_doc)
        self.assertEqual(set(self.cases), set(self.answers["cases"]))

    def test_all_integrated_layer_projections_obey_contract(self):
        for case in self.cases.values():
            for token in (build_token(case, history=False, situation=False),
                          build_token(case, situation=False), build_token(case),
                          build_token(case, detail=True)):
                self.assertIs(validate_integrated(token), token)

    def test_required_layer_strata_are_not_all_situation_layer(self):
        result = evaluate(self.case_doc["cases"], self.answers, repeats=3)
        self.assertEqual(result["B_base"]["correct_answers"], 2)
        self.assertEqual(result["C_base_history"]["correct_answers"], 5)
        self.assertEqual(result["D_situation"]["correct_answers"], 10)
        self.assertEqual(result["E_on_demand"]["correct_answers"], 11)
        self.assertEqual(result["F_all_observations"]["correct_answers"], 11)
        for row in result.values():
            self.assertEqual(row["unwarranted_assertion"], 0)
            self.assertEqual(row["inappropriate_abstention"], 0)

    def test_scoped_detail_query_returns_only_requested_event_fields(self):
        case = self.cases["S11"]
        token = build_token(case)
        request = make_detail_request(token, ("events",), query=case["query"]["detail_query"])
        archive = {"session_id": token["identity"]["session_id"], "sequence": 1,
                   "source": {"scene": {"events": case["layers"]["detail_events"]}, "speech": None, "f2": {}}}
        response = fulfill_from_archive(request, archive)
        events = response["fields"]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_id"], "S11/e6")
        self.assertEqual(set(events[0]), set(case["query"]["detail_query"]["fields"]))
        enriched = apply_detail_response(token, request, response)
        self.assertEqual(enriched["layers"]["on_demand_detail"]["events"]["status"], "observed")

    def test_all_observations_still_abstain_on_true_ambiguity(self):
        case = self.cases["S10"]
        for name, token in (("A", build_legacy(case)), ("B", build_token(case, history=False, situation=False)),
                            ("F", build_token(case, detail=True))):
            result = solve(case["query"], *(
                (token["scene"], token["f2"], token["situation"], token["event_archive"])
                if name == "A" else
                (token["layers"]["base"]["state"].get("value", {}), {},
                 {"speech": token["layers"]["situation_dependent"]["speech"].get("value")}
                 if token["layers"]["situation_dependent"]["speech"]["status"] == "observed" else {},
                 token["layers"]["on_demand_detail"]["events"].get("value", []))))
            self.assertIsNone(result["result"], name)

    def test_position_and_orientation_context_supports_concrete_correction(self):
        for case_id, expected in (("S03", {"status": "position_misaligned", "part_id": "magnetic-leg", "suggested_position_m": [0.36, 0.10, 0.20]}),
                                  ("S04", {"status": "orientation_misaligned", "part_id": "rotor-C", "suggested_yaw_deg": 90})):
            case = self.cases[case_id]
            token = build_token(case)
            base, history, situation, events = _unpack(token, "D_situation")
            result = solve(case["query"], base, history, situation, events)
            self.assertEqual(result["result"], expected)
            self.assertEqual(result["level"], 4)

    def test_legacy_and_full_observation_have_equal_normalized_facts(self):
        for case in self.cases.values():
            legacy = _unpack(build_legacy(case), "A_legacy_projection")
            full = _unpack(build_token(case, detail=True), "F_all_observations")
            normalize = lambda row: (row[0], {k:v for k,v in row[1].items() if v is not None and k != "coverage"},
                                     {k:v for k,v in row[2].items() if v is not None}, row[3])
            self.assertEqual(normalize(legacy), normalize(full), case["case_id"])


if __name__ == "__main__":
    unittest.main()
