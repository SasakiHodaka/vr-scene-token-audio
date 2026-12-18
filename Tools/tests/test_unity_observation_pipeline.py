import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from offline_scene_token import encode
from compare_collaboration_evidence import compare as compare_evidence, delivered_wires, evidence
from scene_token_collaboration import export_frame, unity_frame, validate
from scene_token_advice_llm import check_reply, prepare
from scene_token_live_composition import project_handoff
from scene_token_live_preview import Latest, archived_delivery, endpoint, publication_frames
from scene_token_work_forecast import forecast
from scene_token_window_delta import MissingBase, export_delta, restore_delta
from compare_dynamic_scene_queries import IndexedObservations
from scene_token_projection_increment import apply_increment, fingerprint, projection_response
from incremental_observation_packet import IncrementalObservationPacket
from unity_observation_pipeline import (read_observations,import_archive,status_mapping,
    produce,deliver,Receiver,audio_view,run,SCHEMA)


def records(items):
    return [{'schema':SCHEMA,'session_id':'unit-fixture','clock_id':'unit-clock','coordinate_frame':'unity_world',
        'execution_mode':'unity_pc_automation','event_id':'unit/'+str(i),'sequence':i+1,
        'source':'python_unit_fixture_not_unity_acquisition','observed_at_s':at,'known':True,**data}
        for i,(at,data) in enumerate(items)]


