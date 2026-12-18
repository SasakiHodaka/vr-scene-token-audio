import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import e1_parts as parts


class PartSummaryTests(unittest.TestCase):
    def setUp(self):
        protocol = json.loads((parts.pc.DOCS / "pc-rework-protocol.json").read_text(encoding="utf-8-sig"))
        self.rows = parts.pc.replay("test", protocol["start"] + protocol["branches"]["b"] + protocol["finish"])
        self.base = dict(source=parts.boundary(self.rows), data={"history": {"grab_count": 4}})

    def test_paired(self):
        result = parts.compare(self.rows)
        for profile in ("parts", "fetch"):
            self.assertEqual(result["variants"][profile]["answers"], result["variants"]["history"]["answers"])
        self.assertEqual(result["variants"]["parts"]["answers"]["board_grabs"], 2)
        self.assertEqual(result["support"]["evidence_ids"],
                         [r["event_id"] for r in self.rows if r.get("action") == "attachment_rejected"])
        self.assertTrue(result["support"]["requires_approval"])

    def test_wrong_boundary(self):
        for key, val in (("clock_id", "other"), ("coordinate_frame", "other"), ("sequence", 10),
                         ("event_id", self.rows[0]["event_id"]), ("observed_at_s", -1)):
            with self.assertRaises(ValueError):
                parts.boundary([self.rows[0], dict(self.rows[1], **{key: val}), *self.rows[2:]])

    def test_missing(self):
        self.rows[1]["known"] = False
        self.assertIsNone(parts.counts(self.rows))
        self.assertEqual(parts.candidate({"data": {}})["status"], "unknown")
        self.rows[1]["kind"] = "gap"
        self.assertIsNone(parts.counts(self.rows))

    def test_invalid_reply(self):
        query = parts.request(self.base, "upper-board")
        reply = parts.serve(self.rows, query)
        for override in (dict(version="stale"), dict(part="magnetic-leg"), dict(events=["x", "x"])):
            with self.assertRaises(ValueError):
                parts.accept(self.base, "upper-board", dict(reply, **override))
        self.assertIsNone(parts.accept(self.base, "upper-board", dict(reply, events=None)))
        self.rows[-1]["observed_at_s"] += 1
        with self.assertRaises(ValueError):
            parts.serve(self.rows, query)
