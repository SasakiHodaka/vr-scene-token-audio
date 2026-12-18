import io
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from test_scene_token_work_support import KNOWLEDGE, fixture as support_fixture, with_rotations
from run_scene_token_session import asr_command
from scene_token_support_dialogue import apply_action, call_model, context, model_job, recognize_capture
from scene_token_work_support import choose_compositions, evaluate
from test_unity_observation_pipeline import records
from unity_observation_pipeline import deliver, produce


def fixture(explicit=True):
    rows = [row for row in with_rotations(support_fixture()) if row["observed_at_s"] <= .7]
    def add(at, **fields):
        rows.append({**rows[0], **fields, "observed_at_s": at,
                     "sequence": len(rows)+1, "event_id": f"unit/{len(rows)}"})
    if explicit:
        add(.72, kind="relation", relation_id="speech-step", relation_kind="refers_to",
            action="add", subject_id="question", target_id="board-mount")
        add(.74, kind="relation", relation_id="speech-part", relation_kind="refers_to_part",
            action="add", subject_id="question", target_id="board")
    add(.8, kind="speech", actor_id="worker", utterance_id="question", action="end")
    add(.9, kind="native", actor_id="worker", utterance_id="question", action="speech_transcript",
        source="manual_transcript", evidence_note="これはどこにつける？")
    add(1.1, kind="session_end")
    return rows


