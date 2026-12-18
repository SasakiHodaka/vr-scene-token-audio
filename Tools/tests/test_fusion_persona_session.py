import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fusion_persona_policy import Persona, choices_for, choose_part, goal_choices
from run_fusion_persona_session import PersonaSession, collaborate, group_attempts, model_policies


class SessionFixture:
    def __init__(self, question):
        self.question = question
        self.commands = []

    def command(self, action, **fields):
        self.commands.append((action, fields))
        return {
            "id": f"{len(self.commands):03d}", "heldPart": "a",
            "visibleParts": [{"id": "a", "label": "交換用部材"}, {"id": "b", "label": "台座"}],
            "visiblePoints": [
                {"id": "a-port", "partId": "a", "occupied": False, "tags": ["pin"], "accepts": ["slot"]},
                {"id": "b-port", "partId": "b", "occupied": False, "tags": ["slot"], "accepts": ["pin"]},
            ],
        }

    def received_question(self, contract, utterance, *, reply_to=None):
        if reply_to:
            return {"target": "a", "source": "learner_self_report"}
        return self.question


class FusionPersonaSessionTest(unittest.TestCase):
    def test_result_wait_reports_unity_request_timeout(self):
        class RunningEditor:
            def poll(self):
                return None

        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "ready.json").write_text('{"sessionId":"trial"}', encoding="utf-8")
            session = PersonaSession(folder, RunningEditor())
            (folder / "report.json").write_text(
                '{"state":"failed","error":"persona request 010"}', encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "result-010.json: persona request 010"):
                session.wait_for(folder / "result-010.json", 0)

    def test_sdk_status_can_block_second_connector_goal_after_attachment(self):
        class GatedSession(SessionFixture):
            def command(self, action, **fields):
                view = super().command(action, **fields)
                view["phases"] = [{"taskId": "first", "status": "Started"},
                                  {"taskId": "second", "status": "ReadyToStart"}]
                view["visiblePoints"][1]["tags"].append("second")
                if action == "Release":
                    view["attached"] = True
                return view

        session = GatedSession({"target": "a"})
        profile = Persona(connector_goals=("slot", "second"), sdk_goal_phase_ids=("first", "second"),
                          placement_limit=3)
        result = collaborate(session, "F", persona=profile)
        self.assertEqual(result["goals_completed_from_unity_callbacks"], 1)
        self.assertEqual(result["sdk_phase_gate_stop"]["unfinished_predecessors"], {"first": "Started"})
        self.assertEqual(sum(action == "Grab" for action, _ in session.commands), 1)

    def test_sdk_completion_enables_next_phase_after_observation(self):
        class GateSession(SessionFixture):
            def command(self, action, **fields):
                view = super().command(action, **fields)
                view["visiblePoints"][1]["tags"].append("second")
                first_released = any(verb == "Release" for verb, _ in self.commands)
                view["phases"] = [{"taskId": "first", "status": "Succeeded" if first_released else "Started"},
                                  {"taskId": "second", "status": "ReadyToStart"}]
                if action == "Release":
                    view["attached"] = True
                return view

        session = GateSession({"target": "a"})
        persona = Persona(connector_goals=("slot", "second"), sdk_goal_phase_ids=("first", "second"),
                          placement_limit=3)
        result = collaborate(session, "F", persona=persona)
        self.assertIsNone(result["sdk_phase_gate_stop"])
        self.assertEqual([episode["goal_index"] for episode in result["episodes"]], [0, 1])

    def test_ordered_goals_advance_only_on_engine_attachment(self):
        class GoalSession(SessionFixture):
            def command(self, action, **fields):
                view = super().command(action, **fields)
                view["visiblePoints"][1]["tags"].append("second")
                if action == "Release":
                    view["attached"] = sum(verb == "Release" for verb, _ in self.commands) > 1
                return view

        session = GoalSession({"target": "a"})
        profile = Persona(connector_goals=("slot", "second"), placement_limit=3)
        result = collaborate(session, "F", persona=profile)
        self.assertEqual(result["goals_completed_from_unity_callbacks"], 0)
        self.assertEqual([episode["goal_index"] for episode in result["episodes"]], [0])

    def test_multiple_unity_attempts_bind_to_the_same_episode(self):
        groups = group_attempts([{"selected_part": "a", "unity_attempts": 2}, {"selected_part": "b"}],
                                [{"objectId": "a"}, {"objectId": "a"}, {"objectId": "b"}])
        self.assertEqual([len(group) for group in groups], [2, 1])
        with self.assertRaises(ValueError):
            group_attempts([{"selected_part": "a", "unity_attempts": 2}],
                           [{"objectId": "a"}, {"objectId": "b"}])

    def test_retry_uses_observed_failure_and_visible_free_points(self):
        class RetrySession(SessionFixture):
            def command(self, action, **fields):
                view = super().command(action, **fields)
                if action == "Release":
                    view["attached"] = sum(verb == "Release" for verb, _ in self.commands) == 2
                if action == "Observe":
                    view["heldPart"] = ""
                return view

        session = RetrySession({"target": "a"})
        episode, = collaborate(session, "F", persona=Persona(retry_limit=1, alignment_error_m=.1))["episodes"]
        self.assertEqual(episode["attachment_attempts"], 2)
        moves = [fields for verb, fields in session.commands if verb == "MoveHand"]
        self.assertEqual([move["vector"]["y"] for move in moves], [.1, 0])

    def test_goal_selection_uses_connector_and_distance_without_identifier_rank(self):
        view = SessionFixture(None).command("Observe")
        view["visibleParts"].append({"id": "z", "label": "closer"})
        source, mount = view["visiblePoints"]
        source["position"] = {"x": 4, "y": 0, "z": 0}
        mount["position"] = {"x": 0, "y": 0, "z": 0}
        view["visiblePoints"].append({**source, "id": "other", "partId": "z",
                                      "position": {"x": 1, "y": 0, "z": 0}})
        persona = Persona(goal_connector_tag="slot", selection_rank=0)
        self.assertEqual(choose_part(goal_choices(view, set(), persona), persona), "z")
        view["visiblePoints"][-1]["position"] = source["position"]
        self.assertIsNone(choose_part(goal_choices(view, set(), persona), persona))

    def test_hint_precedes_move_and_unity_decides_attachment(self):
        session = SessionFixture({"target": "a"})
        outcome = collaborate(session, "F")
        actions = [action for action, _ in session.commands]
        self.assertLess(actions.index("Grab"), actions.index("Speak"))
        self.assertLess(actions.index("MoveHand"), actions.index("Release"))
        speech = [fields for action, fields in session.commands if action == "Speak"]
        self.assertEqual([row["actor"] for row in speech], ["persona-learner", "persona-expert"])
        self.assertTrue(outcome["episodes"][0]["mount_selected"])
        self.assertNotIn("attached", outcome)

    def test_missing_context_is_recovered_by_a_linked_confirmation(self):
        session = SessionFixture(None)
        episode, = collaborate(session, "W")["episodes"]
        self.assertEqual(episode["clarification_turns"], 1)
        self.assertEqual(episode["initial_guidance"], "clarify")
        self.assertTrue(episode["mount_selected"])
        self.assertIn("MoveHand", [action for action, _ in session.commands])

    def test_selection_is_based_on_ports_without_known_labels_or_ids(self):
        view = SessionFixture(None).command("Observe")
        view["visibleParts"][0]["label"] = "unseen part"
        choices = choices_for(view, {"b"})
        self.assertEqual(list(choices), ["a"])
        self.assertEqual(choices["a"][1]["id"], "b-port")
        self.assertTrue(collaborate(SessionFixture({"target": "a"}), "F",
                                    persona=Persona(alignment_error_m=.2))["episodes"][0]["mount_selected"])

    def test_external_expert_only_sees_delivered_question(self):
        def model(job):
            self.assertEqual(job["received_question"], None)
            self.assertEqual(job["allowed_actions"], ["clarify"])
            return {"action": "clarify"}

        self.assertEqual(model_policies(model)["expert"](None), "clarify")

    def test_compact_model_actions_preserve_candidate_identity(self):
        source = {"position": {"x": 1, "y": 2, "z": 3}}
        target = {"id": "private-internal-point", "position": {"x": 2, "y": 2, "z": 3},
                  "tags": ["private-category"], "accepts": ["private-category"]}

        def model(job):
            if "visible_candidates" in job:
                self.assertEqual(len(job["visible_candidates"]), 32)
                return {"action": "32"}
            self.assertEqual(job["allowed_actions"], ["1", "hold"])
            self.assertNotIn("tags", job["visible_destinations"][0])
            return {"action": "1"}

        policies = model_policies(model, compact=True)
        persona = Persona(connector_knowledge=False)
        choices = {f"part-{index}": (source, target) for index in range(32)}
        self.assertEqual(policies["learner"](choices, persona), "part-31")
        self.assertEqual(policies["choose_destination"](persona, "guidance", [target]), target)

    def test_external_learner_gets_visible_context_and_can_hold(self):
        contexts = []

        def model(job):
            self.assertEqual(job["allowed_actions"], ["visible-mount", "hold"])
            self.assertNotIn("tags", job["visible_destinations"][0])
            return {"action": "hold"}

        def generate(job):
            contexts.append(job)
            return {"question": "作業台のどこを先に確認すればよいですか？"}

        policies = model_policies(model, generate)
        persona = Persona(connector_knowledge=False)
        question = policies["ask_question"](persona, {"heldPart": "visible-part", "visibleParts": [], "phases": []})
        self.assertTrue(question.endswith("？"))
        self.assertEqual(contexts[0]["held_part_id"], "visible-part")
        self.assertIsNone(policies["choose_destination"](persona, "位置を確認してください。", [
            {"id": "visible-mount", "tags": ["private-category"], "accepts": ["private-category"]},
        ]))
