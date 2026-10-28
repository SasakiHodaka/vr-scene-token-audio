import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_comparison import convert, repeated_speech_warnings

FIXTURE = Path(__file__).resolve().parents[2] / "docs/fixtures/scenario-design-v0.1.json"


class ComparisonExportTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_drafts_only_in_development_and_emergency_not_fabricated(self):
        before = copy.deepcopy(self.data)
        dev, research, skipped = convert(self.data, "test-source-hash")
        self.assertEqual(len(dev["cases"]), 8)
        self.assertEqual(research["cases"], [])
        self.assertEqual(len(skipped), 4)
        self.assertEqual(dev["scope"], "development")
        self.assertEqual(dev["sourceSha256"], "test-source-hash")
        self.assertEqual(self.data, before)

    def test_only_synthetic_reviewed_case_enters_research(self):
        case = self.data["scenarios"][0]
        case["events"][-1]["at_s"] = 2
        case["deadline"]["at_s"] = 2
        case["review"] = dict(status="reviewed", reviewer="synthetic-test", date="2026-10-28", rationale="Synthetic test only.")
        dev, research, _ = convert(self.data, "hash")
        self.assertEqual([c["scenarioId"] for c in research["cases"]], ["S01"])
        self.assertEqual(sum(c["evaluationApproved"] for c in dev["cases"]), 1)

    def test_labels_and_future_actions_do_not_enter_interpreter_input(self):
        dev, _, _ = convert(self.data, "hash")
        for case in dev["cases"]:
            observation = case["input"]
            self.assertFalse({"label", "requiredRecipients", "review", "deadline", "rationale"} & set(observation))
            self.assertNotIn("next_action", [e["id"] for e in observation["history"]])
        self.assertFalse(dev["cases"][7]["hasRequiredRecipients"])
        self.assertEqual(dev["cases"][7]["requiredRecipients"], [])

    def test_assignment_and_rework_commit_once(self):
        dev, _, _ = convert(self.data, "hash")
        reassigned = dev["cases"][5]["input"]
        self.assertEqual(next(p for p in reassigned["processes"] if p["id"] == "wiring")["assignee"], "C")
        self.assertEqual(len(reassigned["observedChanges"]), 1)
        rework = dev["cases"][4]["input"]
        self.assertEqual(next(p for p in rework["processes"] if p["id"] == "wiring")["state"], 3)
        self.assertEqual(next(p for p in rework["processes"] if p["id"] == "safety")["state"], 0)

    def test_future_state_change_is_not_visible_at_speech_time(self):
        # Valid source draft with a later, independent completion event.
        case = self.data["scenarios"][0]
        case["events"][1]["at_s"] = 5
        dev, _, _ = convert(self.data, "hash")
        observation = dev["cases"][0]["input"]
        self.assertEqual(observation["observedChanges"], [])
        self.assertEqual(next(p for p in observation["processes"] if p["id"] == "motors")["state"], 1)

    def test_changing_candidate_label_cannot_change_observation(self):
        first = convert(self.data, "hash")[0]["cases"][0]["input"]
        label = self.data["scenarios"][0]["label"]
        label["recipients"] = ["C"]
        label["actions"] = [dict(actor="C", description="Synthetic alternative use, not a data correction.")]
        second = convert(self.data, "hash")[0]["cases"][0]["input"]
        self.assertEqual(first, second)

    def test_source_wording_is_preserved_and_repetition_is_reported(self):
        dev, _, _ = convert(self.data, "hash")
        source = next(e for e in self.data["scenarios"][6]["events"] if e["id"] == "trigger")
        self.assertEqual(dev["cases"][6]["input"]["text"], source["text"])
        self.assertIn("S07", [w["scenario_id"] for w in repeated_speech_warnings(dev)])

    def test_structural_errors_prevent_export(self):
        self.data["scenarios"][0]["snapshot"]["motors"]["assignee"] = "unknown"
        with self.assertRaises(ValueError):
            convert(self.data, "hash")


if __name__ == "__main__":
    unittest.main()