class DialogueSupportTests(unittest.TestCase):
    def test_asr_backend_selects_windows_or_local_whisper_without_cloud(self):
        with patch.dict("os.environ", {"SCENE_TOKEN_ASR_BACKEND": "windows"}, clear=True):
            windows = asr_command("ja-JP")
        self.assertTrue(windows[-3].endswith("Invoke-SceneTokenWindowsAsr.ps1"))
        with patch.dict("os.environ", {"SCENE_TOKEN_ASR_BACKEND": "whisper.cpp",
                                        "SCENE_TOKEN_WHISPER_CPP": r"C:\bin\whisper-cli.exe",
                                        "SCENE_TOKEN_WHISPER_MODEL": r"C:\models\ggml-small.bin"}, clear=True):
            local = asr_command("ja-JP")
        self.assertTrue(local[local.index("-File") + 1].endswith("Invoke-SceneTokenWhisperCppAsr.ps1"))
        self.assertEqual(local[local.index("-Language") + 1], "ja")
        self.assertIn(r"C:\models\ggml-small.bin", local)

    def test_asr_backend_rejects_missing_local_whisper_configuration(self):
        with patch.dict("os.environ", {"SCENE_TOKEN_ASR_BACKEND": "whisper.cpp",
                                        "SCENE_TOKEN_WHISPER_CPP": "",
                                        "SCENE_TOKEN_WHISPER_MODEL": ""}, clear=True):
            with self.assertRaisesRegex(ValueError, "SCENE_TOKEN_WHISPER_CPP"):
                asr_command("ja-JP")

    def test_quiet_capture_is_boosted_for_windows_asr_with_original_evidence_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            descriptor = Path(folder) / "clip.capture.json"
            capture = {"session_id": "trial", "actor_id": "worker", "utterance_id": "u1"}
            descriptor.write_text(json.dumps(capture), encoding="utf-8")
            audio = descriptor.with_name("clip.wav")
            frame = (50, -50) * 8000 + (30000,)
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                wav.writeframes(struct.pack(f"<{len(frame)}h", *frame))
            original = audio.read_bytes()
            with patch("scene_token_recorded_advice.subprocess.run") as recognizer:
                recognizer.return_value = subprocess.CompletedProcess([], 0, stdout=b"Where?")
                receipt = recognize_capture(descriptor, "trial", asr_command("ja-JP"))
                delivered = recognizer.call_args.kwargs["input"]
            with wave.open(io.BytesIO(delivered), "rb") as wav:
                self.assertEqual((wav.getframerate(), wav.getnframes()), (16000, len(frame)))
                self.assertEqual(struct.unpack("<hh", wav.readframes(2)), (800, -800))
                wav.setpos(len(frame) - 1)
                self.assertEqual(struct.unpack("<h", wav.readframes(1)), (32767,))
            self.assertEqual(audio.read_bytes(), original)
            self.assertEqual(receipt, {**capture, "text": "Where?", "audio_sha256": sha256(original).hexdigest()})

    def test_detected_audio_timing_is_preserved_separately_from_arrival(self):
        rows = fixture()
        for row in rows:
            if row["kind"] == "speech":
                row["source"] = "microphone_vad"
                row["audio_at_s"] = .63 if row["action"] == "start" else .76
        packet = produce(rows, {})
        delivered = deliver(packet, "F", 2)
        result = context(delivered)
        self.assertEqual(result["utterance_id"], "question")
        self.assertAlmostEqual(result["speech"]["start_s"], .63)
        self.assertAlmostEqual(result["speech"]["end_s"], .76)


    def test_correction_updates_dialogue_and_keeps_original_evidence_after_window_changes(self):
        rows = fixture(False)[:-1]
        original = rows[-1]
        first = {**original, 'event_id': 'unit/correction1', 'sequence': original['sequence'] + 1,
                 'observed_at_s': 1.1, 'action': 'speech_transcript_corrected', 'known': True,
                 'source': 'operator_transcript_correction', 'source_event_id': original['event_id'],
                 'evidence_note': 'Which board?'}
        second = {**first, 'event_id': 'unit/correction2', 'sequence': first['sequence'] + 1,
                  'observed_at_s': 2.1, 'source_event_id': first['event_id'], 'evidence_note': 'Where is the board?'}
        dialogue = context(deliver(produce([*rows, first, second], {}), 'W', 3))
        self.assertEqual(dialogue['speech']['text'], second['evidence_note'])
        self.assertEqual(dialogue['transcript_revision'], second['event_id'])
        self.assertTrue({row['event_id'] for row in (original, first, second)} <= set(dialogue['evidence_ids']))
        second['source_event_id'] = original['event_id']
        with self.assertRaisesRegex(ValueError, 'current unconfirmed transcript'):
            produce([*rows, first, second], {})

    def test_unique_phase_part_link_can_replace_direct_speech_part_link(self):
        rows = fixture()
        direct = next(row for row in rows if row.get("relation_id") == "speech-part")
        direct.update(kind="native", action="unused")
        dialogue = context(deliver(produce(rows, {}), "W", 1))
        self.assertEqual(dialogue["part_id"], "board")
        self.assertNotIn(direct["event_id"], dialogue["evidence_ids"])
        uses = next(row for row in rows if row.get("relation_id") == "step-board")
        self.assertIn(uses["event_id"], dialogue["evidence_ids"])

    def test_verified_reply_reopens_original_question_with_grounded_target(self):
        rows = fixture(False)[:-1]
        def add(at, **fields):
            rows.append({**rows[0], **fields, "observed_at_s": at,
                         "sequence": len(rows)+1, "event_id": f"unit/{len(rows)}"})
        add(1.1, kind="speech", actor_id="worker", utterance_id="reply", action="start")
        add(1.3, kind="speech", actor_id="worker", utterance_id="reply", action="end")
        add(1.4, kind="native", actor_id="worker", utterance_id="reply", action="speech_transcript",
            source="manual_transcript", evidence_note="基板です")
        add(1.45, kind="pose", object_id="board", has_position=True, position={"x": 0, "y": 1, "z": 0})
        add(1.5, kind="pose", object_id="slot-A", has_position=True, position={"x": 1, "y": 1, "z": 0})
        before = deliver(produce(rows, {}), "W", 2)
        self.assertIsNone(context(before, "question")["part_id"])
        add(1.6, kind="native", actor_id="worker", utterance_id="reply", subject_id="question",
            action="speech_target_confirmed", source="operator_verified_reply",
            object_id="board", process_id="board-mount")
        after = deliver(produce(rows, {}), "W", 2)
        dialogue = context(after)
        self.assertEqual((dialogue["utterance_id"], dialogue["confirmation"]["reply_id"],
                          dialogue["part_id"], dialogue["process_id"]),
                         ("question", "reply", "board", "board-mount"))
        self.assertIn(rows[-1]["event_id"], dialogue["evidence_ids"])
        self.assertEqual(dialogue["confirmation"]["reply_kind"], "answer")
        self.assertIn(rows[-4]["event_id"], dialogue["evidence_ids"])
        base = evaluate(after, KNOWLEDGE, next(profile for profile in choose_compositions()
                                                if profile[0] == "C6"))["decision"]
        self.assertIn("direct", model_job(dialogue, base, KNOWLEDGE, "direct")["allowed_actions"])
        self.assertEqual(context(after, "question")["confirmation"]["reply_id"], "reply")
        rows[-1]["actor_id"] = "other"
        with self.assertRaisesRegex(ValueError, "ordered utterances"):
            produce(rows, {})

    def test_overlapping_speakers_and_multiple_grabs_remain_separate_candidates(self):
        entries = [
            (0, {"kind": "session_start"}),
            (.1, {"kind": "operation", "actor_id": "learner", "object_id": "A", "action": "grab"}),
            (.2, {"kind": "operation", "actor_id": "learner", "object_id": "B", "action": "grab"}),
            (.3, {"kind": "speech", "actor_id": "learner", "utterance_id": "question", "action": "start"}),
            (.4, {"kind": "speech", "actor_id": "expert", "utterance_id": "other", "action": "start"}),
            (.5, {"kind": "speech", "actor_id": "learner", "utterance_id": "question", "action": "end"}),
            (.6, {"kind": "speech", "actor_id": "expert", "utterance_id": "other", "action": "end"}),
            (.7, {"kind": "native", "actor_id": "expert", "utterance_id": "other",
                  "action": "speech_transcript", "evidence_note": "Please check."}),
            (.8, {"kind": "native", "actor_id": "learner", "utterance_id": "question",
                  "action": "speech_transcript", "evidence_note": "Where?"}),
            (1.1, {"kind": "session_end"}),
        ]
        dialogue = context(deliver(produce(records(entries), {}), "W", 1))
        self.assertIsNone(dialogue["part_id"])
        self.assertNotIn("part_candidate", dialogue)
        self.assertEqual([row["id"] for row in dialogue["part_candidates"]], ["A", "B"])
        self.assertEqual(dialogue["overlapping_utterances"][0]["actor_id"], "expert")
        self.assertIn(dialogue["overlapping_utterances"][0]["evidence_id"], dialogue["evidence_ids"])

    def test_transcript_preserves_explicit_references_and_withholds_unbound_navigation(self):
        known = deliver(produce(fixture(), {}), "W", 1)
        base = evaluate(known, KNOWLEDGE, next(p for p in choose_compositions() if p[0] == "C6"))["decision"]
        dialogue = context(known, "question")
        self.assertEqual((dialogue["utterance_id"], dialogue["speech"]["actor_id"], dialogue["part_id"],
                          dialogue["process_id"], dialogue["last_observed_operation"]),
                         ("question", "worker", "board", "board-mount", "grab"))
        self.assertEqual(dialogue["speech"]["source"], "manual_transcript")
        job = model_job(dialogue, base, KNOWLEDGE, "direct")
        self.assertIn("direct", job["allowed_actions"])
        hint = model_job(dialogue, base, KNOWLEDGE, "hint")
        self.assertIn("hint", hint["allowed_actions"])
        self.assertNotIn("direct", hint["allowed_actions"])
        result = call_model(hint, [sys.executable, "-c", 'import sys;sys.stdin.read();print(\'{"action":"hint"}\')'])
        self.assertEqual(result, {"action": "hint", "provider_status": "accepted"})
        self.assertNotIn("target_position", apply_action(base, result))
        ambiguous_records = fixture(False)
        next(row for row in ambiguous_records if row.get("action") == "grab")["actor_id"] = "worker"
        uncertain = context(deliver(produce(ambiguous_records, {}), "W", 1))
        self.assertIsNone(uncertain["part_id"])
        self.assertEqual(uncertain["part_candidate"]["id"], "board")
        limited = model_job(uncertain, base, KNOWLEDGE, "direct")
        self.assertEqual(limited["allowed_actions"], ["clarify", "hold"])
        result = call_model(limited, [sys.executable, "-c", 'import sys;sys.stdin.read();print(\'{"action":"direct"}\')'])
        self.assertEqual(result["provider_status"], "invalid-response")
        self.assertNotIn("target_position", apply_action(base, result))

    def test_transcript_requires_a_closed_utterance_from_the_declared_speaker(self):
        events = fixture()
        events[-2]["actor_id"] = "other"
        with self.assertRaisesRegex(ValueError, "unique closed utterance"):
            produce(events, {})
