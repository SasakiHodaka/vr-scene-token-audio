import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pc_live_context import subject
from pc_live_context import resolve_speech_target
from pc_voice import review_caption


class SpeechTargetTests(unittest.TestCase):
    def test_correction_is_only_a_suggestion(self):
        result = review_caption("上田を確認して")
        self.assertEqual(result["text"], "上田を確認して")
        self.assertEqual(result["candidate"], "上板を確認して")
        self.assertTrue(result["needs_check"])
        for text in ("上田さんに確認", "上田と脚", "上板と脚", "それ"):
            self.assertIsNone(review_caption(text)["candidate"])
            self.assertTrue(review_caption(text)["needs_check"])
        self.assertFalse(review_caption("上板を確認")["needs_check"])

    def test_asr_near_miss_is_held(self):
        self.assertIsNone(subject("上田を確認して"))

    def test_explicit_correction_selects_the_corrected_part(self):
        self.assertEqual(subject("脚じゃなく上板についてです"), "upper-board")
        self.assertEqual(subject("上板ではなく脚を見て"), "magnetic-leg")
        self.assertIsNone(subject("脚ではなく上板と脚を確認"))

    def test_clear_target_is_selected(self):
        self.assertEqual(subject("上板を見せて"), "upper-board")
        self.assertEqual(subject("脚を見せて"), "magnetic-leg")

    def test_multiple_targets_are_held(self):
        self.assertIsNone(subject("脚と上板を確認して"))

    def test_contextual_target_requires_deictic_attachment_issue_and_one_observed_part(self):
        held = {"held_parts": {"magnetic-leg": "session/4"}}
        inferred = resolve_speech_target("これが入らない", held, 2.0)
        self.assertEqual(inferred, {"part": "magnetic-leg", "basis": "single-observed-held-part",
                                    "evidence_ids": ["session/4"]})
        self.assertIsNone(resolve_speech_target("これですか", held, 2.0))
        self.assertIsNone(resolve_speech_target("上田が入らない", held, 2.0))
        self.assertIsNone(resolve_speech_target("これが入らない", {
            "held_parts": {"magnetic-leg": "session/4", "upper-board": "session/8"}}, 2.0))

    def test_explicit_label_overrides_context_and_recent_rejection_expires(self):
        context = {"held_parts": {"magnetic-leg": "session/4"},
                   "latest_rejection": {"part": "magnetic-leg", "event_id": "session/7", "at_s": 1.0},
                   "recent_rejections": [{"part": "magnetic-leg", "event_id": "session/7", "at_s": 1.0}]}
        self.assertEqual(resolve_speech_target("上板が入らない", context, 2.0)["part"], "upper-board")
        self.assertEqual(resolve_speech_target("これが入らない", {
            "held_parts": {}, "recent_rejections": context["recent_rejections"]}, 5.0)["part"], "magnetic-leg")
        self.assertIsNone(resolve_speech_target("これが入らない", {
            "held_parts": {}, "recent_rejections": context["recent_rejections"]}, 7.0))
        self.assertIsNone(resolve_speech_target("これが入らない", {
            "held_parts": {}, "recent_rejections": [
                {"part": "magnetic-leg", "event_id": "s/1", "at_s": 1.0},
                {"part": "upper-board", "event_id": "s/2", "at_s": 2.0}]}, 3.0))

    def test_summary_abstains_on_held_and_failure_conflict(self):
        context = {"summary": {"current_target": None,
                                "held_parts": [{"part": "upper-board", "event_id": "s/grab"}],
                                "recent_rejections": [{"part": "magnetic-leg", "event_id": "s/reject",
                                                       "at_s": 1.5}]}}
        self.assertIsNone(resolve_speech_target("それが入らない", context, 2.0))

    def test_explicit_current_reference_disambiguates_active_part(self):
        context = {"summary": {"current_target": None,
                                "held_parts": [{"part": "magnetic-leg", "event_id": "s/grab"}],
                                "recent_rejections": [{"part": "upper-board", "event_id": "s/reject",
                                                       "at_s": 1.5}]}}
        self.assertEqual(resolve_speech_target("今のこれが入らない", context, 2.0)["part"], "magnetic-leg")

    def test_summary_resolves_past_failure_and_current_target(self):
        context = {"summary": {"current_target": {"part": "upper-board", "event_id": "s/move", "at_s": 1.9},
                                "held_parts": [],
                                "recent_rejections": [{"part": "magnetic-leg", "event_id": "s/reject",
                                                       "at_s": 1.5}]}}
        self.assertEqual(resolve_speech_target("さっき失敗した部品は", context, 2.0)["part"], "magnetic-leg")
        self.assertEqual(resolve_speech_target("今作業中の部品を確認して", context, 2.0)["part"], "upper-board")


if __name__ == "__main__":
    unittest.main()
