import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_context_payload import audit_wire, partition, run
from context_scene_token import checkpoints, materialize, produce
from offline_scene_token import encode, load_json

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "docs/fixtures"


class ContextPayloadAuditTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_json((FIXTURES / "context-synthetic-catalog-v1.json").read_bytes())
        self.doc = load_json((FIXTURES / "avsp-validation-v1/rework-observations.json").read_bytes())

    def test_exact_partition_and_utf8_not_character_count(self):
        packet = {"tokens": [{"state_end": {"位置": "右"}, "relations": [],
                               "events": [{"event": {"a": 1}, "before_known": {}, "relations": []}]}]}
        groups, wire = partition(packet)
        self.assertEqual(encode(packet), wire)
        self.assertEqual(len(wire), sum(groups.values()))
        self.assertEqual(len(encode({"位置": "右"})), groups["state"])
        self.assertEqual(4, groups["relations_cache"]+groups["relations_history"])
        self.assertGreater(groups["state"], len(encode({"位置": "右"}).decode()))

    def test_existing_five_case_total_and_derivability(self):
        total = 0
        for case in load_json((FIXTURES / "avsp-validation-v1/suite.json").read_bytes())["cases"]:
            doc = load_json((FIXTURES / "avsp-validation-v1" / case["observations"]).read_bytes())
            original = copy.deepcopy(doc)
            # Match adopted CLI's float window=1.0, including JSON numeric spelling.
            row = audit_wire(encode(produce(materialize(doc, self.catalog), "context", 1.0)))
            self.assertTrue(all(row["derivability_checks"].values()))
            total += row["wire_bytes"]
            self.assertEqual(original, doc)
        self.assertEqual(165445, total)

    def test_repeated_values_with_new_evidence_are_not_full_cell_duplicates(self):
        row = audit_wire(encode(produce(materialize(self.doc, self.catalog), "context", 1)))
        self.assertGreater(row["repetition"]["unchanged_full_cells"], 0)
        self.assertGreater(row["repetition"]["same_value_new_evidence_cells"], 0)
        self.assertEqual(row["repetition"]["relation_cache_assertions"],
                         row["repetition"]["relation_cache_assertions_also_in_event_history"])

    def test_whitespace_cannot_silently_escape_byte_accounting(self):
        wire = encode(produce(materialize(self.doc, self.catalog), "context", 1))
        with self.assertRaises(ValueError): audit_wire(wire+b"\n")

    def test_adopted_input_read_only_output_protected(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = base / "source"
            (source / "0").mkdir(parents=True)
            wire = encode(produce(materialize(self.doc, self.catalog), "context", 1))
            (source / "0/context.json").write_bytes(wire)
            report = {"schema": "scene-token-context/1", "provenance": "synthetic",
                      "cases": [{"session_id": self.doc["session_id"], "variants": {"context": {"wire_bytes": len(wire)}}}],
                      "summary": {"context": {"wire_bytes": len(wire)}}}
            (source / "report.json").write_bytes(encode(report))
            result = run(source, base / "audit")
            self.assertEqual(len(wire), sum(result["groups_bytes"].values()))
            self.assertFalse(result["alternative_protocol_implemented"])
            self.assertEqual(wire, (source / "0/context.json").read_bytes())
            with self.assertRaises(FileExistsError): run(source, base / "audit")
            with self.assertRaises(ValueError): run(source, source / "bad")

    def test_same_endpoint_does_not_determine_interruption_history(self):
        def variant(first):
            d = copy.deepcopy(self.doc)
            d["events"] = [{"event_id": "e"+str(i), "sequence": i, "domain": "process",
                            "facts": {"process_id": "assembly", "state": value},
                            "occurred_at_s": i, "observed_at_s": i}
                           for i, value in enumerate((first, "started", "completed"), 1)]
            return materialize(d, self.catalog)
        ordinary, interrupted = variant("started"), variant("paused")
        self.assertEqual(checkpoints(ordinary, 4)[-1]["state_end"], checkpoints(interrupted, 4)[-1]["state_end"])
        self.assertNotEqual(ordinary["records"], interrupted["records"])

    def test_same_end_and_after_value_do_not_determine_before_without_prefix(self):
        def variant(first):
            d = copy.deepcopy(self.doc)
            d["events"] = [{"event_id": "e"+str(i), "sequence": i, "domain": "spatial",
                            "facts": {"distance_m": value}, "occurred_at_s": i, "observed_at_s": i}
                           for i, value in enumerate((first, 2), 1)]
            return materialize(d, self.catalog)
        one, three = variant(1), variant(3)
        self.assertEqual(checkpoints(one, 4)[-1]["state_end"], checkpoints(three, 4)[-1]["state_end"])
        self.assertEqual(one["records"][-1]["event"], three["records"][-1]["event"])
        self.assertNotEqual(one["records"][-1]["before_known"], three["records"][-1]["before_known"])


if __name__ == "__main__":
    unittest.main()
