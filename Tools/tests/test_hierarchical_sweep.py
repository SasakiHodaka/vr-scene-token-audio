import json
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import research_task_hierarchical_sweep as sweep


class HierarchicalSweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = TOOLS.parent / "docs/fixtures/order-ablation-development-v1"
        cls.cases = json.loads((data / "cases.json").read_text(encoding="utf-8"))
        cls.answers = json.loads((data / "answers.json").read_text(encoding="utf-8"))

    def test_frequency_endpoints_select_expected_information(self):
        none = sweep.summarize(self.cases, self.answers, 0)["results"]
        all_detail = sweep.summarize(self.cases, self.answers, 100)["results"]
        self.assertEqual(none["summary"]["accuracy"], 1.0)
        self.assertEqual(all_detail["summary"]["accuracy"], 0.0)
        self.assertEqual(all_detail["full"]["accuracy"], 1.0)
        self.assertEqual(all_detail["on_demand"]["accuracy"], 1.0)
        self.assertEqual(all_detail["adaptive"]["accuracy"], 1.0)
        self.assertEqual(all_detail["on_demand"]["successful_retrievals"], 100)
        self.assertEqual(all_detail["adaptive"]["extra_round_trips"], 0)

    def test_retrieval_failure_and_lateness_reduce_answerability(self):
        unavailable = sweep.summarize(self.cases, self.answers, 50, "unavailable")["results"]["on_demand"]
        late = sweep.summarize(self.cases, self.answers, 50, "late")["results"]["on_demand"]
        self.assertEqual(unavailable["accuracy"], 0.5)
        self.assertEqual(late["accuracy"], 0.5)
        self.assertEqual(unavailable["retrieval_requests"], 50)
        self.assertEqual(unavailable["successful_retrievals"], 0)
        self.assertEqual(late["extra_round_trips"], 100)

    def test_all_rates_are_present_in_ten_point_increments(self):
        self.assertEqual([sweep.summarize(self.cases, self.answers, p)["detail_query_percent"]
                          for p in range(0, 101, 10)], list(range(0, 101, 10)))


if __name__ == "__main__":
    unittest.main()
