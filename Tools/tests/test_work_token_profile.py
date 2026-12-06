import unittest

from evaluate_work_token_profile import evaluate
from test_unity_observation_pipeline import records


class WorkTokenProfileTests(unittest.TestCase):
    def test_snapshot_restores_connection_while_partial_delivery_holds_history(self):
        report = evaluate(records([
            (0, {"kind": "session_start"}),
            (0, {"kind": "process", "process_id": "step", "process_state": "started"}),
            (1, {"kind": "operation", "action": "grab", "object_id": "part"}),
            (2, {"kind": "operation", "action": "grab", "object_id": "spare"}),
            (4, {"kind": "operation", "action": "attach", "object_id": "part", "target_id": "socket"}),
            (4, {"kind": "session_end"}),
        ]))
        results = {(row["condition"], row["question"], row["entity"]): row
                   for row in report["rows"] if row["profile"] == "work-profile"}
        for condition in ("F", "W", "R"):
            self.assertEqual(results[condition, "connection", "part"]["score"], "correct")
            self.assertEqual(results[condition, "connection", "spare"]["score"], "expected-hold")
        self.assertEqual(results["F", "operations", "part"]["score"], "correct")
        for condition in ("W", "R"):
            self.assertEqual(results[condition, "operations", "part"]["score"], "expected-hold")
