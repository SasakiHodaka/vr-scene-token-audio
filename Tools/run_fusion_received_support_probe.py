"""Drive a Fusion PC trial with a mock expert reading the HTTP-received archive."""

import argparse
from base64 import b64encode
import gzip
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import subprocess
import sys
from time import monotonic, perf_counter_ns, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import wave

from run_fusion_persona_session import run
from scene_token_collaboration import export_frame
from scene_token_live_preview import archived_delivery
from scene_token_purpose_live import events, hint_projection, position_increment
from scene_token_question_projection import project_questions
from scene_token_support_dialogue import call_model
from unity_observation_pipeline import deliver, encode, load_json


def audit_scope(output):
    """Measure a geometry-hint event projection on the saved physical receipt."""
    report = load_json((output / "report.json").read_bytes())
    question = next(decision["job"]["question"] for decision in report["expert_decisions"]
                    if decision["result"]["action"] == "geometry_hint")
    archive = output / "received.jsonl"
    boundary = report.get("before_operation_window_count")
    rows = [event for frame in archived_delivery(archive)["tokens"][:boundary] for event in frame["events"]]
    purpose = [event for event in rows if event["kind"] in {"speech", "operation", "relation", "process", "gap"}
               or event.get("action") in {"speech_transcript", "persona_reply"}]
    candidate = next((row for row in project_questions(purpose) if row["utterance_id"] == question["utterance_id"]), {})
    fields = ("intent", "target", "target_status", "evidence_ids")
    packets = archive.read_bytes().splitlines()[:boundary]
    audit = {"session_id": report["session_id"], "simulated_after_capture": True,
             "full_wire_body_bytes": sum(map(len, packets)),
             "full_wire_if_frame_gzip_body_bytes": sum(len(gzip.compress(wire, compresslevel=6, mtime=0)) for wire in packets),
             "raw_events": len(rows), "purpose_events": len(purpose),
             "raw_flat_event_bytes": len(encode(rows)), "purpose_flat_event_bytes": len(encode(purpose)),
             "candidate_fields_equal": {key: candidate.get(key) == question.get(key) for key in fields},
             "full_has_highlight": bool(question.get("highlight")),
             "purpose_has_highlight": bool(candidate.get("highlight"))}
    (output / "purpose-replay.json").write_bytes(encode(audit))


