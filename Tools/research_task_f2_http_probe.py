"""Exercise the frozen target-order fragment through separate local HTTP processes."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
sys.path.insert(0, str(ROOT / "Tools/tests"))
from test_unity_observation_pipeline import records
from unity_observation_pipeline import encode, load_json


def main() -> Path:
    log_dir = ROOT / "SceneTokenLogs" / ("f2-http-input-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    log_dir.mkdir(parents=True, exist_ok=False)
    source_log = log_dir / "source.jsonl"
    rows = records([
        (0, {"kind": "session_start"}),
        (0, {"kind": "operation", "object_id": "part-A", "action": "attach", "target_id": "socket-1"}),
        (1, {"kind": "operation", "object_id": "part-A", "action": "grab"}),
        (2, {"kind": "session_end"}),
    ])
    source_log.write_bytes(b"".join(encode(row) + b"\n" for row in rows))

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    secret = "scene-token-local-probe-secret-2026"
    environment = os.environ.copy()
    environment["SCENE_TOKEN_PREVIEW_SECRET"] = secret
    process = subprocess.Popen([
        sys.executable, "-X", "utf8", "-B", str(ROOT / "Tools/scene_token_live_preview.py"),
        "--port", str(port), "serve", "--listen", "127.0.0.1", "--source-log", str(source_log),
    ], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace")

    request_body = encode({"coverage": "full", "requests": [{
        "purpose": "operations", "subject": "part-A", "precision": "target-order", "proof": "root"}]})
    request = Request(f"http://127.0.0.1:{port}/composition/request", data=request_body,
                      headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
                      method="POST")
    started = time.perf_counter_ns()
    response_body = b""
    http_round_trip_ms = None
    try:
        deadline = time.monotonic() + 8
        last_error = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("local composition server exited: " + process.stderr.read()[-2000:])
            attempt_started = time.perf_counter_ns()
            try:
                with urlopen(request, timeout=2) as response:
                    if response.status != 200:
                        raise RuntimeError(f"unexpected HTTP status {response.status}")
                    response_body = response.read()
                    http_round_trip_ms = (time.perf_counter_ns() - attempt_started) / 1_000_000
                    break
            except URLError as exc:
                last_error = exc
                time.sleep(.05)
        else:
            raise TimeoutError(f"local composition endpoint did not answer: {last_error}")
        startup_and_first_response_ms = (time.perf_counter_ns() - started) / 1_000_000
        payload = load_json(response_body)
        if len(payload.get("judgments", [])) != 1:
            raise AssertionError("composition response did not contain one judgment")
        fragment = next(iter(payload["fragments"].values()))
        if fragment.get("format") != "target-sequence" or fragment.get("value", {}).get("targets") != ["socket-1", None]:
            raise AssertionError("HTTP receiver returned an unexpected target-order fragment")
        result = {"status": "passed", "communication": "separate localhost HTTP sender/receiver processes",
                  "endpoint": "/composition/request", "requested_precision": "target-order",
                  "selected_format": fragment["format"], "ordered_targets": fragment["value"]["targets"],
                  "evidence_ids": fragment["evidence"]["ids"], "request_bytes": len(request_body),
                  "response_bytes": len(response_body), "http_round_trips": 1,
                  "client_observed_first_response_ms": http_round_trip_ms,
                  "startup_and_first_response_ms": startup_and_first_response_ms,
                  "network_scope": "localhost only; not two-device or Unity runtime"}
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        if process.stderr:
            process.stderr.close()

    output_dir = ROOT / "SceneTokenLogs" / ("f2-http-probe-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    output_dir.mkdir(parents=True, exist_ok=False)
    report = output_dir / "report.json"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": report.relative_to(ROOT).as_posix(), **result}, ensure_ascii=False))
    return report


if __name__ == "__main__":
    main()
