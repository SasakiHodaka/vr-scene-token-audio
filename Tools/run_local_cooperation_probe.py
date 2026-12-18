"""Exercise the receiver, grounded dialogue and audio context in a separate PC process."""

import argparse
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import subprocess
import sys
from time import monotonic, perf_counter_ns, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from scene_token_collaboration import export_frame
from scene_token_live_preview import archived_delivery
from scene_token_support_dialogue import apply_action, call_model, model_job
from scene_token_window_delta import export_delta
from unity_observation_pipeline import SCHEMA, encode, load_json, produce


def synthetic_observations():
    events = [
        (0, {"kind": "session_start"}),
        (.1, {"kind": "process", "process_id": "fit-seal", "process_state": "started"}),
        (.2, {"kind": "relation", "action": "add", "relation_id": "question-phase",
              "relation_kind": "refers_to", "subject_id": "question", "target_id": "fit-seal"}),
        (.2, {"kind": "relation", "action": "add", "relation_id": "question-part",
              "relation_kind": "refers_to_part", "subject_id": "question", "target_id": "seal"}),
        (.3, {"kind": "relation", "action": "add", "relation_id": "expert-assignment",
              "relation_kind": "assigned_to", "subject_id": "expert", "target_id": "fit-seal"}),
        (.4, {"kind": "speech", "action": "start", "actor_id": "learner", "utterance_id": "question"}),
        (1.4, {"kind": "speech", "action": "end", "actor_id": "learner", "utterance_id": "question"}),
        (1.5, {"kind": "native", "action": "speech_transcript", "actor_id": "learner",
               "utterance_id": "question", "evidence_note": "これはどこに付ければよいですか？"}),
        (2.5, {"kind": "relation", "action": "retract", "relation_id": "question-part"}),
        (3.5, {"kind": "session_end"}),
    ]
    return [{"schema": SCHEMA, "session_id": "cooperation-probe", "clock_id": "synthetic-clock",
             "coordinate_frame": "simulated_workbench", "execution_mode": "python_persona_simulation",
             "source": "authored_cooperation_probe", "known": True, "sequence": i,
             "event_id": f"probe/{i}", "observed_at_s": at, **event}
            for i, (at, event) in enumerate(events, 1)]


