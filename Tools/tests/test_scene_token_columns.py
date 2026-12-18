import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scene_token_columns as columns


class ObservationColumnsTests(unittest.TestCase):
    def test_exact_types_and_absence(self):
        row = {"kind": "", "actor_id": None, "known": False, "sequence": 0,
               "distance_m": -0.0, "custom": {"nested": [1, None]}}
        result = columns.unpack(columns.pack(row))
        self.assertEqual(columns.encode(row), columns.encode(result))
        self.assertNotIn("position", result)

    def test_invalid_rows(self):
        for row in ([True, 1, {}], [-1, {}], [1, {}], [1 << len(columns.COLUMNS), {}],
                    [0, {"kind": "x"}], [0, 1, {}], None):
            with self.assertRaises(ValueError):
                columns.unpack(row)

    def test_full_and_delta(self):
        row = {key: "" for key in columns.COLUMNS}
        for schema in (columns.FULL, columns.DELTA):
            section = dict(events=[row], evidence={"id": row})
            message = dict(schema=schema)
            if schema == columns.FULL:
                message.update(events=[row], metadata=dict(evidence={"id": row}))
            else:
                message["window"] = section
            plain = columns.encode(message)
            wire = columns.wire(message, True, len(plain))
            self.assertLess(len(wire), len(plain))
            self.assertEqual(columns.wire(message, False, len(plain)), plain)
            data = json.loads(wire)
            self.assertEqual(columns.encode(columns.restore(data, len(plain))), plain)
            with self.assertRaises(ValueError):
                columns.restore(data, len(plain)-1)
            data["sha256"] = "0"*64
            with self.assertRaises(ValueError):
                columns.restore(data, len(plain))

    def test_small_message_stays_plain(self):
        message = dict(schema=columns.FULL, events=[], metadata=dict(evidence={}))
        self.assertEqual(columns.wire(message, True, 10000), columns.encode(message))
