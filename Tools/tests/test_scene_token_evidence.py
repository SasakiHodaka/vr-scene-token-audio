import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scene_token_evidence import EvidenceCache, evidence_package, normalize_event, root_digest


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.event = {"known": True, "event_id": "s/e2", "action": "attachment_rejected",
                      "part": "magnetic-leg", "target_id": "board-slot", "at_s": 4.0, "sequence": 2}
        self.answer = {"part": "magnetic-leg", "basis": "recent-rejection", "evidence_ids": ["s/e2"]}

    def test_inline_root_is_observed_and_self_contained(self):
        package = evidence_package(self.answer, self.event, "self-contained")
        self.assertEqual(package["evidence_root"]["event_id"], "s/e2")
        self.assertEqual(package["evidence_root"]["action"], "attachment_rejected")
        self.assertEqual(package["evidence_root"]["part"], package["part"])
        with self.assertRaisesRegex(ValueError, "explicitly observed"):
            normalize_event(dict(self.event, known=False))

    def test_reference_and_cache_packages_are_distinct(self):
        self.assertEqual(evidence_package(self.answer, self.event, "reference")["evidence_ref"], "s/e2")
        package = evidence_package(self.answer, self.event, "cache")
        self.assertEqual(package["evidence_ref"], "s/e2")
        self.assertEqual(package["root_sha256"], root_digest(normalize_event(self.event)))

    def test_cache_reorder_duplicate_and_session_isolation(self):
        cache = EvidenceCache()
        later = dict(self.event, event_id="s/e3", at_s=4.5, sequence=3)
        self.assertEqual(cache.put("s", later), "stored")
        self.assertEqual(cache.put("s", self.event), "stored")
        self.assertEqual(cache.put("s", self.event), "duplicate")
        self.assertEqual(cache.get("s", "s/e2", now_s=4.7)["status"], "hit")
        self.assertEqual(cache.get("other-session", "s/e2", now_s=4.7)["status"], "miss")

    def test_cache_fails_closed_on_conflict_expiry_future_and_stale_digest(self):
        cache = EvidenceCache()
        cache.put("s", self.event)
        self.assertEqual(cache.get("s", "s/e2", now_s=10)["status"], "expired")
        self.assertEqual(cache.get("s", "s/e2", now_s=3)["status"], "future")
        self.assertEqual(cache.get("s", "s/e2", now_s=4.2, expected_digest="bad")["status"], "stale")
        self.assertEqual(cache.put("s", dict(self.event, action="grab")), "conflict")
        self.assertEqual(cache.get("s", "s/e2", now_s=4.2)["status"], "conflict")


if __name__ == "__main__":
    unittest.main()
