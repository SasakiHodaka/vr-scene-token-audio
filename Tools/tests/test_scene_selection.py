import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_scene_selection import MATCHED, Requirement, decode_matched, encode_matched, evaluate, pack_frames, select, synthetic_observation
from test_scene_selection_timeline import run_timeline
from unity_observation_pipeline import load_json


class SceneSelectionTests(unittest.TestCase):
    def test_matched_wire_formats_round_trip_the_same_information(self):
        context = {"session_id": "a", "clock_id": "c", "at_s": 1, "last_sequence": 2}
        value = {"detail": {"transitions": [{"state": "started"}], "current": None,
                            "relation": {"retracted": True}},
                 "summary": {"state": "started"}, "reference": {"id": "one", "version": 1}}
        for condition in MATCHED:
            with self.subTest(condition=condition):
                wire, _, _ = encode_matched(condition, value, context)
                self.assertEqual(decode_matched(condition, wire), {"context": context, **value})

    def test_old_observation_response_does_not_replace_current_revision(self):
        path = Path(__file__).resolve().parents[2] / "docs/fixtures/scene-selection-timelines.json"
        case = next(row for row in load_json(path.read_bytes()) if row["id"] == "observation-updates-while-waiting")
        old = list(run_timeline(case, reject_old=False))
        improved = list(run_timeline(case, reject_old=True))
        self.assertEqual(sum(row["false_assertion"] for row in old), 1)
        self.assertTrue(all(row["correct"] for row in improved))

    def test_selection_uses_only_request_and_covers_four_representations(self):
        self.assertEqual(select(Requirement("operation", "guidance", 1, 2)), ("summary", "complete"))
        self.assertEqual(select(Requirement("operation", "attach_count", 2, 1, followup_audit=True)),
                         ("summary_reference", "demand"))
        self.assertEqual(select(Requirement("spatial", "position", 1, 2, joining=True)), ("detail", "complete"))
        self.assertEqual(select(Requirement("spatial", "position", 2, 1)), ("reference", "demand"))

    def test_required_evidence_is_available_even_if_reference_fails(self):
        requirement = Requirement("evidence", "root_source", 2, 1, require_root=True)
        source = {"relation": {"retracted": True, "evidence_id": "test/1"},
                  "observation": {"source": "explicit"}}
        records = [synthetic_observation("evidence", source)]
        frames = pack_frames(records, {})
        case = dict(id="audit", scene="S6", source="synthetic", purpose="trace", expected="explicit",
                    reference_available=False, acceptable_hold=["C6_before"])
        old = evaluate(case, requirement, records, {}, "C6_before", frames, source)
        new = evaluate(case, requirement, records, {}, "C6", frames, source)
        self.assertEqual(old["appropriate_hold"], 1)
        self.assertEqual(new["correct"], 1)
        self.assertEqual(new["fetch_bytes"], 0)

    def test_delta_holds_if_the_previous_bundle_hash_does_not_match(self):
        requirement = Requirement("skill", "trial_order", 2, 1, cached=True)
        source = {"unassisted_trials": [True, False]}
        records = [synthetic_observation("skill", source)]
        case = dict(id="cache", scene="S4", source="synthetic", purpose="context", expected=[True, False])
        row = evaluate(case, requirement, records, {}, "C6", pack_frames(records, {}), source, b"{}")
        self.assertEqual(row["delivery"], "delta")
        self.assertEqual(row["actual"], "hold")

    def test_missing_position_holds_across_representations(self):
        requirement = Requirement("spatial", "horizontal_side", 2, 1)
        source = {"part": None, "observer": {"value": {"x": 0}}}
        records = [synthetic_observation("spatial", source)]
        case = dict(id="missing", scene="S1", source="synthetic", purpose="context", expected="hold")
        frames = pack_frames(records, {})
        for condition in ("C1", "C3", "C4", "C5", "C6"):
            with self.subTest(condition=condition):
                self.assertEqual(evaluate(case, requirement, records, {}, condition, frames, source)["actual"], "hold")
