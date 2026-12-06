import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_offline_scene_fixture import fixture
from offline_scene_token import answer, encode, evaluate, generate, load_json, restore, validate

ROOT = Path(__file__).resolve().parents[2]


class OfflineSceneTokenTests(unittest.TestCase):
    def setUp(self):
        self.doc = fixture()
        self.queries = json.loads((ROOT / "docs/fixtures/offline-avsp-queries-v1.json").read_text(encoding="utf-8"))

    def test_ablations_and_hand_authored_checkpoints(self):
        report, _ = evaluate(self.doc, self.queries, repeats=2, warmups=0)
        rows = report["conditions"]
        self.assertEqual([6, 11, 16], [rows[c]["required_correct"] for c in ("C1", "C2", "C3")])
        self.assertEqual([16]*3, [rows[c]["required_total"] for c in rows])
        self.assertTrue(all(r["projected_roundtrip_exact"] for r in rows.values()))
        self.assertEqual(2, rows["C3"]["unknown_expected_queries"])
        self.assertEqual(0, rows["C3"]["unexpected_known_for_unknown"])
        self.assertLess(rows["C1"]["payload_bytes_utf8"], rows["C3"]["payload_bytes_utf8"])

    def test_expectations_do_not_change_generated_tokens(self):
        _, before = evaluate(self.doc, self.queries, 1, 0)
        self.queries[0]["expected"] = False
        report, after = evaluate(self.doc, self.queries, 1, 0)
        self.assertEqual(before, after)
        self.assertEqual(15, report["conditions"]["C3"]["required_correct"])

    def test_missing_observation_is_failure_not_filled_from_expectation(self):
        self.doc["events"] = [e for e in self.doc["events"] if e["sequence"] != 8]
        report, _ = evaluate(self.doc, self.queries, 1, 0)
        row = report["conditions"]["C3"]
        self.assertTrue(row["projected_roundtrip_exact"])
        self.assertEqual(14, row["required_correct"])

    def test_unknown_clears_previous_fact_and_no_future_leak(self):
        result = restore(encode(generate(self.doc, "C3")))
        q = next(q for q in self.queries if q["query_id"] == "occlusion-missing")
        self.assertIsNone(answer(result, q))
        q = next(q for q in self.queries if q["query_id"] == "attach-is-not-completion")
        self.assertEqual("started", answer(result, q))

    def test_malformed_inputs_rejected(self):
        for mutation in ("duplicate", "clock", "nan", "vector", "enum", "identity", "sequence", "boolean"):
            d = copy.deepcopy(self.doc)
            if mutation == "duplicate": d["events"][1]["event_id"] = "e1"
            if mutation == "clock": d["events"][0]["occurred_at_s"] = 100
            if mutation == "nan": d["events"][2]["facts"]["distance_m"] = float("nan")
            if mutation == "vector": d["events"][2]["facts"]["direction_listener"] = [0, 0, 2]
            if mutation == "enum": d["events"][0]["facts"]["state"] = "guessed"
            if mutation == "identity": del d["events"][1]["facts"]["utterance_id"]
            if mutation == "sequence": d["events"][1]["sequence"] = 1
            if mutation == "boolean": d["events"][1]["facts"]["speaking"] = 1
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): validate(d)

    def test_domain_leak_rejected_by_receiver(self):
        wire = generate(self.doc, "C3")
        wire["condition"] = "C1"
        with self.assertRaises(ValueError): restore(encode(wire))

    def test_duplicate_json_keys_and_nonstandard_numbers_rejected(self):
        for value in ('{"schema":1,"schema":2}', '{"x":NaN}', '{"x":Infinity}'):
            with self.subTest(value=value), self.assertRaises(ValueError): load_json(value)

    def test_audio_identity_separator_cannot_collide(self):
        self.doc["events"][1]["facts"]["speaker_id"] = "novice/other"
        with self.assertRaises(ValueError): validate(self.doc)

    def test_multiple_objects_do_not_overwrite_each_other(self):
        e = copy.deepcopy(self.doc["events"][5])
        e.update(event_id="e12", sequence=12, occurred_at_s=None, observed_at_s=12)
        e["facts"]["object_id"] = "motor"
        self.doc["events"].append(e)
        q = dict(at_sequence=12, domain="operation", entity="leg", field="event")
        self.assertEqual("release", answer(restore(encode(generate(self.doc, "C3"))), q))

    def test_empty_denominators_are_na(self):
        self.doc["events"] = []
        queries = [q for q in self.queries if q["expected"] is None]
        report, _ = evaluate(self.doc, queries, 1, 0)
        self.assertIsNone(report["conditions"]["C1"]["required_information_retention"])
        self.assertIsNone(report["conditions"]["C1"]["known_fact_retention"])


if __name__ == "__main__":
    unittest.main()
