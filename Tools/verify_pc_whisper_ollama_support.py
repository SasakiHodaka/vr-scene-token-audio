"""Run one real saved-WAV -> local Whisper -> local Ollama support session.

No microphone, cloud API, model download, or existing Ollama process shutdown.
The session-owned whisper-server is stopped by SceneTokenSystem.close().
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic, sleep
import wave

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from pc_system import SceneTokenSystem


def configure_local_whisper():
    root = Path(os.environ["LOCALAPPDATA"]) / "SceneTokenAudio" / "whisper.cpp" / "b5907"
    release = root / "Release"
    defaults = {
        "SCENE_TOKEN_ASR_BACKEND":"whisper.cpp",
        "SCENE_TOKEN_WHISPER_CPP":str(release / "whisper-cli.exe"),
        "SCENE_TOKEN_WHISPER_SERVER":str(release / "whisper-server.exe"),
        "SCENE_TOKEN_WHISPER_MODEL":str(root / "ggml-small.bin"),
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
    for key in ("SCENE_TOKEN_WHISPER_CPP", "SCENE_TOKEN_WHISPER_SERVER", "SCENE_TOKEN_WHISPER_MODEL"):
        if not Path(os.environ[key]).is_file():
            raise FileNotFoundError(f"Configured local Whisper file is missing: {key}")
    return {key:os.environ[key] for key in defaults}


def read_pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise ValueError("Expected the existing 16 kHz mono PCM16 WAV")
        pcm = wav.readframes(wav.getnframes())
        duration = wav.getnframes() / wav.getframerate()
    return pcm, duration


def wait_until(predicate, timeout, label):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        value = predicate()
        if value:
            return value
        sleep(.05)
    return None


def run(wav_path):
    wav_path = Path(wav_path).resolve()
    pcm, duration = read_pcm(wav_path)
    runtime = configure_local_whisper()
    import local_agent_team as team
    model_digests=team.doctor()
    runner = SceneTokenSystem(port=0, no_ai=False)
    launch = runner.start()
    app = runner.app
    session_folder = app.folder
    source_version = app.version
    report = {
        "schema":"pc-real-asr-ai-support-integration/1",
        "started_at_utc":datetime.now(timezone.utc).isoformat(),
        "input":{"path":str(wav_path),"sha256":hashlib.sha256(wav_path.read_bytes()).hexdigest(),
                 "duration_s":duration,"sample_rate_hz":16000,"channels":1,"sample_width_bytes":2,
                 "kind":"saved_wav_replay_not_live_microphone"},
        "runtime":{"whisper":runtime,"startup_features":launch["features"],
                    "ollama":"local endpoint; preflight models present",
                    "model_digests":model_digests},
        "session_folder":str(session_folder),
    }
    try:
        if not launch["features"]["whisper_ready"]:
            raise RuntimeError("Session did not report a ready local Whisper server")
        if launch["features"].get("local_ai", {}).get("status") != "ready":
            raise RuntimeError("Local Ollama/models were not ready at startup")

        app.trial.command("grab magnetic-leg")
        app.send(app.trial.observations)
        replay_clock = app.trial.observations[-1]["observed_at_s"]
        stream_id = "saved-wav-" + hashlib.sha256(pcm).hexdigest()[:16]
        packet_samples = 3200
        packet_count = (len(pcm) // 2 + packet_samples - 1) // packet_samples
        for index in range(packet_count):
            first = index * packet_samples
            last = min(first + packet_samples, len(pcm) // 2)
            chunk = pcm[first * 2:last * 2]
            end = index == packet_count - 1
            app.route("voice", {
                "role":"learner", "kind":"conversation", "stream_id":stream_id,
                "sequence":index + 1, "version":app.version,
                "pcm":base64.b64encode(chunk).decode("ascii"), "asr":True, "end":end,
                "capture":{"clock":"saved-wav-sample-clock/16000-hz",
                           "sample_rate_hz":16000,"start_sample":first,"end_sample":last,
                           "duration_s":(last-first)/16000,
                           "observation_clock_id":"saved-wav-replay-timeline",
                           "observed_at_s":replay_clock + last/16000,
                           "mapping":"synthetic replay timeline; not a live-clock calibration"},
            })

        transcript = wait_until(
            lambda:next((row for row in reversed(app.rows)
                         if row.get("action")=="speech_transcript"), None), 90,
            "local Whisper transcript")
        report["transcription"] = transcript
        report["recognized_text"] = transcript.get("evidence_note") if transcript else None
        report["source_token_version_at_audio_start"] = source_version
        report["token_after_transcription"] = app.token

        app.trial.command("mount board-slot")
        app.send(app.trial.observations)
        ai_completion = wait_until(lambda:(app.ai,app.candidate) if app.ai != "pending" else None,
                                   180, "local Ollama inference")
        candidate = ai_completion[1] if ai_completion else None
        inference_rows = [json.loads(line) for line in (session_folder / "events.jsonl").read_text(
            encoding="utf-8").splitlines() if line]
        report["inference"] = next((row for row in reversed(inference_rows)
                                    if row.get("kind")=="inference"), None)
        report["candidate"] = candidate
        report["ai_status"] = ai_completion[0] if ai_completion else app.ai
        report["token_after_rejection"] = app.token

        if candidate:
            decision = app.decide({"version":app.version,"action":"approve"})
            report["expert_decision"] = {"action":"approve","returned_hint":decision["hint"]}
            app.trial.command("mount leg-socket")
            app.send(app.trial.observations)
            report["work_outcome"] = app.support_record
        else:
            report["expert_decision"] = None
            report["work_outcome"] = None

        report["final_token"] = app.token
        report["session_id"] = app.token.get("session_id")
        report["integrated_receiver"] = app.integrated_view
        report["result"] = ("support_completed" if report["work_outcome"]
                            and report["work_outcome"].get("result")=="attached_after_approval"
                            else "incomplete_ai_or_support")
    except Exception as exc:
        report["result"] = "error"
        report["error"] = {"type":type(exc).__name__,"message":str(exc)}
    finally:
        runner.close()

    # Resume the same archive/checkpoint using real Whisper startup again, then close it.
    if report.get("result") != "error":
        resumed = SceneTokenSystem(port=0, no_ai=False, resume_folder=session_folder)
        try:
            resumed_launch = resumed.start()
            report["resume"] = {
                "features":resumed_launch["features"],
                "checkpoint_status":resumed.app.resume_checkpoint_status,
                "session_id":resumed.app.token.get("session_id"),
                "sequence":resumed.app.token.get("sequence"),
                "version":resumed.app.version,
                "speech_restored":any(row.get("action")=="speech_transcript" for row in resumed.app.rows),
                "support_history_count":len(resumed.app.support_history),
            }
            report["result"] = ("complete" if report["result"]=="support_completed"
                                and report["resume"]["speech_restored"] else report["result"])
        except Exception as exc:
            report["resume"] = {"error_type":type(exc).__name__,"message":str(exc)}
            report["result"] = "resume_failed"
        finally:
            resumed.close()

    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    output_path = session_folder / "real-whisper-ollama-integration.json"
    output_path.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                           encoding="utf-8")
    print(json.dumps({"result":report["result"],"output":str(output_path),
                      "session_folder":str(session_folder),"transcript":(report.get("transcription") or {}).get("evidence_note"),
                      "candidate":report.get("candidate"),"outcome":report.get("work_outcome"),
                      "resume":report.get("resume")},ensure_ascii=False,indent=2),flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav",nargs="?",default="SceneTokenLogs/field-audio-20261125/training-voice.wav")
    args=parser.parse_args()
    report=run(args.wav)
    return 0 if report.get("result")=="complete" else 1


if __name__=="__main__":
    raise SystemExit(main())
