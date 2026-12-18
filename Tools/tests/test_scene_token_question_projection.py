import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_persona_workbench_simulation import simulate
from evaluate_scene_token_semantics import evaluate
from scene_token_question_projection import project_questions
from scene_token_question_knowledge import (
    accept_relationship_delivery, knowledge_stamp, plan_relationship_delivery, restore_requested_relationships,
)
from unity_observation_pipeline import load_json, read_observations

KNOWLEDGE = load_json((Path(__file__).resolve().parents[2] / "docs/fixtures/workbench-question-knowledge.json").read_bytes())


class SemanticEvaluationTest(unittest.TestCase):
    def test_reference_expiry_is_evaluated_at_speech_end_across_engines(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v2"
        original = read_observations(fixture / "observations.jsonl")
        label = next(row for row in load_json((fixture / "design.json").read_bytes())["labels"]
                     if row["utterance_id"] == "reference")
        end = next(row for row in original if row.get("utterance_id") == "reference" and row.get("action") == "end")
        reference = next(row for row in original if row.get("subject_id") == "reference"
                         and row.get("relation_kind") == "refers_to_part")
        rows = [{**row, "valid_until_s": end["observed_at_s"]} if row is reference else row for row in original]
        question = next(row for row in project_questions(rows) if row["utterance_id"] == "reference")
        self.assertIsNone(question["target"])

        def model(job):
            return {"intent": label["intent"], "part_id": reference["target_id"],
                    "evidence_ids": [job["transcript_evidence_id"], reference["event_id"]]}

        condition = {"id": "expiry", "kinds": sorted({row["kind"] for row in rows}),
                     "direct_context": True, "token_fields": "all"}
        score, = evaluate(rows, [label], condition, model)["scores"]
        self.assertEqual(score["model_reason"], "invalid_model_target_evidence")
        self.assertIsNone(score["target"])

    def test_compact_history_scores_roots_from_the_actual_model_input(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v2"
        records = read_observations(fixture / "observations.jsonl")
        design = load_json((fixture / "design.json").read_bytes())
        labels = [label for label in design["labels"] if label["utterance_id"] == "orientation"]
        condition = {"id": "window", "kinds": sorted({row["kind"] for row in records}),
                     "direct_context": True, "token_fields": "all", "compact_context": True,
                     "recent_per_kind": 2, "history_seconds": 1}

        def model(job):
            available = {row["event_id"] for row in job["scene_token"]["observations"]}
            available.add(job["transcript_evidence_id"])
            self.assertEqual(sum(bool(set(group) & available) for group in labels[0]["required_root_groups"]), 1)
            return {"intent": "ask_orientation", "part_id": None, "evidence_ids": [job["transcript_evidence_id"]]}

        report = evaluate(records, labels, condition, model)
        self.assertEqual(len(report["measured_model_calls"]), 1)
        self.assertEqual(report["summary"]["available_root_groups"], 1)
        self.assertEqual(report["summary"]["annotated_root_groups"], 2)

    def test_transcript_id_is_required_in_both_token_presentations(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-groq-pilot"
        records = read_observations(fixture / "observations.jsonl")
        labels = load_json((fixture / "design.json").read_bytes())["labels"]
        for compact in (False, True):
            condition = {"id": "direct", "kinds": ["operation"], "direct_context": True,
                         "token_fields": "all", "compact_context": compact}
            for transcript_roots in ([], ["fit/11"]):
                with self.subTest(compact=compact, transcript_roots=transcript_roots):
                    def model(job):
                        self.assertIn("must include transcript_evidence_id", job["instruction"])
                        self.assertEqual(job["transcript_evidence_id"], "fit/11")
                        return {"intent": "ask_mount_location", "part_id": "bracket",
                                "evidence_ids": ["fit/8", *transcript_roots]}

                    score, = evaluate(records, labels, condition, model)["scores"]
                    self.assertEqual(score["available_annotated_root_groups"], 2)
                    self.assertEqual(score["target_outcome"], "correct" if transcript_roots else "information_hold")
                    self.assertEqual(score["model_reason"], None if transcript_roots else "invalid_model_target_evidence")

    def test_direct_context_uses_speech_end_and_rejects_unobserved_target(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v2"
        records = read_observations(fixture / "observations.jsonl")
        design = load_json((fixture / "design.json").read_bytes())
        labels = [label for label in design["labels"] if label["utterance_id"] == "reference"]
        seen = []

        def model(job):
            seen.append(job["utterance_id"])
            latest = job["observations"][-1]
            self.assertEqual((latest["action"], latest["utterance_id"]), ("end", "reference"))
            self.assertNotIn("labels", job)
            return {"intent": "ask_mount_location", "part_id": "unobserved",
                    "evidence_ids": [job["transcript_evidence_id"], latest["event_id"]]}

        report = evaluate(records, labels, {"id": "direct", "kinds": ["relation"], "direct_context": True},
                          model, model_utterances={"reference"})
        self.assertEqual(seen, ["reference"])
        score, = report["scores"]
        self.assertEqual(score["target_outcome"], "information_hold")
        self.assertEqual(score["model_reason"], "invalid_model_target_evidence")

    def test_observed_reference_can_differ_from_held_part_and_conflict_holds(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v2"
        records = read_observations(fixture / "observations.jsonl")
        design = load_json((fixture / "design.json").read_bytes())
        knowledge = load_json((fixture / "knowledge.json").read_bytes())
        rows = project_questions(records, knowledge=knowledge)
        subjects = {row["utterance_id"]: row for row in rows}
        self.assertEqual(subjects["reference"]["target"], "clip")
        self.assertEqual(subjects["reference"]["inferred_target"]["source"], "observed_reference")
        self.assertIsNone(subjects["conflict"]["target"])
        self.assertIsNone(subjects["withdrawn"]["target"])
        self.assertIsNone(subjects["unseen"]["target"])
        self.assertEqual(subjects["later-progress"]["observed_phase_link"]["process_id"], "check-panel")
        self.assertEqual(len(design["labels"]), 15)

    def test_scoring_keeps_ambiguity_and_rejects_foreign_model_evidence(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/semantic-grounding-v1"
        records = read_observations(fixture / "observations.jsonl")
        design = load_json((fixture / "design.json").read_bytes())
        condition = design["conditions"][1]

        def model(job):
            self.assertNotIn("labels", job)
            self.assertNotIn("expected_target", job)
            return {"part_id": "bracket", "intent": "ask_mount_location", "evidence_ids": ["not-observed"]}

        report = evaluate(records, design["labels"], condition, model)
        scores = {row["utterance_id"]: row for row in report["scores"]}
        self.assertEqual(scores["mount"]["target_outcome"], "correct")
        self.assertTrue(scores["mount"]["satisfies_annotated_root_groups"])
        self.assertEqual(scores["ambiguous"]["target_outcome"], "appropriate_hold")
        self.assertEqual(scores["novel"]["model_reason"], "invalid_model_evidence")
        self.assertEqual(scores["novel"]["target_outcome"], "information_hold")


class QuestionProjectionTest(unittest.TestCase):
    def setUp(self):
        self.records, _ = simulate(1, "novice", "hint")
        self.transcript_index = next(
            i for i, record in enumerate(self.records)
            if record.get("action") == "speech_transcript" and record.get("utterance_id") == "question-1"
        )

    def test_delayed_transcript_uses_question_time_state(self):
        transcript = self.records.pop(self.transcript_index)
        transcript["sequence"] = self.records[-1]["sequence"] + 1
        transcript["observed_at_s"] = self.records[-1]["observed_at_s"] + 1
        self.records.append(transcript)
        result = project_questions(self.records)[-1]
        self.assertEqual(result["utterance_id"], "question-1")
        self.assertEqual(result["target"], "magnetic-leg")
        self.assertEqual(result["highlight"]["position"], dict(x=0, y=0, z=1))
        self.assertEqual(result["analysis"]["process_id"], "landing-leg")

    def test_gap_between_question_and_transcript_requests_clarification(self):
        before = self.records[self.transcript_index - 1]
        self.records.insert(self.transcript_index, {**before, "kind": "gap"})
        result = project_questions(self.records)[0]
        self.assertIsNone(result["target"])
        self.assertIsNone(result["highlight"])
        self.assertTrue(result["clarification"])

    def test_second_held_part_requests_clarification(self):
        grab = self.records[self.transcript_index - 3]
        self.assertEqual(grab["action"], "grab")
        self.records.insert(self.transcript_index - 2, {**grab, "object_id": "upper-board"})
        result = project_questions(self.records)[0]
        self.assertIsNone(result["target"])
        self.assertTrue(result["clarification"])

    def test_named_part_can_differ_from_held_part(self):
        self.records[self.transcript_index]["evidence_note"] = "上部基板はどこに付けるの？"
        result = project_questions(self.records, knowledge=KNOWLEDGE)[0]
        self.assertEqual(result["target"], "upper-board")
        self.assertEqual(result["mount_candidate"]["mount_id"], "board-slot")
        self.assertIsNone(result["analysis"])

    def test_progress_and_search_questions_do_not_assume_the_held_part(self):
        transcript = self.records[self.transcript_index]
        for sentence, intent in (("次の工程を教えてください。", "ask_progress"),
                                 ("部品はどこにありますか？", "ask_part_location")):
            transcript["evidence_note"] = sentence
            result = project_questions(self.records)[0]
            self.assertEqual(result["intent"], intent)
            self.assertIsNone(result["target"])

    def test_phase_part_relationship_can_be_reconstructed_from_shared_knowledge(self):
        records = [event for event in self.records if event["kind"] != "relation"]
        result = project_questions(records, knowledge=KNOWLEDGE)[0]
        self.assertEqual(result["analysis"]["process_id"], "landing-leg")
        self.assertEqual(result["analysis"]["relation_source"], "work_knowledge")

    def test_model_candidate_keeps_clarification_and_rejects_foreign_evidence(self):
        self.records[self.transcript_index]["evidence_note"] = "支えのパーツはどこに付けるの？"

        def model(job):
            evidence = job["candidates"]["magnetic-leg"]["observation_ids"]
            return {"part_id": "magnetic-leg", "evidence_ids": evidence}

        result = project_questions(self.records, knowledge=KNOWLEDGE, model=model)[0]
        self.assertEqual(result["inferred_target"]["source"], "external_model")
        self.assertIsNone(result["highlight"])
        self.assertTrue(result["clarification"])
        result = project_questions(self.records, knowledge=KNOWLEDGE, model=lambda _: {
            "part_id": "magnetic-leg", "evidence_ids": ["foreign-event-id"],
        })[0]
        self.assertNotIn("inferred_target", result)
        self.assertEqual(result["model_reason"], "invalid_model_evidence")

    def test_unknown_phrasing_can_return_an_unconfirmed_model_intent(self):
        self.records[self.transcript_index]["evidence_note"] = "どうすれば組み合わせられますか？"

        def model(job):
            self.assertIn("ask_mount_location", job["allowed_intents"])
            return {"part_id": "magnetic-leg", "intent": "ask_mount_location",
                    "evidence_ids": job["candidates"]["magnetic-leg"]["observation_ids"]}

        result = project_questions(self.records, knowledge=KNOWLEDGE, model=model)[0]
        self.assertEqual(result["inferred_target"]["intent"], "ask_mount_location")
        self.assertIsNone(result["target"])
        self.assertTrue(result["clarification"])

    def test_changed_catalog_recovers_the_original_observed_relation(self):
        delivery = plan_relationship_delivery(self.records, KNOWLEDGE, knowledge_stamp(KNOWLEDGE))
        self.assertEqual(len(delivery["omitted"]), 2)
        local = {**KNOWLEDGE, "parts": {"magnetic-leg": KNOWLEDGE["parts"]["magnetic-leg"]}}
        trusted, requests = accept_relationship_delivery(delivery, local)
        self.assertEqual(requests, {"step-part/upper-board": "upper-board"})
        restored = restore_requested_relationships(delivery, self.records, requests)
        self.assertEqual(accept_relationship_delivery(restored, local)[1], {})
        second = project_questions(restored["records"], knowledge=trusted)[-1]
        self.assertEqual(second["analysis"]["process_id"], "upper-board")
        self.assertIsNone(second.get("mount_candidate"))

    def test_conflicting_observed_phase_keeps_root_and_blocks_mount_candidate(self):
        relation = next(e for e in self.records if e.get("relation_id") == "step-part/landing-leg")
        relation["subject_id"] = "upper-board"
        result = project_questions(self.records, knowledge=KNOWLEDGE)[0]
        self.assertIsNone(result.get("mount_candidate"))
        self.assertEqual(result["knowledge_conflict"]["evidence_ids"], [relation["event_id"]])

    def test_retraction_is_not_omitted_or_reinstated_by_the_catalog(self):
        relation = next(e for e in self.records if e.get("relation_id") == "step-part/landing-leg")
        self.records.insert(self.transcript_index - 3, {**relation, "action": "retract", "sequence": -1})
        delivery = plan_relationship_delivery(self.records, KNOWLEDGE, knowledge_stamp(KNOWLEDGE))
        self.assertNotIn("step-part/landing-leg", delivery["omitted"])
        self.assertIsNone(project_questions(delivery["records"], knowledge=KNOWLEDGE)[0]["analysis"])
