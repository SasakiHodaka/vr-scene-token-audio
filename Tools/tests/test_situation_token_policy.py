import json
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import situation_token_policy as policy
import research_task_situation_adaptation as experiment


class SituationTokenPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = TOOLS.parent / "docs/fixtures/situation-adaptation-holdout-v1"
        cls.cases = json.loads((data / "cases.json").read_text(encoding="utf-8"))
        cls.answers = json.loads((data / "answers.json").read_text(encoding="utf-8"))

    def test_policy_uses_events_and_not_query_or_gold(self):
        routine = self.cases[0]
        risk = self.cases[3]
        self.assertEqual(policy.select_layout(routine["events"]), "summary")
        self.assertEqual(policy.select_layout(risk["events"]), "full")
        self.assertNotIn("query", policy.inspect_observations(risk["events"]))
        self.assertNotIn("answer", policy.inspect_observations(risk["events"]))

    def test_e_and_f_results_cover_omission_and_fetch_tradeoff(self):
        result = experiment.evaluate(self.cases, self.answers, "available")
        totals, selection = result["totals"], result["selection"]
        self.assertEqual(totals["B_summary"]["accuracy"], 0.5)
        self.assertEqual(totals["E_situation"]["correct"], 21)
        self.assertEqual(totals["F_situation_fetch"]["accuracy"], 1.0)
        self.assertEqual(totals["C_on_demand"]["retrieval_requests"], 12)
        self.assertEqual(totals["F_situation_fetch"]["retrieval_requests"], 3)
        self.assertEqual(selection["detail_query_selection_recall"], 0.75)
        self.assertEqual(selection["basic_query_overselection_rate"], 0.75)

    def test_situation_prefetch_reduces_retrieval_failure_damage(self):
        c = experiment.evaluate(self.cases, self.answers, "unavailable")["totals"]
        self.assertEqual(c["C_on_demand"]["accuracy"], 0.5)
        self.assertEqual(c["F_situation_fetch"]["accuracy"], 0.875)
        late = experiment.evaluate(self.cases, self.answers, "late")["totals"]
        self.assertEqual(late["F_situation_fetch"]["accuracy"], 0.875)

    def test_item_selected_history_keeps_only_incident_fields(self):
        events = [dict(event) for event in self.cases[3]["events"]]
        next(event for event in events if event.get("kind") == "rejected")["reason"] = "misaligned"
        records = policy.select_detail_records(events)
        self.assertTrue(all("source" not in record and "unrelated_metadata" not in record
                            for record in records))
        self.assertTrue(any(record.get("kind") == "rejected" and record.get("action") == "reject"
                            and record.get("reason") == "misaligned"
                            for record in records))
        self.assertTrue(any(record.get("kind") == "operation" and record.get("sequence") == 1
                            for record in records))

    def test_f2_improves_on_the_separate_synthetic_holdout(self):
        data = TOOLS.parent / "docs/fixtures/situation-adaptation-holdout-v2"
        cases = json.loads((data / "cases.json").read_text(encoding="utf-8"))
        answers = json.loads((data / "answers.json").read_text(encoding="utf-8"))
        result = experiment.evaluate(cases, answers)
        totals = result["totals"]
        self.assertLess(totals["F2_item_fetch"]["bytes"], totals["F_situation_fetch"]["bytes"])
        self.assertEqual(totals["F2_item_fetch"]["accuracy"], 1.0)
        self.assertEqual(totals["F2_item_fetch"]["retrieval_requests"], 0)
        failed = experiment.evaluate(cases, answers, "unavailable")["totals"]["F2_item_fetch"]
        self.assertEqual(failed["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
