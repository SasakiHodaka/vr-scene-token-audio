import unittest

from compare_offline_capture_representations import pack, unpack


class OfflineCapturePackingTests(unittest.TestCase):
    def test_reused_evidence_and_distinct_absent_empty_and_null_fields_round_trip(self):
        first = {"event_id": "one", "nullable": None, "empty": ""}
        second = {"event_id": "two", "empty": False}
        packet = {"schema": "test", "metadata": {}, "tokens": [
            {"index": 0, "events": [first], "snapshot": {"evidence": {"one": first}}},
            {"index": 1, "events": [second], "snapshot": {"evidence": {"one": first, "two": second}}},
        ]}
        packed = pack(packet)
        self.assertEqual(2, len(packed["observations"]))
        self.assertEqual(packet, unpack(packed))

    def test_conflicting_evidence_is_rejected(self):
        packet = {"schema": "test", "metadata": {}, "tokens": [
            {"events": [{"event_id": "one", "value": 1}],
             "snapshot": {"evidence": {"one": {"event_id": "one", "value": 2}}}},
        ]}
        with self.assertRaisesRegex(ValueError, "Nonunique"):
            pack(packet)
