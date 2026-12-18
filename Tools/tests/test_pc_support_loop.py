import base64
import json
import math
import os
import urllib.error
import urllib.request
from copy import deepcopy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch
from threading import Event
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pc_support_loop as loop
import pc_system
import study_task_information as study
from scene_token_integrated import from_pc_support
from scene_token_integrated_delta import make_integrated_checkpoint_document


class SupportLoopTests(unittest.TestCase):
    def test_fresh_unity_launcher_creates_session_before_bridge_directory(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(study,"ROOT",Path(directory)):
            runner=pc_system.SceneTokenSystem(port=0,unity_live=True,no_ai=True)
            try:
                runner.start()
                self.assertTrue(runner.app.unity.is_dir())
                self.assertIsNone(runner.app.token)
            finally:
                runner.close()

    def test_explicit_workbench_name_precedes_held_part_and_multiple_names_abstain(self):
        self.begin(lambda fact:"check_socket")
        self.move("ask 上板を何回つかみましたか")
        self.assertEqual(self.app.fact["part"],"upper-board")
        self.assertEqual(self.app.fact.get("grabs"),0)
        self.move("ask 脚と上板を何回つかみましたか")
        self.assertIsNone(self.app.fact["part"])

    def test_browser_draw_diagnostic_records_sampling_interval(self):
        self.begin()
        version=self.app.version
        self.app.started[version]=0
        self.app.route("drawn",{"version":version,"sample_every_updates":5,
                                 "stages":{"draw":12.5}})
        events=[json.loads(line) for line in
                (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
        row=next(row for row in reversed(events) if row.get("kind")=="drawn")
        self.assertEqual(row["sample_every_updates"],5)
        self.assertEqual(row["stages"]["draw"],12.5)

    def test_action_ack_returns_next_version_for_sequential_sender(self):
        self.begin()
        previous=self.app.version
        ack=self.move("wait")
        self.assertNotEqual(ack["version"],previous)
        self.assertEqual(ack["version"],self.app.version)
        self.assertEqual(ack["sequence"],self.app.token["sequence"])
        events=[json.loads(line) for line in
                (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
        metric=next(row for row in reversed(events)
                    if row.get("kind")=="http" and row.get("route")=="move")
        self.assertGreater(metric["http_header_bytes"],0)
        self.assertEqual(metric["request_wire_bytes"],
                         metric["request_header_bytes"]+metric["request_body_bytes"])
        self.assertEqual(metric["response_wire_bytes"],
                         metric["response_header_bytes"]+metric["response_body_bytes"])
        self.assertEqual(metric["http_wire_bytes"],
                         metric["request_wire_bytes"]+metric["response_wire_bytes"])

    def test_http_retry_after_lost_observation_ack_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            app=loop.Session(Path(directory)/"retry-session",infer=None)
            endpoint=app.start()
            self.addCleanup(app.stop)
            base=dict(schema="unity-scene-observation/1",session_id="retry-session",
                      clock_id="retry-session/unity-monotonic",coordinate_frame="unity_world",
                      execution_mode="unity_runtime_unverified",known=True)
            start=dict(base,event_id="retry-session/1",sequence=1,observed_at_s=0,
                       kind="session_start",source="recorder")
            pose=dict(base,event_id="retry-session/2",sequence=2,observed_at_s=.1,
                      kind="pose",source="unity_transform",object_id="leg",
                      has_position=True,position=dict(x=.1,y=0,z=0))

            def post(row):
                request=urllib.request.Request(endpoint+"/unity-observation",
                    data=json.dumps(row).encode(),headers={"Content-Type":"application/json"},method="POST")
                with urllib.request.urlopen(request,timeout=4) as response:
                    self.assertEqual(response.status,200)
                    return json.loads(response.read())

            post(start)
            first=post(pose)
            retry=post(pose)  # Simulates retry after the original response was lost.
            self.assertEqual(first["sequence"],2)
            self.assertTrue(retry["duplicate"])
            self.assertEqual(retry["sequence"],2)
            self.assertEqual(len(app.rows),2)
            archived=(app.folder/"observations.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(archived),2)

    def test_missing_prerequisite_and_manual_phase_transition(self):
        self.begin()
        self.move("next")
        preview=self.app.route("state",{"expert_view_version":None})["forecast"]["preview"]
        self.assertIn("工程移行前に未取付の部品を確認",preview["risks"])
        self.move("mount leg-socket")
        self.move("next")
        preview=self.app.route("state",{"expert_view_version":None})["forecast"]["preview"]
        self.assertEqual((preview["part"],preview["action"]),("upper-board","grab"))

    def test_delayed_deictic_speech_does_not_pick_newly_held_part(self):
        self.begin()
        version=self.app.version
        self.move("release")
        self.move("grab upper-board")
        self.app.commit_asr_transcript("learner", version, "これが入らない",bytes(3200))
        self.assertIsNone(self.app.fact["part"])
        self.assertEqual(self.app.integrated_interpretation["inferred_speech_target"]["reason"],
                         "work_state_changed_during_asr")

    def test_workbench_numeric_guidance_requires_current_common_pose(self):
        self.begin(lambda f:"check_socket")
        self.move("misalign")
        self.wait(lambda:self.app.candidate)
        data = self.app.candidate["grounding"]
        self.assertEqual(data["correction"]["delta_cm"], [2.5,0,0])
        self.assertEqual(data["correction"]["yaw_deg"], -90)
        self.assertEqual(data["cause"],"unknown")
        token = deepcopy(self.app.token)
        token["at_s"] += .6
        self.assertIsNone(loop.pc_guidance.diagnose(token,self.app.fact)["correction"])
        token["coordinate_frame"]="unity_world"
        self.assertIsNone(loop.pc_guidance.diagnose(token,self.app.fact))
        hint = self.decide("approve")["hint"]
        self.app.route("voice",dict(role="coach",version=self.app.version,kind="support",
            support_id=hint["id"],part="magnetic-leg",pcm="AAA="))
        self.move("move 0.5 0.5 0.5")
        self.assertFalse(self.app.route("listen",dict(role="learner",timeout_s=0)))

    def test_forecast_is_cached_and_wrong_part_is_review_only(self):
        self.begin(lambda f:"check_socket")
        self.move("release")
        self.move("grab upper-board")
        state=self.app.route("state",dict(expert_view_version=None,display_only=True))
        forecast=state["forecast"]
        self.assertEqual(forecast["preview"]["action"],"release")
        self.assertFalse(forecast["automatic_instruction"])
        self.assertIsNone(state["hint"])
        self.assertNotIn("forecast", self.app.route("state",dict(expert_view_version=None,
                                                              forecast_id=state["forecast_id"])))
        self.move("mount board-slot")
        self.wait(lambda:self.app.candidate)
        self.assertEqual(self.app.candidate["grounding"]["problem"],"unexpected_part")
        self.assertIsNone(self.app.hint)
        self.assertFalse(self.app.token["attachments"])

    def test_expert_state_exposes_separate_tool_readiness_for_observed_workflow(self):
        self.begin()
        blocked = {"phase":"install-leg", "part":"magnetic-leg",
                   "required_tools":["hex-driver"], "missing_tools":[],
                   "unknown_tools":["hex-driver"], "evidence_ids":[]}
        self.app.token["assembly_progress"]["tool_blocked_steps"] = [blocked]
        ready = {"phase":"secure-pin", "part":"safety-pin", "mount":"pin-slot",
                 "tool_evidence_ids":["tool-observation-7"]}
        waiting = {"phase":"install-board", "missing_prerequisites":["install-leg"]}
        self.app.token["assembly_progress"]["ready_steps"] = [ready]
        self.app.token["assembly_progress"]["blocked_steps"] = [waiting]
        state = self.app.route("state", {"expert_view_version":None})
        self.assertEqual(state["workflow_readiness"]["tool_blocked_steps"], [blocked])
        self.assertEqual(state["workflow_readiness"]["ready_steps"], [ready])
        self.assertEqual(state["workflow_readiness"]["blocked_steps"], [waiting])
        self.assertNotIn("workflow_readiness", self.app.route("state", {}))

    def test_incremental_live_forecast_and_hash_match_replay_at_every_boundary(self):
        trial = study.Trial("index")
        index = loop.CaptureIndex()
        for command in ("grab magnetic-leg","move 0.5 0 0","release","grab magnetic-leg",
                        "mount board-slot","ask これ？","mount leg-socket","grab upper-board","release"):
            trial.command(command)
            rows=trial.observations
            version, forecast=index.append(rows)
            self.assertEqual(loop.fingerprint(rows),version)
            self.assertEqual(loop.context.prediction(rows),forecast)

    def test_unity_asr_merge_retains_external_sequence_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"asr"
            app=loop.Session(folder,infer=None)
            app.start()
            base=dict(schema="unity-scene-observation/1",session_id="live",clock_id="live/unity-monotonic",
                      coordinate_frame="unity_world",execution_mode="unity_runtime_unverified",known=True)
            pose=dict(base,event_id="live/2",sequence=2,observed_at_s=.2,kind="pose",source="unity_transform",
                      object_id="leg",has_position=True,position=dict(x=0,y=0,z=0))
            try:
                app.request("unity-observation",dict(base,event_id="live/1",sequence=1,observed_at_s=0,
                                                      kind="session_start",source="recorder"))
                initial=app.version
                app.commit_asr_transcript("learner",initial,"脚ですか",bytes(3200))
                self.assertEqual(app.token["event"]["recognized_text"],"脚ですか")
                self.assertEqual(app.request("unity-observation",pose)["sequence"],5)
                self.assertTrue(app.request("unity-observation",pose)["duplicate"])
                app.route("voice",dict(role="learner",version=initial,pcm="AAA="))
                self.assertEqual(app.route("listen",dict(role="coach",timeout_s=0))["version"],initial)
                with self.assertRaises(ValueError):
                    app.route("voice",dict(role="learner",version="alien",pcm="AAA="))
            finally:
                app.stop()
            resumed=loop.Session(folder,infer=None,resume=True)
            try:
                resumed.start()
                self.assertTrue(resumed.request("unity-observation",pose)["duplicate"])
                self.assertEqual(resumed.request("unity-observation",dict(pose,sequence=3,
                                 event_id="live/3",observed_at_s=.3))["sequence"],6)
                self.assertEqual(len(resumed.token["speech"]),1)
            finally:
                resumed.stop()

    def test_local_ai_startup_probe_is_bounded_and_reports_model_readiness(self):
        self.assertEqual(pc_system.local_ai_readiness(False)["status"], "disabled")
        with patch("pc_system.urlopen") as opener:
            opener.return_value.__enter__.return_value.read.return_value = json.dumps({
                "models":[{"name":"qwen2.5-coder:7b"},{"name":"qwen3:4b"}]
            }).encode()
            self.assertEqual(pc_system.local_ai_readiness(True)["status"], "ready")
            self.assertEqual(opener.call_args.kwargs["timeout"], 1.5)
        with patch("pc_system.urlopen", side_effect=TimeoutError):
            self.assertEqual(pc_system.local_ai_readiness(True)["status"], "unreachable")

    def test_voice_sequence_deduplicates_and_preserves_microphone_clock_metadata(self):
        self.begin()
        pcm = base64.b64encode(bytes(6400)).decode("ascii")

        def packet(sequence, start_sample):
            return {"role":"learner", "stream_id":"unity-test-stream", "sequence":sequence,
                    "version":self.app.version, "pcm":pcm, "asr":True,
                    "capture":{"clock":"unity-microphone-sample-clock/16000-hz",
                               "sample_rate_hz":16000,"start_sample":start_sample,
                               "end_sample":start_sample+3200,"duration_s":.2,
                           "observation_clock_id":self.app.trial.observations[0]["session_id"]+"/unity-monotonic",
                               "observed_at_s":1.2,"mapping":"test"}}

        first = packet(1, 0)
        self.app.route("voice", first)
        self.assertTrue(self.app.route("voice", first)["duplicate"])
        self.app.route("voice", packet(3, 6400))
        received_first = self.app.route("listen", {"role":"coach","timeout_s":0})
        received_after_gap = self.app.route("listen", {"role":"coach","timeout_s":0})
        self.assertEqual(received_first["sequence"], 1)
        self.assertEqual(received_after_gap["sequence"], 3)
        self.assertEqual(received_after_gap["gap_before"], 1)
        self.assertEqual(received_after_gap["capture"]["observation_clock_id"],
                         first["capture"]["observation_clock_id"])
        self.assertEqual(bytes(self.app.voice.clips["learner"]["pcm"]), bytes(6400))

    def test_voice_sequence_deduplication_window_uses_lru_for_active_streams(self):
        self.begin()
        pcm=base64.b64encode(bytes(320)).decode("ascii")
        def packet(stream_id):
            return {"role":"learner","stream_id":stream_id,"sequence":1,
                    "version":self.app.version,"pcm":pcm,"asr":False}

        active=packet("active-stream")
        self.app.route("voice",active)
        self.assertTrue(self.app.route("voice",active)["duplicate"])
        for index in range(63):
            self.app.route("voice",packet(f"short-lived-{index}"))
        self.assertTrue(self.app.route("voice",active)["duplicate"])
        self.app.route("voice",packet("short-lived-63"))

        # The active key remains within the bounded deduplication window.
        self.assertEqual(len(self.app.voice.stream_sequences),64)
        self.assertTrue(self.app.route("voice",active)["duplicate"])
        self.assertEqual(len(self.app.voice.queues["coach"]),24)

    def test_slow_asr_keeps_bounded_queue_and_logs_dropped_oldest_clip(self):
        self.begin()
        entered=Event()
        release=Event()
        def blocked_recognize(pcm,*args):
            entered.set()
            release.wait(3)
            return ""
        body={"role":"learner","version":self.app.version,
              "pcm":base64.b64encode(bytes(3200)).decode("ascii"),"asr":True,"end":True}
        try:
            with patch("pc_voice.recognize",side_effect=blocked_recognize):
                self.app.voice.route("voice",body)
                self.assertTrue(entered.wait(2),"ASR worker did not start")
                for _ in range(10):
                    self.app.voice.route("voice",body)
                self.assertEqual(len(self.app.voice.asr_queues["learner"]),8)
                events=[json.loads(line) for line in
                        (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
                overflow=[row for row in events if row.get("kind")=="asr_queue_overflow"]
                self.assertEqual(len(overflow),2)
                self.assertTrue(all(row.get("dropped_oldest") for row in overflow))
        finally:
            release.set()
            deadline=monotonic()+3
            while self.app.voice.busy and monotonic()<deadline:
                sleep(.01)
        self.assertFalse(self.app.voice.busy)

    def test_conversation_survives_state_advance_but_support_audio_is_version_bound(self):
        self.begin()
        old_version = self.app.version
        pcm = base64.b64encode(bytes(3200)).decode("ascii")
        common = {"role":"coach", "version":old_version, "pcm":pcm, "asr":False,
                  "stream_id":"coach-stream", "sequence":1}
        self.app.route("voice", dict(common, kind="conversation", part="magnetic-leg"))
        self.app.route("voice", dict(common, kind="support", stream_id="support-stream",
                                      part="magnetic-leg"))
        self.move("release")
        conversation = self.app.route("listen", {"role":"learner","timeout_s":0})
        self.assertEqual(conversation["kind"], "conversation")
        self.assertEqual(conversation["pcm"], pcm)
        self.assertIsNone(conversation["xyz"])
        self.assertEqual(self.app.route("listen", {"role":"learner","timeout_s":0}), {})
        events = [json.loads(line) for line in
                  (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind") == "voice_packet_dropped"
                            and row.get("reason") == "stale_support" for row in events))

    def test_voice_queue_overflow_marks_the_first_retained_packet_gap(self):
        self.begin()
        pcm=base64.b64encode(bytes(320)).decode("ascii")
        for sequence in range(1,26):
            self.app.route("voice",{"role":"coach","stream_id":"overflow-stream",
                "sequence":sequence,"version":self.app.version,"pcm":pcm,"asr":False})
        queue=self.app.voice.queues["learner"]
        self.assertEqual(len(queue),24)
        self.assertEqual(queue[0][1]["sequence"],2)
        self.assertEqual(queue[0][1]["gap_before"],1)
        self.assertEqual(queue[-1][1]["sequence"],25)
        events=[json.loads(line) for line in
                (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind")=="voice_queue_overflow"
                            and row.get("dropped_sequence")==1 for row in events))

    def test_asr_capture_resets_on_microphone_clock_discontinuity(self):
        self.begin()
        pcm=base64.b64encode(bytes(6400)).decode("ascii")
        capture_base={"clock":"unity-microphone-sample-clock/16000-hz",
            "sample_rate_hz":16000,"duration_s":.2,
            "observation_clock_id":self.app.trial.observations[0]["session_id"]+"/unity-monotonic",
            "observed_at_s":1.2,"mapping":"test"}
        def send(sequence,start):
            capture=dict(capture_base,start_sample=start,end_sample=start+3200)
            return self.app.route("voice",{"role":"learner","stream_id":"clock-stream",
                "sequence":sequence,"version":self.app.version,"pcm":pcm,"asr":True,
                "capture":capture})
        send(1,0)
        send(2,6400)  # Sequence is consecutive, but the sample clock skipped 3,200 samples.
        self.assertEqual(bytes(self.app.voice.clips["learner"]["pcm"]),bytes(6400))
        send(3,9600)
        self.assertEqual(len(self.app.voice.clips["learner"]["pcm"]),16000*2//3)

    def test_asr_capture_resets_when_voice_stream_identity_changes(self):
        self.begin()
        pcm=base64.b64encode(bytes(3200)).decode("ascii")
        for stream_id in ("first-stream","reconnected-stream"):
            self.app.route("voice",{"role":"learner","stream_id":stream_id,"sequence":1,
                "version":self.app.version,"pcm":pcm,"asr":True})
        clip=self.app.voice.clips["learner"]
        self.assertEqual(clip["stream_id"],"reconnected-stream")
        self.assertEqual(bytes(clip["pcm"]),bytes(3200))

    def test_support_audio_survives_target_pose_only_change_but_not_work_operation(self):
        self.begin(infer=lambda fact:"check_socket")
        self.move("mount board-slot")
        self.wait(lambda:self.app.candidate is not None)
        support_id=self.decide("approve")["hint"]["id"]
        pcm=base64.b64encode(bytes(3200)).decode("ascii")

        def enqueue(sequence):
            return self.app.route("voice", {"role":"coach","kind":"support",
                "support_id":support_id,"stream_id":"approved-support-stream",
                "sequence":sequence,"version":self.app.version,"part":"magnetic-leg",
                "pcm":pcm,"asr":False})

        enqueue(1)
        self.move("move 0.5 0.5 0.5")
        delivered=self.app.route("listen",{"role":"learner","timeout_s":0})
        self.assertTrue(delivered["state_compatible"])
        self.assertIsNone(delivered["xyz"])
        self.assertEqual(delivered["support_id"],support_id)

        enqueue(2)
        self.move("release")
        self.assertEqual(self.app.route("listen",{"role":"learner","timeout_s":0}),{})

    def test_python_launcher_stops_children_and_resumes_same_session_without_duplicate_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "session"
            first = pc_system.SceneTokenSystem(port=0, no_ai=True, session_factory=loop.Session)
            first.resume_folder = None
            try:
                started = first.start()
                self.assertTrue(started["features"]["integrated_receiver"])
                self.assertEqual(started["features"]["local_ai"]["status"], "disabled")
                first.app.trial.command("grab magnetic-leg")
                first.app.send(first.app.trial.observations)
                version = first.app.version
                archive_path = first.app.folder / "observations.jsonl"
                archive_lines = len(archive_path.read_text(encoding="utf-8").splitlines())
                session_folder = first.app.folder
                receiver_process = first.app.integrated_receiver.process
                first.close()
                self.assertIsNotNone(receiver_process.poll())

                resumed = pc_system.SceneTokenSystem(port=0, no_ai=True,
                    resume_folder=session_folder, session_factory=loop.Session)
                try:
                    resumed_document = resumed.start()
                    self.assertTrue(resumed_document["features"]["session_resumed"])
                    self.assertEqual(resumed.app.version, version)
                    self.assertEqual(len(archive_path.read_text(encoding="utf-8").splitlines()), archive_lines)
                    resumed.app.trial.command("release")
                    resumed.app.send(resumed.app.trial.observations)
                    self.assertEqual(resumed.app.token["f2"]["operation_counts"]
                                     ["action_counts_by_part"]["magnetic-leg"],
                                     {"grab":1,"release":1})
                finally:
                    resumed_receiver = resumed.app.integrated_receiver.process
                    resumed.close()
                    self.assertIsNotNone(resumed_receiver.poll())
            finally:
                first.close()

    def test_python_launcher_cleans_up_partial_runtime_after_startup_exception(self):
        instances=[]
        class StartThenFail(loop.Session):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                instances.append(self)
            def start(self,*args,**kwargs):
                super().start(*args,**kwargs)
                self.test_child=self.integrated_receiver.process
                raise RuntimeError("injected startup failure after all children started")

        runner=pc_system.SceneTokenSystem(port=0,no_ai=True,session_factory=StartThenFail)
        with self.assertRaisesRegex(RuntimeError,"injected startup failure"):
            runner.start()
        self.assertEqual(len(instances),1)
        app=instances[0]
        self.assertIsNotNone(app.test_child.poll())
        self.assertFalse(app.worker.is_alive())
        self.assertIsNone(app.integrated_receiver)
        self.assertIsNone(runner.app)

    def test_single_session_speech_ai_approval_outcome_and_resume_integration(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "integrated-session"
            app = loop.Session(folder, infer=lambda fact:"check_socket")
            app.start()
            self.addCleanup(app.stop)
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)

            pcm = bytes([0x00, 0x20]) * 1600
            body = {"role":"learner", "kind":"conversation", "stream_id":"e2e-mic",
                    "sequence":1, "version":app.version,
                    "pcm":base64.b64encode(pcm).decode("ascii"), "asr":True, "end":True,
                    "capture":{"clock":"unity-microphone-sample-clock/16000-hz",
                               "sample_rate_hz":16000, "start_sample":0,
                               "end_sample":1600, "duration_s":0.1,
                               "observation_clock_id":"test-session/unity-monotonic",
                               "observed_at_s":1.1, "mapping":"test-only"}}
            with patch("pc_voice.recognize", return_value="取付位置を確認してください"):
                app.route("voice", body)
                deadline = monotonic() + 3
                while (not any(row.get("action") == "speech_transcript" for row in app.rows)
                       and monotonic() < deadline):
                    sleep(.01)
            self.assertTrue(any(row.get("action") == "speech_transcript" for row in app.rows))

            app.trial.command("mount board-slot")
            app.send(app.trial.observations)
            deadline = monotonic() + 3
            while app.candidate is None and monotonic() < deadline:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            approved = app.decide({"version":app.version,"action":"approve"})["hint"]
            self.assertIn("機体下の脚用取付口（leg-socket）",approved["text"])
            self.assertEqual(approved["support_plan"]["attempted_target"],"board-slot")
            app.trial.command("mount leg-socket")
            app.send(app.trial.observations)
            self.assertEqual(app.support_record["result"], "attached_after_approval")
            self.assertEqual(app.support_record["causal_effect"], "not_established")
            session_id, final_version = app.token["session_id"], app.version
            app.stop()

            resumed = loop.Session(folder, infer=None, resume=True)
            self.addCleanup(resumed.stop)
            resumed.start()
            self.assertEqual(resumed.token["session_id"], session_id)
            self.assertEqual(resumed.version, final_version)
            self.assertTrue(any(row.get("action") == "speech_transcript"
                                for row in resumed.rows))
            self.assertTrue(resumed.support_history)
            self.assertEqual(resumed.trial.installed["magnetic-leg"], "leg-socket")

    def test_live_forecast_is_evidence_linked_and_never_auto_delivered(self):
        self.begin()
        self.move("release")
        self.move("grab magnetic-leg")
        forecast = loop.context.prediction(self.app.trial.observations)
        self.assertEqual(forecast["schema"], "scene-token-forecast/1")
        self.assertEqual(forecast["delivery"], "expert_reference_only")
        self.assertFalse(forecast["automatic_instruction"])
        next_action = next(row for row in forecast["predictions"] if row["kind"] == "next_action")
        self.assertEqual(next_action["value"], "release")
        self.assertEqual(next_action["support_count"], 1)
        self.assertEqual(next_action["uncertainty"], "high")
        self.assertTrue(next_action["evidence_ids"])

    def test_independent_lan_clients_complete_observe_support_and_outcome_in_one_session(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        app = loop.Session(root / "session", infer=None)
        endpoint = app.start(host="0.0.0.0", advertise_host="127.0.0.1")
        address = endpoint.rsplit(":", 1)[0] + ":" + str(app.port)

        def process_post(route, body):
            code = """import json,sys,urllib.request
u,k,r,p=sys.argv[1:]
q=urllib.request.Request(u+'/'+r,data=p.encode(),headers={'Content-Type':'application/json','X-Scene-Token-Key':k},method='POST')
try: print(urllib.request.urlopen(q,timeout=8).read().decode())
except urllib.error.HTTPError as e: print(e.read().decode(),file=sys.stderr);raise
"""
            result = subprocess.run([sys.executable, "-c", code, address, app.access_key,
                                     route, json.dumps(body)], capture_output=True, text=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        try:
            app.send(app.trial.observations)
            process_post("move", {"version":app.version,"command":"grab magnetic-leg"})
            process_post("move", {"version":app.version,"command":"mount board-slot"})
            process_post("decision", {"version":app.version,"action":"direct",
                                      "text":"Check the magnetic-leg socket before attaching."})
            delivery = process_post("unity-support-poll", {})
            self.assertIn(delivery["status"], ("guide", "hold"))
            process_post("move", {"version":app.version,"command":"mount leg-socket"})
            self.assertEqual(app.support_record["result"], "attached_after_approval")
            self.assertEqual(app.support_record["causal_effect"], "not_established")
            self.assertEqual(app.integrated_token["identity"]["sequence"], app.token["sequence"])
        finally:
            child = app.integrated_receiver.process
            app.stop()
            self.assertIsNotNone(child.poll(), "integrated receiver process remained after session stop")

    def test_lan_mode_authenticates_clients_and_relays_audio_between_processes(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = loop.Session(Path(folder.name) / "lan", infer=None)
        url = app.start(host="0.0.0.0", advertise_host="127.0.0.1")
        self.addCleanup(app.stop)
        app.send(app.trial.observations)
        key = app.access_key
        endpoint = url.rsplit(":", 1)[0] + ":" + str(app.port)

        def request(path, data=None, headers=None):
            request_headers = dict(headers or {})
            if data is not None:
                request_headers.setdefault("Content-Type", "application/json")
            req = urllib.request.Request(endpoint + path, data=data, headers=request_headers,
                                         method="POST" if data is not None else "GET")
            try:
                with urllib.request.urlopen(req, timeout=4) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as error:
                with error:
                    return error.code, error.read()

        self.assertEqual(request("/")[0], 403)
        self.assertEqual(request("/?key=" + key)[0], 200)
        body = json.dumps({"role": "learner", "version": app.version,
                           "pcm": base64.b64encode(bytes(3200)).decode("ascii")}).encode()
        self.assertEqual(request("/voice", body)[0], 403)
        sender_code = """import json,sys,urllib.request
u,k,v,role=sys.argv[1:]
d=json.dumps({'role':role,'version':v,'pcm':'""" + base64.b64encode(bytes(3200)).decode("ascii") + """'}).encode()
r=urllib.request.Request(u+'/voice',data=d,headers={'Content-Type':'application/json','X-Scene-Token-Key':k},method='POST')
print(urllib.request.urlopen(r,timeout=4).status)
"""
        receiver_code = """import json,sys,urllib.request
u,k,role=sys.argv[1:]
d=json.dumps({'role':role,'timeout_s':1.5}).encode()
r=urllib.request.Request(u+'/listen',data=d,headers={'Content-Type':'application/json','X-Scene-Token-Key':k},method='POST')
p=json.load(urllib.request.urlopen(r,timeout=4));print(p.get('role'),len(p.get('pcm','')))
"""
        for sender_role, receiver_role in (("learner", "coach"), ("coach", "learner")):
            receiver = subprocess.Popen([sys.executable, "-c", receiver_code, endpoint, key, receiver_role],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            sender = subprocess.run([sys.executable, "-c", sender_code, endpoint, key,
                                     app.version, sender_role], capture_output=True, text=True, timeout=5)
            output, errors = receiver.communicate(timeout=5)
            self.assertEqual(sender.returncode, 0, sender.stderr)
            self.assertEqual(receiver.returncode, 0, errors)
            self.assertIn(sender_role, output)

    def test_support_assessment_separates_observed_events_from_need_inference(self):
        no_trigger = loop.Session.assess_situation(None)
        self.assertEqual(no_trigger["inference"]["assistance_need"],
                         "not_indicated_by_current_events")

        rejected = loop.Session.assess_situation(
            {"kind":"rejected", "part":"magnetic-leg", "evidence":["event/7"]})
        self.assertEqual(rejected["observed"],
                         {"kind":"attachment_rejected", "part":"magnetic-leg",
                          "evidence_ids":["event/7"], "coexisting_failures":[]})
        self.assertEqual(rejected["inference"]["assistance_need"], "support_needed")
        self.assertEqual(rejected["inference"]["source"], "event_rules")
        self.assertEqual(rejected["inference"]["causal_effect"], "not_applicable")

        multiple = loop.Session.assess_situation({
            "kind":"rejected", "part":"left-panel", "target_id":"right-slot",
            "evidence":["event/10"], "current_at_s":4.1,
            "coexisting_failures":[
                {"part":"right-panel", "target_id":"brace-slot", "event_id":"event/9",
                 "at_s":4.0, "status":"observed", "priority":"coexisting"},
                {"part":"left-panel", "target_id":"right-slot", "event_id":"event/10",
                 "at_s":4.1, "status":"observed", "priority":"current_trigger"}]})
        self.assertEqual(multiple["observed"]["target_id"], "right-slot")
        self.assertEqual([row["part"] for row in multiple["observed"]["coexisting_failures"]],
                         ["left-panel", "right-panel"])
        self.assertEqual([row["priority_rank"] for row in multiple["observed"]["coexisting_failures"]],
                         [1,2])
        self.assertAlmostEqual(multiple["observed"]["coexisting_failures"][1]["age_s"],.1)
        self.assertEqual(multiple["inference"]["support_candidate_order"],
                         "current_trigger_then_recent_failures")
        self.assertEqual(multiple["inference"]["support_priority_basis"]["current_work_impact"],
                         "unknown_without_task_link")
        self.assertEqual(multiple["inference"]["support_priority_basis"]["freshness_policy"],
                         "provisional_rule_not_empirically_tuned")

        unclear = loop.Session.assess_situation(
            {"kind":"question", "part":None, "evidence":["event/8"]})
        self.assertEqual(unclear["inference"]["assistance_need"], "clarification_needed")
        self.assertEqual(unclear["inference"]["missing_information"], ["target_part"])

        pause = loop.Session.assess_situation(
            {"kind":"interval", "evidence":["event/9"]})
        self.assertEqual(pause["inference"]["assistance_need"], "optional_check_in")
        self.assertEqual(pause["observed"]["kind"], "elapsed_interval")

    def test_workflow_priority_uses_prerequisite_impact_and_holds_on_definition_mismatch(self):
        import pc_guidance
        parts = tuple(pc_guidance.AssemblyPart(part, mount, phase, (0,0,0), (0,0,0,1))
                      for part,mount,phase in (("base","base-slot","base-phase"),
                                               ("blocked-part","blocked-slot","blocked-phase"),
                                               ("ready-part","ready-slot","ready-phase")))
        definition = pc_guidance.AssemblyDefinition("scene-token-assembly-definition/1", "world", "m",
            parts, (pc_guidance.AssemblyStep("base-phase","base","base-slot"),
                    pc_guidance.AssemblyStep("blocked-phase","blocked-part","blocked-slot",
                                             ("base-phase",)),
                    pc_guidance.AssemblyStep("ready-phase","ready-part","ready-slot")),
            definition_id="priority-kit", version="1")
        token = {"coordinate_frame":"world", "valid":True, "scene":{"processes":[]},
                 "attachments":{}, "assembly_definition_ref":{"definition_id":"priority-kit","version":"1"}}
        token["assembly_progress"] = pc_guidance.assembly_progress(token, definition)
        rows = [{"part":"blocked-part","event_id":"older-blocker","at_s":1.0,"status":"observed"},
                {"part":"ready-part","event_id":"current-trigger","at_s":2.0,"status":"observed"}]
        ranked = loop._prioritize_failures_by_workflow(token, rows, "current-trigger", definition)
        self.assertEqual([row["event_id"] for row in ranked], ["older-blocker","current-trigger"])
        self.assertEqual(ranked[0]["work_impact"], "prerequisite_blocked")
        self.assertEqual(ranked[0]["missing_prerequisite_ids"], ["base-phase"])
        self.assertEqual(ranked[1]["work_impact"], "ready_phase")
        session = object.__new__(loop.Session)
        session.workflow_definition = definition
        session.assembly_definition = definition
        grounded = session._ground(token, {"kind":"rejected", "part":"ready-part",
            "target_id":"wrong-slot", "evidence":["current-trigger"], "current_at_s":2.0,
            "coexisting_failures":rows})
        self.assertEqual(grounded["coexisting_failures"][0]["event_id"], "older-blocker")
        self.assertTrue(grounded["priority_selection_required"])
        self.assertEqual(loop.Session.assess_situation(grounded)["inference"]["assistance_need"],
                         "expert_issue_selection_required")
        token["assembly_definition_ref"] = {"definition_id":"other-kit","version":"1"}
        unlinked = loop._prioritize_failures_by_workflow(token, rows, "current-trigger", definition)
        self.assertEqual(unlinked[0]["event_id"], "current-trigger")
        self.assertEqual({row["work_impact"] for row in unlinked}, {"unknown"})

    def test_workflow_priority_conflict_holds_generated_novice_candidate(self):
        import pc_guidance
        parts = (pc_guidance.AssemblyPart("magnetic-leg","leg-socket","landing-leg",
                                          (0,0,0),(0,0,0,1)),
                 pc_guidance.AssemblyPart("upper-board","board-slot","secure-board",
                                          (0,0,0),(0,0,0,1)))
        mounts = (pc_guidance.AssemblyMount("leg-socket",(0,0,0),(0,0,0,1)),
                  pc_guidance.AssemblyMount("board-slot",(1,0,0),(0,0,0,1)))
        definition = pc_guidance.AssemblyDefinition("scene-token-assembly-definition/1",
            "simulated_workbench","m",parts,
            (pc_guidance.AssemblyStep("landing-leg","magnetic-leg","leg-socket"),
             pc_guidance.AssemblyStep("secure-board","upper-board","board-slot",("landing-leg",))),
            mounts,"priority-live-test","1")
        with tempfile.TemporaryDirectory() as directory:
            app = loop.Session(Path(directory)/"priority-session",
                               infer=lambda fact:"check_socket", assembly_definition=definition)
            self.addCleanup(app.stop)
            app.start()
            app.send(app.trial.observations)
            app.trial.emit("native",action="attachment_rejected",object_id="upper-board",
                           target_id="leg-socket")
            app.trial.emit("native",action="attachment_rejected",object_id="magnetic-leg",
                           target_id="board-slot")
            app.send(app.trial.observations)
            deadline = monotonic()+3
            while app.ai == "pending" and monotonic() < deadline:
                sleep(.01)
            self.assertEqual(app.ai,"abstain")
            self.assertIsNone(app.candidate)
            assessment = app.assess_situation(app.fact)
            self.assertEqual(assessment["inference"]["assistance_need"],
                             "expert_issue_selection_required")
            self.assertEqual(assessment["observed"]["coexisting_failures"][0]["work_impact"],
                             "prerequisite_blocked")
            chosen = assessment["observed"]["coexisting_failures"][0]
            ack = app.route("focus-issue", {"version":app.version,"event_id":chosen["event_id"]})
            self.assertEqual(ack["selected_issue_event_id"], chosen["event_id"])
            deadline = monotonic()+3
            while app.ai == "pending" and monotonic() < deadline:
                sleep(.01)
            self.assertEqual(app.fact["part"], "upper-board")
            self.assertEqual(app.fact["target_id"], "leg-socket")
            self.assertFalse(app.fact["priority_selection_required"])
            self.assertEqual(app.candidate["situation_assessment"]["observed"]["selected_issue_event_id"],
                             chosen["event_id"])
            approved = app.decide({"version":app.version,"action":"approve"})["hint"]
            self.assertEqual(approved["support_plan"]["target_part"], "upper-board")
            self.assertIsNone(approved["support_plan"]["target_location"])
            self.assertFalse(approved["support_plan"]["has_positions"])
            self.assertEqual(approved["support_plan"]["phase"], "landing-leg")
            self.assertIn(chosen["event_id"], approved["evidence"])
            selection=app.support_record["issue_selection"]
            self.assertEqual(selection["event_id"],chosen["event_id"])
            focused_fact=deepcopy(app.fact)
            app.trial.emit("native",action="interval_elapsed")
            app.send(app.trial.observations)
            token_support=app.integrated_token["layers"]["situation_dependent"]["support"]["value"]
            self.assertEqual(token_support["issue_selection"]["event_id"],chosen["event_id"])
            self.assertEqual(app.support_history[-1]["issue_selection"]["event_id"],chosen["event_id"])
            precedent=app._matching_support_history(focused_fact)[0]
            self.assertEqual(precedent["issue_selection"]["basis"]["priority_reason"],
                             "workflow_prerequisite_gap")

    def test_issue_focus_rejects_stale_or_unobserved_failures(self):
        self.begin()
        self.app.trial.emit("native",action="attachment_rejected",object_id="magnetic-leg",
                            target_id="board-slot")
        self.app.trial.emit("native",action="attachment_rejected",object_id="upper-board",
                            target_id="leg-socket")
        self.app.send(self.app.trial.observations)
        rows=self.app.fact["coexisting_failures"]
        stale=dict(rows[0], freshness="aging", age_s=11)
        self.app.fact["coexisting_failures"][0]=stale
        with self.assertRaisesRegex(ValueError,"stale"):
            self.app.route("focus-issue",{"version":self.app.version,"event_id":stale["event_id"]})
        with self.assertRaisesRegex(ValueError,"no longer"):
            self.app.route("focus-issue",{"version":self.app.version,"event_id":"invented-event"})
        current=self.app.fact["coexisting_failures"][0]
        current.update(freshness="fresh",age_s=0)
        self.app.observation_received_at=loop.perf_counter()-11
        state=self.app.route("state",{"version":self.app.version,"since":self.app.token["sequence"],
                                       "expert_view_version":None})
        self.assertTrue(state["stale"])
        self.assertEqual(state["situation_assessment"]["observed"]["coexisting_failures"][0]["freshness"],
                         "aging")
        with self.assertRaisesRegex(ValueError,"expired"):
            self.app.route("decision",{"version":self.app.version,"action":"direct","text":"review"})
        with self.assertRaisesRegex(ValueError,"stale"):
            self.app.route("focus-issue",{"version":self.app.version,"event_id":current["event_id"]})

    def test_issue_focus_invalidates_inflight_candidate_for_previous_issue(self):
        import pc_guidance
        parts=(pc_guidance.AssemblyPart("magnetic-leg","leg-socket","landing-leg",
                                        (0,0,0),(0,0,0,1)),
               pc_guidance.AssemblyPart("upper-board","board-slot","secure-board",
                                        (0,0,0),(0,0,0,1)))
        mounts=(pc_guidance.AssemblyMount("leg-socket",(0,0,0),(0,0,0,1)),
                pc_guidance.AssemblyMount("board-slot",(1,0,0),(0,0,0,1)))
        definition=pc_guidance.AssemblyDefinition("scene-token-assembly-definition/1",
            "simulated_workbench","m",parts,
            (pc_guidance.AssemblyStep("landing-leg","magnetic-leg","leg-socket"),
             pc_guidance.AssemblyStep("secure-board","upper-board","board-slot",("landing-leg",))),
            mounts,"focus-cancel-kit","1")
        started,release=Event(),Event()
        calls=[]
        def infer(fact):
            calls.append(fact.get("selected_issue_event_id"))
            if len(calls)==1:
                started.set()
                release.wait(3)
            return "check_socket"
        with tempfile.TemporaryDirectory() as directory:
            app=loop.Session(Path(directory)/"focus-cancel",infer,assembly_definition=definition)
            self.addCleanup(lambda: (release.set(),app.stop()))
            app.start()
            app.send(app.trial.observations)
            app.trial.emit("native",action="attachment_rejected",object_id="magnetic-leg",
                           target_id="board-slot")
            app.send(app.trial.observations)
            self.assertTrue(started.wait(2))
            app.trial.emit("native",action="attachment_rejected",object_id="upper-board",
                           target_id="leg-socket")
            app.send(app.trial.observations)
            release.set()
            deadline=monotonic()+3
            while app.ai != "abstain" and monotonic()<deadline:
                sleep(.01)
            selected=app.assess_situation(app.fact)["observed"]["coexisting_failures"][0]
            app.route("focus-issue",{"version":app.version,"event_id":selected["event_id"]})
            deadline=monotonic()+3
            while app.ai=="pending" and monotonic()<deadline:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            self.assertEqual(app.candidate["evidence"][0],selected["event_id"])
            self.assertEqual(app.candidate["situation_assessment"]["observed"]["selected_issue_event_id"],
                             selected["event_id"])
            inference_rows=[json.loads(line) for line in
                (app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()
                if '"kind":"inference"' in line]
            self.assertTrue(any(row.get("stale") is True for row in inference_rows))

    def test_unobserved_required_tool_holds_ai_support_and_blocks_pose_delivery(self):
        from pc_workflow_priority_browser_fixture import definition
        calls=[]
        with tempfile.TemporaryDirectory() as directory:
            app=loop.Session(Path(directory)/"tool-readiness-session",
                infer=lambda fact: calls.append(fact) or "check_socket",
                assembly_definition=definition())
            self.addCleanup(app.stop)
            app.start()
            app.send(app.trial.observations)
            app.trial.emit("native",action="attachment_rejected",object_id="magnetic-leg",
                           target_id="board-slot")
            app.send(app.trial.observations)
            deadline=monotonic()+3
            while app.ai=="pending" and monotonic()<deadline:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            self.assertEqual(calls,[])
            requirements=app.candidate["workflow_requirements"]
            self.assertEqual(requirements["status"],"tool_state_unknown")
            self.assertEqual(requirements["tool_readiness"]["unknown_tool_ids"],["hex-driver"])
            self.assertEqual(requirements["tool_readiness"]["unavailable_tool_ids"],[])
            self.assertIn("未観測",app.candidate["text"])
            self.assertNotIn("不足",app.candidate["text"])
            approved=app.route("decision",{"action":"approve","version":app.version})
            plan=approved["hint"]["support_plan"]
            self.assertEqual(plan["workflow_requirements"]["status"],"tool_state_unknown")
            self.assertFalse(plan["has_positions"])
            delivery=app._unity_support_delivery(app.token,approved["hint"])
            self.assertEqual(delivery["status"],"hold")
            self.assertFalse(delivery["has_positions"])

    def test_workflow_tool_evidence_distinguishes_ready_unavailable_and_definition_mismatch(self):
        import pc_guidance
        from pc_workflow_priority_browser_fixture import definition
        assembly=definition()
        session=object.__new__(loop.Session)
        session.assembly_definition=assembly
        session.workflow_definition=assembly
        token={"at_s":5.0,"coordinate_frame":"simulated_workbench","attachments":{},
               "assembly_definition_ref":{"definition_id":assembly.definition_id,
                                            "version":assembly.version},
               "tool_states":{"hex-driver":{"available":True,"evidence_id":"tool/7",
                    "observed_at_s":4.0,"valid_until_s":10.0}},
               "scene":{"events":[{"event_id":"tool/7"}],"processes":[]}}
        token["assembly_progress"]=pc_guidance.assembly_progress(token,assembly)
        step=assembly.steps[0]
        ready=session._workflow_requirements(token,step)
        self.assertEqual(ready["status"],"ready")
        self.assertEqual(ready["tool_readiness"]["evidence_ids"],["tool/7"])
        token["tool_states"]["hex-driver"]["available"]=False
        unavailable=session._workflow_requirements(token,step)
        self.assertEqual(unavailable["status"],"tool_unavailable")
        self.assertEqual(unavailable["tool_readiness"]["unavailable_tool_ids"],["hex-driver"])
        self.assertEqual(unavailable["tool_readiness"]["evidence_ids"],["tool/7"])
        token["tool_states"]["hex-driver"]["available"]=True
        token["tool_states"]["hex-driver"]["valid_until_s"]=4.5
        expired=session._workflow_requirements(token,step)
        self.assertEqual(expired["status"],"tool_state_unknown")
        self.assertEqual(expired["tool_readiness"]["unknown_tool_ids"],["hex-driver"])
        token["assembly_definition_ref"]["version"]="old"
        mismatch=session._workflow_requirements(token,step)
        self.assertEqual(mismatch["status"],"definition_mismatch")
        self.assertFalse(mismatch["is_observed_fact"])

    def test_known_part_without_observed_active_phase_is_held(self):
        import pc_guidance
        assembly=pc_guidance.AssemblyDefinition("scene-token-assembly-definition/1","world","m",
            (pc_guidance.AssemblyPart("panel","slot","install-panel",(0,0,0),(0,0,0,1)),),
            (pc_guidance.AssemblyStep("install-panel","panel","slot"),),
            (pc_guidance.AssemblyMount("slot",(0,0,0),(0,0,0,1)),),"panel-kit","v3")
        session=object.__new__(loop.Session)
        session.assembly_definition=assembly
        session.workflow_definition=assembly
        token={"valid":True,"coordinate_frame":"world","at_s":1.0,"attachments":{},
            "assembly_definition_ref":{"definition_id":"panel-kit","version":"v3"},
            "scene":{"gap":False,"processes":[],"points":[]},"rotation":{}}
        grounded=session._ground(token,{"kind":"rejected","part":"panel","target_id":"wrong-slot",
            "evidence":["reject/1"],"coexisting_failures":[]})
        self.assertFalse(grounded["active_phase_observed"])
        self.assertEqual(grounded["workflow_requirements"]["status"],"active_phase_unavailable")
        self.assertIs(grounded["workflow_requirements"]["is_observed_fact"],False)

    def begin(self, infer=None):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app=loop.Session(Path(folder.name)/"test",infer)
        self.url=self.app.start()
        self.addCleanup(self.app.stop)
        self.app.send(self.app.trial.observations)
        self.move("grab magnetic-leg")

    def test_scoped_detail_request_runs_over_http_from_separate_receiver_process(self):
        self.begin()
        token = deepcopy(self.app.integrated_token)
        query = {"event_type":"grab", "part_id":"magnetic-leg",
                 "at_or_before_sequence":token["identity"]["sequence"],
                 "fields":["event_id","event_type","part_id","action","sequence","time_s"]}
        client = Path(__file__).resolve().parents[1] / "scene_token_detail_http_client.py"
        payload = json.dumps({"token":token,"query":query},ensure_ascii=False,separators=(",",":"))
        completed = subprocess.run([sys.executable,"-B",str(client),"--url",self.url],
                                   input=payload,text=True,encoding="utf-8",capture_output=True,
                                   timeout=8,check=True)
        result=json.loads(completed.stdout)
        events=result["response"]["fields"]["events"]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["part_id"],"magnetic-leg")
        self.assertEqual(result["enriched_token"]["layers"]["on_demand_detail"]["events"]["status"],"observed")
        self.assertEqual(result["round_trip_bytes"],result["request_bytes"]+result["response_bytes"])
        self.assertGreaterEqual(result["http_elapsed_ms"],0)
        logs=[json.loads(line) for line in (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind")=="detail_exchange" and row.get("event_count")==1 for row in logs))

    def test_detail_request_rejects_stale_token_and_duplicate_response_is_idempotent(self):
        self.begin()
        token=deepcopy(self.app.integrated_token)
        query={"event_type":"grab","part_id":"magnetic-leg","at_or_before_sequence":token["identity"]["sequence"],
               "fields":["event_id","event_type","part_id","sequence"]}
        from scene_token_detail_protocol import make_detail_request, apply_detail_response
        request=make_detail_request(token,("events",),query)
        archive={"session_id":token["identity"]["session_id"],"sequence":token["identity"]["sequence"],
                 "source":{"scene":{"events":[]},"speech":None,"f2":{}}}
        # The HTTP endpoint will reject an otherwise valid request from an older token.
        stale=deepcopy(request); stale["sequence"]-=1
        with self.assertRaises(ValueError):
            self.app.request("detail-request",stale)
        response=self.app.request("detail-request",request)
        first=apply_detail_response(token,request,response)
        second=apply_detail_response(token,request,response)
        self.assertEqual(first,second)

    def test_bounded_detail_query_projects_only_matching_sequence_window(self):
        rows=[]
        for sequence in range(1,10001):
            attach=sequence%5==0
            rows.append({"sequence":sequence,"event_id":f"session/{sequence}",
                "kind":"operation" if attach else "pose","action":"attach" if attach else "observe",
                "object_id":f"part-{sequence%12}","target_id":"mount"})
        request={"query":{"after_sequence":9900,"at_or_before_sequence":10000,
                          "event_type":"attach","part_id":"part-0"}}
        events=loop.detail_archive_events(rows,request)
        self.assertEqual([row["sequence"] for row in events],[9960])
        self.assertEqual(events[0]["event_id"],"session/9960")

    def move(self, cmd):
        return self.app.request("move",dict(command=cmd,version=self.app.version))

    def decide(self, action, text="",version=None):
        return self.app.request("decision",dict(action=action,text=text,version=version or self.app.version))

    def state(self):
        return self.app.request("state",{})

    def wait(self, condition):
        end=monotonic()+3
        while True:
            if condition():
                return
            remaining=end-monotonic()
            if remaining<=0:
                # Give async work one final read at the deadline; otherwise a
                # condition turning true between the loop check and assert is flaky.
                self.assertTrue(condition())
                return
            sleep(min(.01,remaining))

    def test_normal(self):
        self.begin()
        self.assertEqual(self.app.integrated_token["schema"], "scene-token-integrated/1")
        self.assertEqual(self.app.integrated_view["session_id"], self.app.token["session_id"])
        self.assertEqual(self.state()["integrated_view"]["sequence"], self.app.token["sequence"])
        self.assertEqual(self.state()["integrated_expert_view"]["schema"], "scene-token-expert-view/1")
        self.assertEqual(self.state()["input_basis"], "integrated-token")
        self.assertEqual(self.state()["integrated_rule_candidate"]["status"], "not_needed")
        logs=[json.loads(line) for line in (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
        delta_http=[row for row in logs if row.get("kind")=="http" and row.get("route")=="integrated-delta"]
        self.assertTrue(delta_http)
        self.assertLess(max(row["response_body_bytes"] for row in delta_http),512)
        self.assertGreater(max(row["request_body_bytes"] for row in delta_http),1000)
        send_timing=next(row for row in logs if row.get("kind")=="integrated_send_timing")
        receive_timing=next(row for row in logs if row.get("kind")=="integrated_receive_timing")
        self.assertGreaterEqual(send_timing["adapter_ms"],0)
        self.assertGreater(send_timing["encoded_request_bytes"],0)
        self.assertGreaterEqual(receive_timing["receiver_process_ms"],0)
        self.move("rotate 90")
        self.assertAlmostEqual(self.state()["token"]["scene"]["points"][0]["direction"]["vector"][0],1)
        self.move("mount leg-socket")
        self.move("grab upper-board")
        self.move("mount board-slot")
        self.move("end")
        self.assertEqual(len(self.state()["token"]["attachments"]),2)
        self.assertIsNone(self.state()["candidate"])

    def test_expert_state_poll_uses_delta_then_unchanged_and_resynchronizes(self):
        from pc_receiver import apply_expert_view_delta, expert_display
        self.begin()
        first = self.app.route("state", {"expert_view_version":None})
        initial_view = first["integrated_expert_view"]
        self.assertIsNotNone(initial_view)
        self.assertIsNone(first["integrated_view"])
        self.assertEqual(set(first["token"]), {"version", "sequence", "changes"})

        unchanged = self.app.route("state", {"expert_view_version":initial_view["version"]})
        self.assertTrue(unchanged["expert_view_unchanged"])
        self.assertIsNone(unchanged["integrated_expert_view"])

        self.move("move 0.5 0.5 0.5")
        changed = self.app.route("state", {"expert_view_version":initial_view["version"]})
        delta = changed["integrated_expert_delta"]
        reconstructed = apply_expert_view_delta(initial_view, delta)
        self.assertEqual(reconstructed, expert_display(self.app.integrated_token))
        self.assertIsNone(changed["integrated_view"])

        missed_base = self.app.route("state", {"expert_view_version":"expired-view-version"})
        self.assertEqual(missed_base["integrated_expert_view"]["version"], delta["version"])
        self.assertTrue(missed_base["expert_view_resync"])

    def test_unity_observation_endpoint_builds_and_receives_integrated_token(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app=loop.Session(Path(folder.name)/"unity-live",infer=None)
        self.url=self.app.start()
        self.addCleanup(self.app.stop)
        base={"schema":"unity-scene-observation/1","session_id":"unity-fixture",
              "clock_id":"unity-fixture/unity-monotonic","coordinate_frame":"unity_world",
              "execution_mode":"unity_runtime_unverified","known":True}
        first={**base,"event_id":"unity-fixture/1","sequence":1,"observed_at_s":0,
               "kind":"session_start","source":"recorder"}
        ack=self.app.request("unity-observation",first)
        self.assertEqual(ack["sequence"],1)
        pose={**base,"event_id":"unity-fixture/2","sequence":2,"observed_at_s":.1,
              "kind":"pose","source":"unity_transform","object_id":"part-A",
              "has_position":True,"position":{"x":.25,"y":.5,"z":.75}}
        ack=self.app.request("unity-observation",pose)
        self.assertEqual(ack["sequence"],2)
        self.assertEqual(self.app.integrated_token["identity"]["session_id"],"unity-fixture")
        self.assertEqual(self.app.integrated_view["sequence"],2)
        self.assertEqual(self.app.route("unity-support-poll",{})["status"],"none")
        receiver=self.app.route("unity-view",{})
        self.assertEqual(receiver["schema"],"pc-receiver-unity/2")
        self.assertEqual((receiver["session_id"],receiver["sequence"]),("unity-fixture",2))
        self.assertEqual((receiver["parts"][0]["id"],receiver["parts"][0]["x"]),("part-A",.25))
        duplicate=self.app.request("unity-observation",pose)
        self.assertTrue(duplicate["duplicate"])

    def test_unity_observation_batch_preserves_order_and_retries_idempotently(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app=loop.Session(Path(folder.name)/"unity-batch",infer=None)
        self.app.start()
        self.addCleanup(self.app.stop)
        base={"schema":"unity-scene-observation/1","session_id":"unity-batch",
              "clock_id":"unity-batch/unity-monotonic","coordinate_frame":"unity_world",
              "execution_mode":"unity_runtime_unverified","known":True}
        batch=[
            {**base,"event_id":"unity-batch/1","sequence":1,"observed_at_s":0,
             "kind":"session_start","source":"recorder"},
            {**base,"event_id":"unity-batch/2","sequence":2,"observed_at_s":.02,
             "kind":"pose","source":"unity_transform","object_id":"part-A",
             "has_position":True,"position":{"x":.1,"y":.2,"z":.3}},
            {**base,"event_id":"unity-batch/3","sequence":3,"observed_at_s":.03,
             "kind":"operation","action":"grab","source":"unity_input","object_id":"part-A"},
        ]
        envelope={"schema":"unity-scene-observation-batch/1","observations":batch}
        ack=self.app.request("unity-observations",envelope)
        self.assertEqual(ack["batch_count"],3)
        self.assertEqual((ack["batch_sequence_start"],ack["batch_sequence_end"]),(1,3))
        retry=self.app.request("unity-observations",envelope)
        self.assertEqual(retry["sequence"],3)
        self.assertEqual(len(self.app.unity_rows),3)
        self.assertEqual(self.app.token["sequence"],3)
        with self.assertRaises(ValueError):
            self.app.request("unity-observations",{"schema":"unity-scene-observation-batch/1",
                "observations":[{**batch[1],"position":{"x":9,"y":9,"z":9}}]})

    def test_unity_support_poll_delivers_only_current_approved_instruction(self):
        self.begin(lambda fact:"check_socket")
        self.move("mount board-slot")
        self.wait(lambda:self.state()["candidate"] is not None)
        self.decide("approve")
        delivery=self.app.request("unity-support-poll",{})
        self.assertEqual(delivery["schema"],"scene-token-support-delivery/1")
        self.assertEqual(delivery["status"],"hold")
        self.assertEqual(delivery["session_id"],self.app.token["session_id"])
        self.assertEqual(delivery["sequence"],self.app.token["sequence"])
        self.assertEqual(delivery["support_id"],self.app.hint["id"])
        self.assertEqual(delivery["part_label"],"magnetic-leg")
        self.assertEqual(delivery["target_label"],"leg-socket")
        self.assertFalse(delivery["has_positions"])
        self.move("mount leg-socket")
        self.assertEqual(self.app.request("unity-support-poll",{})["status"],"none")

    def test_unity_guide_uses_only_observed_part_and_target_positions(self):
        self.begin(lambda fact:"check_socket")
        self.move("mount board-slot")
        self.wait(lambda:self.state()["candidate"] is not None)
        self.decide("approve")
        base_delivery=self.app.request("unity-support-poll",{})
        self.assertEqual(base_delivery["status"],"hold")
        self.assertIn("observed_target_position",base_delivery["support_plan"]["missing_information"])

        token=deepcopy(self.app.token)
        token["scene"]["points"].append({"name":"board-slot","xyz":[.25,.5,.75],
                                         "time":token["at_s"],"domain":"object","id":"wrong"})
        self.assertFalse(self.app._support_plan(token,self.app.fact,"check",[])["has_positions"])
        token["scene"]["points"].append({"name":"leg-socket","xyz":[.25,.5,.75],
                                         "time":token["at_s"],"domain":"object","id":"right"})
        fact=deepcopy(self.app.fact)
        plan=self.app._support_plan(token,fact,self.app.hint["text"],self.app.hint["evidence"])
        hint={**self.app.hint,"support_plan":plan}
        delivery=self.app._unity_support_delivery(token,hint)
        self.assertEqual(delivery["status"],"guide")
        self.assertTrue(delivery["has_positions"])
        self.assertFalse(delivery["has_part_origin_target"])
        self.assertFalse(delivery["has_rotations"])
        self.assertEqual(delivery["part_position"],{"x":1,"y":0,"z":0})
        self.assertEqual(delivery["target_position"],{"x":.25,"y":.5,"z":.75})

    def test_pose_correction_without_observed_part_origin_withholds_unity_guide(self):
        self.begin(infer=None)
        token=deepcopy(self.app.token)
        token["scene"]["points"]=[]
        fact={"kind":"rejected", "part":"magnetic-leg", "target_id":"leg-socket",
              "evidence":["rejection-1"], "guidance":{"problem":"pose_difference",
              "expected_part":"magnetic-leg", "expected_mount":"leg-socket",
              "pose_correction":{"status":"available", "frame":"unity_world", "unit":"m",
                                  "target_socket_position_m":[.3,.2,.1],
                                  "translation_delta_m":[-.1,0,0]}}}
        plan=self.app._support_plan(token,fact,"Align the part",fact["evidence"])
        self.assertFalse(plan["has_positions"])
        self.assertIsNone(plan["part_position"])
        self.assertIsNone(plan["target_position"])
        self.assertIn("observed_part_position",plan["missing_information"])
        delivery=self.app._unity_support_delivery(token,{"id":"support-test","text":"Align the part",
                                                          "evidence":fact["evidence"],"support_plan":plan})
        self.assertEqual(delivery["status"],"hold")
        self.assertFalse(delivery["has_positions"])
        self.assertIsNone(delivery["part_position"])

        malformed_fact=deepcopy(fact)
        malformed_fact["guidance"]["pose_correction"]={"status":"available"}
        malformed=self.app._support_plan(token,malformed_fact,"Wait for valid pose evidence",fact["evidence"])
        self.assertFalse(malformed["has_positions"])
        self.assertIn("observed_part_position",malformed["missing_information"])
        self.assertIn("observed_target_position",malformed["missing_information"])

    def test_scene_token_pose_solver_flows_through_expert_approval_to_unity_payload(self):
        from pc_guidance import AssemblyDefinition, AssemblyMount, AssemblyPart, AssemblyStep
        self.begin(infer=None)
        token = deepcopy(self.app.token)
        token["coordinate_frame"] = "simulated_workbench"
        token["at_s"] = 10.0
        token["scene"]["points"] = [{"name":"magnetic-leg", "xyz":[.02,0,0],
            "time":10.0, "domain":"object", "id":"part-position-1"}]
        token["rotation"] = {"magnetic-leg":[{"x":0,"y":0,"z":0,"w":1},
                                                   "part-rotation-1",10.0]}
        self.app.token = token
        self.app.assembly_definition = AssemblyDefinition("scene-token-assembly-definition/1",
            "simulated_workbench", "m",
            (AssemblyPart("magnetic-leg", "leg-socket", "install-leg", (0,0,0), (0,0,0,1)),),
            (AssemblyStep("install-leg", "magnetic-leg", "leg-socket"),),
            (AssemblyMount("leg-socket", (0,0,0), (0,0,0,1)),),"drone-dev","1")
        self.app.workflow_definition=self.app.assembly_definition
        token["assembly_definition_ref"]={"definition_id":"drone-dev","version":"1"}
        token["scene"]["processes"]=[{"name":"install-leg","value":"started","id":"phase-1"}]
        self.app.fact = self.app._ground(token, {"kind":"rejected", "part":"magnetic-leg",
            "target_id":"leg-socket", "evidence":["rejection-1"]})
        self.assertEqual(self.app.fact["guidance"]["problem"], "pose_difference")
        self.assertIn("X-0.020 m", self.app.fact["guidance"]["text"])
        self.app.candidate = {"text":self.app.fact["guidance"]["text"],
                              "evidence":self.app.fact["guidance"]["evidence_ids"]}
        decision = self.app.decide({"version":self.app.version, "action":"approve"})
        plan = decision["hint"]["support_plan"]
        self.assertAlmostEqual(plan["pose_correction"]["translation_delta_m"][0], -.02)
        self.assertEqual(plan["pose_correction"]["rotation_axis"], [0.0,0.0,0.0])
        delivery = self.app._unity_support_delivery(token, decision["hint"])
        self.assertEqual(delivery["status"], "guide")
        self.assertTrue(delivery["has_part_origin_target"])
        self.assertEqual(delivery["part_origin_target"],
                         dict(zip(("x","y","z"),plan["pose_correction"]["part_origin_target_m"])))
        self.assertTrue(delivery["has_rotations"])
        self.assertEqual(delivery["target_rotation"],
                         dict(zip(("x","y","z","w"),plan["pose_correction"]["part_rotation_target_xyzw"])))
        self.assertEqual(delivery["pose_correction"]["frame"], "simulated_workbench")
        self.assertEqual(delivery["pose_correction"]["evidence_ids"],
                         ["part-position-1", "part-rotation-1", "assembly-definition:drone-dev@1"])
        self.assertEqual(delivery["pose_correction"]["target_socket_position_m"], [0.0,0.0,0.0])

    def test_multi_axis_rotation_and_local_socket_reach_approved_unity_payload(self):
        from pc_guidance import AssemblyDefinition, AssemblyMount, AssemblyPart, AssemblyStep, _qmul, _rotate
        self.begin(infer=None)
        qx=(math.sqrt(.5),0,0,math.sqrt(.5))
        qz=(0,0,.5,math.sqrt(.75))
        target_q=_qmul(qx,qz)
        token=deepcopy(self.app.token)
        token["coordinate_frame"]="simulated_workbench"
        token["at_s"]=10.0
        token["scene"]["points"]=[{"name":"panel", "xyz":[.3,.4,.1], "time":10.0,
                                   "domain":"object", "id":"panel-pos"}]
        token["rotation"]={"panel":[{"x":0,"y":0,"z":0,"w":1},"panel-rot",10.0]}
        self.app.token=token
        self.app.assembly_definition=AssemblyDefinition("scene-token-assembly-definition/1",
            "simulated_workbench","m",
            (AssemblyPart("panel","slot","install-panel",(0,0,0),(0,0,0,1),
                          local_socket=(.1,.02,0)),),
            (AssemblyStep("install-panel","panel","slot"),),
            (AssemblyMount("slot",(0,0,0),target_q,local_socket=(.02,0,0)),),"panel-kit","v2")
        self.app.workflow_definition=self.app.assembly_definition
        token["assembly_definition_ref"]={"definition_id":"panel-kit","version":"v2"}
        token["scene"]["processes"]=[{"name":"install-panel","value":"started","id":"phase-1"}]
        self.app.fact=self.app._ground(token,{"kind":"rejected", "part":"panel",
            "target_id":"slot", "evidence":["reject-1"]})
        pose=self.app.fact["guidance"]["pose_correction"]
        self.assertEqual(pose["status"],"available")
        self.assertGreater(pose["rotation_angle_deg"],100)
        self.assertAlmostEqual(math.sqrt(sum(v*v for v in pose["rotation_axis"])),1.0,places=6)
        self.assertTrue(any(abs(v)>1e-3 for v in pose["translation_delta_m"]))
        self.app.candidate={"text":self.app.fact["guidance"]["text"],
                            "evidence":self.app.fact["guidance"]["evidence_ids"]}
        approved=self.app.decide({"version":self.app.version,"action":"approve"})["hint"]
        delivery=self.app._unity_support_delivery(token,approved)
        self.assertEqual(delivery["status"],"guide")
        self.assertTrue(delivery["has_part_origin_target"])
        self.assertTrue(delivery["has_rotations"])
        self.assertNotEqual(delivery["part_origin_target"], delivery["target_position"])
        self.assertEqual(delivery["part_origin_target"],
                         dict(zip(("x","y","z"),pose["part_origin_target_m"])))
        self.assertAlmostEqual(delivery["pose_correction"]["rotation_angle_deg"],
                               pose["rotation_angle_deg"])
        self.assertEqual(delivery["pose_correction"]["part_rotation_target_xyzw"],
                         pose["part_rotation_target_xyzw"])
        expected_socket=_rotate(target_q,(.02,0,0))
        for actual, expected in zip(delivery["pose_correction"]["target_socket_position_m"],expected_socket):
            self.assertAlmostEqual(actual,expected)
        self.assertIn("panel-pos",delivery["evidence_ids"])
        self.assertIn("panel-rot",delivery["evidence_ids"])

    def test_session_loads_versioned_assembly_definition_from_session_folder(self):
        definition = {"schema":"scene-token-assembly-definition/1", "frame":"world", "unit":"m",
            "parts":[{"part":"leg", "mount":"socket", "phase":"attach",
                      "position":[0,0,0], "rotation":[0,0,0,1]}],
            "definition_id":"simple-assembly","version":"1",
            "steps":[{"phase":"attach", "part":"leg", "mount":"socket"}],
            "mounts":[{"mount":"socket", "position":[0,0,0], "rotation":[0,0,0,1]}]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "configured-session"
            folder.mkdir()
            (folder / "assembly-definition.json").write_text(json.dumps(definition), encoding="utf-8")
            app = loop.Session(folder, infer=None)
            try:
                self.assertEqual(app.assembly_definition.frame, "world")
                app.start()
                app.send(app.trial.observations)
                self.assertEqual(app.integrated_token["extensions"]["assembly_definition_ref"],
                                 {"status":"observed","value":{"definition_id":"simple-assembly",
                                                                    "version":"1"}})
            finally:
                app.stop()

    def test_generic_assembly_dag_is_exposed_as_expert_reference_forecast(self):
        from pc_guidance import AssemblyDefinition, AssemblyMount, AssemblyPart, AssemblyStep
        self.begin(infer=None)
        self.app.assembly_definition = AssemblyDefinition("scene-token-assembly-definition/1",
            "simulated_workbench", "m",
            (AssemblyPart("magnetic-leg","leg-socket","install-leg",(0,0,0),(0,0,0,1)),),
            (AssemblyStep("install-leg","magnetic-leg","leg-socket"),),
            (AssemblyMount("leg-socket",(0,0,0),(0,0,0,1)),),"drone-dev","1")
        self.app._stamp_assembly_reference(self.app.token)
        state = self.app.route("state", {"expert_view_version":None})
        self.assertEqual(state["forecast"]["preview"]["schema"], "scene-token-assembly-progress/1")
        self.assertEqual(state["forecast"]["delivery"], "expert_reference_only")
        self.assertFalse(state["forecast"]["automatic_instruction"])
        shared = state["integrated_expert_view"]["future_work"]
        self.assertEqual(shared["status"], "observed")
        work_preview = shared["value"]["definition_derived_work"]["value"]["value"]
        self.assertFalse(work_preview["future_work"]["behavioral_prediction"])
        self.assertEqual(work_preview["future_work"]["condition"], "current_phase_verified_complete")

    def test_integrated_checkpoint_round_trip_is_accepted_by_pc_receiver(self):
        self.begin()
        source = deepcopy(self.app.source)
        source["workflow_preview"] = loop.pc_guidance.preview(
            source, deepcopy(self.app.support_history), self.app.workflow_definition)
        token = from_pc_support(source)
        checkpoint = make_integrated_checkpoint_document(token, self.app.rows, tail_limit=256)
        result = self.app.request("integrated-checkpoint", {"token":token,"checkpoint":checkpoint})
        self.assertEqual(result["transport_mode"], "checkpoint")
        self.assertEqual(result["restored"]["sequence"], token["identity"]["sequence"])
        self.assertEqual(checkpoint["operation_counts"],
                         token["layers"]["history_summary"]["operation_counts"]["value"])
        self.assertEqual(result["restored"]["operation_counts"],
                         token["layers"]["history_summary"]["operation_counts"])
        self.assertEqual(result["restored"]["operation_order_scope"]["value"], "checkpoint_tail")

    def test_integrated_receiver_rejects_a_different_session_without_advancing(self):
        self.begin()
        token = deepcopy(self.app.integrated_token)
        token["identity"]["session_id"] = "other-session"
        with self.assertRaises(ValueError):
            self.app.request("integrated-token", token)
        self.assertEqual(self.app.integrated_view["session_id"], self.app.token["session_id"])

    def test_dead_integrated_receiver_restarts_and_replays_current_materialized_token(self):
        self.begin()
        old_pid = self.app.integrated_receiver.process.pid
        self.app.integrated_receiver.process.kill()
        ack = self.move("wait")
        self.assertEqual(ack["sequence"], self.app.token["sequence"])
        self.assertNotEqual(self.app.integrated_receiver.process.pid, old_pid)
        self.assertEqual(self.app.integrated_view["sequence"], self.app.token["sequence"])
        events = [json.loads(line) for line in
                  (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind") == "integrated_receiver_restarted"
                            and row.get("sequence") == self.app.token["sequence"]
                            for row in events))

    def test_integrated_receiver_timeout_restarts_once_and_recovers(self):
        self.begin()
        receiver = self.app.integrated_receiver
        old_pid = receiver.process.pid
        with patch.object(receiver, "request", side_effect=loop.queue.Empty):
            ack = self.move("wait")
        self.assertEqual(ack["sequence"], self.app.token["sequence"])
        self.assertNotEqual(self.app.integrated_receiver.process.pid, old_pid)
        self.assertEqual(self.app.integrated_view["sequence"], self.app.token["sequence"])
        events = [json.loads(line) for line in
                  (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind") == "integrated_receiver_restarted"
                            and row.get("reason") == "Empty"
                            for row in events))

    def test_standalone_receiver_interprets_only_transmitted_integrated_token(self):
        self.begin(lambda fact: "check_socket")
        self.move("mount board-slot")
        self.move("ask これが入らない")
        token_json = json.dumps(self.app.integrated_token, ensure_ascii=False, separators=(",", ":"))
        receiver = Path(__file__).resolve().parents[1] / "scene_token_integrated_receiver.py"
        completed = subprocess.run([sys.executable, "-B", str(receiver)], input=token_json + "\n" + token_json + "\n",
                                   text=True, encoding="utf-8", capture_output=True, timeout=10, check=True)
        results = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0], results[1])
        result = results[0]
        self.assertEqual(result["schema"], "scene-token-integrated-receiver-result/1")
        self.assertEqual(result["restored"]["session_id"], self.app.integrated_token["identity"]["session_id"])
        self.assertEqual(result["interpretation"]["inferred_speech_target"]["status"], "inferred",
                         msg=json.dumps(result["interpretation"], ensure_ascii=True))
        self.assertEqual(result["support_candidate"]["status"], "candidate")
        self.assertEqual(result["support_candidate"]["specificity_level"], 2)
        self.assertIn("取付拒否", result["support_candidate"]["text"])
        self.assertIn(self.app.integrated_token["layers"]["situation_dependent"]["failures"]["value"][0]["event_id"],
                      result["support_candidate"]["evidence_ids"])
        self.assertTrue(result["approval_required"])
        self.assertNotIn('"tracking"', completed.stdout)

    def test_edit_and_recover(self):
        self.begin(lambda f:"check_socket")
        self.move("mount board-slot")
        self.wait(lambda:self.state()["candidate"])
        state=self.state()
        self.assertEqual(state["candidate"]["evidence"],[state["token"]["event"]["event_id"],
                                                           state["token"]["scene"]["processes"][0]["id"]])
        self.decide("edit","Review leg")
        self.assertEqual(self.state()["hint"]["text"],"Review leg")
        self.move("mount leg-socket")
        self.assertIsNone(self.state()["hint"])
        self.assertTrue(self.state()["token"]["attachments"]["magnetic-leg"][0]["attached"])

    def test_prior_support_and_observed_outcome_are_reused_as_expert_reference(self):
        self.begin(lambda fact: "check_socket")
        self.move("mount board-slot")
        self.wait(lambda: self.state()["candidate"] is not None)
        self.decide("approve")
        self.move("mount board-slot")
        first_case = self.app.support_history[-1]
        self.assertEqual(first_case["result"], "follow_up_observed")
        self.assertEqual(first_case["causal_effect"], "not_established")
        self.wait(lambda: self.state()["candidate"] is not None)
        candidate = self.state()["candidate"]
        self.assertEqual(len(candidate["history_examples"]), 1)
        self.assertEqual(candidate["history_examples"][0]["text"], first_case["text"])
        self.assertEqual(candidate["history_examples"][0]["result"], "follow_up_observed")
        self.assertEqual(candidate["history_examples"][0]["causal_effect"], "not_established")
        self.assertEqual(candidate["history_examples"][0]["reuse_policy"], "editable_reference")

    def test_similar_support_history_requires_same_problem_part_and_target_and_is_reference_only(self):
        fact={"kind":"rejected","part":"panel","target_id":"left-slot",
              "phase":"install-left","related_failure":{"action":"attachment_rejected",
                  "target_id":"left-slot"},
              "guidance":{"problem":"pose_mismatch","correction":{
                  "delta_cm":[1,0,0],"yaw_deg":90}},
              "workflow_requirements":{"status":"ready","required_tool_ids":["driver"],
                  "tool_readiness":{"status":"ready"},
                  "definition_ref":{"definition_id":"panel-kit","version":"1"}}}
        current=loop.Session._support_situation(fact)
        similar=deepcopy(current)
        similar.update(phase="older-phase",condition="prior pose diagnosis",offset_cm=[2,0,0])
        wrong_target=deepcopy(current);wrong_target["target"]="right-slot"
        wrong_definition=deepcopy(current)
        wrong_definition["definition_ref"]={"definition_id":"other-kit","version":"1"}
        history=[{"support_id":"wrong-target","situation":wrong_target},
                 {"support_id":"similar","situation":similar,"text":"Check the mount.",
                  "decision":"approved","result":"follow_up_observed",
                  "causal_effect":"not_established","evidence_ids":["obs/7"]},
                 {"support_id":"wrong-definition","situation":wrong_definition}]
        receiver=SimpleNamespace(support_history=history,
                                 _support_situation=loop.Session._support_situation)
        matches=loop.Session._matching_support_history(receiver,fact)
        self.assertEqual([row["support_id"] for row in matches],["similar"])
        row=matches[0]
        self.assertEqual(row["similarity"],"similar_conditions")
        self.assertGreaterEqual(row["similarity_score"],.5)
        self.assertIn("phase",row["differences"])
        self.assertIn("offset_cm",row["differences"])
        self.assertEqual(row["reuse_policy"],"reference_only")
        self.assertEqual(row["causal_effect"],"not_established")

    def test_support_outcome_history_survives_session_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "history-session"
            app = loop.Session(folder, lambda fact: "check_socket")
            app.start()
            self.addCleanup(lambda: app.stop() if not app.closed else None)
            app.send(app.trial.observations)
            app.request("move", {"command":"grab magnetic-leg", "version":app.version})
            app.request("move", {"command":"mount board-slot", "version":app.version})
            deadline = monotonic() + 3
            while app.candidate is None and monotonic() < deadline:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            app.request("decision", {"action":"approve", "version":app.version})
            app.request("move", {"command":"mount board-slot", "version":app.version})
            app.stop()
            resumed = loop.Session(folder, lambda fact: "check_socket", resume=True)
            resumed.start()
            self.addCleanup(lambda: resumed.stop() if not resumed.closed else None)
            self.assertEqual(len(resumed.support_history), 1)
            self.assertEqual(resumed.support_history[0]["causal_effect"], "not_established")
            self.assertEqual(resumed.support_history[0]["result"], "follow_up_observed")
            resumed.stop()

    def test_support_history_restore_streams_large_event_log_and_caps_at_100(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            events=folder/"events.jsonl"
            rows=[{"kind":"clear","support_case":{"support_id":f"support-{i}",
                "text":f"support text {i}","result":"follow_up_observed"}} for i in range(250)]
            events.write_text("\n".join(json.dumps(row) for row in rows)+"\n{invalid json\n",
                              encoding="utf-8")
            receiver=SimpleNamespace(folder=folder,support_history=[])
            with patch.object(Path,"read_text",side_effect=AssertionError("whole-file read is unbounded")):
                loop.Session._restore_support_history(receiver)
            self.assertEqual(len(receiver.support_history),100)
            self.assertEqual(receiver.support_history[0]["support_id"],"support-150")
            self.assertEqual(receiver.support_history[-1]["support_id"],"support-249")

    def test_ambiguous_failure_question_produces_grounded_reviewable_rule_candidate(self):
        self.begin(loop.qwen)
        with patch.object(loop.context,"compose_with_trace",return_value={
            "text":None,"raw_text":"これが入らない","accepted":False,
            "reason":"repeated_learner_utterance"}):
            self.move("mount board-slot")
            self.move("ask これが入らない")
            self.wait(lambda:self.state()["candidate"] is not None)
        state=self.state()
        candidate=state["candidate"]
        self.assertEqual(candidate["origin"],"rule-fallback")
        self.assertIn("取付拒否",candidate["text"])
        self.assertIn("位置と向き",candidate["text"])
        self.assertIn(state["fact"]["related_failure"]["event_id"],candidate["evidence"])
        approved=self.decide("approve")
        self.assertEqual(approved["hint"]["text"],candidate["text"])
        self.assertEqual(approved["hint"]["evidence"],candidate["evidence"])
        self.move("mount leg-socket")
        support=self.state()["integrated_view"]["support"]
        self.assertEqual(support["status"],"observed")
        self.assertEqual(support["value"]["result"],"attached_after_approval")
        self.assertEqual(support["value"]["causal_effect"],"not_established")
        self.assertEqual(support["value"]["target_part"],"magnetic-leg")
        history_case=self.app.support_history[-1]
        self.assertEqual(history_case["result"],"target_attached_after_support")
        self.assertEqual(history_case["outcome_event"]["event_id"],support["value"]["result_event_id"])

    def test_new_observation_cancels_stale_model_request_and_worker_stops_cleanly(self):
        from threading import Event
        import local_agent_team

        self.begin(loop.qwen)
        request_started = Event()
        cancelled = Event()

        def blocked_request(*args, cancel_event=None, **kwargs):
            request_started.set()
            self.assertTrue(cancel_event.wait(3), "new observation did not cancel stale inference")
            cancelled.set()
            raise InterruptedError("cancelled by newer observation")

        with patch.object(local_agent_team, "doctor", return_value={"qwen3:4b": "test"}), \
             patch.object(local_agent_team, "ask", side_effect=blocked_request), \
             patch.object(loop.context, "compose_with_trace", return_value={
                 "text":"取付先を確認しましょう。", "accepted":True,
                 "structured":{"action":"clarify"}}):
            self.move("mount board-slot")
            self.assertTrue(request_started.wait(2), "rejection did not start model inference")
            self.move("ask これが入らない")
            self.wait(lambda:self.state()["candidate"] is not None)

        self.assertTrue(cancelled.is_set())
        stop_started = Event()
        stop_cancelled = Event()

        def blocked_during_stop(*args, cancel_event=None, **kwargs):
            stop_started.set()
            self.assertTrue(cancel_event.wait(3), "Session.stop did not cancel active inference")
            stop_cancelled.set()
            raise InterruptedError("cancelled by Session.stop")

        with patch.object(local_agent_team, "doctor", return_value={"qwen3:4b": "test"}), \
             patch.object(local_agent_team, "ask", side_effect=blocked_during_stop):
            self.move("mount board-slot")
            self.assertTrue(stop_started.wait(2), "follow-up rejection did not start inference")
            self.app.stop()
        self.assertTrue(stop_cancelled.is_set())
        self.assertFalse(self.app.worker.is_alive())

    def test_structured_ai_analysis_is_validated_then_rendered_as_grounded_japanese(self):
        self.begin(loop.qwen)
        analysis = {"target":"magnetic-leg", "problem":"attachment_rejected",
                    "cause":"unknown", "missing":"position_or_orientation", "action":"clarify"}
        trace = {"text":"脚のboard-slotへの取付拒否を確認しました。位置と向きのどちらを確認しますか？",
                 "structured":analysis, "accepted":True, "reason":"accepted_structured_analysis",
                 "model":"qwen3:4b", "seconds":0.49}
        with patch.object(loop.context,"compose_with_trace",return_value=trace):
            self.move("mount board-slot")
            self.move("ask これが入らない")
            self.wait(lambda:self.state()["candidate"] is not None)
        candidate=self.state()["candidate"]
        self.assertEqual(candidate["origin"],"local-ai-structured")
        self.assertEqual(candidate["analysis"],analysis)
        self.assertIn("取付拒否",candidate["text"])
        self.assertIn(self.state()["fact"]["related_failure"]["event_id"],candidate["evidence"])

    def test_qwen_runtime_error_uses_grounded_fallback_instead_of_unavailable(self):
        self.begin(loop.qwen)
        with patch.object(loop.context,"compose_with_trace",side_effect=RuntimeError("model timeout")):
            self.move("mount board-slot")
            self.move("ask これが入らない")
            self.wait(lambda:self.state()["candidate"] is not None)
        state=self.state()
        self.assertEqual(state["candidate"]["origin"],"rule-fallback")
        self.assertIn("取付拒否",state["candidate"]["text"])
        log=[json.loads(line) for line in (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
        inference=next(row for row in reversed(log) if row.get("kind")=="inference")
        self.assertEqual(inference["ai_trace"]["error_type"],"RuntimeError")

    def test_local_asr_transcript_is_appended_to_integrated_token_for_learner(self):
        self.begin(lambda fact:"check_socket")
        from pc_voice import Voice
        pcm=bytes([1,0])*8000
        recognized_text="localized speech sample"
        with patch("pc_voice.recognize",return_value=recognized_text):
            self.app.voice.transcript("learner",self.app.version,pcm)
        token=self.app.token
        self.assertEqual(token["event"]["action"],"speech_transcript")
        self.assertEqual(token["event"]["actor_id"],"learner")
        self.assertEqual(token["event"]["source"],"windows_local_asr")
        self.assertEqual(token["event"]["audio_duration_s"],.5)
        self.assertEqual(token["event"]["recognized_text"],recognized_text)
        self.assertEqual(token["event"]["source"],"windows_local_asr")
        self.assertIsNone(token["event"]["recognition_confidence"])
        self.assertEqual(self.app.fact["text"],recognized_text)
        self.assertEqual(self.app.integrated_token["identity"]["sequence"],token["sequence"])

    def test_streaming_asr_keeps_utterance_version_across_work_updates_and_vad_silence(self):
        self.begin(lambda fact:"check_socket")
        start_version=self.app.version
        voiced=bytes([0,16])*1600
        silence=bytes(3200)
        packet_sample_offset=0
        def voice_body(pcm, version):
            nonlocal packet_sample_offset
            count=len(pcm)//2
            start=packet_sample_offset
            packet_sample_offset+=count
            return dict(role="learner",version=version,pcm=base64.b64encode(pcm).decode(),asr=True,
                        capture={"clock":"unity-microphone-sample-clock/16000-hz",
                                 "sample_rate_hz":16000,"start_sample":start,
                                 "end_sample":packet_sample_offset,"duration_s":count/16000,
                               "observation_clock_id":self.app.trial.observations[0]["session_id"]+"/unity-monotonic",
                                 "observed_at_s":packet_sample_offset/16000,"mapping":"test"})
        with patch("pc_voice.recognize",return_value="localized continuous speech"):
            self.app.voice.route("voice",voice_body(voiced,start_version))
            self.move("rotate 90")
            self.app.voice.route("voice",voice_body(voiced,self.app.version))
            for _ in range(3):
                self.app.voice.route("voice",voice_body(silence,self.app.version))
            self.wait(lambda:any(row.get("kind")=="asr_transcript_committed"
                                 for row in (json.loads(line) for line in
                                     (self.app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines())))
        token=self.app.token
        interval=token["event"]["audio_capture_interval"]
        self.assertEqual(token["event"]["recognized_text"],"localized continuous speech")
        self.assertEqual(token["event"]["speech_based_on_version"],start_version)
        self.assertEqual(interval["sample_rate_hz"],16000)
        self.assertAlmostEqual(interval["duration_s"],len(voiced)*2/32000+len(silence)*3/32000)
        self.assertEqual(interval["boundary"],"recording-clip; VAD onset/offset not calibrated")
        client_interval=interval["client_source"]
        self.assertEqual(client_interval["observation_clock_id"],
                         self.app.trial.observations[0]["session_id"]+"/unity-monotonic")
        self.assertEqual(client_interval["start_sample"],0)
        self.assertEqual(client_interval["end_sample"],packet_sample_offset)

    def test_local_asr_coach_speech_is_recorded_without_becoming_learner_question(self):
        self.begin(lambda fact:"check_socket")
        with patch("pc_voice.recognize",return_value="一緒に確認しましょう"):
            self.app.voice.transcript("coach",self.app.version,bytes([1,0])*8000)
        self.assertEqual(self.app.token["event"]["actor_id"],"coach")
        self.assertIsNone(self.app.fact)

    def test_whisper_transcript_keeps_local_backend_provenance(self):
        self.begin(lambda fact:"check_socket")
        from pc_voice import Voice
        pcm=bytes([1,0])*8000
        with patch.dict(os.environ, {"SCENE_TOKEN_ASR_BACKEND":"whisper.cpp"}, clear=False), \
                patch("pc_voice.recognize",return_value="確認します"):
            self.app.voice.transcript("learner",self.app.version,pcm)
        self.assertEqual(self.app.token["event"]["source"],"whisper_cpp_local_asr")

    def test_f2_snapshot_unity_restore_and_approved_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = loop.Session(root / "pc-loop", lambda fact: "check_socket", root)
            app.start()
            self.addCleanup(app.stop)
            app.send(app.trial.observations)

            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            app.trial.command("mount board-slot")
            app.send(app.trial.observations)
            end = monotonic() + 3
            while not app.candidate and monotonic() < end:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            rejected = app.token
            self.assertEqual(rejected["event"]["action"], "attachment_rejected")
            self.assertEqual(rejected["f2"]["schema"], "scene-token-f2-operations/2")
            self.assertEqual(rejected["f2"]["speech_summary"]["schema"], "scene-token-speech-summary/1")
            # The captured grab had no target_id. Keep the problem/rejection fact,
            # but do not present a target-order spine as if its target were observed.
            self.assertEqual(rejected["f2"]["target_order"], {})
            self.assertIsNone(rejected["f2"]["version"])
            self.assertEqual(rejected["f2"]["target_order_scope"], "per_part_tail/256")
            self.assertEqual(rejected["f2"]["operation_counts"]["grabs_by_part"]["magnetic-leg"], 1)
            rejection_view = json.loads((root / "receiver-unity.json").read_text(encoding="utf-8"))
            held_view = next(item for item in rejection_view["parts"] if item["id"] == "magnetic-leg")
            self.assertTrue(held_view["held"])
            self.assertEqual(rejection_view["speech_context"]["held_parts"][0]["id"], "magnetic-leg")
            self.assertEqual(rejection_view["speech_context"]["latest_rejection"]["event_id"], rejected["event"]["event_id"])
            self.assertEqual(rejection_view["schema"], "pc-receiver-unity/2")
            self.assertEqual(rejection_view["speech_summary"]["recent_rejections"][0]["part"], "magnetic-leg")
            self.assertIsNotNone(rejection_view["speech_summary"]["current_target"])
            self.assertEqual(app.integrated_token["layers"]["history_summary"]["operation_order_scope"]["value"],
                             "per_part_tail/256")
            self.assertEqual(app.integrated_token["layers"]["history_summary"]["operation_counts"]["status"],
                             "observed")
            app.request("decision", dict(action="approve", version=app.version))
            self.assertEqual(json.loads((root / "support-latest.json").read_text(encoding="utf-8"))["status"], "hold")

            app.trial.command("mount leg-socket")
            app.send(app.trial.observations)
            receiver = json.loads((root / "receiver-unity.json").read_text(encoding="utf-8"))
            part = next(item for item in receiver["parts"] if item["id"] == "magnetic-leg")
            self.assertTrue(part["attached"])
            self.assertEqual(part["target"], "leg-socket")
            spine = next(item for item in receiver["operation_target_order"] if item["id"] == "magnetic-leg")
            self.assertIn("leg-socket", spine["targets"])
            decisions = [json.loads(line) for line in (app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(row["kind"] == "decision" and row["action"] == "approve" for row in decisions))
            self.assertTrue(any(row["kind"] == "clear" for row in decisions))
            captures = [row for row in decisions if row["kind"] == "capture"]
            self.assertTrue(all("token_projection_ms" in row and "f2_composition_ms" in row for row in captures))
            self.assertTrue(any(row["kind"] == "unity_restore" and row["output_bytes"] > 0 for row in decisions))
            self.assertTrue(all("encode_ms" in row for row in decisions if row["kind"] == "http"))
            self.assertFalse((root / "support-latest.json").exists())

    def test_session_restart_restores_archive_checkpoint_and_accepts_next_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "persistent-session"
            app = loop.Session(folder, infer=None)
            app.start()
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            sequence = app.token["sequence"]
            app.stop()

            checkpoint_path = folder / "f2-checkpoint.json"
            self.assertTrue(checkpoint_path.exists())
            archive_lines_before = len((folder / "observations.jsonl").read_text(encoding="utf-8").splitlines())
            resumed = loop.Session(folder, infer=None, resume=True)
            resumed.start()
            self.addCleanup(resumed.stop)
            self.assertEqual(resumed.resume_checkpoint_status, "checkpoint_restored")
            self.assertEqual(resumed.token["sequence"], sequence)
            self.assertEqual(resumed.integrated_view["sequence"], sequence)
            self.assertEqual(resumed.trial.held, "magnetic-leg")
            self.assertEqual(resumed.token["f2"]["operation_counts"]["grabs_by_part"],
                             {"magnetic-leg":1})
            self.assertEqual(len((folder / "observations.jsonl").read_text(encoding="utf-8").splitlines()),
                             archive_lines_before)

            resumed.trial.command("release")
            resumed.send(resumed.trial.observations)
            counts = resumed.token["f2"]["operation_counts"]["action_counts_by_part"]["magnetic-leg"]
            self.assertEqual(counts, {"grab":1,"release":1})

    def test_session_resume_replays_archive_when_checkpoint_digest_is_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "corrupt-checkpoint-session"
            app = loop.Session(folder, infer=None)
            app.start()
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            app.stop()

            checkpoint_path = folder / "f2-checkpoint.json"
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            checkpoint["f2_state"]["grabs_by_part"]["magnetic-leg"] = 999
            checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
            resumed = loop.Session(folder, infer=None, resume=True)
            resumed.start()
            self.addCleanup(resumed.stop)
            self.assertEqual(resumed.resume_checkpoint_status, "archive_replay_checkpoint_rejected")
            self.assertEqual(resumed.token["f2"]["operation_counts"]["grabs_by_part"]["magnetic-leg"],1)

    def test_session_restart_restores_approved_support_and_pending_outcome_link(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "approved-support-session"
            app = loop.Session(folder, infer=lambda fact:"check_socket")
            app.start()
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.trial.command("mount board-slot")
            app.send(app.trial.observations)
            end = monotonic() + 3
            while not app.candidate and monotonic() < end:
                sleep(.01)
            self.assertIsNotNone(app.candidate)
            approved = app.decide({"version":app.version,"action":"approve"})["hint"]
            app.stop()

            resumed = loop.Session(folder, infer=None, resume=True)
            resumed.start()
            self.addCleanup(resumed.stop)
            self.assertEqual(resumed.hint["id"], approved["id"])
            self.assertEqual(resumed.support_record["support_id"], approved["id"])
            self.assertEqual(resumed.support_record["target_part"], "magnetic-leg")
            support = resumed.integrated_token["layers"]["situation_dependent"]["support"]
            self.assertEqual(support["value"]["support_id"], approved["id"])

    def test_deictic_attachment_speech_uses_recent_event_evidence(self):
        self.begin(lambda fact: "check_socket")
        self.move("mount board-slot")
        rejection = self.app.trial.observations[-1]["event_id"]
        self.move("release")
        self.move("ask これが入らない")
        transcript = self.app.trial.observations[-1]["event_id"]
        self.wait(lambda: self.state()["candidate"] is not None)
        state = self.state()
        self.assertEqual(state["fact"]["part"], "magnetic-leg")
        self.assertEqual(state["fact"]["target_basis"], "recent-observed-attachment-rejection")
        self.assertIn(rejection, state["fact"]["evidence"])
        self.assertIn(transcript, state["fact"]["evidence"])
        self.assertEqual(state["candidate"]["evidence"], state["fact"]["evidence"])
        self.assertEqual(state["input_basis"], "integrated-token")
        self.assertEqual(state["integrated_interpretation"]["fact"], state["fact"])
        self.assertEqual(state["integrated_interpretation"]["inferred_speech_target"]["status"], "inferred")

    def test_deictic_speech_abstains_when_recent_rejections_conflict(self):
        self.begin(lambda fact: "check_socket")
        self.move("release")
        self.app.trial.emit("native", action="attachment_rejected", object_id="magnetic-leg", target_id="board-slot")
        self.app.trial.emit("native", action="attachment_rejected", object_id="upper-board", target_id="leg-socket")
        self.move("ask これが入らない")
        state = self.state()
        self.assertIsNone(state["fact"]["part"])
        self.assertEqual(state["fact"]["target_basis"], "unresolved")
        self.assertEqual(len(state["token"]["f2"]["speech_context"]["recent_rejections"]), 2)

    def test_simultaneous_mount_failures_are_retained_with_current_trigger_priority(self):
        self.begin(lambda fact: "check_socket")
        self.app.trial.emit("native", action="attachment_rejected",
                            object_id="magnetic-leg", target_id="board-slot")
        current = self.app.trial.emit("native", action="attachment_rejected",
                                      object_id="upper-board", target_id="leg-socket")
        self.app.send(self.app.trial.observations)
        state = self.app.assess_situation(self.app.fact)
        failures = state["observed"]["coexisting_failures"]
        self.assertEqual({row["part"] for row in failures}, {"magnetic-leg", "upper-board"})
        self.assertEqual(failures[0]["event_id"],current)
        self.assertEqual(failures[0]["priority_rank"],1)
        self.assertEqual(next(row for row in failures if row["event_id"] == current)["priority"],
                         "current_trigger")
        self.assertEqual(self.app.fact["part"], "upper-board")

    def test_integrated_count_question_uses_complete_incremental_summary_without_detail_fetch(self):
        self.begin(lambda fact: "check_socket")
        self.move("ask これを何回つかんだ？")
        self.wait(lambda:self.state()["candidate"] is not None)
        state = self.state()
        self.assertIn("1回", state["candidate"]["text"])
        self.assertTrue(state["integrated_interpretation"]["fact"]["detail_available"])
        logs = [json.loads(line) for line in (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertFalse(any(row.get("kind") == "detail_exchange" for row in logs))
        self.assertFalse(any(row.get("kind") == "http" and row.get("route") == "fetch" for row in logs))
        approved = self.decide("approve")
        self.assertIn("1回", approved["hint"]["text"])
        self.assertIn(state["fact"]["evidence"][-1], approved["hint"]["evidence"])

    def test_integrated_detail_timeout_keeps_safe_abstention(self):
        self.begin(lambda fact: "check_socket")
        self.app.incremental_f2.history_complete = False
        self.app.trial.command("ask これを何回つかんだ？")
        original_request = self.app.request

        def fail_detail(route, body):
            if route == "detail-request":
                raise TimeoutError("synthetic timeout")
            return original_request(route, body)

        with patch.object(self.app, "request", side_effect=fail_detail):
            delivery = self.app.send(self.app.trial.observations)
        self.assertEqual(delivery["detail_retrieval"]["status"], "retrieval_failed")
        self.wait(lambda: self.state()["candidate"] is not None)
        candidate = self.state()["candidate"]
        self.assertIn("確認できません", candidate["text"])
        self.assertNotIn("回です", candidate["text"])
        self.assertEqual(self.state()["integrated_interpretation"]["fact"]["detail_available"], False)

    def test_partial_detail_history_never_becomes_a_total_grab_count(self):
        self.begin(lambda fact: "check_socket")
        self.app.trial.command("ask これを何回つかんだ？")
        from scene_token_integrated import from_pc_support
        from scene_token_detail_protocol import make_detail_request, fulfill_from_archive, apply_detail_response
        from scene_token_integrated_receiver import process
        token = from_pc_support(loop.capture(self.app.trial.observations))
        token["layers"]["history_summary"]["operation_counts"] = {"status": "not_acquired"}
        before = process(token)
        request = make_detail_request(token, before["detail_request"]["fields"],
                                      before["detail_request"]["query"])
        source_rows = [{"event_id":"event-7","event_type":"operation","part_id":"magnetic-leg",
                        "action":"grab","sequence":7,"time_s":1.75}]
        archive = {"session_id":token["identity"]["session_id"],"sequence":token["identity"]["sequence"],
                   "earliest_sequence":4,"complete_through_sequence":token["identity"]["sequence"],
                   "history_complete":False,"source":{"scene":{"events":source_rows},"speech":None,"f2":{}}}
        response = fulfill_from_archive(request, archive)
        enriched = apply_detail_response(token, request, response)
        after = process(enriched)
        self.assertFalse(after["interpretation"]["understanding"]["operation_history"]["detail_complete"])
        self.assertFalse(after["interpretation"]["fact"]["detail_available"])
        self.assertEqual(after["support_candidate"]["status"], "needs_more_information")
        self.assertNotIn("1回", after["support_candidate"]["text"])

    def test_pause_approve(self):
        self.begin(lambda f:"offer_help")
        self.move("wait")
        self.wait(lambda:self.state()["candidate"])
        self.assertGreaterEqual(self.state()["fact"]["seconds"],12)
        self.decide("approve")
        self.move("mount leg-socket")
        self.assertIsNone(self.state()["hint"])

    def test_reject_then_manual(self):
        self.begin(lambda f:"check_socket")
        self.move("mount board-slot")
        self.wait(lambda:self.state()["candidate"])
        self.decide("reject")
        self.assertIsNone(self.state()["hint"])
        self.decide("direct","manual")
        self.assertEqual(self.state()["hint"]["text"],"manual")

    def test_ai_offline(self):
        def broken(fact):
            raise RuntimeError()
        self.begin(broken)
        self.move("mount board-slot")
        self.wait(lambda:self.state()["ai"]=="unavailable")
        self.decide("direct","manual")
        self.move("mount leg-socket")
        self.assertIsNone(self.state()["hint"])

    def test_delayed_ai(self):
        entered, release=Event(),Event()
        def blocked(fact):
            entered.set()
            release.wait(5)
            return "check_socket"
        self.begin(blocked)
        self.addCleanup(release.set)
        self.move("mount board-slot")
        self.assertTrue(entered.wait(1))
        old=self.app.version
        self.decide("direct","go")
        self.move("move 0.5 0.5 0.5")
        self.assertEqual(self.state()["token"]["scene"]["points"][0]["xyz"],[.5,.5,.5])
        with self.assertRaises(ValueError):
            self.decide("approve",version=old)
        release.set()
        self.wait(lambda:any(json.loads(x).get("stale") for x in (self.app.folder/"events.jsonl").read_bytes().splitlines()))
        self.assertIsNone(self.state()["candidate"])

    def test_loss_and_history(self):
        self.begin()
        old=self.app.version
        self.app.trial.command("release")
        self.app.send(self.app.trial.observations,drop=True)
        self.assertTrue(self.state()["stale"])
        with self.assertRaises(ValueError):
            self.decide("direct","obsolete")
        self.app.trial.command("grab magnetic-leg")
        self.app.send(self.app.trial.observations)
        self.assertFalse(self.state()["stale"])
        with self.assertRaises(ValueError):
            self.app.request("fetch",dict(version=old,part="magnetic-leg"))
        reply=self.app.request("fetch",dict(version=self.app.version,part="magnetic-leg"))
        self.assertEqual(len(reply["ids"]),2)

    def test_failed_delta_automatically_resynchronizes_with_checkpoint(self):
        self.begin()
        original = self.app.request
        rejected = {"done": False}
        def lose_delta(route, body):
            if route == "integrated-delta" and not rejected["done"]:
                rejected["done"] = True
                raise ValueError("receiver reports missing delta base")
            return original(route, body)
        with patch.object(self.app, "request", side_effect=lose_delta):
            self.move("rotate 90")
        state = self.state()
        self.assertTrue(rejected["done"])
        self.assertFalse(state["stale"])
        self.assertEqual(state["integrated_view"]["sequence"], self.app.token["sequence"])
        self.assertEqual(state["integrated_expert_view"]["sequence"], self.app.token["sequence"])
        rows = [json.loads(line) for line in (self.app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(row.get("kind") == "integrated_resync" and row.get("mode") == "checkpoint" for row in rows))

    def test_integrated_transport_checkpoint_boundary_255_256_257(self):
        route = loop.integrated_transport_route
        def token(seq, session="s"):
            return {"identity": {"session_id":session,"sequence":seq}}
        self.assertEqual(route(None, token(255)), "integrated-token")
        self.assertEqual(route(token(254), token(255)), "integrated-delta")
        self.assertEqual(route(token(255), token(256)), "integrated-checkpoint")
        self.assertEqual(route(token(256), token(257)), "integrated-delta")
        self.assertEqual(route(token(255), token(257)), "integrated-checkpoint")
        self.assertEqual(route(token(257,"old"), token(1,"new")), "integrated-token")
        source = loop.capture(study.Trial("checkpoint-boundary").observations)
        for sequence, expected_length, expected_first in ((255,255,1),(256,256,1),(257,256,2)):
            candidate = dict(source, sequence=sequence, at_s=float(sequence), version=f"v{sequence}")
            integrated = from_pc_support(candidate)
            checkpoint = make_integrated_checkpoint_document(
                integrated, [{"sequence":index} for index in range(1,sequence+1)], tail_limit=256)
            self.assertEqual(len(checkpoint["order_tail"]), expected_length)
            self.assertEqual(checkpoint["order_tail"][0]["sequence"], expected_first)
            self.assertEqual(checkpoint["order_tail"][-1]["sequence"], sequence)

    def test_clock_and_gap(self):
        self.begin()
        rows=self.app.rows
        with self.assertRaises(ValueError):
            loop.capture(rows[:-1]+[dict(rows[-1],clock_id="other")])
        self.assertIsNone(loop.facts(dict(self.app.token,valid=False,event=dict(kind="native",action="attachment_rejected"))))
