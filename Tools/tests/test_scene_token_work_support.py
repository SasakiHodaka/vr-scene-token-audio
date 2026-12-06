from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import unittest

from test_unity_observation_pipeline import records
from scene_token_learning import context_key
from scene_token_work_support import LiveWindows, compare, follow, training_examples
from unity_observation_pipeline import encode, produce, read_observations

KNOWLEDGE = {"session_id": "unit-fixture", "task": "board-mount", "part": "board", "target": "slot-A",
             "task_label": "Mount the board", "part_label": "Board", "target_label": "Slot A",
             "basis": "Author-specified synthetic work knowledge"}
GUIDE = {"status": "guide", "target": "slot-A", "roots": ["unit/1", "unit/2", "unit/3", "unit/4", "unit/5"]}


def fixture():
    return records([
        (0, {"kind": "session_start"}),
        (.1, {"kind": "process", "process_id": "board-mount", "process_state": "started"}),
        (.2, {"kind": "relation", "action": "add", "relation_id": "step-board", "relation_kind": "uses_part",
              "subject_id": "board-mount", "target_id": "board"}),
        (.3, {"kind": "native", "source": "explicit_connection_marker", "action": "unattached_snapshot",
              "object_id": "board"}),
        (.4, {"kind": "pose", "has_position": True, "object_id": "board", "position": {"x": 0, "y": 1, "z": 0}}),
        (.5, {"kind": "pose", "has_position": True, "object_id": "slot-A", "position": {"x": 1, "y": 1, "z": 0}}),
        (.6, {"kind": "operation", "action": "grab", "object_id": "board"}),
        (.7, {"kind": "speech", "action": "start", "actor_id": "worker", "utterance_id": "question"}),
        (1.2, {"kind": "operation", "action": "attach", "object_id": "board", "target_id": "slot-A"}),
        (2.2, {"kind": "process", "process_id": "board-mount", "process_state": "completed"}),
        (3.2, {"kind": "session_end"}),
    ])


