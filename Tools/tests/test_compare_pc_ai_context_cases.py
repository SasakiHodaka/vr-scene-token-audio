import json
import tempfile
import unittest
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import compare_pc_ai_context_cases as comparison


ROOT = Path(__file__).resolve().parents[2]
CASE_FILE = ROOT / "docs/fixtures/integrated-scene-scenarios-dev-v2/cases.json"
ANSWER_FILE = ROOT / "docs/fixtures/integrated-scene-scenarios-dev-v2/answers.json"


class ComparePcAiContextCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(CASE_FILE.read_text(encoding="utf-8"))["cases"]

    def test_all_12_development_cases_have_same_six_projections(self):
        self.assertEqual(len(self.cases), 12)
        for case in self.cases:
            for _, _, rank in comparison.CONDITIONS:
                projected = comparison.project_observations(case, rank)
                self.assertFalse({"case_id", "scenario", "query", "gold", "answers"} & projected.keys())

    def test_speech_only_projection_contains_no_other_layer(self):
        case = next(row for row in self.cases if row["case_id"] == "S08")
        self.assertEqual(comparison.project_observations(case, 0),
                         {"speech": case["layers"]["situation"]["speech"]})

    def test_progressive_projection_adds_only_authorized_layers(self):
        case = next(row for row in self.cases if row["case_id"] == "S03")
        self.assertEqual(set(comparison.project_observations(case, 1)), {"base"})
        self.assertEqual(set(comparison.project_observations(case, 2)), {"base", "history_summary"})
        self.assertEqual(set(comparison.project_observations(case, 3)),
                         {"base", "history_summary", "situation_dependent"})
        self.assertEqual(set(comparison.project_observations(case, 4)),
                         {"base", "history_summary", "situation_dependent", "on_demand_detail"})

    def test_ai4_and_ai5_match_when_fixture_has_no_extra_observations(self):
        for case in self.cases:
            self.assertEqual(comparison.project_observations(case, 4),
                             comparison.project_observations(case, 5))

    def test_spatial_mismatch_is_not_scored_as_a_known_cause(self):
        answers = json.loads(ANSWER_FILE.read_text(encoding="utf-8"))["cases"]
        expected = comparison._expected(answers["S03"])
        self.assertEqual(expected["cause"], "unknown")
        self.assertEqual(expected["problem"], "position_misaligned")
        self.assertEqual(expected["action"], "give_grounded_guidance")

    def test_ambiguous_case_requires_abstention(self):
        answers = json.loads(ANSWER_FILE.read_text(encoding="utf-8"))["cases"]
        self.assertEqual(comparison._expected(answers["S10"])["action"], "abstain")

    def test_dry_run_generates_72_requests_without_calling_model_or_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "run.json"
            result = comparison.run(CASE_FILE, ANSWER_FILE, output, repeats=1, dry_run=True)
            self.assertEqual(result["request_count"], 0)
            self.assertEqual(len(result["results"]), 72)
            self.assertFalse(output.exists())
            self.assertTrue(all(row.get("dry_run") for row in result["results"]))


if __name__ == "__main__":
    unittest.main()
