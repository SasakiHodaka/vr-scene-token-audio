"""Compare Japanese recognizers on saved clips without changing the recordings."""
import argparse
import io
import json
import subprocess
import sys
import wave
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from run_scene_token_session import asr_command
from scene_token_recorded_advice import transcribe, windows_asr_input


def compare(model_dir, clips, whisper_only=False):
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(str(model_dir.resolve()), device="cpu", compute_type="int8",
                         cpu_threads=1, num_workers=1, local_files_only=True)
    for clip in clips:
        source = clip.read_bytes()
        with wave.open(io.BytesIO(source), "rb") as wav:
            if ((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000)
                    or not 0 < wav.getnframes() <= 30 * wav.getframerate()):
                raise ValueError(f"Expected a nonempty 16 kHz mono PCM16 clip of up to 30 seconds: {clip}")
            raw = wav.readframes(wav.getnframes())
            wav.rewind()
            boosted = windows_asr_input(wav)
        result = {"clip": clip.name, "audio_sha256": sha256(source).hexdigest()}
        if not whisper_only:
            started = perf_counter()
            try:
                windows = transcribe(clip, asr_command("ja-JP"))
            except subprocess.CalledProcessError as error:
                if b"No utterance was recognized" not in error.stderr:
                    raise
                windows = ""
            result.update(windows=windows, windows_ms=round((perf_counter() - started) * 1000))
        normalized = raw
        if boosted:
            with wave.open(io.BytesIO(boosted), "rb") as wav:
                normalized = wav.readframes(wav.getnframes())
        inputs = [("whisper_boosted", normalized)]
        if not whisper_only:
            inputs.insert(0, ("whisper_raw", raw))
        for name, pcm in inputs:
            audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            started = perf_counter()
            segments, _ = model.transcribe(audio, language="ja", beam_size=5,
                                              condition_on_previous_text=False)
            result[name] = [{"text": segment.text.strip(),
                             "no_speech_probability": round(segment.no_speech_prob, 3),
                             "avg_logprob": round(segment.avg_logprob, 3)}
                            for segment in segments]
            result[name + "_ms"] = round((perf_counter() - started) * 1000)
        yield result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("clips", nargs="+", type=Path,
                        help="16 kHz mono PCM16 clips or a completed capture's speech-audio folder")
    parser.add_argument("--output", type=Path, help="Write a new UTF-8 JSONL report")
    parser.add_argument("--whisper-only", action="store_true", help="Transcribe boosted audio once with Whisper")
    args = parser.parse_args()
    clips = [clip for path in args.clips
             for clip in (sorted(path.glob("*.wav")) if path.is_dir() else [path])]
    if not clips:
        parser.error("No WAV clips found")
    output = args.output.open("x", encoding="utf-8") if args.output else nullcontext(sys.stdout)
    with output as stream:
        for row in compare(args.model_dir, clips, args.whisper_only):
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
