import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pc_receiver_recovery_smoke import run


class ReceiverRecoverySmokeTests(unittest.TestCase):
    def test_repeated_process_exit_and_timeout_replay_without_sequence_gaps(self):
        result = run(iterations=8, crash_every=3)
        self.assertEqual(result["iterations"], 8)
        self.assertEqual(result["injections"], ["process_exit", "response_timeout_injected", "process_exit"])
        self.assertEqual(result["restart_audit_events"], 3)
        self.assertEqual(result["restoration_sequence_gaps"], 0)
        self.assertEqual(result["final_sequence"] - result["first_sequence"], 7)
        self.assertEqual(len(result["samples"]), 8)


if __name__ == "__main__":
    unittest.main()
