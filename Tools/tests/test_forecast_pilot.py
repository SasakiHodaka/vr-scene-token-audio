import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecast_pilot import evaluate


def op(t, action="grab", target=None):
    return dict(kind="operation", action=action, observed_at_s=t, sequence=t,
                known=True, target_id=target, object_id="part")


START = dict(kind="process", process_id="phase", process_state="started", observed_at_s=0, known=True)


class ForecastTests(unittest.TestCase):
    def test_future_changes_only_labels(self):
        prefix = [START, op(1), op(2, "release"), op(3)]
        a = evaluate(prefix + [op(4, "attach", "ok")], {"part": "ok"})
        b = evaluate(prefix + [op(20, "detach")], {"part": "ok"})
        for task in a["metrics"]:
            for field in ("baseline", "online", "support", "context"):
                self.assertEqual(a["trials"][2][task][field], b["trials"][2][task][field])
        self.assertEqual(a["trials"][2]["next_action"]["online"], "release")
        self.assertFalse(a["trials"][2]["stall_proxy"]["actual"])
        self.assertTrue(b["trials"][2]["stall_proxy"]["actual"])

    def test_censoring_and_no_phase(self):
        self.assertEqual(evaluate([op(1)])["trials"][0]["stall_proxy"]["excluded"], "no_active_phase")
        stats = evaluate([START, op(1)])["metrics"]
        for metric in stats.values():
            self.assertIsNone(metric["online"]["accuracy"])
            self.assertEqual(metric["eligible"], 0)

    def test_deadline_and_phase_reset(self):
        result = evaluate([START, op(1), START | {"observed_at_s": 6}, op(11), START | {
            "observed_at_s": 12, "process_state": "completed"}])
        self.assertEqual(result["metrics"]["stall_proxy"]["positive"], 1)
        self.assertEqual(result["metrics"]["stall_proxy"]["online"]["false_alarms"], 1)

    def test_declared_target_required(self):
        rows = [op(1), op(2, "attach", "other"), op(3), op(4, "attach", "expected")]
        self.assertEqual(evaluate(rows)["metrics"]["unexpected_target"]["eligible"], 0)
        report = evaluate(rows, {"part": "expected"})
        self.assertEqual(report["metrics"]["unexpected_target"]["positive"], 1)
        self.assertTrue(report["trials"][2]["unexpected_target"]["online"])
        self.assertIsNone(report["trials"][0]["unexpected_target"]["online"])

    def test_gap_rejected(self):
        with self.assertRaises(ValueError):
            evaluate([op(1), dict(kind="gap", observed_at_s=2)])
