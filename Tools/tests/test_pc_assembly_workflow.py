import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pc_guidance
import pc_receiver
import pc_support_loop
from pc_rework_trial import Trial, completed_phases


ROOT = Path(__file__).resolve().parents[2]
PANEL_DEFINITION = pc_guidance.assembly_definition_from_dict(
    json.loads((ROOT / "docs/fixtures/assembly-panel-kit-dev-v1.json").read_text(encoding="utf-8")))


class GenericAssemblyWorkflowTests(unittest.TestCase):
    def test_legacy_drone_steps_flow_through_generic_session_dag(self):
        from run_persona_workbench_simulation import STEPS, Workbench

        with tempfile.TemporaryDirectory() as temp:
            workbench = Workbench("legacy-drone-generic-dag")
            workbench.emit("session_start")
            for step in STEPS:
                workbench.process(step, "not_started")
            workbench.process(STEPS[0], "started")
            workbench.grab(STEPS[0].part)
            workbench.try_mount(STEPS[0].mount)
            workbench.process(STEPS[1], "started")
            session = pc_support_loop.Session(Path(temp) / "drone-generic", infer=None)
            try:
                session.start()
                session.send(workbench.observations)
                progress = session.token["assembly_progress"]
                self.assertEqual(progress["status"], "available")
                self.assertEqual(progress["completed_phases"], [STEPS[0].phase])
                self.assertEqual(progress["active_phase"], STEPS[1].phase)
                self.assertEqual([row["phase"] for row in progress["ready_steps"]],
                                 [STEPS[1].phase])
                self.assertFalse(session.workflow_definition.definition_id)
            finally:
                session.stop()

    def test_panel_dag_parallel_order_detach_retry_and_resume(self):
        trial = Trial("panel-kit-order", PANEL_DEFINITION)
        self.assertEqual([step.phase for step in trial._ready()], ["install-base-rail"])
        trial.command("grab base-rail")
        trial.command("mount rail-slot")
        self.assertEqual(completed_phases(PANEL_DEFINITION, trial.installed), {"install-base-rail"})

        trial.command("next")
        trial.command("next")
        self.assertEqual({step.phase for step in trial._ready()},
                         {"install-left-panel", "install-right-panel"})
        trial.command("grab right-panel")
        trial.command("mount right-slot")
        self.assertEqual(trial.installed["right-panel"], "right-slot")
        trial.command("detach right-panel")
        self.assertNotIn("right-panel", trial.installed)
        restored = Trial("restored", PANEL_DEFINITION)
        restored.restore(trial.observations)
        self.assertEqual(restored.installed, {"base-rail": "rail-slot"})
        self.assertEqual({step.phase for step in restored._ready()},
                         {"install-left-panel", "install-right-panel"})

        trial = restored
        trial.command("grab left-panel")
        trial.command("mount left-slot")
        trial.command("grab right-panel")
        trial.command("mount right-slot")
        self.assertEqual({step.phase for step in trial._ready()}, {"install-cross-brace"})
        trial.command("grab cross-brace")
        trial.command("mount brace-slot")
        trial.command("end")
        self.assertEqual(len(completed_phases(PANEL_DEFINITION, trial.installed)), 4)
        self.assertTrue(trial.closed)

    def test_session_persists_exact_definition_and_restores_generic_state(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "panel-session"
            session = pc_support_loop.Session(folder, infer=None,
                                             assembly_definition=PANEL_DEFINITION)
            try:
                session.start()
                trial = session.trial
                session.send(trial.observations)
                for command in ("grab base-rail", "mount rail-slot", "next",
                                "next", "grab right-panel", "mount right-slot"):
                    trial.command(command)
                    session.send(trial.observations)
                self.assertEqual(session.token["assembly_definition_ref"],
                                 {"definition_id":"panel-kit", "version":"dev-1"})
            finally:
                session.stop()

            resumed = pc_support_loop.Session(folder, infer=None, resume=True)
            try:
                resumed.start()
                self.assertEqual(resumed.workflow_definition, PANEL_DEFINITION)
                self.assertEqual(resumed.trial.installed,
                                 {"base-rail":"rail-slot", "right-panel":"right-slot"})
                self.assertEqual(resumed.token["assembly_definition_ref"],
                                 {"definition_id":"panel-kit", "version":"dev-1"})
                self.assertEqual({step.phase for step in resumed.trial._ready()},
                                 {"install-left-panel"})
                display = pc_receiver.expert_display(resumed.integrated_wire_token)
                progress = display["assembly_progress"]["value"]
                self.assertEqual(progress["status"], "available")
                self.assertEqual(progress["completed_phases"],
                                 ["install-base-rail", "install-right-panel"])
                self.assertEqual([row["phase"] for row in progress["ready_steps"]],
                                 ["install-left-panel"])
                self.assertEqual(display["assembly_definition_ref"]["value"],
                                 {"definition_id":"panel-kit", "version":"dev-1"})
                self.assertNotIn("pc-support/1", json.dumps(display))
                unity_payload = pc_receiver.unity_document(
                    resumed.source, pc_receiver.restore(resumed.source))
                self.assertEqual(unity_payload["assembly_definition_ref"],
                                 {"definition_id":"panel-kit", "version":"dev-1"})
                self.assertEqual(unity_payload["assembly_progress"]["completed_phases"],
                                 ["install-base-rail", "install-right-panel"])
                self.assertTrue(unity_payload["observed_process_states"])
                resumed.trial.command("detach base-rail")
                resumed.send(resumed.trial.observations)
                invalidated = pc_receiver.expert_display(resumed.integrated_wire_token)
                self.assertNotIn("base-rail", invalidated["attachments"])
                self.assertEqual(invalidated["attachments"]["right-panel"],
                                 {"attached":True, "target_id":"right-slot"})
                invalid_rows = invalidated["assembly_progress"]["value"]["invalidated_steps"]
                self.assertIn("install-right-panel", [row["phase"] for row in invalid_rows])
                self.assertTrue(next(row for row in invalid_rows
                                     if row["phase"] == "install-right-panel")[
                                         "physical_attachment_preserved"])
            finally:
                resumed.stop()
            with self.assertRaisesRegex(ValueError, "differs from its persisted"):
                pc_support_loop.Session(folder, infer=None, resume=True,
                                        assembly_definition=replace(PANEL_DEFINITION, version="dev-2"))

    def test_generic_rejection_support_delivery_and_post_support_attachment(self):
        with tempfile.TemporaryDirectory() as temp:
            session = pc_support_loop.Session(Path(temp) / "panel-support", infer=None,
                                             assembly_definition=PANEL_DEFINITION)
            try:
                session.start()
                trial = session.trial

                def publish():
                    return session.send(trial.observations)

                publish()
                for command in ("grab base-rail", "mount rail-slot", "next", "grab left-panel",
                                "mount right-slot"):
                    trial.command(command)
                    publish()
                guidance = session.fact["guidance"]
                self.assertEqual(guidance["problem"], "unexpected_mount")
                self.assertEqual(guidance["expected_mount"], "left-slot")
                self.assertEqual(guidance["attempted_target"], "right-slot")
                session.candidate = {"text":guidance["text"], "evidence":guidance["evidence_ids"]}
                approved = session.decide({"version":session.version, "action":"approve"})["hint"]
                delivery = session._unity_support_delivery(session.token, approved)
                self.assertEqual(delivery["support_id"], approved["id"])
                self.assertEqual(delivery["support_plan"]["target_location"], "left-slot")
                self.assertEqual(delivery["assembly_definition_ref"],
                                 {"definition_id":"panel-kit", "version":"dev-1"})
                self.assertEqual(delivery["phase"], "install-left-panel")
                self.assertEqual(delivery["status"], "hold")
                self.assertFalse(delivery["has_positions"])

                trial.command("mount left-slot")
                publish()
                self.assertEqual(session.support_record["result"], "attached_after_approval")
                self.assertEqual(session.support_record["target_part"], "left-panel")
            finally:
                session.stop()

    def test_definition_serialization_round_trip_and_dependency_validation(self):
        wire = pc_guidance.assembly_definition_to_dict(PANEL_DEFINITION)
        self.assertEqual(pc_guidance.assembly_definition_from_dict(wire), PANEL_DEFINITION)
        wire["steps"][-1]["prerequisites"] = ["missing-phase"]
        with self.assertRaises(ValueError):
            pc_guidance.assembly_definition_from_dict(wire)

    def test_definition_reference_mismatch_holds_dag_interpretation(self):
        trial = Trial("panel-definition-mismatch", PANEL_DEFINITION)
        token = pc_support_loop.capture(trial.observations)
        token["assembly_definition_ref"] = {"definition_id":"panel-kit", "version":"dev-2"}
        progress = pc_guidance.assembly_progress(token, PANEL_DEFINITION)
        self.assertEqual(progress["status"], "unavailable")
        self.assertEqual(progress["reason"], "assembly_definition_identity_mismatch")
        self.assertEqual(progress["ready_steps"], [])

    def test_removing_prerequisite_preserves_downstream_physical_observations(self):
        trial = Trial("panel-cascade", PANEL_DEFINITION)
        for command in ("grab base-rail", "mount rail-slot", "next", "next",
                        "grab left-panel", "mount left-slot", "grab right-panel",
                        "mount right-slot", "next", "grab cross-brace", "mount brace-slot"):
            trial.command(command)
        before = len([row for row in trial.observations
                      if row.get("kind") == "operation" and row.get("action") == "detach"])
        trial.command("detach base-rail")
        self.assertEqual(trial.installed, {"left-panel":"left-slot",
                                           "right-panel":"right-slot",
                                           "cross-brace":"brace-slot"})
        detach_rows = [row for row in trial.observations
                       if row.get("kind") == "operation" and row.get("action") == "detach"]
        self.assertEqual(len(detach_rows), before + 1)
        self.assertEqual(detach_rows[-1]["object_id"], "base-rail")
        self.assertEqual(trial._step_states()["install-base-rail"], "started")
        token = pc_support_loop.capture(trial.observations)
        token["assembly_definition_ref"] = {"definition_id":"panel-kit", "version":"dev-1"}
        progress = pc_guidance.assembly_progress(token, PANEL_DEFINITION)
        self.assertEqual(progress["status"], "available")
        self.assertEqual(progress["completed_phases"], [])
        self.assertEqual({row["part"] for row in progress["invalidated_steps"]},
                         {"left-panel", "right-panel", "cross-brace"})
        self.assertTrue(all(row["physical_attachment_preserved"]
                            for row in progress["invalidated_steps"]))
        self.assertEqual({step.phase for step in trial._ready()}, {"install-base-rail"})
        replayed = Trial("panel-cascade-restored", PANEL_DEFINITION)
        replayed.restore(trial.observations)
        self.assertEqual(replayed.installed, trial.installed)
        self.assertEqual(completed_phases(PANEL_DEFINITION, replayed.installed), set())

        # Re-establishing the prerequisite makes still-present downstream parts
        # logically valid again without fabricating new attach observations.
        attach_count = len([row for row in trial.observations
                            if row.get("kind") == "operation" and row.get("action") == "attach"])
        trial.command("grab base-rail")
        trial.command("mount rail-slot")
        self.assertEqual(len([row for row in trial.observations
                              if row.get("kind") == "operation" and row.get("action") == "attach"]),
                         attach_count + 1)
        self.assertEqual(len(completed_phases(PANEL_DEFINITION, trial.installed)), 4)


if __name__ == "__main__":
    unittest.main()
