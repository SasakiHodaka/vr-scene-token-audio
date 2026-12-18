"""Bridge the Unity experiment window to the existing session and evaluation tools."""
import argparse
import json
import math
import os
import secrets
import struct
import wave
from html import escape
from statistics import median
from argparse import Namespace
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from run_quest_research_trial import evaluate, inspect_capture, overview
from run_scene_token_session import asr_command, completed, run
from unity_observation_pipeline import read_observations, produce, speech_part

import subprocess


def write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def whisper_results(log):
    if not completed(log):
        raise ValueError("Close the capture before running Whisper")
    audio = log.parent / "speech-audio"
    output = log.with_name("experiment-whisper.jsonl")
    if not next(audio.glob("*.wav"), None):
        return
    root = Path(__file__).resolve().parents[1]
    python = Path(os.environ.get("SCENE_TOKEN_WHISPER_PYTHON",
                                root / "SceneTokenLogs/quiet-asr-env/Scripts/python.exe"))
    model = Path(os.environ.get("SCENE_TOKEN_WHISPER_MODEL",
                               root / "SceneTokenLogs/quiet-asr-model-small"))
    if not python.is_file() or not (model / "model.bin").is_file():
        raise FileNotFoundError("Whisper requires a local Python environment and CTranslate2 model")
    temporary = output.with_name(f".whisper-{uuid4().hex}.jsonl")
    try:
        subprocess.run([str(python), "-X", "utf8", str(root / "Tools/compare_quiet_voice_asr.py"),
                        str(model), str(audio), "--whisper-only", "--output", str(temporary)], check=True)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


def launch(args):
    folder = args.log.parent
    first = read_observations(args.log)[0]
    condition = first["support_condition"]
    write(folder / "experiment-mode.json", {"session_id": first["session_id"], "mode": args.mode})
    if args.mode in ("solo-auto", "solo-simulated") and condition != "proposed":
        raise ValueError("Automatic support requires a proposed support capture")
    knowledge = None
    if condition == "proposed":
        if not args.profile and not (args.scene_play or getattr(args, "scene_scope", False)):
            raise ValueError("Select a verified work profile for proposed support")
        if args.profile:
            profile = json.loads(args.profile.read_bytes())
            profile["session_id"] = first["session_id"]
            knowledge = folder / "experiment-work-profile.json"
            write(knowledge, profile)
    if condition != "none":
        os.environ.setdefault("SCENE_TOKEN_PREVIEW_SECRET", secrets.token_urlsafe(24))
    run(Namespace(log=args.log, knowledge=knowledge, measurement_knowledge=None,
                  windows_asr="ja-JP" if args.asr else None, dialogue="hint",
                  listen="127.0.0.1", port=args.port, cert=None, key=None,
                  model_url=args.model_url or None, model=args.model or None,
                  learned_policy=getattr(args, "learned_policy", None),
                  learner_id=getattr(args, "learner_id", None), event_driven=getattr(args, "event_driven", False),
                  solo_simulated=args.mode == "solo-simulated",
                  solo_auto=args.mode == "solo-auto", scene_play=args.scene_play, scene_scope=getattr(args, "scene_scope", False)))
    if completed(args.log):
        results(args.log, False)


