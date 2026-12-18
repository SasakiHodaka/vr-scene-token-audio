import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pc_guidance import (AssemblyDefinition, AssemblyMount, AssemblyPart, AssemblyStep,
                         assembly_definition_from_dict, assembly_progress,
                         preview, scene_token_pose_guidance, solve_pose)


class PoseSolutionTests(unittest.TestCase):
    def test_identity_socket_offset_and_nonzero_target_rotation(self):
        qz = (0, 0, math.sqrt(.5), math.sqrt(.5))
        result = solve_pose(((0,0,0),(0,0,0,1)), ((1,0,0),(0,0,0,1)),
                            ((0,0,0),qz), ((0,0,0),(0,0,0,1)),
                            frame="world",expected_frame="world")
        self.assertAlmostEqual(result["part_origin_target_m"][0],0)
        self.assertAlmostEqual(result["part_origin_target_m"][1],-1)
        self.assertFalse(result["within_tolerance"])
        self.assertAlmostEqual(result["socket_error_m"],1.,places=6)

    def test_full_xyz_quaternion_composition_and_local_mount_frames(self):
        qa=(.5,.5,.5,.5)
        qb=(-.5,.5,.5,.5)
        target_q=(0,0,0,1)
        result=solve_pose(((0,0,0),(0,0,0,1)), ((.2,.1,-.3),qa),
                          ((1,2,3),target_q), ((.4,-.2,.1),qb),
                          frame="world",expected_frame="world")
        self.assertEqual(result["status"],"available")
        self.assertGreater(result["socket_error_m"],0.)
        self.assertLess(result["socket_error_deg"],1e-5)
        desired=result["part_rotation_target_xyzw"]
        from pc_guidance import _qmul
        socket_q=_qmul(desired,qa)
        self.assertAlmostEqual(abs(sum(a*b for a,b in zip(socket_q,qb))),1.,places=6)

    def test_symmetry_tolerance_and_unavailable_inputs(self):
        half_turn=(0,0,1,0)
        result=solve_pose(((0,0,0),(0,0,0,1)),((0,0,0),(0,0,0,1)),
                          ((0,0,0),(0,0,0,1)),((0,0,0),(0,0,0,1)),
                          symmetry=((0,0,0,1),half_turn),frame="world",expected_frame="world")
        self.assertEqual(result["symmetry_index"],0)
        self.assertTrue(result["within_tolerance"])
        self.assertEqual(solve_pose(((0,0,0),(0,0,0,0)),((0,0,0),(0,0,0,1)),
                          ((0,0,0),(0,0,0,1)),((0,0,0),(0,0,0,1)),
                          frame="world",expected_frame="world")["status"],"unavailable")
        self.assertEqual(solve_pose(((0,0,0),(0,0,0,1)),((0,0,0),(0,0,0,1)),
                          ((0,0,0),(0,0,0,1)),((0,0,0),(0,0,0,1)),
                          frame="local",expected_frame="world")["status"],"unavailable")

    def test_assembly_definition_accepts_parallel_steps_rejects_cycles(self):
        parts=(AssemblyPart("a","socket-a","pa",(0,0,0),(0,0,0,1)),
               AssemblyPart("b","socket-b","pb",(0,0,0),(0,0,0,1)))
        definition=AssemblyDefinition("scene-token-assembly-definition/1","world","m",parts,
            (AssemblyStep("pa","a","socket-a"),AssemblyStep("pb","b","socket-b")))
        self.assertEqual(len(definition.steps),2)
        with self.assertRaises(ValueError):
            AssemblyDefinition("scene-token-assembly-definition/1","world","m",parts,
                (AssemblyStep("pa","a","socket-a",("pb",)),AssemblyStep("pb","b","socket-b",("pa",))))

    def test_scene_token_adapter_uses_observed_pose_declared_mount_and_evidence(self):
        definition = AssemblyDefinition("scene-token-assembly-definition/1", "world", "m",
            (AssemblyPart("leg", "socket", "attach-leg", (0,0,0), (0,0,0,1),
                          local_socket=(0.1,0,0), symmetry=((0,0,0,1),),
                          position_tolerance_m=.01, rotation_tolerance_deg=2),),
            (AssemblyStep("attach-leg", "leg", "socket"),),
            (AssemblyMount("socket", (1,2,3), (0,0,0,1)),),"fixture-a","v1")
        token = {"coordinate_frame":"world", "at_s":12.0,
                 "assembly_definition_ref":{"definition_id":"fixture-a","version":"v1"},
                 "scene":{"points":[{"name":"leg", "xyz":[1.1,2.02,3], "time":11.9,
                                       "domain":"object", "id":"p-1"}]},
                 "rotation":{"leg":[{"x":0,"y":0,"z":0,"w":1},"q-1",11.9]}}
        result = scene_token_pose_guidance(token, definition, "leg", "socket")
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["evidence_ids"], ["p-1", "q-1", "assembly-definition:fixture-a@v1"])
        self.assertEqual(result["frame"], "world")
        self.assertAlmostEqual(result["translation_delta_m"][1], -.02)
        self.assertAlmostEqual(result["part_origin_target_m"][0], .9)
        token["assembly_definition_ref"]={"definition_id":"wrong", "version":"v1"}
        self.assertEqual(scene_token_pose_guidance(token, definition, "leg", "socket")["reason"],
                         "assembly_definition_identity_mismatch")

    def test_dynamic_mount_pose_is_required_and_its_observation_is_evidence(self):
        definition=AssemblyDefinition("scene-token-assembly-definition/1","world","m",
            (AssemblyPart("part","mount","fit",(0,0,0),(0,0,0,1)),),
            (AssemblyStep("fit","part","mount"),),
            (AssemblyMount("mount",(0,0,0),(0,0,0,1),observed_name="socket-object"),),
            "dynamic-mount-kit","3")
        token={"coordinate_frame":"world","at_s":5.0,
               "assembly_definition_ref":{"definition_id":"dynamic-mount-kit","version":"3"},
               "scene":{"points":[
                   {"name":"part","xyz":[.1,0,0],"time":5.0,"domain":"object","id":"part-pos"},
                   {"name":"socket-object","xyz":[0,0,0],"time":5.0,"domain":"object","id":"socket-pos"}]},
               "rotation":{"part":[{"x":0,"y":0,"z":0,"w":1},"part-rot",5.0],
                           "socket-object":[{"x":0,"y":0,"z":0,"w":1},"socket-rot",5.0]}}
        result=scene_token_pose_guidance(token,definition,"part","mount")
        self.assertEqual(result["status"],"available")
        self.assertEqual(result["evidence_ids"], ["part-pos","part-rot","socket-pos","socket-rot",
                                                  "assembly-definition:dynamic-mount-kit@3"])

    def test_scene_token_adapter_selects_symmetric_pose_and_marks_tolerance(self):
        half_turn=(0,0,1,0)
        definition=AssemblyDefinition("scene-token-assembly-definition/1","world","m",
            (AssemblyPart("part","mount","fit",(0,0,0),(0,0,0,1),
                          symmetry=(half_turn,), position_tolerance_m=.005,
                          rotation_tolerance_deg=2),),
            (AssemblyStep("fit","part","mount"),),
            (AssemblyMount("mount",(.001,0,0),half_turn),),"symmetric-part","1")
        token={"coordinate_frame":"world","at_s":1.0,
               "assembly_definition_ref":{"definition_id":"symmetric-part","version":"1"},
               "scene":{"points":[{"name":"part","xyz":[0,0,0],"time":1.0,
                                     "domain":"object","id":"part-p"}]},
               "rotation":{"part":[{"x":0,"y":0,"z":0,"w":1},"part-q",1.0]}}
        result=scene_token_pose_guidance(token,definition,"part","mount")
        self.assertEqual(result["symmetry_index"],0)
        self.assertTrue(result["within_tolerance"])
        self.assertEqual(result["rotation_angle_deg"],0.0)
        self.assertAlmostEqual(result["socket_error_m"],.001)

    def test_versioned_assembly_definition_json_loader(self):
        definition = assembly_definition_from_dict({"schema":"scene-token-assembly-definition/1",
            "definition_id":"panel-kit", "version":"1.2",
            "frame":"world", "unit":"m",
            "parts":[{"part":"leg", "mount":"socket", "phase":"attach",
                      "position":[0,0,0], "rotation":[0,0,0,1]}],
            "steps":[{"phase":"attach", "part":"leg", "mount":"socket"}],
            "mounts":[{"mount":"socket", "position":[0,0,0], "rotation":[0,0,0,1]}]})
        self.assertEqual(definition.mounts[0].mount, "socket")
        with self.assertRaises(ValueError):
            assembly_definition_from_dict({"schema":"future/2"})

    def test_required_tool_is_unknown_missing_or_ready_only_with_fresh_evidence(self):
        definition = AssemblyDefinition("scene-token-assembly-definition/1", "world", "m",
            (AssemblyPart("part", "socket", "fit", (0,0,0), (0,0,0,1)),),
            (AssemblyStep("fit", "part", "socket", required_tools=("driver",)),),
            (AssemblyMount("socket", (0,0,0), (0,0,0,1)),), "tool-kit", "1", ("driver",))
        token = {"coordinate_frame":"world", "at_s":10.0, "valid":True,
                 "scene":{"processes":[]}, "attachments":{},
                 "assembly_definition_ref":{"definition_id":"tool-kit","version":"1"}}
        state = assembly_progress(token, definition)
        self.assertEqual(state["ready_steps"], [])
        self.assertEqual(state["tool_blocked_steps"][0]["unknown_tools"], ["driver"])
        token["scene"]["processes"] = [{"name":"fit","value":"started"}]
        forecast = preview(token, [], definition)
        self.assertEqual(forecast["action"], "wait_for_tools")
        self.assertEqual(forecast["evidence_ids"], [])
        token["event"] = {"event_id":"latest-observation"}
        forecast = preview(token, [], definition)
        self.assertEqual(forecast["action"], "wait_for_tools")
        self.assertEqual(forecast["tool_readiness"]["status"], "unknown")
        self.assertEqual(forecast["required_tools"], ["driver"])
        token["tool_states"] = ["driver"]
        self.assertEqual(assembly_progress(token, definition)["tool_blocked_steps"][0]["unknown_tools"],
                         ["driver"])
        token.pop("tool_states")
        token["tool_states"] = {"driver":{"available":True,"evidence_id":"tool-observation-1",
                                            "observed_at_s":9.0,"valid_until_s":11.0}}
        token["changes"] = [[7, "tool-observation-1", "tool_availability", "driver"]]
        state = assembly_progress(token, definition)
        self.assertEqual([row["phase"] for row in state["ready_steps"]], ["fit"])
        forecast = preview(token, [], definition)
        self.assertEqual(forecast["action"], "grab")
        self.assertEqual(forecast["tool_readiness"]["status"], "ready")
        self.assertEqual(forecast["tool_readiness"]["evidence_ids"], ["tool-observation-1"])
        token["tool_states"]["driver"]["valid_until_s"] = 10.0
        self.assertEqual(assembly_progress(token, definition)["tool_blocked_steps"][0]["unknown_tools"],
                         ["driver"])
        token["tool_states"]["driver"]["valid_until_s"] = 11.0
        token["tool_states"]["driver"]["available"] = False
        self.assertEqual(assembly_progress(token, definition)["tool_blocked_steps"][0]["missing_tools"],
                         ["driver"])
        token["tool_states"]["driver"]["evidence_id"] = "unlinked-evidence"
        token["tool_states"]["driver"]["available"] = True
        self.assertEqual(assembly_progress(token, definition)["tool_blocked_steps"][0]["unknown_tools"],
                         ["driver"])

    def test_tool_requirements_round_trip_and_unknown_tool_is_rejected(self):
        document = {"schema":"scene-token-assembly-definition/1", "definition_id":"kit",
                    "version":"2", "frame":"world", "unit":"m", "tools":["driver"],
                    "parts":[{"part":"part","mount":"socket","phase":"fit",
                               "position":[0,0,0],"rotation":[0,0,0,1]}],
                    "steps":[{"phase":"fit","part":"part","mount":"socket",
                              "required_tools":["driver"]}],
                    "mounts":[{"mount":"socket","position":[0,0,0],"rotation":[0,0,0,1]}]}
        definition = assembly_definition_from_dict(document)
        from pc_guidance import assembly_definition_to_dict
        self.assertEqual(assembly_definition_to_dict(definition)["steps"][0]["required_tools"],
                         ["driver"])
        document["steps"][0]["required_tools"] = ["unknown-tool"]
        with self.assertRaisesRegex(ValueError, "undeclared"):
            assembly_definition_from_dict(document)
        document["steps"][0]["required_tools"] = "driver"
        with self.assertRaisesRegex(ValueError, "required_tools must be a list"):
            assembly_definition_from_dict(document)

    def test_conditional_future_work_lists_required_parts_and_tools_without_asserting_observation(self):
        rows = (("base","base-mount","base-phase",()),
                ("left-panel","left-mount","left-phase",("base-phase",)),
                ("right-panel","right-mount","right-phase",("base-phase",)))
        parts = tuple(AssemblyPart(part,mount,phase,(0,0,0),(0,0,0,1))
                      for part,mount,phase,_ in rows)
        steps = (AssemblyStep("base-phase","base","base-mount",required_tools=("driver",)),
                 AssemblyStep("left-phase","left-panel","left-mount",("base-phase",),
                              required_tools=("clamp",)),
                 AssemblyStep("right-phase","right-panel","right-mount",("base-phase",),
                              required_tools=("clamp",)))
        mounts = tuple(AssemblyMount(mount,(i,0,0),(0,0,0,1))
                       for i,(_,mount,_,_) in enumerate(rows))
        definition = AssemblyDefinition("scene-token-assembly-definition/1","world","m",
            parts,steps,mounts,"future-kit","1",("driver","clamp"))
        token = {"coordinate_frame":"world","at_s":4.0,"valid":True,
                 "version":"token-v4","sequence":4,
                 "scene":{"processes":[{"name":"base-phase","value":"started"}]},
                 "attachments":{},"assembly_definition_ref":{"definition_id":"future-kit","version":"1"},
                 "event":{"event_id":"event/4"},"changes":[[3,"tool/3","tool_availability","driver"]],
                 "tool_states":{"driver":{"available":True,"evidence_id":"tool/3",
                    "observed_at_s":3.0,"valid_until_s":5.0}},"interval":0,
                 "f2":{"speech_context":{"held_parts":{}}}}
        result = preview(token,[],definition)
        future = result["future_work"]
        self.assertEqual(result["tool_readiness"]["status"],"ready")
        self.assertEqual(future["prediction_type"],"definition_derived_conditional_candidates")
        self.assertFalse(future["is_observed_fact"])
        self.assertEqual(future["condition"],"current_phase_verified_complete")
        self.assertEqual(future["as_of"]["token_version"],"token-v4")
        self.assertTrue(future["expires_on_version_change"])
        self.assertTrue(future["expires_on_sequence_change"])
        self.assertTrue(future["requires_recompute_on_update"])
        self.assertFalse(future["behavioral_prediction"])
        self.assertEqual(future["required_part_ids"],["left-panel","right-panel"])
        self.assertEqual(future["required_tool_ids"],["clamp"])
        self.assertTrue(all(not row["is_observed_fact"] for row in future["candidates"]))

    def test_generic_assembly_progress_handles_parallel_prerequisite_and_detach(self):
        parts = tuple(AssemblyPart(name, mount, phase, (0,0,0), (0,0,0,1))
                      for name,mount,phase in (("a","ma","pa"),("b","mb","pb"),("c","mc","pc")))
        definition = AssemblyDefinition("scene-token-assembly-definition/1", "world", "m", parts,
            (AssemblyStep("pa","a","ma"), AssemblyStep("pb","b","mb"),
             AssemblyStep("pc","c","mc",("pa",))),
            tuple(AssemblyMount(mount,(0,0,0),(0,0,0,1)) for mount in ("ma","mb","mc")),
            "generic-kit","2")
        token = {"coordinate_frame":"world", "valid":True, "scene":{"processes":[]},
                 "attachments":{},"assembly_definition_ref":{"definition_id":"generic-kit","version":"2"}}
        self.assertEqual({s["phase"] for s in assembly_progress(token,definition)["ready_steps"]},
                         {"pa","pb"})
        token["attachments"]["a"] = [{"attached":True,"target_id":"ma"},"event-a",1.0]
        state = assembly_progress(token,definition)
        self.assertEqual(state["completed_phases"], ["pa"])
        self.assertEqual({s["phase"] for s in state["ready_steps"]}, {"pb","pc"})
        token["attachments"]["a"][0]["attached"] = False
        state = assembly_progress(token,definition)
        self.assertEqual(state["completed_phases"], [])
        blocked = next(row for row in state["blocked_steps"] if row["phase"] == "pc")
        self.assertEqual(blocked["missing_prerequisites"], ["pa"])
        self.assertFalse(blocked["physical_attachment_present"])

    def test_scene_token_adapter_holds_stale_frame_and_invalid_quaternion(self):
        definition = AssemblyDefinition("scene-token-assembly-definition/1", "world", "m",
            (AssemblyPart("leg", "socket", "attach-leg", (0,0,0), (0,0,0,1)),),
            (AssemblyStep("attach-leg", "leg", "socket"),),
            (AssemblyMount("socket", (0,0,0), (0,0,0,1)),),"stale-test","1")
        token = {"coordinate_frame":"world", "at_s":2.0,
                 "assembly_definition_ref":{"definition_id":"stale-test","version":"1"},
                 "scene":{"points":[{"name":"leg", "xyz":[0,0,0], "time":1.0,
                                       "domain":"object", "id":"p"}]},
                 "rotation":{"leg":[{"x":0,"y":0,"z":0,"w":1},"q",1.0]}}
        self.assertEqual(scene_token_pose_guidance(token, definition, "leg", "socket")["reason"],
                         "coordinate_frame_or_freshness_unverified")
        token["coordinate_frame"] = "other"
        self.assertEqual(scene_token_pose_guidance(token, definition, "leg", "socket")["reason"],
                         "coordinate_frame_mismatch")
        token["coordinate_frame"] = "world"
        token["at_s"] = 1.1
        token["rotation"]["leg"][0]["w"] = 0
        self.assertEqual(scene_token_pose_guidance(token, definition, "leg", "socket")["reason"],
                         "required_pose_or_mount_missing")
        token["rotation"]["leg"][0]["w"] = 1
        token["rotation"]["leg"][2] = .89
        self.assertEqual(scene_token_pose_guidance(token, definition, "leg", "socket")["reason"],
                         "pose_observation_time_mismatch")


if __name__ == "__main__":
    unittest.main()
