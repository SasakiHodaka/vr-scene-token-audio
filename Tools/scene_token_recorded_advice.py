"""Transcribe a local expert recording and prepare Scene Token-grounded advice."""
import argparse
import io
import struct
import json
import subprocess
import wave
from pathlib import Path

from scene_token_advice_llm import MODES, check_reply, prepare
from unity_observation_pipeline import encode, load_json


def windows_asr_input(wav):
    frames = wav.readframes(wav.getnframes())
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    # Use a percentile so that a single click cannot determine the gain.
    levels = sorted(map(abs, samples))
    reference = levels[int((len(levels) - 1) * .99)]
    gain = min(16, 8192 / max(1, reference))
    if gain <= 1:
        return None
    normalized = (max(-32768, min(32767, round(sample * gain))) for sample in samples)
    data = io.BytesIO()
    with wave.open(data, "wb") as output:
        output.setparams(wav.getparams())
        output.writeframes(struct.pack(f"<{len(samples)}h", *normalized))
    return data.getvalue()


def transcribe(recording, command):
    with wave.open(str(recording), "rb") as wav:
        if not (wav.getsampwidth() == 2 and 1 <= wav.getnchannels() <= 2 and
                0 < wav.getnframes() <= 30 * wav.getframerate()):
            raise ValueError("Expected a local PCM16 advice clip of up to 30 seconds")
        windows_asr = any(Path(arg).name.casefold() == "invoke-scenetokenwindowsasr.ps1"
                          for arg in command)
        prepared = windows_asr_input(wav) if windows_asr else None
    response = subprocess.run(command, input=prepared or recording.read_bytes(), capture_output=True,
                              check=True, timeout=60)
    transcript = response.stdout.decode("utf-8").strip()
    if not transcript or len(transcript) > 2000:
        raise ValueError("Expected a nonempty UTF-8 transcript of up to 2000 characters")
    return transcript


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("token", type=Path)
    parser.add_argument("utterance_id")
    parser.add_argument("mode", choices=sorted(MODES))
    parser.add_argument("output", type=Path)
    parser.add_argument("--asr-command", nargs="+", required=True,
                        help="Adapter executable and arguments. WAV on stdin, UTF-8 transcript on stdout.")
    parser.add_argument("--model-command", nargs=argparse.REMAINDER,
                        help="Last option. Task JSON on stdin, proposed reply JSON on stdout.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    token = load_json(args.token.read_bytes())
    request = {"utterance_id": args.utterance_id, "mode": args.mode,
               "max_age_s": 3, "expert_advice": ""}
    job = prepare(token, request)
    if job["status"] == "ready":
        try:
            job["expert_advice"] = transcribe(args.recording, args.asr_command)
            if args.model_command:
                response = subprocess.run(args.model_command, input=encode(job), capture_output=True,
                                          check=True, timeout=30)
                reply = load_json(response.stdout)
                check = check_reply(job, reply)
                job = {**check, "reply": reply} if check["status"] == "review" else check
        except (OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError) as error:
            job = {"status": "hold", "reason": type(error).__name__}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(encode(job) + b"\n")
    print(json.dumps({"status": job["status"]}))


if __name__ == "__main__":
    main()
