import copy
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from context_scene_token import FORMATS, Receiver, materialize, produce
from offline_scene_token import EXTENDED_SCHEMA, encode, load_json
from run_context_comparison import evaluate_case, run
from scene_token_validation import load_truth

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "docs/fixtures"
SUITE = FIXTURES / "avsp-validation-v1/suite.json"
ANNOTATIONS = FIXTURES / "context-author-queries-v1.json"
CATALOG = FIXTURES / "context-synthetic-catalog-v1.json"


def trace(rows):
    return {"schema": EXTENDED_SCHEMA, "session_id": "test", "clock_id": "test-clock",
            "coordinate_frame": "unity_world_m_listener_local_direction", "provenance": "synthetic",
            "events": [{"event_id": "e"+str(i), "sequence": i, "domain": domain,
                        "facts": facts, "occurred_at_s": occurred, "observed_at_s": observed}
                       for i, (domain, facts, occurred, observed) in enumerate(rows, 1)]}


class ContextSceneTokenTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_json(CATALOG.read_bytes())
        self.doc = load_json((FIXTURES / "avsp-validation-v1/rework-observations.json").read_bytes())

    def receivers(self, doc=None, width=4):
        facts = materialize(doc or self.doc, self.catalog)
        return facts, [Receiver(encode(produce(facts, fmt, width))) for fmt in FORMATS]

    def test_all_five_scenarios_preserve_all_facts_in_all_formats(self):
        annotations = load_json(ANNOTATIONS.read_bytes())
        for case in load_json(SUITE.read_bytes())["cases"]:
            doc = load_json((SUITE.parent / case["observations"]).read_bytes())
            original = copy.deepcopy(doc)
            truth = load_truth(SUITE.parent / case["truth"], doc)
            report, _ = evaluate_case(doc, self.catalog, truth, annotations["sessions"][doc["session_id"]], width=4, repeats=1)
            self.assertTrue(report["representations_agree"])
            self.assertTrue(all(v["canonical_roundtrip_exact"] for v in report["variants"].values()))
            self.assertEqual(original, doc)

    def test_interval_reverse_read_has_no_future_state_and_keeps_evidence(self):
        _, receivers = self.receivers()
        # Rework e7 completed, e9 started, e12 completed. Both in-window reversals matter.
        for receiver in receivers:
            with self.subTest(format=receiver.format):
                self.assertEqual("started", receiver.state_cell(6, "process", "assembly", "state")["value"])
                self.assertEqual("completed", receiver.state_cell(7, "process", "assembly", "state")["value"])
                at9 = receiver.state_cell(9, "process", "assembly", "state")
                self.assertEqual(("started", "e9"), (at9["value"], at9["evidence_id"]))
                self.assertEqual("completed", receiver.state_cell(12, "process", "assembly", "state")["value"])
                self.assertIsNone(receiver.state_cell(0, "process", "assembly", "state"))

    def test_absence_and_explicit_unknown_are_distinct_during_reverse(self):
        doc = trace([("spatial", {"occlusion": 0}, 1, 1),
                     ("spatial", {"occlusion": None}, 2, 2),
                     ("spatial", {"distance_m": 2}, 3, 3)])
        _, receivers = self.receivers(doc, 4)
        for r in receivers:
            self.assertEqual(0, r.state_cell(1, "spatial", "pair", "occlusion")["value"])
            self.assertEqual("unknown", r.state_cell(2, "spatial", "pair", "occlusion")["status"])
            self.assertIsNone(r.state_cell(1, "spatial", "pair", "distance_m"))

    def test_bootstrap_boundary_and_simultaneous_events_owned_once(self):
        doc = trace([("spatial", {"distance_m": 0}, 0, 0),
                     ("spatial", {"distance_m": 1}, 1, 1),
                     ("spatial", {"distance_m": 2}, 1, 1)])
        facts, receivers = self.receivers(doc, 1)
        tokens = produce(facts, "context", 1)["tokens"]
        self.assertEqual([["e1"], ["e2", "e3"]], [t["coverage"]["event_ids"] for t in tokens])
        for r in receivers:
            self.assertEqual(1, r.state_cell(2, "spatial", "pair", "distance_m")["value"])

    def test_delayed_speech_end_resolves_relation_only_when_observed(self):
        doc = trace([("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "start", "speaking": True}, 1, 1.1),
                     ("operation", {"object_id": "leg", "event": "grab", "actor_id": None}, 2, 2.1),
                     ("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "end", "speaking": False}, 3, 5)])
        facts, receivers = self.receivers(doc, 1)
        self.assertEqual(1, sum(edge["id"] == "e2/temporal/novice/u1" for edge in facts["records"][1]["relations"]))
        for r in receivers:
            self.assertEqual("unknown", r.relation(2, "e2/temporal/novice/u1")["status"])
            self.assertEqual("during", r.relation(3, "e2/temporal/novice/u1")["value"])
            self.assertEqual(2, r.relation(3, "e2/temporal/novice/u1")["valid_at_s"])
            self.assertEqual("unknown", r.relation(3, "e2/performed_by")["status"])
            self.assertIsNone(r.relation(3, "u1/refers_to"))

    def test_temporal_end_is_exclusive_not_overlap(self):
        start = {"speaker_id": "novice", "utterance_id": "u1", "event": "start", "speaking": True}
        end = {**start, "event": "end", "speaking": False}
        op = {"object_id": "leg", "event": "grab"}
        doc = trace([("audio", start, 1, 1.1), ("operation", op, .5, 1.2),
                     ("operation", op, 1, 1.3), ("operation", op, 3, 3.1),
                     ("audio", end, 3, 3.2), ("operation", op, 3.5, 3.6)])
        _, receivers = self.receivers(doc)
        for r in receivers:
            for eid, expected in (("e2", "before"), ("e3", "during"), ("e4", "meets_end"), ("e6", "after")):
                self.assertEqual(expected, r.relation(6, eid+"/temporal/novice/u1")["value"])

    def test_missing_event_time_stays_unknown(self):
        doc = trace([("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "start"}, 1, 1),
                     ("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "end"}, 2, 2),
                     ("operation", {"object_id": "leg", "event": "grab"}, None, 3)])
        _, receivers = self.receivers(doc)
        self.assertTrue(all(r.relation(3, "e3/temporal/novice/u1")["status"] == "unknown" for r in receivers))

    def test_no_duplicate_temporal_assertions_on_unrelated_operations(self):
        facts = materialize(self.doc, self.catalog)
        versions = [edge for row in facts["records"] for edge in row["relations"] if edge["id"] == "e5/temporal/novice/u1"]
        self.assertEqual(1, len(versions))

    def test_expected_answers_cannot_change_producer_artifacts(self):
        doc = load_json((FIXTURES / "avsp-validation-v1/failed-retry-observations.json").read_bytes())
        truth = load_truth(FIXTURES / "avsp-validation-v1/failed-retry-truth.json", doc)
        extra = load_json(ANNOTATIONS.read_bytes())["sessions"]["failed-retry"]
        _, before = evaluate_case(doc, self.catalog, truth, extra, repeats=1)
        changed = copy.deepcopy(extra)
        changed["queries"][0]["expected"] = "WRONG_EXPECTATION"
        _, after = evaluate_case(doc, self.catalog, truth, changed, repeats=1)
        self.assertEqual(before, after)

    def test_snapshot_before_and_graph_corruption_rejected(self):
        facts = materialize(self.doc, self.catalog)
        for mutation in ("state", "before", "coverage", "graph"):
            fmt = "temporal_graph" if mutation == "graph" else "context"
            p = produce(facts, fmt, 4)
            if mutation == "state": p["tokens"][-1]["state_end"] = {}
            if mutation == "before": p["tokens"][-1]["events"][-1]["before_known"] = {}
            if mutation == "coverage": p["tokens"][-1]["coverage"]["event_ids"] = []
            if mutation == "graph": p["attribute_edges"].pop()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): Receiver(encode(p))

    def test_provenance_scope_cycles_and_window_controls(self):
        for mutation in ("measured", "scope", "cycle", "duplicate-start"):
            doc, cat = copy.deepcopy(self.doc), copy.deepcopy(self.catalog)
            if mutation == "measured": doc["provenance"] = "measured"
            if mutation == "scope": cat["scope"]["objects"] = []
            if mutation == "cycle": cat["requires"] = [["assembly", "assembly"]]
            if mutation == "duplicate-start": doc["events"][3]["facts"]["event"] = "start"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): materialize(doc, cat)
        facts = materialize(self.doc, self.catalog)
        for width in (0, -1, float("nan"), float("inf"), True, .000001):
            with self.subTest(width=width), self.assertRaises(ValueError): produce(facts, "context", width)

    def test_indexes_are_serializable_and_log_without_checkpoint_is_available(self):
        facts, receivers = self.receivers()
        for r in receivers:
            self.assertGreater(len(encode(r.index)), 0)
        self.assertNotIn("checkpoints", produce(facts, "indexed_log", 1))
        self.assertIn("checkpoints", produce(facts, "checkpoint_log", 1))

    def test_empty_source_is_not_invented(self):
        doc = copy.deepcopy(self.doc)
        doc["events"] = []
        facts, receivers = self.receivers(doc)
        self.assertTrue(all(r.canonical() == facts for r in receivers))

    def test_end_to_end_and_output_protection(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            report = run(SUITE, ANNOTATIONS, CATALOG, out, width=4, repeats=1)
            self.assertTrue(all(c["representations_agree"] for c in report["cases"]))
            self.assertFalse(report["independent_human_validation_completed"])
            self.assertEqual(39, report["summary"]["context"]["legacy_work_correct"])
            self.assertEqual(24, report["summary"]["context"]["quality"]["state"]["correct"])
            self.assertEqual(25, report["summary"]["context"]["quality"]["relation"]["correct"])
            self.assertEqual(0, report["summary"]["context"]["quality"]["relation"]["unsupported_claims"])
            self.assertTrue((out / "0/context-index.json").is_file())
            with self.assertRaises(FileExistsError): run(SUITE, ANNOTATIONS, CATALOG, out, repeats=1)


if __name__ == "__main__":
    unittest.main()
