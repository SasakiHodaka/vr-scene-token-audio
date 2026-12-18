import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audit_master_registers import audit_registers, extract_declared_parent_total


class MasterRegisterAuditTests(unittest.TestCase):
    def test_parent_count_parser_accepts_legacy_and_current_japanese_wording(self):
        self.assertEqual(extract_declared_parent_total(chr(0x5168) + "221" + chr(0x4ef6)), 221)
        self.assertEqual(extract_declared_parent_total(chr(0x958b) + chr(0x767a) + "221" + chr(0x4ef6)), 221)
        self.assertIsNone(extract_declared_parent_total("件数未記載"))

    def test_distinct_register_counts_are_reported_without_merging(self):
        result = audit_registers(ROOT.parent)
        self.assertEqual(result["development_master"], {
            "declared_parent_total": 221,
            "enumerated_checkbox_count": 61,
            "checked": 58,
            "open": 3,
            "unenumerated_parent_count": 160,
        })
        self.assertEqual(result["research_checklist"]["declared_checked"], 92)
        self.assertEqual(result["research_checklist"]["declared_total"], 191)
        ledger = result["research_task_ledger"]
        self.assertEqual((ledger["rows"], ledger["unique_ids"]), (224, 224))
        self.assertEqual(sum(ledger["status_counts"].values()), 224)
        self.assertTrue(result["registers_are_distinct"])
        self.assertEqual(result["crosswalk"]["development_master_to_224_ledger"],
                         "no_explicit_crosswalk")


if __name__ == "__main__":
    unittest.main()
