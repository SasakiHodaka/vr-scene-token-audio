import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
from run_support_context_probes import evaluate

CASES = {case["id"]: case for case in json.loads(
    (ROOT / "docs/fixtures/support-context-probes-v1.json").read_text(encoding="utf-8")
)}


class SupportContextProbeTests(unittest.TestCase):
    def test_request_recovers_question_ahead_of_error_and_accounts_for_round_trip(self):
        case = CASES["asked-before-error"]
        self.assertEqual(evaluate(case, "sender_error")["actual"], "hold")
        row = evaluate(case, "request")
        self.assertEqual(row["actual"], "ask_cause")
        self.assertEqual(row["total_bytes"], row["initial_bytes"] + row["request_bytes"] + row["response_bytes"])

    def test_delayed_missing_and_expired_context_cannot_authorize_support(self):
        for name in ("extra-delayed", "extra-lost", "expired"):
            for mode in ("C5", "sender_intent", "request"):
                with self.subTest(name=name, mode=mode):
                    self.assertEqual(evaluate(CASES[name], mode)["actual"], "hold")

    def test_older_version_does_not_overwrite_newer_context(self):
        row = evaluate(CASES["extra-reordered"], "C5")
        self.assertEqual(row["actual"], "ask_cause")
        self.assertIn("extra-reordered/trend/2", row["evidence"])
