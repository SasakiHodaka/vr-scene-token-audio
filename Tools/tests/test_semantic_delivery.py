import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scene_token_semantic_delivery as semantic
from compare_preview_http import compare
from scene_token_collaboration import export_frame
from test_unity_observation_pipeline import records
from unity_observation_pipeline import encode, produce

LIMIT = 2 * 1024 * 1024


class DerivedStateTests(unittest.TestCase):
    def setUp(self):
        self.rows = records([(0, dict(kind="session_start")),
                             (.2, dict(kind="operation", action="grab", object_id="part")),
                             (.4, dict(kind="operation", action="release", object_id="part")),
                             (1.2, dict(kind="session_end"))])
        packet = produce(self.rows, {})
        self.tokens = [export_frame(packet, frame) for frame in packet["tokens"]]

    def test_full_and_delta(self):
        previous, token = self.tokens[:2]
        before = deepcopy(previous)
        for compact in (False, True):
            for base in (None, previous):
                message = json.loads(semantic.shortest(token, base, encode(token), compact, LIMIT))
                self.assertEqual(message["schema"], semantic.SCHEMA)
                self.assertEqual(encode(semantic.restore(message, base, LIMIT)), encode(token))
                if base:
                    with self.assertRaises(semantic.MissingBase):
                        semantic.restore(message, None, LIMIT)
                    with self.assertRaises(semantic.MissingBase):
                        semantic.restore(message, self.tokens[-1], LIMIT)
                    self.assertEqual(semantic.restore(message, token, LIMIT), token)
                with self.assertRaises(ValueError):
                    semantic.restore(message, base, 1)
                message["sha256"] = "a" * 64
                with self.assertRaises(ValueError):
                    semantic.restore(message, base, LIMIT)
        self.assertEqual(previous, before)

    def test_unsupported_state_falls_back(self):
        token = self.tokens[1]
        token["metadata"]["observation_gap"] = True
        original = encode(token)
        self.assertEqual(semantic.shortest(token, None, original, True, LIMIT), original)

    def test_http_bytes_and_archive_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "log.jsonl"
            log.write_bytes(b"".join(encode(row) + b"\n" for row in self.rows))
            results = compare(log, {}, Path(folder)/"report", 4, study=True)
            for mode in ("periodic", "event"):
                self.assertTrue(results[mode+"_derived"]["identical_archive"])
                for suffix in ("", "_columns", "_derived"):
                    data = results[mode+suffix]
                    self.assertEqual(data["observations_replayed"], len(self.rows))
                    self.assertEqual(sum(t["observations"] for t in data["trace"]), len(self.rows))
                    self.assertEqual(data["sent_body_bytes"], sum(sum(t["sections"].values()) for t in data["trace"]))
                    self.assertEqual(data["http_total_bytes"], sum(
                        t["body_bytes"]+t["request_overhead_bytes"]+t["response_bytes"] for t in data["trace"]))
