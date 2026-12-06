import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_context_representations import answer, evaluate, statistics


class ContextRepresentationsTests(unittest.TestCase):
    def test_total_failures_cannot_replace_consecutive_failures(self):
        streak = statistics("operation", {"outcomes": ["failure", "success", "failure", "failure", "failure"]})
        intermittent = statistics("operation", {"outcomes": ["failure", "failure", "failure", "success", "failure"]})
        self.assertEqual(streak["failures"], intermittent["failures"])
        self.assertEqual(answer(None, {"failures": streak["failures"]}, "guidance"), "hold")
        self.assertEqual(answer(None, streak, "guidance"), "ask_cause")
        self.assertEqual(answer(None, intermittent, "guidance"), "hint")

    def test_reference_after_deadline_does_not_authorize_the_judgment(self):
        case = {"id": "late", "scene": "S5", "source": "synthetic", "bundle": "urgent", "group": "speech",
                "purpose": "support", "query": "urgent_route", "expected": "relay", "deadline": 1,
                "fetch_tick": 2, "expected_hold_modes": ["reference"]}
        data = {"urgency": True}
        late = evaluate(case, data, "reference")
        self.assertEqual(late["appropriate_hold"], 1)
        self.assertGreater(late["response_bytes"], 0)
        combined = evaluate(case, data, "summary_reference")
        self.assertEqual(combined["actual"], "relay")
        self.assertEqual(combined["request_bytes"], 0)
