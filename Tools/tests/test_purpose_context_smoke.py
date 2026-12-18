import json
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from purpose_context_smoke import run, work_definition_reference
from unity_observation_pipeline import SCHEMA


class PurposeContextSmokeTests(unittest.TestCase):
    def test_work_definition_reference_is_missing_when_source_has_none(self):
        self.assertEqual(work_definition_reference([{"kind": "operation"}]),
                         {"status": "not_present_in_source", "id": None, "version": None,
                          "source_rows_with_reference": 0})

    def test_work_definition_reference_preserves_observed_and_mixed_values(self):
        empty_reference = work_definition_reference([{"work_definition_ref": {}}])
        self.assertEqual(empty_reference,
                         {"status": "incomplete_in_source", "id": None, "version": None,
                          "source_rows_with_reference": 1})
        incomplete = work_definition_reference([{"work_definition_id": "panel-kit"}])
        self.assertEqual(incomplete,
                         {"status": "incomplete_in_source", "id": "panel-kit", "version": None,
                          "source_rows_with_reference": 1})
        observed = work_definition_reference([
            {"assembly_definition_ref": {"status": "observed", "value": {
                "definition_id": "panel-kit", "version": "2.1"}}}
        ])
        self.assertEqual(observed,
                         {"status": "present_in_source", "id": "panel-kit", "version": "2.1",
                          "source_rows_with_reference": 1})
        mixed = work_definition_reference([
            {"work_definition_ref": {"id": "drone", "version": "1"}},
            {"work_definition_id": "panel-kit", "work_definition_version": "2"},
        ])
        self.assertEqual(mixed, {"status": "mixed_in_source", "references": [
            {"id": "drone", "version": "1", "source_rows": 1},
            {"id": "panel-kit", "version": "2", "source_rows": 1},
        ], "source_rows_with_reference": 2})

    def test_artifact_records_source_counts_missingness_and_measurement_limits(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.jsonl"
            output = root / "smoke.json"
            rows = []
            for sequence, (at, kind, action, target) in enumerate((
                    (0.0, "session_start", "", None),
                    (0.1, "operation", "attach", "socket-A"),
                    (0.2, "operation", "grab", ""),
                    (0.3, "operation", "release", "unknown")), start=1):
                row = {"schema": SCHEMA, "session_id": "purpose-smoke-test",
                       "clock_id": "fixture-clock", "coordinate_frame": "unity_world",
                       "execution_mode": "unity_pc_automation", "sequence": sequence,
                       "event_id": f"purpose-smoke-test/{sequence}", "observed_at_s": at,
                       "known": True, "kind": kind, "action": action,
                       "object_id": "part-A" if kind == "operation" else "",
                       "target_id": target}
                rows.append(row)
            source.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                              encoding="utf-8")

            scenario_id = source.parent.name
            expected_source_hash = sha256(source.read_bytes()).hexdigest()
            artifact = run(source, output, "part-A", "F")
            saved = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(artifact, saved)
        self.assertEqual(artifact["schema"], "scene-token-purpose-context-smoke/2")
        self.assertEqual(artifact["dataset"]["record_count"], 4)
        self.assertEqual(artifact["dataset"]["scenario_id"], scenario_id)
        self.assertEqual(artifact["dataset"]["acquisition_method"],
                         "replay_saved_observation_jsonl")
        self.assertEqual(artifact["source_sha256"], expected_source_hash)
        self.assertEqual(artifact["dataset"]["record_kind_counts"],
                         {"operation": 3, "session_start": 1})
        self.assertEqual(artifact["dataset"]["execution_mode_counts"],
                         {"unity_pc_automation": 4})
        self.assertEqual(artifact["dataset"]["operation_target_ids"],
                         {"operations": 3, "observed": 1, "unavailable": 2})
        self.assertTrue(artifact["dataset"]["artifact_generated_at_utc"].endswith("+00:00"))
        self.assertIsNone(artifact["dataset"]["source_acquisition_time_utc"])
        self.assertEqual(artifact["dataset"]["source_acquisition_time_status"],
                         "not_recorded_in_source")
        self.assertEqual(artifact["dataset"]["work_definition_reference"],
                         {"status": "not_present_in_source", "id": None, "version": None,
                          "source_rows_with_reference": 0})
        self.assertEqual(artifact["dataset"]["ai_model"], "not_invoked")
        self.assertEqual(artifact["dataset"]["asr_model"], "not_invoked")
        self.assertFalse(artifact["dataset"]["research_evaluation"])
        assembly = next(row for row in artifact["cases"] if row["case"] == "assembly_during")
        self.assertEqual(assembly["fragment"]["value"]["targets"],
                         ["socket-A", None, None])
        self.assertGreater(assembly["composition_elapsed_ms"], 0)

    def test_all_missing_targets_are_withheld_end_to_end(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.jsonl"
            output = root / "smoke.json"
            rows = []
            for sequence, (at, kind, action, target) in enumerate((
                    (0.0, "session_start", "", None),
                    (0.1, "operation", "grab", ""),
                    (0.2, "operation", "release", "unknown")), start=1):
                rows.append({"schema": SCHEMA, "session_id": "all-targets-missing",
                             "clock_id": "fixture-clock", "coordinate_frame": "unity_world",
                             "execution_mode": "unity_pc_automation", "sequence": sequence,
                             "event_id": f"all-targets-missing/{sequence}", "observed_at_s": at,
                             "known": True, "kind": kind, "action": action,
                             "object_id": "part-A" if kind == "operation" else "",
                             "target_id": target,
                             "assembly_definition_ref": {
                                 "definition_id": "panel-kit", "version": "2.1"}})
            source.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                              encoding="utf-8")

            artifact = run(source, output, "part-A", "F")

        self.assertEqual(artifact["dataset"]["operation_target_ids"],
                         {"operations": 2, "observed": 0, "unavailable": 2})
        self.assertEqual(artifact["dataset"]["work_definition_reference"],
                         {"status": "present_in_source", "id": "panel-kit", "version": "2.1",
                          "source_rows_with_reference": 3})
        assembly = next(row for row in artifact["cases"] if row["case"] == "assembly_during")
        self.assertIsNone(assembly["fragment"])
        self.assertIsNone(assembly["decision"]["selected"])
        self.assertEqual(assembly["decision"]["reason"], "insufficient-information")
        self.assertEqual(assembly["decision"]["rejected"]["target-sequence"],
                         "all-target-identifiers-unavailable")


if __name__ == "__main__":
    unittest.main()
