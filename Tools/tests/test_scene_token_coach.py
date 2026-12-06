import unittest

from test_scene_token_support_dialogue import fixture
from test_scene_token_work_support import KNOWLEDGE
from scene_token_coach import approve, auto_reply, authorized, confirm_target, presentation, snapshot
from scene_token_support_dialogue import FIELDS
from scene_token_work_support import choose_compositions, evaluate
from unity_observation_pipeline import deliver, produce


class CoachTests(unittest.TestCase):
    def test_solo_reply_requires_same_actor_and_explicit_in_scope_name(self):
        view, _ = self.view(False)
        view["version"]["at_s"] = 3
        view["history"] = [
            {"utterance_id": "question", "actor_id": "worker", "transcript": "どこですか", "observed_at_s": 1},
            {"utterance_id": "reply", "actor_id": "worker", "transcript": "基板です。", "observed_at_s": 2.6},
        ]
        cfg = {**KNOWLEDGE, "part_label": "基板", "part_aliases": ["基盤"]}
        waiting = ("question", "worker", 2)
        self.assertEqual(auto_reply(view, waiting, cfg)["reply_id"], "reply")
        for text in ("基板ではありません", "モーターです", "はい"):
            view["history"][-1]["transcript"] = text
            self.assertIsNone(auto_reply(view, waiting, cfg))
        view["history"][-1].update(transcript="基板です", actor_id="other")
        self.assertIsNone(auto_reply(view, waiting, cfg))


    def test_confirmation_binds_recorded_replies_to_current_scope(self):
        view, _ = self.view(True)
        view["history"] = [
            {"utterance_id": "q", "actor_id": "worker", "transcript": "Where?", "observed_at_s": 1},
            {"utterance_id": "r", "actor_id": "worker", "transcript": "Board", "observed_at_s": 2},
        ]
        request = {"session_id": view["session_id"], "revision": view["revision"],
                   "question_id": "q", "reply_id": "r", "part": "untrusted"}
        command = confirm_target(view, request)
        self.assertEqual((command["part"], command["phase"], command["revision"]),
                         ("board", "board-mount", view["revision"]))
        with self.assertRaises(ValueError):
            confirm_target(view, {**request, "reply_id": "q", "question_id": "r"})

    def view(self, explicit, skill=None):
        token = deliver(produce(fixture(explicit), {}), "W", 1)
        name, fields, selection = next(p for p in choose_compositions() if p[0] == "C6")
        row = evaluate(token, KNOWLEDGE, (name, fields | FIELDS, selection))
        if skill:
            row["skill_assessment"] = {"level": skill, "basis": "expert review"}
        base = row["decision"]
        return snapshot(row, base, [], KNOWLEDGE["session_id"], "worker", 1, 4, None), base

    def test_unknown_question_cannot_enable_navigation(self):
        view, _ = self.view(False)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            approve(view, {"session_id": view["session_id"], "revision": view["revision"],
                           "kind": "direct", "text": "Guide"})
        self.assertIsNone(view["question"]["part_id"])
        self.assertEqual(view["navigation"], {})

    def test_reviewed_skill_changes_candidate_order_only_when_target_is_confirmed(self):
        for level, expected in (("novice", "hint"), ("experienced", "prompt")):
            view, _ = self.view(True, level)
            self.assertEqual(view["candidates"][0]["kind"], expected)
            self.assertEqual(view["skill_assessment"]["level"], level)
            uncertain, _ = self.view(False, level)
            self.assertEqual(uncertain["candidates"][0]["kind"], "clarify")

    def test_edited_candidate_requires_current_revision_and_cannot_supply_coordinates(self):
        view, base = self.view(True)
        request = {"session_id": view["session_id"], "revision": view["revision"],
                   "kind": "hint", "text": "Check the orientation first", "target_position": {"x": 900}}
        edited = approve(view, request)
        self.assertTrue(authorized(edited, view))
        self.assertFalse(authorized(edited, {**view, "revision": "updated"}))
        outgoing = presentation(edited, base)
        self.assertEqual(outgoing["dialogue_text"], request["text"])
        self.assertNotIn("target_position", outgoing)
        direct = presentation(approve(view, {**request, "kind": "direct"}), base)
        self.assertEqual(direct["target_position"], base["target_position"])
