import sys
from pathlib import Path
from hashlib import sha256
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark_loopback_tls_transport import describe_input_artifact, percentile, timing_summary


class LoopbackTlsTransportBenchmarkTests(unittest.TestCase):
    def test_transport_artifact_carries_source_and_manifest_hashes(self):
        source = b'{"source":"capture"}'
        described = describe_input_artifact(Path("manifest.json"), source, {
            "schema": "scene-token-purpose-context-smoke/2",
            "source_sha256": "capture-hash",
        })
        self.assertEqual(described, {
            "path": "manifest.json",
            "sha256": sha256(source).hexdigest(),
            "schema": "scene-token-purpose-context-smoke/2",
            "source_sha256": "capture-hash",
        })

    def test_timing_summary_uses_upper_nearest_rank_p95(self):
        self.assertIsNone(percentile([], .95))
        self.assertEqual(percentile([4, 1, 3, 2], .95), 4)
        self.assertEqual(timing_summary([4, 1, 3, 2]), {
            "count": 4, "mean_ms": 2.5, "median_ms": 2.5, "p95_ms": 4, "max_ms": 4})


if __name__ == "__main__":
    unittest.main()