def run(output, mock_model=False):
    output.mkdir(parents=True, exist_ok=False)
    rows = synthetic_observations()
    (output / "observations.jsonl").write_bytes(b"".join(encode(row) + b"\n" for row in rows))
    packet = produce(rows, {"catalog_complete": True, "catalog_basis": "authored fixture"})
    first, speaking, transcribed, retracted, final = [export_frame(packet, frame) for frame in packet["tokens"]]
    archive = output / "received.jsonl"
    secret = token_urlsafe(32)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    exchanges = []
    decisions = []

    def choose(job, attempted_action):
        started = perf_counter_ns()
        if mock_model:
            command = [sys.executable, "-B", "-c",
                       "import json, sys; json.load(sys.stdin); print(json.dumps({'action':sys.argv[1]}))",
                       attempted_action]
            result = call_model(job, command)
        else:
            result = {"action": attempted_action if attempted_action in job["allowed_actions"] else "hold",
                      "provider_status": "local-rule"}
        decisions.append({"session_id": rows[0]["session_id"], "attempted_action": attempted_action,
                          "allowed_actions": job["allowed_actions"], "result": result,
                          "input_bytes": len(encode(job)), "elapsed_ns": perf_counter_ns() - started,
                          "evidence_ids": job["context"]["evidence_ids"]})
        return result

    def request(label, path, expected, job=None, *, authenticated=True):
        body = encode(job) if job is not None else None
        headers = {"Authorization": f"Bearer {secret}"} if authenticated else {}
        started = perf_counter_ns()
        try:
            with urlopen(Request(origin + path, body, headers), timeout=3) as response:
                status, data = response.status, response.read()
        except HTTPError as error:
            with error:
                status, data = error.code, error.read()
        exchanges.append({"step": label, "status": status, "request_body_bytes": len(body or b""),
                          "response_body_bytes": len(data), "elapsed_ns": perf_counter_ns() - started})
        if status != expected:
            raise RuntimeError(f"{label}: expected HTTP {expected}, got {status}: {data!r}")
        return load_json(data) if status == 200 else None

    with (output / "receiver.log").open("wb") as log, subprocess.Popen(
        [sys.executable, "-B", str(Path(__file__).with_name("scene_token_live_preview.py")),
         "--port", str(port), "serve", "--archive-received", str(archive)],
        env={**os.environ, "SCENE_TOKEN_PREVIEW_SECRET": secret}, stdout=log, stderr=log,
    ) as server:
        try:
            deadline = monotonic() + 8
            while True:
                try:
                    request("empty receiver", "/dialogue/received", 503, {})
                    break
                except URLError:
                    if server.poll() is not None or monotonic() >= deadline:
                        raise
                    sleep(.05)
            request("authentication", "/dialogue/received", 401, {}, authenticated=False)
            request("bootstrap", "/token", 204, first)
            request("missing base", "/token", 409, export_delta(transcribed, speaking))
            request("corrupted delta", "/token", 400, {**export_delta(speaking, first), "sha256": "incorrect"})
            request("delayed window recovered", "/token", 204, export_delta(speaking, first))
            audio_path = "/audio-context?speaker=learner&listener=expert"
            audio = request("relevant speech", audio_path, 200)
            if not audio.get("relevant") or not audio.get("evidenceId"):
                raise RuntimeError("Expected grounded audio context during speech")
            request("duplicate window", "/token", 204, export_delta(speaking, first))
            request("transcript arrives", "/token", 204, export_delta(transcribed, speaking))
            request("old full window", "/token", 204, first)
            dialogue_path = "/dialogue/received"
            received = request("received question", dialogue_path, 200, {"utterance_id": "question"})
            dialogue = received["context"]
            if dialogue.get("part_id") != "seal" or "probe/8" not in dialogue["evidence_ids"]:
                raise RuntimeError("Expected grounded part and transcript evidence")
            if request("speech ended", audio_path, 200) != {}:
                raise RuntimeError("Audio context persisted after speech ended")
            base = {"status": "guide", "target": "mount-point"}
            knowledge = {"part": "seal", "task": "fit-seal", "part_label": "Seal", "task_label": "Fit seal"}
            job = model_job(dialogue, base, knowledge, "hint")
            guidance = apply_action(base, choose(job, "hint"))
            if guidance["dialogue_action"] != "hint" or "target" in guidance:
                raise RuntimeError("Hint should be permitted and withhold the exact destination")
            request("relation withdrawn", "/token", 204, retracted)
            request("old dialogue version", dialogue_path, 409, {"version": received["version"]})
            after = request("received question after withdrawal", dialogue_path, 200,
                            {"utterance_id": "question"})["context"]
            after_job = model_job(after, base, knowledge, "hint")
            actions = after_job["allowed_actions"]
            if after["part_id"] is not None or actions != ["clarify", "hold"]:
                raise RuntimeError("A withdrawn relation should permit only clarification or hold")
            if choose(after_job, "direct")["action"] != "hold" or choose(after_job, "clarify")["action"] != "clarify":
                raise RuntimeError("Out-of-scope guidance must be withheld while clarification remains available")
            request("final checkpoint", "/token", 204, final)
        finally:
            server.terminate()
    replay = archived_delivery(archive)
    if [event for frame in replay["tokens"] for event in frame["events"]] != rows:
        raise RuntimeError("Loss/reordering recovery failed to restore complete observations")
    report = {"source": "authored synthetic", "transport": "loopback HTTP, separate receiver process",
              "session_id": rows[0]["session_id"], "policy": "mock-subprocess" if mock_model else "local-rule",
              "decisions": decisions,
              "exchanges": exchanges, "observations_restored": len(rows), "windows_restored": len(replay["tokens"]),
              "audio_context": audio, "grounded_question": dialogue, "guidance": guidance,
              "after_withdrawal": after, "allowed_after_withdrawal": actions}
    if not mock_model:
        report["local_rule_hint"] = guidance
    (output / "report.json").write_bytes(encode(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mock-model", action="store_true")
    args = parser.parse_args()
    run(args.output, args.mock_model)
