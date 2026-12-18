from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import unittest

from test_unity_observation_pipeline import records
from scene_token_coach import active_view, approve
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


def with_rotations(observations):
    """Add explicit quaternion samples only to cases that require a pose guide."""
    events = [(row["observed_at_s"], {k: v for k, v in row.items() if k not in {
        "schema", "session_id", "clock_id", "coordinate_frame", "execution_mode", "event_id",
        "sequence", "observed_at_s", "known"}}) for row in observations]
    events.extend((.51, {"kind": "native", "action": "object_orientation", "object_id": entity,
                         "known": True, "evidence_note": '{"x":0,"y":0,"z":0,"w":1}'})
                  for entity in ("board", "slot-A"))
    return records(sorted(events, key=lambda row: row[0]))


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
        rows = {(r["case"], r["composition"]): r for r in compare(with_rotations(fixture()), KNOWLEDGE, cases)}
        for composition in ("C1", "C2", "C3", "C4", "without-relations", "without-space", "without-work"):
            self.assertEqual(rows["guide", composition]["decision"]["status"], "hold")
        full, compact = rows["guide", "C5"], rows["guide", "C6"]
        self.assertEqual(compact["decision"], full["decision"])
        self.assertEqual(compact["score"], "correct")
        self.assertLess(compact["token_bytes"], full["token_bytes"])
        self.assertEqual(rows["installed", "C6"]["decision"]["reason"], "installed-at-target-awaiting-phase-completion")
        self.assertEqual(rows["complete", "C6"]["decision"]["status"], "complete")

    def test_unknown_conflicting_and_wrong_targets_hold(self):
        cases = [
            ("rotation", {"object_id": "other"}, 1, "rotation-not-observed"),
            ("attach", {"target_id": "wrong-socket"}, 2, "unexpected-or-unknown-attachment-target"),
            ("conflict", {}, 1, "phase-part-multiple-targets"),
            ("gap", {}, 1, "source-observation-gap"),
            ("connection", {"known": False}, 1, "connection-not-observed"),
        ]
        for mutation, update, at, reason in cases:
            with self.subTest(reason=reason):
                observations = with_rotations(fixture())
                if mutation == "rotation":
                    next(row for row in observations if row.get("object_id") == "slot-A"
                         and row.get("action") == "object_orientation").update(update)
                elif mutation == "attach":
                    next(row for row in observations if row.get("action") == "attach").update(update)
                elif mutation == "conflict":
                    duplicate = records([(.21, {"kind": "relation", "action": "add", "relation_id": "other",
                        "relation_kind": "uses_part", "subject_id": "board-mount", "target_id": "not-board"})])[0]
                    observations.insert(3, duplicate)
                    for sequence, row in enumerate(observations, 1):
                        row["sequence"], row["event_id"] = sequence, "unit/" + str(sequence - 1)
                elif mutation == "gap":
                    observations[2]["kind"] = "gap"
                else:
                    observations[3].update(update)
                rows = compare(observations, KNOWLEDGE, [{"id": "test", "at": at, "expected": {"status": "hold"}}])
                answer = next(r["decision"] for r in rows if r["composition"] == "C6")
                self.assertEqual((answer["status"], answer["reason"]), ("hold", reason))

    def test_invalid_and_stale_rotations_hold_numeric_guidance(self):
        malformed = with_rotations(fixture()[:8])
        target_rotation = next(row for row in malformed if row.get("object_id") == "slot-A"
                               and row.get("action") == "object_orientation")
        target_rotation["evidence_note"] = '{"x":0,"y":0,"z":0,"w":0}'
        with self.assertRaisesRegex(ValueError, "Invalid orientation quaternion"):
            compare(malformed, KNOWLEDGE,
                    [{"id": "invalid-rotation", "at": 1, "expected": {"status": "hold"}}])

        stale = with_rotations(fixture()[:8])
        stale.extend(records([
            (2.9, {"kind": "pose", "has_position": True, "object_id": "board",
                   "position": {"x": 0, "y": 1, "z": 0}}),
            (2.91, {"kind": "pose", "has_position": True, "object_id": "slot-A",
                    "position": {"x": 1, "y": 1, "z": 0}}),
        ]))
        stale.sort(key=lambda row: row["observed_at_s"])
        for sequence, row in enumerate(stale, 1):
            row["sequence"], row["event_id"] = sequence, "unit/" + str(sequence - 1)
        rows = compare(stale, KNOWLEDGE,
                       [{"id": "stale-rotation", "at": 3, "expected": {"status": "hold"}}])
        expired = next(row["decision"] for row in rows if row["composition"] == "C6")
        self.assertEqual((expired["status"], expired["reason"]), ("hold", "rotation-stale"))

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

    def test_event_reader_emits_operations_without_waiting_for_a_new_second(self):
        observations = fixture()
        event_rows = observations[:8]
        stream = BytesIO(b"".join(encode(row) + b"\n" for row in event_rows))
        windows = LiveWindows(event_driven=True)
        frames = []
        while batch := windows.read(stream):
            frames.extend(batch)
        self.assertEqual([event for frame in frames for event in frame["events"]], event_rows)
        grab_frame = next(frame for frame in frames if any(event.get("action") == "grab" for event in frame["events"]))
        self.assertEqual(grab_frame["events"][-1]["action"], "grab")

    def test_event_driven_coach_shows_personal_recommendation_in_same_window(self):
        observations = with_rotations(fixture())
        grab_index = next(i for i, row in enumerate(observations) if row.get("action") == "grab")
        token = produce(observations, {})
        context = context_key({"metadata": token["metadata"], "tokens": [token["tokens"][1]]},
                              KNOWLEDGE["task"], part=KNOWLEDGE["part"], personal=True)
        policy = {"learner_id": "A", "training_sessions": ["other"],
                  "rules": {context: {"action": "hint"}}}
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            log = folder / "observations.jsonl"
            log.write_bytes(b"".join(encode(row) + b"\n" for row in observations[:grab_index + 1]))
            worker = Thread(target=follow, args=(log, KNOWLEDGE),
                            kwargs={"learned_policy": (policy, "fixture-policy"), "learner_id": "A",
                                    "event_driven": True, "coach": True}, daemon=True)
            worker.start()
            try:
                deadline = monotonic() + 4
                while monotonic() < deadline:
                    try:
                        view = active_view(log)
                    except (OSError, ValueError):
                        sleep(.02)
                        continue
                    if view["version"]["sequence"] == observations[grab_index]["sequence"]:
                        break
                    sleep(.02)
                else:
                    self.fail("Coach did not process the grab in its current window")
                self.assertEqual(view["model_suggestion"]["source"], "learned-policy")
                self.assertEqual(view["candidates"][0]["kind"], "hint")
                latest = folder / "support-latest.json"
                self.assertFalse(latest.exists())
                command = approve(view, {"session_id": view["session_id"], "revision": view["revision"],
                                         "kind": "hint", "text": "Check the mounting point."})
                (folder / "coach-command.json").write_bytes(encode(command))
                deadline = monotonic() + 4
                while not latest.exists() and monotonic() < deadline:
                    sleep(.02)
                self.assertEqual(json.loads(latest.read_bytes())["sequence"], observations[grab_index]["sequence"])
            finally:
                with log.open("ab") as stream:
                    stream.write(b"".join(encode(row) + b"\n" for row in observations[grab_index + 1:]))
                worker.join(5)
            self.assertFalse(worker.is_alive())

    def test_live_journal_links_guidance_to_later_operation(self):
        observations = fixture()
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            log = folder / "observations.jsonl"
            guided_observations = with_rotations(observations)
            boundary = records([(1.1, {"kind": "pose", "has_position": True, "object_id": "board",
                "position": {"x": 0.1, "y": 1, "z": 0}})])[0]
            boundary["observed_at_s"] = 1.0
            guided_observations.append(boundary)
            trigger = records([(1.01, {"kind": "pose", "has_position": True, "object_id": "slot-A",
                "position": {"x": 1, "y": 1, "z": 0}})])[0]
            guided_observations.append(trigger)
            guided_observations.sort(key=lambda row: row["observed_at_s"])
            for sequence, row in enumerate(guided_observations, 1):
                row["sequence"], row["event_id"] = sequence, "unit/" + str(sequence - 1)
            log.write_bytes(b"".join(encode(row) + b"\n" for row in guided_observations[:12]))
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
                guide = None
                while monotonic() < deadline:
                    try:
                        candidate = json.loads(latest.read_bytes())
                        if candidate.get("status") == "guide":
                            guide = candidate
                            break
                    except (OSError, ValueError):
                        pass
                    sleep(.02)
                self.assertIsNotNone(guide)
            finally:
                with log.open("ab") as stream:
                    for row in guided_observations[12:]:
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