def probe(editor, project, output, delivery_mode="full", local_audio=False):
    if local_audio and (os.name != "nt" or delivery_mode == "full"):
        raise ValueError("Local speech playback requires Windows and a purpose-scoped receiver")
    output.mkdir(parents=True, exist_ok=False)
    archive = output / "received.jsonl"
    secret = token_urlsafe(32)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{reservation.getsockname()[1]}"
    exchanges, decisions, projections, audio_events = [], [], [], []
    published = 0
    latest_ids = set()

    def http(path, body=None):
        encoded = encode(body) if body is not None else None
        started = perf_counter_ns()
        with urlopen(Request(origin + path, encoded, {"Authorization": f"Bearer {secret}"}), timeout=3) as reply:
            data = reply.read()
            exchanges.append({"path": path, "request_bytes": len(encoded or b""), "response_bytes": len(data),
                              "status": reply.status, "elapsed_ns": perf_counter_ns() - started})
            return data

    def transfer(packet, expected, switch_position=True):
        nonlocal published, latest_ids
        if delivery_mode != "full":
            base = hint_projection(expected)
            http("/projection", base)
            received = load_json(archive.read_bytes().splitlines()[-1])
            if received != base:
                raise ValueError("The receiver did not retain the transmitted hint projection")
            before = project_questions(events(received))
            before_highlight = bool(before and before[-1].get("highlight"))
            if delivery_mode == "purpose-switch" and switch_position:
                request = load_json(http("/position-request", {"purpose": "part-position"}))
                http("/increment", position_increment(expected, received, request))
                received = load_json(archive.read_bytes().splitlines()[-1])
                if received != hint_projection(expected, request["part"]):
                    raise ValueError("The receiver did not restore the requested position increment")
            after = project_questions(events(received))
            projections.append({"source_events": len(events(expected)), "initial_events": len(events(base)),
                                "received_events": len(events(received)), "before_highlight": before_highlight,
                                "after_highlight": bool(after and after[-1].get("highlight"))})
            latest_ids = {row["event_id"] for row in events(received)}
            return received
        frames = expected["tokens"]
        for frame in frames[published:]:
            http("/token", export_frame(packet, frame))
            published += 1
        restored = archived_delivery(archive)
        if restored["tokens"] != frames:
            raise ValueError("The expert archive did not preserve the supplied Unity windows")
        audio_path = "/audio-context?speaker=persona-learner&listener=persona-expert"
        audio = load_json(http(audio_path))
        if audio:
            raise ValueError("No observed audio assignment was supplied in this physical fixture")
        latest_ids = {row["event_id"] for row in events(restored)}
        return restored

    def expert(question):
        job = {"question": question, "allowed_actions": ["clarify", "geometry_hint"]}
        command = [sys.executable, "-B", "-c", "import json, sys; q = json.load(sys.stdin)['question'] or {}; "
                   "print(json.dumps({'action':'geometry_hint' if q.get('target') and q.get('evidence_ids') else 'clarify'}))"]
        started = perf_counter_ns()
        result = call_model(job, command)
        decisions.append({"job": job, "result": result, "elapsed_ns": perf_counter_ns() - started,
                          "input_bytes": len(encode(job))})
        if result["provider_status"] != "accepted":
            raise ValueError("The mock expert did not provide a supported action")
        return result["action"]

    def speak(request, result):
        import winsound

        identifier = request["id"]
        source = output / f"source-speech-{identifier}.wav"
        started = perf_counter_ns()
        subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                        "[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false); "
                        "Add-Type -AssemblyName System.Speech; "
                        "$speaker=[System.Speech.Synthesis.SpeechSynthesizer]::new(); "
                        "try { $speaker.SelectVoice('Microsoft Haruka Desktop'); "
                        "$speaker.SetOutputToWaveFile($env:SCENE_TOKEN_PROBE_WAVE); "
                        "$speaker.Speak([Console]::In.ReadToEnd()); $speaker.SetOutputToNull() } "
                        "finally { $speaker.Dispose() }"], input=request["text"].encode("utf-8"),
                       env={**os.environ, "SCENE_TOKEN_PROBE_WAVE": str(source.resolve())}, timeout=15, check=True)
        synthesized = perf_counter_ns()
        payload = source.read_bytes()
        http("/audio", {"session_id": result["sessionId"], "turn": identifier,
                        "actor": request["actor"], "pcm_wav": b64encode(payload).decode("ascii")})
        received = output / f"received-speech-{identifier}.wav"
        if payload != received.read_bytes():
            raise ValueError("Delivered speech bytes differ")
        with wave.open(str(received), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
        play_started = perf_counter_ns()
        winsound.PlaySound(str(received.resolve()), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        audio_events.append({"session_id": result["sessionId"], "turn": identifier, "actor": request["actor"],
                             "utterance_logged_at_s": result["finishedAt"], "wav_bytes": len(payload),
                             "audio_duration_s": duration, "synthesis_ns": synthesized - started,
                             "playback_ns": perf_counter_ns() - play_started})

    port = origin.rsplit(":", 1)[1]
    receiver = ([sys.executable, "-B", str(Path(__file__).with_name("scene_token_live_preview.py")),
                 "--port", port, "serve", "--archive-received", str(archive.resolve())] if delivery_mode == "full" else
                [sys.executable, "-B", "-c", "import os,sys; from pathlib import Path; "
                 "from scene_token_purpose_live import serve; "
                 "serve(int(sys.argv[1]), os.environ['SCENE_TOKEN_PREVIEW_SECRET'], Path(sys.argv[2]))",
                 port, str(archive.resolve())])
    with (output / "receiver.log").open("wb") as log, subprocess.Popen(
        receiver, cwd=Path(__file__).resolve().parent,
        env={**os.environ, "SCENE_TOKEN_PREVIEW_SECRET": secret}, stdout=log, stderr=log,
    ) as server:
        try:
            deadline = monotonic() + 8
            while True:
                try:
                    http("/")
                    break
                except HTTPError as error:
                    if error.code != 503:
                        raise
                    error.close()
                    break
                except URLError:
                    if server.poll() is not None or monotonic() >= deadline:
                        raise
                    sleep(.05)
            summary = run(editor, project, output / "fusion", "F", delivery_bridge=transfer,
                          speech_output=speak if local_audio else None, expert=expert)
            pre_action_exchanges = len(exchanges)
            pre_action_windows = published
            pre_action_events = latest_ids.copy()
            packet = load_json((output / "fusion/token.json").read_bytes())
            final_capture = deliver(packet, "F", len(packet["tokens"]) - 1)
            final_receipt = transfer(packet, final_capture, switch_position=False)
            attachment_ids = [row["event_id"] for row in events(final_receipt)
                              if row.get("kind") == "operation" and row.get("action") == "attach"
                              and row["event_id"] not in pre_action_events]
            if not attachment_ids:
                raise ValueError("The post-operation receipt did not contain an attachment observation")
            receiver_memory = None
            if os.name == "nt":
                memory = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                         f"(Get-Process -Id {server.pid}).PeakWorkingSet64"],
                                        capture_output=True, timeout=8, check=True).stdout.strip()
                receiver_memory = int(memory)
        finally:
            server.terminate()
    evaluation = load_json((output / "fusion/evaluation.json").read_bytes())
    if not summary["attached"] or not evaluation["correct_mount_observed"] or not decisions:
        raise ValueError("No SDK-confirmed attachment followed the received expert decision")
    report = {"source": "separated Fusion PC session", "policy": "mock subprocess",
              "session_id": summary["session_id"], "published_windows": published, "exchanges": exchanges,
              "delivery_mode": delivery_mode, "projections": projections,
              "before_operation_exchange_count": pre_action_exchanges,
              "before_operation_window_count": pre_action_windows,
              "post_operation_attachment_ids": attachment_ids,
              "receiver_peak_working_set_bytes": receiver_memory,
              "receiver_archive_bytes": archive.stat().st_size,
              "expert_decisions": decisions, "sdk_evaluation": evaluation,
              "audio_events": audio_events,
              "audio": ("HTTP context checked; no assignment and no audio rendering in this trial" if delivery_mode == "full"
                        else "synthetic PCM delivered and played on PC" if local_audio else
                        "audio context and rendering outside this scoped trial")}
    (output / "report.json").write_bytes(encode(report))
    if delivery_mode == "full":
        audit_scope(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--delivery", choices=("full", "purpose-hint", "purpose-switch"), default="full")
    parser.add_argument("--local-audio", action="store_true")
    args = parser.parse_args()
    probe(args.editor, args.project, args.output, args.delivery, args.local_audio)
