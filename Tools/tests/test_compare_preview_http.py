import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_preview_http import compare
from test_unity_observation_pipeline import records, encode


class PreviewHttpTest(unittest.TestCase):
    def test_loopback_exchange(self):
        rows = records([(0, dict(kind="session_start")),
                        (.2, dict(kind="operation", action="grab", object_id="part")),
                        (.4, dict(kind="operation", action="release", object_id="part")),
                        (1.2, dict(kind="session_end"))])
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "source.jsonl"
            output = Path(folder) / "results"
            log.write_bytes(b"".join(encode(row) + b"\n" for row in rows[:-1]))
            with self.assertRaisesRegex(ValueError, "completed"):
                compare(log, {}, output)
            log.write_bytes(log.read_bytes() + encode(rows[-1]) + b"\n")
            report = compare(log, {}, output, 4, compact=True)
            for mode in ("periodic", "event", "hybrid"):
                data = report[mode]
                self.assertEqual(data["observations_replayed"], len(rows))
                self.assertGreater(data["request_overhead_bytes"], 0)
                self.assertGreater(data["response_bytes"], 0)
                self.assertEqual(data["http_total_bytes"], data["sent_body_bytes"] +
                                 data["request_overhead_bytes"] + data["response_bytes"])
            for mode in ("periodic", "event"):
                self.assertTrue(report[mode + "_columns"]["identical_archive"])
            self.assertEqual(report["hybrid"]["observations_replayed"], len(rows))
            self.assertEqual(report["hybrid"]["coalescing_window_ms"], 5)
            with self.assertRaises(FileExistsError):
                compare(log, {}, output)