class WorkSupportTests(unittest.TestCase):
    def test_no_support_preserves_token_replay_but_blocks_live_guidance(self):
        observations = [{**row, "support_condition": "none"} for row in fixture()]
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            log = folder / "observations.jsonl"
            log.write_bytes(b"".join(encode(row) + b"\n" for row in observations[:-1]))
            records = read_observations(log)
            self.assertEqual(produce(records, {})["metadata"]["support_condition"], "none")
            with self.assertRaisesRegex(ValueError, "no-support"):
                follow(log, KNOWLEDGE)
            self.assertFalse((folder / "support-worker.active").exists())
            with log.open("ab") as output:
                output.write(encode({**observations[-1], "support_condition": "proposed"}) + b"\n")
            with self.assertRaisesRegex(ValueError, "Mixed assistance condition"):
                read_observations(log)

    def test_composition_removal_changes_the_same_support_decision(self):
        cases = [{"id": "guide", "at": 1, "expected": GUIDE},
                 {"id": "installed", "at": 2, "expected": {"status": "hold"}},
                 {"id": "complete", "at": 3, "expected": {"status": "complete"}}]
        rows = {(r["case"], r["composition"]): r for r in compare(fixture(), KNOWLEDGE, cases)}
        for composition in ("C1", "C2", "C3", "C4", "without-relations", "without-space", "without-work"):
            self.assertEqual(rows["guide", composition]["decision"]["status"], "hold")
        full, compact = rows["guide", "C5"], rows["guide", "C6"]
        self.assertEqual(compact["decision"], full["decision"])
        self.assertEqual(compact["score"], "correct")
        self.assertLess(compact["token_bytes"], full["token_bytes"])
        self.assertEqual(rows["installed", "C6"]["decision"]["reason"], "installed-at-target-awaiting-phase-completion")
        self.assertEqual(rows["complete", "C6"]["decision"]["status"], "complete")

    def test_unknown_conflicting_and_wrong_targets_hold(self):
        for index, update, at, reason in [
            (5, {"kind": "native"}, 1, "target_position-not-observed"),
            (8, {"target_id": "wrong-socket"}, 2, "unexpected-or-unknown-attachment-target"),
            (6, {"kind": "relation", "relation_id": "other", "relation_kind": "uses_part", "action": "add",
                 "subject_id": "board-mount", "target_id": "not-board"}, 1, "phase-part-multiple-targets"),
            (2, {"kind": "gap"}, 1, "source-observation-gap"),
            (3, {"known": False}, 1, "connection-not-observed"),
        ]:
            with self.subTest(reason=reason):
                observations = fixture()
                observations[index].update(update)
                rows = compare(observations, KNOWLEDGE, [{"id": "test", "at": at, "expected": {"status": "hold"}}])
                answer = next(r["decision"] for r in rows if r["composition"] == "C6")
                self.assertEqual((answer["status"], answer["reason"]), ("hold", reason))

    def test_live_windows_match_replay_even_across_partial_lines(self):
        observations = fixture()
        wire = [encode(row) + b"\n" for row in observations]
        stream = BytesIO(b"".join(wire[:8]) + wire[8][:50])
        windows = LiveWindows()
        first = windows.read(stream)
        offset = stream.tell()
        stream.seek(0, 2)
        stream.write(wire[8][50:] + b"".join(wire[9:]))
        stream.seek(offset)
        self.assertEqual(first + windows.read(stream), produce(observations, {})["tokens"])
        self.assertTrue(windows.closed)

    def test_live_journal_links_guidance_to_later_operation(self):
        observations = fixture()
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            log = folder / "observations.jsonl"
            log.write_bytes(b"".join(encode(row) + b"\n" for row in observations[:9]))
            capture = produce(observations, {})
            active = {**capture, "tokens": [capture["tokens"][1]]}
            context = context_key(active, KNOWLEDGE["task"])
            policy = {"training_sessions": ["other"], "rules": {context: {"composition": "C1"}}}
            worker = Thread(target=follow, args=(log, KNOWLEDGE),
                            kwargs={"learned_policy": (policy, "fixture-policy")}, daemon=True)
            worker.start()
            latest = folder / "support-latest.json"
            try:
                deadline = monotonic() + 5
                while not latest.exists() and monotonic() < deadline:
                    sleep(.02)
                guide = json.loads(latest.read_bytes())
                self.assertEqual(guide["status"], "guide")
            finally:
                with log.open("ab") as stream:
                    for row in observations[9:]:
                        stream.write(encode(row) + b"\n")
                worker.join(5)
            self.assertFalse(worker.is_alive())
            outcome = [json.loads(line) for line in next(folder.glob("support-events-*.jsonl")).read_bytes().splitlines()]
            opening, followup = [row for row in outcome if row["support_id"] == guide["support_id"]]
            self.assertEqual(opening["event"], "decision")
            self.assertEqual(opening["learned_policy"]["recommendation"], {"composition": "C1"})
            self.assertEqual(opening["learned_policy"]["selected_composition"], "C6")
            self.assertEqual(followup["event"], "after")
            self.assertEqual(followup["operations_and_phases"][0]["action"], "attach")
            self.assertGreater(followup["token"]["tokens"][0]["snapshot"]["last_sequence"],
                               opening["token"]["tokens"][0]["snapshot"]["last_sequence"])
            display = {"session_id": guide["session_id"], "clock_id": guide["clock_id"],
                       "support_id": guide["support_id"], "event_type": "presented",
                       "unity_displayed_at_s": 1.1, "token_at_s": guide["at_s"], "token_sequence": guide["sequence"]}
            examples = training_examples(outcome, [display])
            self.assertEqual(examples[0]["observations_after_presentation"][0]["action"], "attach")
            self.assertIsNotNone(examples[0]["token_after"])
            display["unity_displayed_at_s"] = 1.3
            self.assertNotIn("attach", [op.get("action") for op in
                                       training_examples(outcome, [display])[0]["observations_after_presentation"]])
