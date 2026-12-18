"""Start and stop the existing ASR, coaching and preview processes for one capture."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import ssl
import subprocess
import sys
from time import sleep
from uuid import uuid4

from scene_token_live_preview import loopback
from scene_token_model_http import validate_endpoint as validate_model_endpoint
from scene_token_work_support import read_jsonl, validate_config
from summarize_scene_token_session import summarize
from unity_observation_pipeline import encode, load_json, read_observations

TOOLS = Path(__file__).resolve().parent


def valid_preview_secret(secret):
    return len(secret) >= 16 and all(33 <= ord(ch) <= 126 for ch in secret)


def asr_backend():
    backend = os.environ.get("SCENE_TOKEN_ASR_BACKEND", "windows").strip().lower()
    if backend in ("windows", "windows-speech"):
        return "windows"
    if backend in ("whisper.cpp", "whisper-cpp"):
        return "whisper.cpp"
    raise ValueError("SCENE_TOKEN_ASR_BACKEND must be windows or whisper.cpp")


def asr_command(culture):
    backend = asr_backend()
    if backend == "windows":
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                str(TOOLS / "Invoke-SceneTokenWindowsAsr.ps1"), "-Culture", culture]
    if backend == "whisper.cpp":
        cli = os.environ.get("SCENE_TOKEN_WHISPER_CPP", "").strip()
        model = os.environ.get("SCENE_TOKEN_WHISPER_MODEL", "").strip()
        if not cli or not model:
            raise ValueError("Set SCENE_TOKEN_WHISPER_CPP and SCENE_TOKEN_WHISPER_MODEL for whisper.cpp")
        language = "ja" if culture.lower().startswith("ja") else culture.split("-")[0].lower()
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                str(TOOLS / "Invoke-SceneTokenWhisperCppAsr.ps1"), "-CliPath", cli,
                "-ModelPath", model, "-Language", language]
    raise AssertionError("Unhandled ASR backend")


def integration_preflight(args, env):
    checks = {}
    checks["preview_auth"] = valid_preview_secret(env.get("SCENE_TOKEN_PREVIEW_SECRET", ""))
    checks["remote_https_configuration"] = False
    if not loopback(args.listen) and args.cert and args.key and 1 <= args.port <= 65535:
        try:
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(args.cert, args.key, password="")
            checks["remote_https_configuration"] = True
        except (OSError, ValueError):
            pass
    checks["model_endpoint_configuration"] = False
    if args.model_url and args.model:
        try:
            validate_model_endpoint(args.model_url)
            checks["model_endpoint_configuration"] = True
        except ValueError:
            pass
    checks["model_bearer_configured"] = bool(env.get("SCENE_TOKEN_MODEL_API_KEY"))
    checks["windows_japanese_recognizer"] = False
    if args.windows_asr == "ja-JP":
        try:
            probe = subprocess.run([*asr_command("ja-JP"), "-CheckOnly"], stdin=subprocess.DEVNULL,
                                   capture_output=True, timeout=15)
            checks["windows_japanese_recognizer"] = probe.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
    checks["matching_active_capture_and_work_knowledge"] = False
    if args.log and args.knowledge:
        try:
            records = read_observations(args.log)
            knowledge = validate_config(load_json(args.knowledge.read_bytes()))
            checks["matching_active_capture_and_work_knowledge"] = (
                args.log.name == "observations.jsonl" and records[0]["kind"] == "session_start"
                and records[0].get("support_condition") == "proposed" and records[-1]["kind"] != "session_end"
                and records[0]["session_id"] == knowledge["session_id"])
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            pass
    required = [name for name in checks if name != "model_bearer_configured"]
    return {"schema": "scene-token-integration-preflight/1", "checks": checks,
            "configuration_ready": all(checks[name] for name in required),
            "external_checks_pending": ["quest_microphone_and_human_operation", "photon_duplex_audio",
                                        "expert_pc_tls_reachability", "provider_response"]}


def completed(path):
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 32768))
        data = stream.read()
    if not data.endswith(b"\n") or not data.strip():
        return False
    try:
        return load_json(data.splitlines()[-1])["kind"] == "session_end"
    except (ValueError, TypeError, KeyError):
        return False


def commands(args, records, env, worker_id):
    first = records[0]
    condition = first.get("support_condition")
    if condition not in ("none", "proposed", "baseline") or first["kind"] != "session_start":
        raise ValueError("Use a capture opened in one of the three trial conditions")
    if records[-1]["kind"] == "session_end":
        raise ValueError("The capture has already ended")
    if (not loopback(args.listen) and not (args.cert and args.key)) or bool(args.cert) != bool(args.key):
        raise ValueError("Remote coaching requires a server certificate and key")
    if args.cert:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(args.cert, args.key)

    def python(script, *arguments):
        return [sys.executable, "-X", "utf8", "-B", str(TOOLS / script), *map(str, arguments)]

    jobs = {}
    if args.windows_asr:
        jobs["recognition"] = python("scene_token_support_dialogue.py", args.log, "--watch", "--asr-command",
                                     *asr_command(args.windows_asr))
    if condition == "none":
        if args.knowledge or args.model_url or args.model or args.learned_policy or not loopback(args.listen) or args.cert:
            raise ValueError("No-support captures may use the recognizer and observation only")
        return jobs

    secret = env.get("SCENE_TOKEN_PREVIEW_SECRET", "")
    if not valid_preview_secret(secret):
        raise ValueError("Set SCENE_TOKEN_PREVIEW_SECRET to at least 16 printable characters without spaces")
    server = python("scene_token_live_preview.py", "--port", args.port, "serve", "--source-log", args.log,
                    "--baseline" if condition == "baseline" else "--coach", "--listen", args.listen)
    if args.cert:
        server.extend(["--cert", str(args.cert), "--key", str(args.key)])
    if condition == "baseline":
        if args.knowledge or args.model or args.model_url or args.learned_policy:
            raise ValueError("The camera condition does not run the proposed coaching worker")
        return {**jobs, "preview": server}
    dynamic = not args.knowledge and (getattr(args, "scene_scope", False)
                                      or (getattr(args, "scene_play", False) and getattr(args, "solo_auto", False)))
    if not dynamic:
        if not args.knowledge:
            raise ValueError("Supply confirmed work knowledge for the current proposed capture")
        knowledge = validate_config(load_json(args.knowledge.read_bytes()))
        if knowledge["session_id"] != first["session_id"]:
            raise ValueError("Work knowledge belongs to another session")
    if bool(args.model_url) != bool(args.model):
        raise ValueError("Supply both the model URL and model identifier")
    if args.model_url:
        validate_model_endpoint(args.model_url)
    scope = args.log.parent / "scene-scope.json" if dynamic else args.knowledge
    support = python("scene_token_work_support.py", "follow", args.log, scope,
                     "--coach", "--dialogue", args.dialogue, "--worker-id", worker_id)
    if args.learned_policy:
        support.extend(["--learned-policy", str(args.learned_policy)])
    if getattr(args, "event_driven", False):
        support.append("--event-driven")
    if getattr(args, "learner_id", None):
        support.extend(["--learner-id", args.learner_id])
    if args.model:
        support.extend(["--model-source", args.model, "--model-command", *python(
            "scene_token_model_http.py", "--url", args.model_url, "--model", args.model)])
    if getattr(args, "solo_simulated", False):
        support.extend(["--solo-simulated"])
    if dynamic:
        support.append("--dynamic-scope")
    if getattr(args, "solo_auto", False):
        support.append("--solo-auto")
    jobs["coaching"] = support
    jobs["preview"] = server
    return jobs


def capture_summary(log, output, knowledge_path):
    folder = log.parent
    journals = sorted(folder.glob("support-events-*.jsonl"))
    presentations = folder / "support-presentations.jsonl"
    sources = [log, *journals]
    events = [row for journal in journals for row in read_jsonl(journal)]
    displays = []
    if presentations.is_file():
        displays = read_jsonl(presentations)
        sources.append(presentations)
    knowledge = None
    if knowledge_path:
        knowledge = load_json(knowledge_path.read_bytes())
        sources.append(knowledge_path)
    result = summarize(read_observations(log), events, displays, knowledge)
    mode_file = folder / "experiment-mode.json"
    if mode_file.is_file():
        mode = load_json(mode_file.read_bytes())
        if mode.get("session_id") == result["session_id"]:
            result["experiment_mode"] = mode.get("mode")
            sources.append(mode_file)
    result["sources"] = [{"file": path.name, "sha256": sha256(path.read_bytes()).hexdigest()} for path in sources]
    with output.open("xb") as stream:
        stream.write(encode(result) + b"\n")


def run(args):
    records = read_observations(args.log)
    worker_id = uuid4().hex
    jobs = commands(args, records, os.environ, worker_id)
    measurement = args.measurement_knowledge or args.knowledge
    if measurement and validate_config(load_json(measurement.read_bytes()))["session_id"] != records[0]["session_id"]:
        raise ValueError("Measurement knowledge belongs to another capture")
    trial = args.log.parent / ("session-run-" + worker_id)
    trial.mkdir()
    started = {}
    result = {"session_id": records[0]["session_id"], "condition": records[0]["support_condition"],
              "model": args.model, "recognizer": args.windows_asr, "status": "starting",
              "workers": {name: name + ".log" for name in jobs}}
    try:
        for name, command in jobs.items():
            with (trial / result["workers"][name]).open("xb") as output:
                started[name] = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
        print("Session", result["session_id"], result["condition"], flush=True)
        if "preview" in started:
            scheme = "https" if args.cert else "http"
            path = "baseline" if result["condition"] == "baseline" else "coach"
            print(f"Expert screen: {scheme}://{args.listen}:{args.port}/{path}", flush=True)
        while not completed(args.log):
            for name, proc in started.items():
                if proc.poll() is not None and not completed(args.log):
                    raise RuntimeError(f"{name} stopped before capture finished (exit {proc.returncode})")
            sleep(.25)
        result["status"] = "capture-closed"
        try:
            if "coaching" in started and started["coaching"].wait(timeout=18) != 0:
                raise RuntimeError("Coaching worker failed while saving the last observation interval")
            if "recognition" in started and started["recognition"].wait(timeout=65) != 0:
                raise RuntimeError("Recognition worker failed while closing")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("A worker did not finish draining after capture closed") from exc
        summary = trial / "summary.json"
        try:
            capture_summary(args.log, summary, measurement)
        except (OSError, ValueError, KeyError) as error:
            result.update(status="summary-failure", error=str(error))
            raise RuntimeError("Capture closed but summary failed") from error
        result["summary"] = summary.name
    except KeyboardInterrupt:
        result["status"] = "interrupted"
        print("Workers stopped. Unity controls capture completion.", flush=True)
    except (OSError, RuntimeError) as error:
        if result["status"] != "summary-failure":
            result.update(status="worker-failure", error=str(error))
        raise
    finally:
        for proc in started.values():
            if proc.poll() is None:
                proc.terminate()
        for proc in started.values():
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if "coaching" in started:
            marker = args.log.parent / "support-worker.active"
            try:
                if marker.read_text(encoding="ascii") == worker_id:
                    marker.unlink()
            except FileNotFoundError:
                pass
        result["exit_codes"] = {name: proc.returncode for name, proc in started.items()}
        (trial / "manifest.json").write_bytes(encode(result) + b"\n")
        print(trial, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path)
    parser.add_argument("--check-only", action="store_true", help="Check one-stage integration configuration without starting workers")
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--measurement-knowledge", type=Path,
                        help="Confirmed work scope for the closing summary, including comparison conditions")
    parser.add_argument("--windows-asr", choices=("ja-JP", "en-US"))
    parser.add_argument("--dialogue", choices=("hint", "direct"), default="hint")
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--model-url")
    parser.add_argument("--model")
    parser.add_argument("--learned-policy", type=Path)
    parser.add_argument("--learner-id", help="Stable learner pseudonym")
    parser.add_argument("--event-driven", action="store_true", help="Evaluate work events without waiting for the next window")
    args = parser.parse_args()
    if args.check_only:
        report = integration_preflight(args, os.environ)
        sys.stdout.buffer.write(encode(report) + b"\n")
        return 0 if report["configuration_ready"] else 1
    if not args.log or args.log.name != "observations.jsonl":
        parser.error("Specify the active Unity observations.jsonl")
    try:
        run(args)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
