import json
import importlib.util
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scene_token_integrated import (SCHEMA, canonical_json, from_collaboration,
                                    from_pc_support, from_unity_packet, apply_checkpoint_view,
                                    restore_integrated_view, tagged,
                                    validate_integrated)
from scene_token_history_sync import make_checkpoint
from scene_token_integrated_delta import (apply_integrated_delta,
                                          make_integrated_checkpoint,
                                          make_integrated_delta)
from scene_token_collaboration import export_frame
from scene_token_interpreter import interpret_scene_token
from test_unity_observation_pipeline import records
from unity_observation_pipeline import produce


class IntegratedSceneTokenTests(unittest.TestCase):
    def test_forecasts_are_shared_in_the_situation_layer_and_stay_distinct_from_observations(self):
        source={"schema":"pc-support/1","session_id":"forecast","sequence":4,
            "version":"v4","at_s":2.5,"valid":True,"scene":{"points":[]},
            "attachments":{},"rotation":{},"speech":[],
            "forecast":{"schema":"scene-token-forecast/1","status":"available",
                "as_of_sequence":4,"delivery":"expert_reference_only",
                "automatic_instruction":False,"predictions":[{"kind":"next_action",
                    "value":"attach","uncertainty":"medium","evidence_ids":["obs/4"]}]},
            "workflow_preview":{"schema":"scene-token-assembly-progress/1",
                "future_work":{"is_observed_fact":False,"behavioral_prediction":False,
                    "condition":"current_phase_verified_complete","candidates":[
                        {"phase":"left","part":"left-panel","mount":"left-slot",
                         "required_tool_ids":["clamp"],"prerequisite_ids":["base"]},
                        {"phase":"right","part":"right-panel","mount":"right-slot",
                         "required_tool_ids":[],"prerequisite_ids":["base"]}]}}}
        token=from_pc_support(source)
        forecast=token["layers"]["situation_dependent"]["forecast"]
        self.assertEqual(forecast["status"],"observed")
        self.assertFalse(forecast["value"]["is_observed_fact"])
        self.assertEqual(forecast["value"]["behavioral_prediction"]["value"][
            "predictions"][0]["value"],"attach")
        work=forecast["value"]["definition_derived_work"]["value"]
        self.assertEqual(work["as_of"]["sequence"],4)
        self.assertTrue(work["freshness"]["expires_on_sequence_change"])
        self.assertTrue(work["freshness"]["expires_on_version_change"])
        self.assertIn("observation_gap",work["freshness"]["invalidated_by"])
        self.assertEqual([row["phase"] for row in work["value"]["future_work"]["candidates"]],
                         ["left","right"])
        self.assertIn("obs/4",token["layers"]["on_demand_detail"]["evidence_refs"]["value"])
        self.assertEqual(restore_integrated_view(token)["forecast"],forecast)
        interpreted=interpret_scene_token(token)
        self.assertEqual(interpreted["requirements"]["future_work"],forecast)
        self.assertEqual(interpreted["understanding"]["future_work"],forecast)
        self.assertNotIn("future_work",interpreted["observed"])

        source["forecast"]["as_of_sequence"]=3
        stale=from_pc_support(source)["layers"]["situation_dependent"]["forecast"]["value"]
        self.assertEqual(stale["behavioral_prediction"],{"status":"unknown"})
        self.assertEqual(stale["definition_derived_work"]["status"],"observed")

    def test_stale_definition_derived_preview_is_not_retagged_as_current(self):
        source={"schema":"pc-support/1","session_id":"workflow-forecast","sequence":4,
            "version":"v4","at_s":3.0,"valid":True,"scene":{"points":[]},
            "attachments":{},"rotation":{},"speech":[],
            "forecast":{"schema":"scene-token-forecast/1","status":"available",
                "as_of_sequence":4,"predictions":[]},
            "workflow_preview":{"schema":"scene-token-assembly-progress/1",
                "future_work":{"as_of":{"token_version":"v3","sequence":3},
                    "candidates":[{"phase":"stale-phase"}]}}}
        forecast=from_pc_support(source)["layers"]["situation_dependent"]["forecast"]
        self.assertEqual(forecast["value"]["definition_derived_work"],
                         {"status":"unknown"})

    def test_stale_abstention_reason_is_preserved_without_reusing_predictions(self):
        source={"schema":"pc-support/1","session_id":"forecast","sequence":12,
            "version":"v12","at_s":8.0,"valid":True,"scene":{"points":[]},
            "attachments":{},"rotation":{},"speech":[],
            "forecast":{"schema":"scene-token-forecast/1","status":"insufficient_history",
                "as_of_sequence":7,"predictions":[]}}
        forecast=from_pc_support(source)["layers"]["situation_dependent"]["forecast"]
        self.assertEqual(forecast["status"],"observed")
        self.assertEqual(forecast["value"]["behavioral_prediction"],
            {"status":"observed","value":{"status":"insufficient_history",
             "source_as_of_sequence":7,"current_sequence":12,"predictions":[]}})

        source["forecast"]["predictions"]=[{"kind":"next_action","value":"attach"}]
        source["workflow_preview"]={"schema":"scene-token-assembly-progress/1",
            "future_work":{"is_observed_fact":False,"behavioral_prediction":False,
                "candidates":[]}}
        forecast=from_pc_support(source)["layers"]["situation_dependent"]["forecast"]
        self.assertEqual(forecast["value"]["behavioral_prediction"],{"status":"unknown"})

    def test_pc_support_maps_f2_and_marks_missing_detail_unavailable(self):
        source = {"schema": "pc-support/1", "session_id": "s1", "clock_id": "c1",
                  "coordinate_frame": "unity", "sequence": 4, "version": "v4", "at_s": 2.5,
                  "scene": {"points": [{"name": "leg", "xyz": [1, 2, 3]}]},
                  "attachments": {"leg": [{"attached": False}, "obs/3"]},
                  "rotation": {}, "speech": [], "valid": True,
                  "event": {"event_id": "obs/4", "kind": "operation", "action": "move",
                            "object_id": "leg", "target_id": "socket"},
                  "f2": {"schema": "scene-token-f2-operations/2",
                         "target_order": {"leg": {"targets": ["socket"], "evidence_ids": ["obs/4"]}},
                         "speech_context": {"held_parts": {"leg": "obs/3"}},
                         "speech_summary": {"current_target": {"part": "leg", "event_id": "obs/4"}}}}
        result = from_pc_support(source)
        validate_integrated(result)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["layers"]["history_summary"]["operation_order"]["value"], source["f2"]["target_order"])
        self.assertEqual(result["layers"]["situation_dependent"]["speech"]["status"], "observed")
        self.assertEqual(result["layers"]["on_demand_detail"]["events"]["status"], "not_acquired")
        self.assertEqual(result["transport"]["checkpoint_id"]["status"], "not_acquired")
        base_state = result["layers"]["base"]["state"]["value"]
        self.assertNotIn("speech_state", base_state)
        self.assertNotIn("events", base_state["scene"]["value"])
        self.assertEqual(base_state["scene"]["value"]["points"], source["scene"]["points"])
        self.assertEqual(json.loads(canonical_json(result)), result)
        restored = restore_integrated_view(result)
        self.assertEqual(restored["session_id"], "s1")
        self.assertEqual(restored["state"]["value"]["scene"], result["layers"]["base"]["state"]["value"]["scene"])
        self.assertEqual(restored["operation_order"]["value"], source["f2"]["target_order"])

    def test_work_requirements_are_shared_in_the_base_process_layer_and_restore_independently(self):
        source={"schema":"pc-support/1","session_id":"workflow","clock_id":"clock",
            "coordinate_frame":"world","sequence":5,"version":"v5","at_s":5.0,
            "scene":{"points":[],"processes":[{"name":"install-leg","value":"started",
                                                       "id":"phase-event/5"}]},
            "attachments":{},"rotation":{},"speech":[],"valid":True,
            "event":{"event_id":"reject/5","kind":"native","action":"attachment_rejected",
                     "object_id":"leg","target_id":"wrong-socket","at_s":5.0},
            "f2":{"speech_context":{"recent_rejections":[{"event_id":"reject/5","part":"leg",
                "target_id":"wrong-socket","at_s":5.0}]}},
            "assembly_definition_ref":{"definition_id":"kit","version":"v2"},
            "assembly_progress":{"schema":"scene-token-assembly-progress/1","status":"available",
                "definition_id":"kit","definition_version":"v2",
                "active_phase":None,"ready_steps":[],"blocked_steps":[],
                "tool_blocked_steps":[{"phase":"install-leg","part":"leg","mount":"socket",
                    "required_tools":["driver"],"unknown_tools":["driver"],
                    "missing_tools":[],"evidence_ids":[]}]}}
        token=from_pc_support(source)
        requirements=token["layers"]["base"]["processes"]["value"][
            "active_work_requirements"]["value"]
        self.assertEqual(requirements["schema"],"scene-token-work-requirements/1")
        self.assertEqual(requirements["status"],"tool_state_unknown")
        self.assertEqual(requirements["phase"],"install-leg")
        self.assertEqual(requirements["part"],"leg")
        self.assertEqual(requirements["mount"],"socket")
        self.assertEqual(requirements["tool_readiness"]["unknown_tool_ids"],["driver"])
        self.assertFalse(requirements["is_observed_fact"])
        from scene_token_integrated_receiver import process as receive_independently
        restored=receive_independently(token)
        self.assertEqual(restored["restored"]["work_requirements"],
                         token["layers"]["base"]["processes"]["value"]["active_work_requirements"])
        self.assertEqual(restored["support_candidate"]["status"],"needs_more_information")
        self.assertEqual(restored["support_candidate"]["claim_type"],"workflow_requirements_not_ready")

        source["sequence"]=6
        source["version"]="v6"
        source["at_s"]=6.0
        source["assembly_progress"]["tool_blocked_steps"]=[]
        source["assembly_progress"]["ready_steps"]=[{"phase":"install-leg","part":"leg",
            "mount":"socket","required_tools":["driver"],"tool_evidence_ids":["tool/6"]}]
        ready=from_pc_support(source)["layers"]["base"]["processes"]["value"][
            "active_work_requirements"]["value"]
        self.assertEqual(ready["status"],"ready")
        self.assertEqual(ready["tool_readiness"]["evidence_ids"],["tool/6"])

        source["assembly_progress"]["definition_version"]="v1"
        mismatch=from_pc_support(source)["layers"]["base"]["processes"]["value"][
            "active_work_requirements"]["value"]
        self.assertEqual(mismatch["status"],"definition_mismatch")
        self.assertEqual(mismatch["progress_definition_ref"],
                         {"definition_id":"kit","version":"v1"})
        from scene_token_integrated_receiver import process as receive_mismatch
        mismatch_token=from_pc_support(source)
        mismatch_result=receive_mismatch(mismatch_token)
        self.assertEqual(mismatch_result["restored"]["work_requirements"]["value"]["status"],
                         "definition_mismatch")
        self.assertEqual(mismatch_result["support_candidate"]["status"],
                         "needs_more_information")

        source["scene"]["processes"]=[]
        source["assembly_progress"]["definition_version"]="v2"
        held=from_pc_support(source)["layers"]["base"]["processes"]["value"][
            "active_work_requirements"]["value"]
        self.assertEqual(held["status"],"active_phase_unavailable")
        self.assertFalse(held["active_phase_observed"])

    def test_collaboration_round_trip_preserves_evidence_and_marks_empty_events_observed(self):
        packet = produce(records([(0, {"kind": "session_start"}),
                                  (.25, {"kind": "operation", "action": "attach",
                                         "object_id": "board", "target_id": "socket"})]), {})
        frame = packet["tokens"][-1]
        collaboration = export_frame(packet, frame)
        result = from_collaboration(collaboration)
        self.assertEqual(result["layers"]["base"]["state"]["status"], "observed")
        self.assertEqual(result["layers"]["on_demand_detail"]["evidence"]["status"], "observed")
        self.assertNotIn("evidence", result["extensions"]["source_metadata"])
        self.assertEqual(result["extensions"]["evidence_location"],
                         "layers.on_demand_detail.evidence")
        self.assertEqual(result["layers"]["on_demand_detail"]["evidence"]["value"],
                         collaboration["metadata"]["evidence"])
        self.assertEqual(result["layers"]["situation_dependent"]["forecast"],
                         {"status":"not_acquired"})
        self.assertEqual(result["layers"]["history_summary"]["operation_counts"]["value"], {"board": 1})
        self.assertEqual(result["layers"]["base"]["processes"]["value"][
            "active_work_requirements"], {"status": "not_acquired"})
        self.assertEqual(restore_integrated_view(result)["work_requirements"],
                         {"status": "not_acquired"})
        self.assertEqual(from_unity_packet(packet, frame["index"]), result)

    def test_statuses_are_unambiguous_and_observed_null_is_rejected(self):
        for status in ("not_acquired", "not_applicable", "unknown", "retrieval_failed"):
            self.assertEqual(tagged(status=status), {"status": status})
        with self.assertRaises(ValueError):
            tagged(None)
        with self.assertRaises(ValueError):
            validate_integrated({"schema": SCHEMA})

    def test_checkpoint_is_attached_to_contract_without_conflating_source_sequence(self):
        source = {"schema": "pc-support/1", "session_id": "s1", "sequence": 8,
                  "version": "v8", "at_s": 4.0, "valid": True, "scene": {"points": []},
                  "attachments": {}, "rotation": {}, "speech": [], "event": {"event_id": "obs/8"}}
        base = from_pc_support(source)
        events = [{"sequence": n, "event_id": f"s1/e{n}", "part_id": "leg",
                   "target_id": f"socket-{n}"} for n in range(1, 4)]
        checkpoint = make_checkpoint("s1", events, tail_limit=2)
        result = apply_checkpoint_view(base, checkpoint)
        self.assertEqual(result["identity"]["sequence"], 8)
        self.assertEqual(result["transport"]["checkpoint_sequence"]["value"], 3)
        self.assertEqual(result["transport"]["mode"], "checkpoint")
        self.assertEqual(result["layers"]["history_summary"]["operation_order_scope"]["value"],
                         "checkpoint_tail")
        self.assertEqual(result["layers"]["history_summary"]["checkpoint_tail"]["value"], events[-2:])
        with self.assertRaises(ValueError):
            apply_checkpoint_view(result, make_checkpoint("s1", events[:1]))

    def test_integrated_delta_round_trip_and_rejects_stale_or_cross_session_base(self):
        source = {"schema":"pc-support/1", "session_id":"s1", "sequence":1,
                  "version":"v1", "at_s":0.5, "valid":True, "scene":{"points":[]},
                  "attachments":{}, "rotation":{}, "speech":[], "event":{"event_id":"e1"}}
        first = from_pc_support(source)
        changed = deepcopy(source)
        changed.update(sequence=2, version="v2", at_s=1.0,
                       event={"event_id":"e2", "kind":"operation", "action":"grab",
                              "object_id":"leg"})
        changed["forecast"]={"schema":"scene-token-forecast/1","status":"available",
                              "as_of_sequence":2,"predictions":[]}
        second = from_pc_support(changed)
        delta = make_integrated_delta(first, second)
        self.assertEqual(apply_integrated_delta(first, delta)["layers"], second["layers"])
        self.assertIn("forecast",delta["changes"]["situation_dependent"]["set"])
        with self.assertRaisesRegex(ValueError, "base token"):
            apply_integrated_delta(second, delta)
        other = deepcopy(first)
        other["identity"]["session_id"] = "another"
        with self.assertRaises(ValueError):
            apply_integrated_delta(other, delta)

    def test_integrated_checkpoint_allows_unknown_counts_without_inventing_zero(self):
        source = {"schema":"pc-support/1", "session_id":"s1", "sequence":2,
                  "version":"v2", "at_s":1.0, "valid":True, "scene":{"points":[]},
                  "attachments":{}, "rotation":{}, "speech":[], "event":{"event_id":"e2"}}
        token = from_pc_support(source)
        token["layers"]["history_summary"]["operation_counts"] = tagged(status="not_acquired")
        rows = [{"sequence":1,"event_id":"e1"},{"sequence":2,"event_id":"e2"}]
        checkpointed = make_integrated_checkpoint(token, rows)
        self.assertEqual(checkpointed["transport"]["mode"], "checkpoint")
        self.assertEqual(checkpointed["layers"]["history_summary"]["operation_counts"],
                         {"status":"not_acquired"})

    def test_schema_document_is_valid_json(self):
        schema = ROOT.parent / "docs" / "fixtures" / "scene-token-integrated-v1.schema.json"
        value = json.loads(schema.read_text(encoding="utf-8"))
        self.assertEqual(value["properties"]["schema"]["const"], SCHEMA)
        self.assertEqual(value["$defs"]["tagged"]["oneOf"][1]["properties"]["status"]["enum"],
                         ["not_acquired", "not_applicable", "unknown", "retrieval_failed"])
        self.assertIn("checkpoint_sequence", value["$defs"]["transport"]["required"])

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "optional jsonschema validator is not installed")
    def test_integrated_token_conforms_to_draft_2020_schema(self):
        import jsonschema
        schema_path = ROOT.parent / "docs" / "fixtures" / "scene-token-integrated-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        source = {"schema": "pc-support/1", "session_id": "s1", "clock_id": "c1",
                  "coordinate_frame": "unity", "sequence": 4, "version": "v4", "at_s": 2.5,
                  "scene": {"points": []}, "attachments": {}, "rotation": {}, "speech": [],
                  "valid": True, "event": None, "f2": {}}
        token = from_pc_support(source)
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(token, schema)
        invalid = dict(token)
        invalid["unknown_field"] = True
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(invalid, schema)
        for mutate in (
            lambda value: value.pop("identity"),
            lambda value: value["identity"].update(sequence="four"),
            lambda value: value["layers"]["base"].update(state={"status": "missing"}),
            lambda value: value.update(schema="scene-token-integrated/99"),
        ):
            invalid = deepcopy(token)
            mutate(invalid)
            with self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(invalid, schema)


if __name__ == "__main__":
    unittest.main()