def recover_closing_transcripts(log, records):
    """Keep the original capture immutable and build a replay with verified late ASR."""
    audio = log.parent / "speech-audio"
    existing = {row.get("utterance_id") for row in records
                if row.get("action") == "speech_transcript"}
    markers = {(row.get("actor_id"), row.get("utterance_id"), row.get("action"))
               for row in records if row["kind"] == "speech"}
    source = records[0]
    terminal = records[-1]
    additions = []
    for receipt in sorted(audio.glob("*.recognized.json")):
        try:
            stem = receipt.name.removesuffix(".recognized.json")
            descriptor = json.loads((audio / (stem + ".capture.json")).read_bytes())
            result = json.loads(receipt.read_bytes())
            actor, utterance = result["actor_id"], result["utterance_id"]
            if (result["session_id"] != source["session_id"] or utterance in existing
                    or any(result[key] != descriptor[key] for key in ("session_id", "actor_id", "utterance_id"))
                    or not all((actor, utterance, edge) in markers for edge in ("start", "end"))
                    or sha256((audio / (stem + ".wav")).read_bytes()).hexdigest() != result["audio_sha256"]
                    or not isinstance(result["text"], str) or not 0 < len(result["text"].strip()) <= 2000):
                continue
            sequence = terminal["sequence"] + len(additions)
            additions.append({**terminal, "event_id": f"{source['session_id']}/late-asr/{sequence}",
                              "sequence": sequence, "kind": "native", "action": "speech_transcript",
                              "source": "external_asr_after_play_stop", "actor_id": actor,
                              "utterance_id": utterance, "source_event_id": result["audio_sha256"],
                              "evidence_note": result["text"].strip(), "known": True})
            existing.add(utterance)
        except (OSError, KeyError, TypeError, ValueError):
            continue
    if not additions:
        return log, records, 0
    recovered = [*records[:-1], *additions, {**terminal, "sequence": terminal["sequence"] + len(additions)}]
    path = log.with_name("observations-final-replay.jsonl")
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(b"".join(json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n" for row in recovered))
    temporary.replace(path)
    return path, recovered, len(additions)


def compose_whisper(log, output):
    records = read_observations(log)
    terminal = records[-1]
    if terminal["kind"] != "session_end":
        raise ValueError("Close the capture before composing Whisper transcripts")
    folder = log.parent / "speech-audio"
    candidates = log.with_name("experiment-whisper.jsonl")
    session = terminal["session_id"]
    markers = {(row["actor_id"], row["utterance_id"], row["action"])
               for row in records if row["kind"] == "speech"}
    protected = {value for row in records if row["action"] in
                 ("speech_transcript_corrected", "speech_target_confirmed", "speech_reply_confirmed")
                 for value in (row.get("utterance_id"), row.get("subject_id"), row.get("target_id"))}
    additions = {}
    for line in candidates.read_text(encoding="utf-8-sig").splitlines():
        result = json.loads(line)
        clip = result["clip"]
        if Path(clip).name != clip or not clip.endswith(".wav"):
            raise ValueError("Invalid Whisper clip filename")
        descriptor = json.loads((folder / Path(clip).with_suffix(".capture.json")).read_bytes())
        actor, utterance = descriptor["actor_id"], descriptor["utterance_id"]
        digest = sha256((folder / clip).read_bytes()).hexdigest()
        if (descriptor["session_id"] != session or digest != result["audio_sha256"]
                or not all((actor, utterance, edge) in markers for edge in ("start", "end"))):
            raise ValueError(f"Whisper evidence does not match capture: {clip}")
        speech = " ".join(segment["text"].strip() for segment in result["whisper_boosted"]).strip()
        if not speech or utterance in protected:
            continue
        if len(speech) > 2000 or utterance in additions:
            raise ValueError(f"Invalid or duplicate Whisper transcript: {clip}")
        sequence = terminal["sequence"] + len(additions)
        additions[utterance] = {**terminal, "event_id": f"{session}/whisper/{sequence}",
                                "sequence": sequence, "kind": "native", "action": "speech_transcript",
                                "source": "whisper_after_play_stop", "actor_id": actor,
                                "utterance_id": utterance, "source_event_id": digest,
                                "evidence_note": speech, "known": True}
    replay = [row for row in records[:-1] if row["action"] != "speech_transcript"
              or row["utterance_id"] not in additions]
    replay.extend(additions.values())
    replay.append({**terminal, "sequence": terminal["sequence"] + len(additions)})
    packet = produce(replay, {})
    with output.open("x", encoding="utf-8") as stream:
        json.dump(packet, stream, ensure_ascii=False)
    print(f"{len(additions)} Whisper transcripts, {len(packet['tokens'])} Scene Tokens")


def audio_file_metrics(path):
    try:
        with wave.open(str(path), "rb") as stream:
            if stream.getsampwidth() != 2:
                return {"file": path.name, "status": "unsupported_format"}
            frames = stream.getnframes()
            count = energy = peak = 0
            while block := stream.readframes(16384):
                for (sample,) in struct.iter_unpack("<h", block):
                    count += 1
                    energy += sample * sample
                    peak = max(peak, abs(sample))
            if count != frames * stream.getnchannels():
                return {"file": path.name, "status": "truncated"}
            return {"file": path.name, "status": "signal" if peak else "silent",
                    "seconds": frames / stream.getframerate(),
                    "rms_dbfs": round(20 * math.log10(math.sqrt(energy / count) / 32768), 1) if peak else None,
                    "peak_dbfs": round(20 * math.log10(peak / 32768), 1) if peak else None}
    except (OSError, EOFError, ValueError, wave.Error, struct.error):
        return {"file": path.name, "status": "unreadable"}


def audio_diagnostics(folder, records, packet):
    starts = {(row["actor_id"], row["utterance_id"]): row for row in records
              if row["kind"] == "speech" and row.get("action") == "start"}
    ends = {(row["actor_id"], row["utterance_id"]): row for row in records
            if row["kind"] == "speech" and row.get("action") == "end"}
    transcripts = {(row["actor_id"], row["utterance_id"]): row for row in records
                   if row.get("action") == "speech_transcript"}
    clips = {}
    unmatched = []
    for descriptor in sorted((folder / "speech-audio").glob("*.capture.json")):
        stem = descriptor.name.removesuffix(".capture.json")
        try:
            info = json.loads(descriptor.read_bytes())
            identity = (info["actor_id"], info["utterance_id"])
            if info["session_id"] != records[0]["session_id"] or identity not in starts:
                unmatched.append(descriptor.name)
                continue
        except (OSError, ValueError, KeyError, TypeError):
            unmatched.append(descriptor.name)
            continue
        entry = audio_file_metrics(descriptor.with_name(stem + ".wav"))
        for suffix, status in ((".error", "failed"), (".rejected", "rejected"), ("", "receipt_not_imported"),
                               (".imported", "import_marker_without_transcript")):
            if descriptor.with_name(stem + ".recognized.json" + suffix).is_file():
                entry["asr_receipt"] = status
                break
        clips.setdefault(identity, []).append(entry)
    at = len(packet["tokens"]) - 1
    snapshot = packet["tokens"][at]["snapshot"]
    utterances = []
    for (actor, utterance), start in starts.items():
        identity = (actor, utterance)
        end = ends.get(identity)
        transcript = transcripts.get(identity)
        utterances.append({"actor_id": actor, "utterance_id": utterance, "source": start["source"],
                           "closed": end is not None, "clips": clips.get(identity, []),
                           "asr": "token_transcript" if transcript else "no_token_transcript",
                           "transcript_source": transcript["source"] if transcript else None,
                           "target_at_session_end": speech_part(snapshot, utterance, at)})
    continuous = [audio_file_metrics(path) for path in sorted(folder.glob("session-audio*.wav"))]
    return {"microphones": list(dict.fromkeys(row["evidence_note"] for row in records
                                             if row.get("action") == "microphone_started")),
            "continuous_audio": continuous, "unmatched_descriptors": unmatched,
            "vad_utterances": sum(row["source"] == "microphone_vad" and row["closed"] for row in utterances),
            "manual_utterances": sum(row["source"] == "manual_speech_marker" for row in utterances),
            "capture_gaps": [row.get("evidence_note") for row in records if row["kind"] == "gap"
                             and (row.get("evidence_note") or "").startswith(("microphone_", "asr_"))],
            "utterances": utterances}


def results(log, comparison):
    records = read_observations(log)
    if records[-1]["kind"] != "session_end":
        raise ValueError("Close the capture before reviewing results")
    log, records, recovered_audio = recover_closing_transcripts(log, records)
    packet = produce(records, {})
    folder = log.parent
    presentations = folder / "support-presentations.jsonl"
    shown = set()
    if presentations.exists():
        for line in presentations.read_text(encoding="utf-8-sig").splitlines():
            row = json.loads(line)
            if row.get("session_id") == records[0]["session_id"] and row.get("event_type") == "presented":
                shown.add(row["support_id"])
    keys = ("pose", "operation", "process", "speech", "relation")
    stats = {key: sum(row["kind"] == key for row in records) for key in keys}
    write(folder / "experiment-results.json", dict(stats, seconds=records[-1]["observed_at_s"],
          observations=len(records), tokens=len(packet["tokens"]), supports=len(shown),
          utterances=len({(r.get("actor_id"), r.get("utterance_id")) for r in records
                          if r["kind"] == "speech" and r.get("utterance_id")})))
    write(folder / "experiment-audit.json", inspect_capture(log, None))
    write(folder / "scene-token.json", packet)
    audio = folder / "speech-audio"
    pending = sum(not path.with_name(path.name.replace(".capture.json", ".recognized.json.imported")).exists()
                  for path in audio.glob("*.capture.json"))
    report = json.loads((folder / "experiment-results.json").read_bytes())
    report["unimported_audio"] = max(0, pending - recovered_audio)
    report["recovered_after_play_stop"] = recovered_audio
    report["condition"] = records[0].get("support_condition", "unknown")
    report["transcripts"] = len({(row.get("actor_id"), row.get("utterance_id")) for row in records
                                 if row.get("action") == "speech_transcript"})
    report["attachment_events"] = sum(row["kind"] == "operation" and row.get("action") == "attach" for row in records)
    report["phase_states"] = {row["process_id"]: row.get("process_state") for row in records
                              if row["kind"] == "process" and row.get("process_id")}
    audio_report = audio_diagnostics(folder, records, packet)
    write(folder / "experiment-audio-diagnostics.json", audio_report)
    report["audio_diagnostics"] = "experiment-audio-diagnostics.json"
    report["vad_utterances"] = audio_report["vad_utterances"]
    write(folder / "experiment-results.json", report)
    (folder / "experiment-results.html").write_text(
        '<meta charset="utf-8"><title>実験結果</title><h1>実験結果</h1>'
        f'<p>条件 {escape(report["condition"])} ／ 収録時間 {report["seconds"]:.1f}秒</p>'
        '<p>工程序列・音声は観測ログ、支援後は支援ジャーナルを参照。</p><ul>' +
        "".join(f"<li>{label}: {report[key]}</li>" for key, label in (
            ("observations", "観測"), ("tokens", "Token"), ("utterances", "発話"),
            ("transcripts", "認識取込済み発話"), ("supports", "支援提示"), ("attachment_events", "取付通知"),
                ("recovered_after_play_stop", "終了後に復元した認識"), ("unimported_audio", "認識未取込音声"))) +
        "</ul><h2>最後に観測した工程状態</h2><ul>" +
        "".join(f"<li>{escape(phase)} — {escape(str(state))}</li>"
                for phase, state in report["phase_states"].items()) + "</ul>", encoding="utf-8")
    with (folder / "experiment-results.html").open("a", encoding="utf-8") as page:
        page.write(f'<p>自動検出した発話 {report["vad_utterances"]}件。'
                   '<a href="experiment-audio-diagnostics.json">音声・認識・発話対象の診断</a></p>')
    if not comparison:
        return
    at = len(packet["tokens"]) - 1
    cases = []
    for question, kind, field, key in (
        ("progress", "process", "task", "process_id"), ("operations", "operation", "part", "object_id"),
        ("position", "pose", "part", "object_id"), ("speech-target", "speech", "utterance", "utterance_id"),
    ):
        key_value = next((r[key] for r in reversed(records) if r["kind"] == kind and r.get(key)), None)
        if question == "speech-target":
            confirmed = next((r for r in reversed(records) if r.get("action") == "speech_target_confirmed"), None)
            if confirmed:
                key_value = confirmed["subject_id"]
                boundary = math.ceil(confirmed["observed_at_s"])
                transcript = next((r for r in records if r.get("action") == "speech_transcript"
                                   and r.get("utterance_id") == key_value), None)
                if transcript and math.ceil(transcript["observed_at_s"]) < boundary:
                    cases.append({"id": "speech-before-confirmation", "at": math.ceil(transcript["observed_at_s"]),
                                  "request": {"question": question, "utterance": key_value}})
                cases.append({"id": "speech-after-confirmation", "at": boundary,
                              "request": {"question": question, "utterance": key_value}})
                continue
        if key_value:
            cases.append({"id": question, "at": at, "request": {"question": question, field: key_value}})
    if not cases:
        if comparison == "automatic":
            return
        raise ValueError("No observed subject is available for a comparison")
    output = folder / ("composition-dashboard-" + uuid4().hex[:8])
    design = output.with_suffix(".json")
    write(design, {"session_id": records[0]["session_id"], "cases": cases})
    report = evaluate(Namespace(log=log, output=output, task=None, evidence_kind="unspecified",
                                different_from=None, compound=None, attachment=None, ablation=None,
                                composition=design, composition_only=True, publication_sensitivity=False))
    write(output / "manifest.json", report)
    (output / "overview.md").write_text(overview(report), encoding="utf-8")
    compared = json.loads((output / "composition.json").read_bytes())["rows"]
    metrics = {}
    for name in ("C1", "C2", "C3", "C4", "C5", "C6"):
        group = [row for row in compared if row["composition"] == name]
        if group:
            metrics[name] = {"rows": len(group), "median_json_bytes": median(row["bytes"] for row in group),
                             "median_local_processing_ms": median(row["processing_ns"] for row in group) / 1e6}
    write(output / "composition-metrics.json", metrics)
    with (folder / "experiment-results.html").open("a", encoding="utf-8") as page:
        page.write("<h2>構成別の中央値</h2><p>全照会・受信条件のJSON本文量とローカル処理時間</p><ul>")
        for name, metric in metrics.items():
            page.write(f"<li>{name} ({metric['rows']}行) — {metric['median_json_bytes']:g} B, "
                       f"{metric['median_local_processing_ms']:.3f} ms</li>")
        page.write("</ul>")
        page.write(f'<p><a href="{output.name}/composition.html">C1〜C6構成比較（本文量・処理時間）</a></p>')
    print(output / "composition.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "results", "compare", "check-asr", "whisper", "compose-whisper"))
    parser.add_argument("log", nargs="?", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--mode", choices=("solo-manual", "solo-simulated", "solo-auto", "pair"), default="solo-manual")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--scene-play", action="store_true")
    parser.add_argument("--scene-scope", action="store_true")
    parser.add_argument("--event-driven", action="store_true")
    parser.add_argument("--learner-id")
    parser.add_argument("--learned-policy", type=Path)
    parser.add_argument("--asr", action="store_true")
    parser.add_argument("--model-url")
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.action == "check-asr":
        raise SystemExit(subprocess.run([*asr_command("ja-JP"), "-CheckOnly"], timeout=15).returncode)
    if not args.log:
        parser.error("A capture log is required")
    if args.action == "start":
        launch(args)
    elif args.action == "whisper":
        whisper_results(args.log)
    elif args.action == "compose-whisper":
        compose_whisper(args.log, args.output or args.log.with_name("scene-token-whisper.json"))
    else:
        results(args.log, args.action == "compare")
