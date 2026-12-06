import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_scene_token_delivery import decode_window, encode_window


def frame(index, states, evidence, events=()):
    return {"index": index, "at_s": index, "events": list(events),
            "snapshot": {"state_end": states, "process_states": {}, "relations": {}, "evidence": evidence}}


class SceneTokenDeliveryComparisonTest(unittest.TestCase):
    def test_shared_root_and_delta_recover_exactly(self):
        root = {"event_id": "root", "value": False}
        first = frame(0, {"keep": 0, "remove": 1}, {"root": root}, [root])
        later = frame(1, {"keep": 0, "new": None}, {"root": root})
        self.assertEqual(decode_window(encode_window(first)), first)
        delta = encode_window(later, first, delta=True)
        self.assertEqual(delta["evidence"], {})
        self.assertEqual(delta["maps"]["state_end"], {"set": {"new": None}, "remove": ["remove"]})
        self.assertEqual(decode_window(delta, first), later)

    def test_missing_duplicate_or_reordered_base_holds_until_checkpoint(self):
        first, middle, last = [frame(i, {}, {}) for i in range(3)]
        update = encode_window(middle, first, delta=True)
        for wrong_base in (None, middle, last):
            with self.assertRaisesRegex(ValueError, "base window"):
                decode_window(update, wrong_base)
        self.assertEqual(decode_window(encode_window(last)), last)