class DetailedPoseTests(unittest.TestCase):
    def test_operation_target_sentinels_are_normalized_at_producer_boundary(self):
        source = records([
            (0, {"kind":"operation", "object_id":"part-A", "action":"grab", "target_id":""}),
            (0, {"kind":"operation", "object_id":"part-A", "action":"release", "target_id":"unknown"}),
            (0, {"kind":"operation", "object_id":"part-A", "action":"attach", "target_id":"not_applicable"}),
            (0, {"kind":"native", "object_id":"part-A", "action":"attachment_rejected",
                 "target_id":""}),
        ])
        packet = produce(source, {})
        targets = [event.get("target_id") for event in packet["tokens"][0]["events"]]
        self.assertEqual(targets, [None, None, None, None])
        self.assertEqual([event["target_id"] for event in source],
                         ["", "unknown", "not_applicable", ""])

    def test_bounded_incremental_packet_preserves_latest_scene_token(self):
        rows=records([
            (0,{"kind":"session_start"}),
            (12,{"kind":"native","action":"interval_elapsed"}),
            (12,{"kind":"pose","action":"hand_pose","object_id":"hand",
                 "has_position":True,"position":{"x":1,"y":2,"z":3}}),
            (24,{"kind":"native","action":"interval_elapsed"}),
        ])
        bounded=IncrementalObservationPacket(history_limit=5)
        reference=IncrementalObservationPacket()
        for row in rows:
            actual=bounded.append([row])
            expected=reference.append([row])
            self.assertEqual(actual["tokens"][-1],expected["tokens"][-1])
            self.assertLessEqual(len(actual["tokens"]),5)
        self.assertEqual(bounded.tokens[0]["index"],20)
        self.assertEqual(bounded.tokens[-1]["index"],24)
        self.assertEqual(bounded._events_by_frame,[frame["events"] for frame in bounded.tokens])

    def test_incremental_packet_history_limit_must_be_positive(self):
        for value in (0,-1,True,1.5):
            with self.subTest(value=value),self.assertRaises(ValueError):
                IncrementalObservationPacket(history_limit=value)

    def test_captured_foreground_session_fixture_replays_deterministically(self):
        path=Path(__file__).resolve().parents[2]/"docs/fixtures/foreground-browser-poll-20261218-observations.jsonl"
        metadata=json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["sha256"],__import__("hashlib").sha256(path.read_bytes()).hexdigest())
        self.assertEqual(metadata["origin"],"synthetic_python_persona_simulation")
        rows=read_observations(path)
        self.assertEqual(len(rows),90)
        self.assertEqual(rows[0]["execution_mode"],"python_persona_simulation")
        self.assertEqual(rows[-1]["sequence"],90)
        packet=produce(rows,{})
        replay=produce(read_observations(path),{})
        self.assertEqual(replay,packet)
        self.assertEqual(packet["metadata"]["physical_event_times_available"],False)
        delivery=deliver(packet,"W",len(packet["tokens"])-1)
        receiver=Receiver(encode(delivery))
        self.assertTrue(receiver.ready)
        self.assertEqual(receiver.meta["execution_mode"],"python_persona_simulation")

    def test_fixture_export_cli_preserves_bytes_provenance_and_refuses_overwrite(self):
        source=Path(__file__).resolve().parents[2]/"docs/fixtures/foreground-browser-poll-20261218-observations.jsonl"
        original=source.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"scenario.jsonl"
            command=[sys.executable,str(Path(__file__).resolve().parents[1]/"export_observation_fixture.py"),
                     str(source),"--output",str(output)]
            result=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            metadata=json.loads(result.stdout)
            sidecar=json.loads(output.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(output.read_bytes(),original)
            self.assertEqual(metadata,sidecar)
            self.assertEqual(sidecar["execution_mode"],"python_persona_simulation")
            self.assertEqual(sidecar["human_operation_verified"],False)
            self.assertEqual(sidecar["physical_event_timing"],"not asserted by this exporter")
            before=output.read_bytes()
            repeated=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(repeated.returncode,2)
            self.assertEqual(output.read_bytes(),before)

    def test_rotations_and_tracking_space_are_recovered_with_capture_evidence(self):
        orientation = '{"x":0,"y":0,"z":0,"w":1}'
        hand = '{"frame":"xr_tracking_origin","position":{"x":0,"y":1,"z":2},"rotation":' + orientation + '}'
        rows = records([
            (.1, dict(kind="native", action="actor_orientation", actor_id="head", evidence_note=orientation)),
            (.2, dict(kind="native", action="hand_pose", subject_id="left", evidence_note=hand)),
            (1.1, dict(kind="native", action="hand_pose", subject_id="right", evidence_note=hand)),
        ])
        packet = produce(rows, {})
        receiver = Receiver(encode(deliver(packet, "W", 2)))
        result = receiver.query(dict(kind="state", domain="xr_hand", entity="left", field="pose"))
        self.assertEqual(result["value"]["frame"], "xr_tracking_origin")
        self.assertEqual(result["evidence_ids"], ["unit/1"])
        self.assertTrue(result["trace_complete"])
        result = receiver.query(dict(kind="state", domain="actor", entity="head", field="rotation"))
        self.assertEqual(result["value"]["w"], 1)
        missing = {**rows[-1], "sequence": 4, "event_id": "unit/3", "known": False, "observed_at_s": 2.1}
        receiver = Receiver(encode(deliver(produce([*rows, missing], {}), "W", 3)))
        result = receiver.query(dict(kind="state", domain="xr_hand", entity="right", field="pose"))
        self.assertNotEqual(result["status"], "known")


class IncrementalPacketTests(unittest.TestCase):
    def test_incremental_packet_matches_full_replay_at_each_observation(self):
        rows=records([(0,dict(kind="session_start"))])
        for i in range(1,121):
            at=i*.13
            if i%5==0:
                row=dict(kind="operation",action="grab" if i%10==0 else "release",object_id="part")
            elif i%3==0:
                row=dict(kind="native",action="object_orientation",object_id="part",
                         evidence_note='{"x":0,"y":0,"z":0,"w":1}')
            else:
                row=dict(kind="pose",object_id="part",has_position=True,
                         position={"x":i*.001,"y":0,"z":0})
            rows.append(records([(at,row)])[0] | {"event_id":f"unit/{i+1}","sequence":i+1})
        incremental=IncrementalObservationPacket()
        packet=None
        for row in rows:
            packet=incremental.append([row])
            self.assertEqual(packet,produce(rows[:row["sequence"]],{}),msg=f"sequence {row['sequence']}")

    def test_incremental_packet_rejects_sequence_and_time_rewrites(self):
        initial=records([(0,dict(kind="session_start"))])
        producer=IncrementalObservationPacket()
        producer.append(initial)
        later=records([(.5,dict(kind="operation",action="grab",object_id="part"))])[0]
        with self.assertRaises(ValueError):
            producer.append([{**later,"sequence":3}])
        valid={**later,"sequence":2,"event_id":"unit/2"}
        producer.append([valid])
        earlier=records([(.25,dict(kind="operation",action="release",object_id="part"))])[0]
        with self.assertRaises(ValueError):
            producer.append([{**earlier,"sequence":3,"event_id":"unit/3"}])


class IncrementalPublicationTests(unittest.TestCase):
    def test_projection_fetch_preserves_roots_and_rejects_stale_bases(self):
        rows = records([(0, dict(kind="session_start")),
                        (.2, dict(kind="pose", object_id="part", has_position=True,
                                  position={"x": 1, "y": 0, "z": 0})),
                        (.5, dict(kind="operation", action="grab", object_id="part"))])
        delivery = deliver(produce(rows, {}), "F", 1)
        base = projection_response(delivery, {"fields": ["space"]})["projection"]
        request = {"fields": ["operation", "history"], "held": ["space"], "base": fingerprint(base)}
        update = projection_response(delivery, request)["increment"]
        self.assertIsNone(projection_response(delivery, {**request, "base": "stale"}))
        restored = apply_increment(base, update)
        expected = projection_response(delivery, {"fields": ["space", "operation", "history"]})["projection"]
        self.assertEqual(restored, expected)
        self.assertTrue(Receiver.from_packet(restored).query({"kind": "history"})["trace_complete"])
        with self.assertRaises(ValueError):
            apply_increment(restored, update)

    def test_delta_restoration_checks_base_and_accepts_identical_retry(self):
        rows = records([(0, dict(kind="session_start")), (.5, dict(kind="session_end"))])
        packet = produce(rows, {})
        first, second = [export_frame(packet, frame) for frame in packet["tokens"]]
        delta = export_delta(second, first)
        self.assertEqual(restore_delta(delta, first), second)
        self.assertEqual(restore_delta(delta, second), second)
        with self.assertRaises(MissingBase):
            restore_delta(delta, None)
        with self.assertRaises(ValueError):
            restore_delta({**delta, "sha256": "incorrect"}, first)

    def test_event_updates_share_a_window_without_conflicting(self):
        rows = records([(0, dict(kind="session_start")),
                        (.1, dict(kind="process", process_id="fit", process_state="started")),
                        (.2, dict(kind="operation", action="grab", object_id="part")),
                        (.3, dict(kind="operation", action="attach", object_id="part", target_id="mount")),
                        (1.4, dict(kind="pose", object_id="part", has_position=True,
                                  position={"x": 0, "y": 0, "z": 0})),
                        (2.1, dict(kind="session_end"))])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "observations.jsonl"
            path.write_bytes(b"".join(encode(row) + b"\n" for row in rows))
            tokens = [export_frame(packet, frame) for packet, frame in
                      publication_frames(path, {}, True, True, event_driven=True)]
            self.assertEqual([token["metadata"]["index"] for token in tokens], [0, 1, 1, 1, 3])
            self.assertEqual([token["metadata"]["update_sequence"] for token in tokens], list(range(1, 6)))
            self.assertEqual(len({token["metadata"]["token_id"] for token in tokens}), 5)
            archive = Path(directory) / "receiver.jsonl"
            with archive.open("wb") as stream:
                latest = Latest(stream)
                self.assertTrue(all(latest.receive(token) for token in tokens[:4]))
                self.assertFalse(latest.receive(tokens[2]))
                self.assertFalse(latest.receive(tokens[3]))
                conflict = copy.deepcopy(tokens[3])
                conflict["metadata"]["catalog_basis"] = "different"
                with self.assertRaises(ValueError):
                    latest.receive(conflict)
                self.assertEqual(latest.receiver.tokens[-1]["events"], rows[1:4])
                self.assertEqual(latest.receiver.at, .3)
                self.assertTrue(latest.receive(tokens[-1]))
                self.assertEqual(latest.receiver.tokens[-1]["events"], rows[4:])
                self.assertEqual(latest.receiver.at, 2.1)
            replay = archived_delivery(archive)
            self.assertEqual(replay, deliver(produce(rows, {}), "F", 3))
            delta = export_delta(tokens[3], tokens[2])
            self.assertEqual(restore_delta(delta, tokens[2]), tokens[3])
            self.assertEqual(restore_delta(delta, tokens[3]), tokens[3])
            with self.assertRaises(MissingBase):
                restore_delta(delta, tokens[1])
            with self.assertRaises(MissingBase):
                restore_delta(delta, None)
            with archive.open("wb") as stream:
                reconnect = Latest(stream)
                self.assertTrue(reconnect.receive(tokens[0]))
                self.assertTrue(reconnect.receive(tokens[3]))
                self.assertEqual(reconnect.skipped_updates, ((2, 3),))
                self.assertFalse(reconnect.receive(tokens[2]))
                self.assertEqual(reconnect.receiver.snapshot["last_sequence"], 4)
            with self.assertRaises(ValueError):
                archived_delivery(archive)

    def test_sqlite_temporal_state_keeps_cutoff_and_root(self):
        rows = records([(0, dict(kind="session_start")),
                        (.5, dict(kind="pose", object_id="x", has_position=True,
                                  position={"x": 1, "y": 0, "z": 0})),
                        (1.5, dict(kind="pose", object_id="x", has_position=True,
                                   position={"x": 2, "y": 0, "z": 0}))])
        packet = produce(rows, {})
        index = IndexedObservations(rows, {})
        try:
            query = dict(kind="state", domain="object", entity="x", field="position")
            for at in range(3):
                self.assertEqual(index.query(query, at), Receiver.from_packet(deliver(packet, "F", at)).query(query))
        finally:
            index.db.close()

    def test_all_windows_keep_empty_windows_and_match_offline_export(self):
        rows = records([(0, dict(kind="session_start")), (2.1, dict(kind="session_end"))])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "observations.jsonl"
            path.write_bytes(b"\xef\xbb\xbf" + b"".join(encode(row) + b"\n" for row in rows))
            config = {"catalog_version": "test-catalog"}
            published = [export_frame(packet, frame)
                         for packet, frame in publication_frames(path, config, True, True)]
            packet = produce(rows, config)
            self.assertEqual(published, [export_frame(packet, frame) for frame in packet["tokens"]])
            preview = Latest()
            self.assertTrue(all(preview.receive(token) for token in published))
            self.assertEqual(preview.skipped, ())
            archive = Path(directory) / "receiver.jsonl"
            with archive.open("wb") as stream:
                receiver = Latest(stream)
                self.assertTrue(all(receiver.receive(token) for token in published))
                self.assertFalse(receiver.receive(published[-1]))
            replay = archived_delivery(archive)
            self.assertEqual([e for f in replay["tokens"] for e in f["events"]], rows)
            archive.write_bytes(b"".join(encode(token) + b"\n" for token in published[1:]))
            with self.assertRaises(ValueError):
                archived_delivery(archive)


class WorkForecastTests(unittest.TestCase):
    def test_requires_completion_and_a_complete_catalog(self):
        rows = records([
            (.1, dict(kind="process", process_id="first", process_state="started")),
            (.1, dict(kind="process", process_id="next", process_state="not_started")),
            (.2, dict(kind="relation", action="add", relation_kind="requires",
                      relation_id="dependency", subject_id="next", target_id="first")),
            (.3, dict(kind="relation", action="add", relation_kind="uses_part",
                      relation_id="required-part", subject_id="next", target_id="panel")),
            (1.1, dict(kind="process", process_id="first", process_state="completed")),
        ])
        packet = produce(rows, {"catalog_complete": True, "catalog_basis": "test declared complete"})
        before = forecast(Receiver(encode(deliver(packet, "W", 1))))
        after = forecast(Receiver(encode(deliver(packet, "W", 2))))
        self.assertEqual(before["phases"][0]["status"], "blocked")
        self.assertEqual(after["phases"][0]["status"], "eligible_candidate")
        self.assertIn("unit/3", after["phases"][0]["evidence_ids"])
        candidate = after["phases"][0]
        self.assertEqual(candidate["required_part_ids"], ["panel"])
        self.assertIn("unit/4", candidate["evidence_ids"])
        self.assertEqual(candidate["part_readiness"], {"panel": "unknown"})
        self.assertEqual(candidate["missing_part_ids"], [])
        self.assertEqual(candidate["prediction_type"], "definition_derived_eligibility")
        self.assertFalse(candidate["is_observed_fact"])
        self.assertEqual(candidate["as_of_sequence"], after["as_of_sequence"])
        self.assertEqual(candidate["valid_through_sequence"], after["as_of_sequence"])
        self.assertIn("workflow_definition_change", candidate["invalidated_by"])
        self.assertIsNone(candidate["valid_until_s"])
        self.assertEqual(after["behavioral_prediction"], False)
        self.assertIn("conditional_on_complete_observations", candidate["uncertainty"])
        packet = produce(rows, {})
        self.assertEqual(forecast(Receiver(encode(deliver(packet, "W", 2))))["status"], "unavailable")


def relation_items():
    return [(0,{'kind':'process','process_id':'P02','process_state':'started'}),
        (0,{'kind':'relation','relation_id':'target','action':'add','relation_kind':'refers_to','subject_id':'S01','target_id':'P01'}),
        (0,{'kind':'relation','relation_id':'assignment','action':'add','relation_kind':'assigned_to','subject_id':'B','target_id':'P02'}),
        (0,{'kind':'relation','relation_id':'dep','action':'add','relation_kind':'requires','subject_id':'P02','target_id':'P01'})]


class UnityObservationPipelineTests(unittest.TestCase):
    def test_state_output_separates_unobserved_unknown_not_applicable_and_conflict(self):
        events = records([
            (0, dict(kind="process", process_id="unknown-phase", process_state="", known=False)),
            (0, dict(kind="process", process_id="outside-phase", process_state="not_applicable", known=False)),
            (1, dict(kind="operation", action="detach", object_id="detached", target_id="socket")),
            (1, dict(kind="operation", action="attach", object_id="part", target_id="socket")),
            (2, dict(kind="operation", action="detach", object_id="part", target_id="other")),
        ])
        packet = produce(events, {})
        wire = deliver(packet, "W", 2)
        exported = export_frame(packet, wire["tokens"][0])
        validate(exported)
        wire["tokens"] = [unity_frame(exported)]
        receiver = Receiver(encode(wire))
        for domain, entity, field, condition, reason, roots in (
            ("process", "never", "state", "unobserved", "not-observed", []),
            ("process", "unknown-phase", "state", "unknown", "observed-value-unknown", ["unit/0"]),
            ("process", "outside-phase", "state", "not_applicable", "declared-not-applicable", ["unit/1"]),
            ("attachment", "detached", "target_id", "not_applicable", "declared-not-applicable", ["unit/2"]),
            ("attachment", "part", "target_id", "conflict", "observations-conflict", ["unit/3", "unit/4"]),
        ):
            answer = receiver.query(dict(kind="state", domain=domain, entity=entity, field=field))
            self.assertEqual((answer["status"], answer["observation_status"], answer["reason"], answer["evidence_ids"]),
                             ("unknown", condition, reason, roots))
            self.assertTrue(answer["trace_complete"])

    def test_attachment_state_is_separate_from_operation_and_cumulative_count(self):
        events = records([
            (0, dict(kind="native", source="attachment_point", action="attachment_snapshot", object_id="part", target_id="socket")),
            (1, dict(kind="operation", action="detach", object_id="part", target_id="socket")),
            (2, dict(kind="operation", action="attach", object_id="part", target_id="socket")),
            (3, dict(kind="operation", action="release", object_id="part")),
            (4, dict(kind="operation", action="detach", object_id="part", target_id="other")),
        ])
        packet = produce(events, {})
        query = dict(kind="attachment_count", objects=["part"])
        for at, count in enumerate((1, 0, 1, 1, None)):
            frame = unity_frame(export_frame(packet, packet["tokens"][at]))
            wire = deliver(packet, "W", at)
            wire["tokens"] = [frame]
            answer = Receiver(encode(wire)).query(query)
            self.assertEqual(answer["value"], count)
        receiver = Receiver(encode(deliver(packet, "F", 3)))
        self.assertEqual(receiver.query(dict(kind="count", action="attach"))["value"], 1)
        self.assertEqual(receiver.query(dict(kind="attachment_count", objects=["part", "unobserved"]))["status"], "unknown")
        cycles = receiver.query(dict(kind="reattachments"))
        self.assertEqual(cycles["value"], [dict(object_id="part", detach_id="unit/1", attach_id="unit/2",
                                               previous_target_id="socket", target_id="socket")])
        self.assertEqual(Receiver(encode(deliver(packet, "W", 3))).query(dict(kind="reattachments"))["status"],
                         "unavailable")

    def test_composite_speech_context_requires_explicit_target_and_speaker(self):
        packet = produce(records(relation_items() + [
            (1, dict(kind="speech", actor_id="A", utterance_id="S01", action="start")),
            (1, dict(kind="operation", action="grab", object_id="part")),
            (2, dict(kind="relation", relation_id="part", action="add", relation_kind="refers_to_part",
                     subject_id="S01", target_id="part")),
        ]), {})
        query = dict(kind="speech_context", speech="S01")
        self.assertEqual(Receiver(encode(deliver(packet, "W", 1))).query(query)["status"], "unavailable")
        answer = Receiver(encode(deliver(packet, "W", 2))).query(query)
        self.assertEqual(answer["value"]["part_id"], "part")
        self.assertEqual(answer["value"]["speaker_id"], "A")
        self.assertEqual(answer["value"]["process_id"], "P01")
        self.assertTrue(answer["trace_complete"])

    def test_live_preview_distinguishes_join_from_skipped_windows(self):
        packet = produce(records(relation_items() + [(5, {"kind": "session_end"})]), {})
        latest = Latest()
        for i in (2, 3, 5):
            latest.receive(export_frame(packet, packet["tokens"][i]))
        self.assertEqual(latest.first_index, 2)
        self.assertEqual(latest.skipped, ((4, 4),))
        page = latest.page.decode()
        self.assertIn("初回受理より前の区間：0–1", page)
        self.assertIn("受理時に飛んだ区間：4", page)

    def test_advice_holds_at_explicit_state_expiry_like_relation_expiry(self):
        packet = produce(records(relation_items() + [
            (0, {"kind": "process", "process_id": "P01", "process_state": "not_started"}),
            (1, {"kind": "session_end"}),
        ]), {})
        request = dict(utterance_id="S01", mode="hint", max_age_s=3, expert_advice="Check P01.")
        frame = packet["tokens"][1]
        frame["snapshot"]["process_states"]["P01"]["valid_until_s"] = 1
        result = prepare(export_frame(packet, frame), request)
        self.assertEqual(result, {"status": "hold", "reason": "stale_process_state"})

    def test_evidence_delta_reuses_prior_event_and_repairs_single_window_join(self):
        packet = produce(records([
            (0.25, {"kind": "process", "process_id": "P01", "process_state": "started"}),
            (2.25, {"kind": "session_end"}),
        ]), {})
        tokens = [export_frame(packet, frame) for frame in packet["tokens"]]
        wires = delivered_wires(tokens, "delta")
        target = tokens[-1]
        prefix = list(range(len(tokens)))
        retained = compare_evidence("delta", wires, target, evidence(target), prefix, prefix)
        joined = compare_evidence("delta", wires, target, evidence(target), [prefix[-1]], [prefix[-1]])
        self.assertEqual(retained["exact_before_fetch"], 1)
        self.assertEqual(joined["missing_before_fetch"], 1)
        self.assertEqual(joined["exact_after_fetch"], 1)
        self.assertEqual(joined["total_bytes"], joined["target_bytes"] + joined["request_bytes"] + joined["response_bytes"])

    def test_advice_uses_v1_evidence_and_blocks_missing_or_leaked_context(self):
        packet = produce(records(relation_items() + [
            (0, {"kind": "process", "process_id": "P01", "process_state": "not_started"}),
            (2, {"kind": "session_end"}),
        ]), {})
        request = dict(utterance_id="S01", mode="hint", max_age_s=1, expert_advice="Check P01.")
        job = prepare(export_frame(packet, packet["tokens"][0]), request)
        self.assertEqual(job["status"], "ready")
        self.assertEqual(job["facts"], {"process": "P01", "state": "not_started"})
        reply = dict(mode="hint", text="Check P01 first.", evidence_ids=job["evidence_ids"])
        self.assertIn("explicit_process_id_leak", check_reply(job, reply)["issues"])
        claim = dict(job["facts"], evidence_id=job["state_evidence_id"])
        wrong = dict(reply, claim=claim, text="この工程は完了済みなので続けましょう。")
        self.assertEqual(check_reply(job, wrong)["issues"], ["text_observation_conflict"])
        self.assertEqual(check_reply(job, dict(wrong, text="話題の工程が完了済みか確認してみましょう。"))["status"],
                         "review")
        self.assertIn("claim_observation_mismatch",
                      check_reply(job, dict(wrong, claim=dict(claim, state="completed")))["issues"])
        self.assertEqual(check_reply(job, [])["status"], "hold")
        self.assertEqual(prepare(export_frame(packet, packet["tokens"][2]), request)["status"], "hold")
        self.assertEqual(prepare(export_frame(packet, packet["tokens"][0]),
                                 dict(request, utterance_id="unknown"))["status"], "clarify")

    def test_live_preview_ignores_older_windows(self):
        packet = produce(records(relation_items() + [(2, {"kind": "session_end"})]), {})
        latest = Latest()
        self.assertTrue(latest.receive(export_frame(packet, packet["tokens"][2])))
        self.assertFalse(latest.receive(export_frame(packet, packet["tokens"][0])))
        self.assertEqual(latest.token["metadata"]["index"], 2)
        self.assertIn(b'http-equiv="refresh"', latest.page)

    def test_live_audio_context_requires_active_speech_and_expires(self):
        packet = produce(records(relation_items() + [
            (0, {"kind": "speech", "actor_id": "A", "utterance_id": "S01", "action": "start"}),
            (1, {"kind": "speech", "actor_id": "A", "utterance_id": "S01", "action": "end"}),
        ]), {"catalog_complete": True, "catalog_basis": "Unit test declares all dependencies"})
        latest = Latest()
        latest.receive(export_frame(packet, packet["tokens"][0]))
        context = latest.audio_context("A", "B")
        self.assertEqual(context["processId"], "P01")
        self.assertTrue(context["relevant"])
        self.assertTrue(0 < context["remainingSeconds"] <= 1)
        self.assertEqual(latest.audio_context("B", "A"), {})
        latest.accepted_at -= 1
        self.assertEqual(latest.audio_context("A", "B"), {})
        latest.receive(export_frame(packet, packet["tokens"][1]))
        self.assertEqual(latest.audio_context("A", "B"), {})

    def test_live_handoff_composition_rejects_stale_references(self):
        packet = produce(records(relation_items() + [(1, {"kind": "session_end"})]), {})
        latest = Latest()
        latest.receive(export_frame(packet, packet["tokens"][0]))
        query = {"worker": "B", "process": "P02", "version": "1", "deadline": "3"}
        initial = project_handoff(latest.receiver, query, 0)
        self.assertEqual(initial["representation"], "reference")
        fetch = {**query, "mode": "reference", "reference": initial["reference"]}
        detail = project_handoff(latest.receiver, fetch, 0)["detail"]
        self.assertEqual(detail["facts"], {"assignee": "B", "process_state": "started"})
        self.assertEqual(set(detail["roots_by_field"]), {"assignee", "process_state"})
        self.assertEqual(project_handoff(latest.receiver, {**query, "joining": "1"}, 0)["detail"], detail)
        self.assertEqual(project_handoff(latest.receiver, {**fetch, "version": "2"}, 0)["status"], "hold")
        self.assertEqual(project_handoff(latest.receiver, fetch, 3)["status"], "hold")
        latest.receive(export_frame(packet, packet["tokens"][1]))
        self.assertEqual(project_handoff(latest.receiver, fetch, 0)["status"], "hold")


    def test_preview_requires_tls_for_remote_publishing(self):
        self.assertEqual(endpoint("https://expert-pc:8765"), "https://expert-pc:8765/token")
        self.assertEqual(endpoint("http://127.0.0.1:8765/"), "http://127.0.0.1:8765/token")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            endpoint("http://expert-pc:8765")
        with self.assertRaisesRegex(ValueError, "origin"):
            endpoint("https://expert-pc:8765/other")

    def test_collaboration_envelope_preserves_catalog_revision_and_observations(self):
        packet = produce(records(relation_items()), {})
        frame = packet["tokens"][0]
        reference = dict(kind="support_history", id="history/P01", version="1",
                         sha256="a" * 64, observed_at_s=0)
        token = export_frame(packet, frame, [reference])
        self.assertEqual(token["references"], [reference])
        self.assertEqual(unity_frame(token), frame)

    def test_collaboration_envelope_rejects_foreign_evidence_and_future_references(self):
        packet = produce(records(relation_items()), {})
        token = copy.deepcopy(export_frame(packet, packet["tokens"][0]))
        token["relations"]["target"]["evidence_id"] = "absent"
        with self.assertRaisesRegex(ValueError, "inconsistent evidence"):
            validate(token)
        reference = dict(kind="support_history", id="history/P01", version="1",
                         sha256="a" * 64, observed_at_s=1)
        with self.assertRaisesRegex(ValueError, "Invalid external reference"):
            export_frame(packet, packet["tokens"][0], [reference])

    def receiver(self,items,contract='F',config=None):
        p=produce(records(items),config or {})
        return Receiver(encode(deliver(p,contract,len(p['tokens'])-1)))

    def test_future_cutoff_and_same_time_operation_sequence(self):
        source=records([(0.2,{'kind':'operation','object_id':'motor','action':'grab'}),
                        (0.2,{'kind':'operation','object_id':'motor','action':'release'})])
        p=produce(source,{})
        self.assertEqual([],p['tokens'][0]['events'])
        a=Receiver(encode(deliver(p,'F',1))).query({'kind':'history'})
        self.assertEqual(['grab','release'],a['value'])
        self.assertFalse(p['metadata']['physical_event_times_available'])

    def test_checkpoint_current_state_and_whole_history_are_separate(self):
        items=[(0,{'kind':'operation','object_id':'motor','action':'grab'}),
               (4.1,{'kind':'operation','object_id':'motor','action':'release'})]
        for contract in ('F','W','R'):
            r=self.receiver(items,contract)
            self.assertEqual('release',r.query({'kind':'state','domain':'operation','entity':'motor','field':'last_action'})['value'])
            self.assertEqual('known' if contract=='F' else 'unavailable',r.query({'kind':'history'})['status'])

    def test_independent_update_retraction_and_unknown_catalog(self):
        items=relation_items()+[(2.1,{'kind':'relation','relation_id':'assignment','action':'retract'}),
                               (4.1,{'kind':'session_end'})]
        for contract in ('F','W','R'):
            r=self.receiver(items,contract)
            self.assertEqual('unknown',r.query({'kind':'assigned','worker':'B'})['status'])
        self.assertEqual('unknown',self.receiver(relation_items()).query({'kind':'relevant','speech':'S01','worker':'B'})['status'])
        r=self.receiver(relation_items(),config={'catalog_complete':True,'catalog_basis':'unit fixture declared complete'})
        self.assertIs(r.query({'kind':'relevant','speech':'S01','worker':'B'})['value'],True)

    def test_observation_gap_is_not_cured_by_a_cached_snapshot(self):
        r=self.receiver([(0,{'kind':'process','process_id':'P01','process_state':'started'}),
                         (2,{'kind':'gap'}),(4,{'kind':'session_end'})],'W')
        self.assertEqual('unavailable',r.query({'kind':'state','domain':'process','entity':'P01','field':'state'})['status'])

    def test_archive_keeps_unobserved_speech_unknown_and_previous_holder_is_not_release_actor(self):
        raw=[]
        for i,kind in enumerate(('grab_confirmed','release_observed')):
            raw.append({'schemaVersion':1,'sessionId':'s','clockId':'c','eventId':str(i),'sequence':i+1,
                'observedAt':10+i,'origin':'unit','eventKind':kind,'hasObjectPose':False,'audioContexts':[],
                'objectId':'motor','actorId':'A','actorEvidence':'grabber_callback_identity' if i==0 else 'previous_confirmed_grabber',
                'targetId':'unknown','taskId':'unknown','evidenceDetail':''})
        converted=import_archive(raw)
        ops=[e for e in converted if e['kind']=='operation']
        self.assertEqual('A',ops[0]['actor_id']);self.assertIsNone(ops[1]['actor_id'])
        self.assertFalse(any(e['kind']=='speech' for e in converted))
        self.assertEqual(raw,[e['native_record'] for e in converted if e['kind']=='native'])

    def test_sdk_status_mapping_does_not_turn_finished_or_report_into_completion(self):
        for raw,value in [('ReadyToStart','not_started'),('Started','started'),('Succeeded','completed'),('Finished',None),('Disabled',None),('PendingSuccessValidation',None)]:
            self.assertEqual(value,status_mapping('status='+raw+';progress=1'))

    def test_cyclic_workflow_declaration_is_not_silently_accepted(self):
        bad=relation_items()+[(1,{'kind':'relation','relation_id':'cycle','action':'add',
            'relation_kind':'requires','subject_id':'P01','target_id':'P02'})]
        with self.assertRaises(ValueError):produce(records(bad),{})

    def test_invalid_sequences_clocks_and_positions_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.jsonl'
            good=records([(0,{'kind':'session_start'}),(1,{'kind':'session_end'})])
            for mutate in ('sequence','clock'):
                bad=copy.deepcopy(good)
                if mutate=='sequence':bad[1]['sequence']=3
                else:bad[1]['clock_id']='other'
                path.write_bytes(b'\n'.join(encode(e) for e in bad))
                with self.assertRaises(ValueError):read_observations(path)
        with self.assertRaises(ValueError):produce(records([(0,{'kind':'pose','actor_id':'unknown','has_position':True,'position':{'x':0,'y':0,'z':0}})]),{})

    def test_missing_occlusion_never_invents_audio_control(self):
        items=relation_items()+[(0,{'kind':'speech','actor_id':'A','utterance_id':'S01','action':'start'}),
            (0,{'kind':'spatial_pair','actor_id':'A','listener_id':'B','distance_m':4,'occlusion':-1,'occlusion_known':False}),
            (1.1,{'kind':'session_end'})]
        p=produce(records(items),{'catalog_complete':True,'catalog_basis':'unit fixture'})
        view=audio_view(p,{'speaker':'A','listener':'B','utterance':'S01'})
        self.assertTrue(all(not f['known'] for f in view['frames']))

    def test_oracle_separation_no_accuracy_without_annotation_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input.jsonl'
            source.write_bytes(b'\n'.join(encode(e) for e in records([(0,{'kind':'process','process_id':'P01','process_state':'started'}),(4.1,{'kind':'session_end'})])))
            r=run(source,root/'first')
            self.assertIsNone(r['variants']['F']['correct'])
            q=root/'queries.json'
            q.write_bytes(encode({'annotation_status':'author_draft','questions':[{'id':'q','query':{'kind':'state','domain':'process','entity':'P01','field':'state'},'expected':{'status':'known','value':'wrong'}}]}))
            r=run(source,root/'second',queries_path=q)
            self.assertEqual(1,r['variants']['F']['false_assertions'])
            self.assertEqual((root/'first/token.json').read_bytes(),(root/'second/token.json').read_bytes())
            with self.assertRaises(ValueError):run(source,root/'first')


if __name__=='__main__':unittest.main()
