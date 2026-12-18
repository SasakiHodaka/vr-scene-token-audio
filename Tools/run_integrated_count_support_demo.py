"""Record an end-to-end PC synthetic count-question retrieval and support turn."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import pc_support_loop as loop
from scene_token_integrated import from_pc_support
from scene_token_integrated_receiver import process

OUT = ROOT / "docs/fixtures/integrated-scene-scenarios-holdout-v3/results/detail-support-loop-count-demo-6.json"


def run():
    if OUT.exists():
        raise FileExistsError(OUT)
    with tempfile.TemporaryDirectory(prefix="scene-token-count-demo-") as directory:
        app = loop.Session(Path(directory) / "run", infer=lambda fact: "check_socket")
        app.start()
        try:
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.trial.command("ask 脚を何回つかんだ？")
            base_pc_token = loop.capture(app.trial.observations)
            base_integrated_token = from_pc_support(base_pc_token)
            before = process(base_integrated_token)
            delivery = app.send(app.trial.observations)
            end = monotonic() + 4
            while app.candidate is None and monotonic() < end:
                sleep(.01)
            if app.candidate is None:
                raise RuntimeError("support candidate did not arrive")
            candidate = deepcopy(app.candidate)
            approved = app.request("decision", {"action":"approve", "version":app.version})
            request_result = app.request("state", {})
            logs = [json.loads(line) for line in (app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            exchange = next(row for row in reversed(logs) if row.get("kind") == "detail_exchange")
            client_exchange = next(row for row in reversed(logs)
                                   if row.get("kind") == "http" and row.get("route") == "detail-request")
            result = {
                "schema": "scene-token-detail-support-loop-demo/1",
                "status": "synthetic PC end-to-end integration demonstration; not user study",
                "base_token": base_integrated_token,
                "receiver_before_detail": before,
                "detail_exchange": {
                    "request": delivery.get("detail_exchange", {}).get("request"),
                    "response": delivery.get("detail_exchange", {}).get("response"),
                    "request_bytes": exchange["request_bytes"],
                    "response_bytes": exchange["response_bytes"],
                    "round_trip_bytes": exchange["request_bytes"] + exchange["response_bytes"],
                    "client_elapsed_ms": client_exchange["elapsed_ms"],
                    "server_elapsed_ms": exchange["elapsed_ms"],
                },
                "receiver_after_detail": {
                    "token": app.integrated_token,
                    "interpretation": app.integrated_interpretation,
                    "support_candidate": app.integrated_rule_candidate,
                },
                "pc_support_loop": {
                    "candidate": candidate,
                    "approved_hint": approved["hint"],
                    "ai_status": app.ai,
                    "approval_required": True,
                },
                "limitations": ["synthetic assembly event stream", "localhost HTTP only", "no Unity/Quest or human participant"]
            }
            OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"output": str(OUT.relative_to(ROOT)),
                              "request_bytes": exchange["request_bytes"],
                              "response_bytes": exchange["response_bytes"],
                              "client_elapsed_ms": client_exchange["elapsed_ms"],
                              "before": before["support_candidate"],
                              "after": app.integrated_rule_candidate,
                              "loop_candidate": candidate,
                              "approved_hint": approved["hint"]}, ensure_ascii=False, indent=2))
        finally:
            app.stop()


if __name__ == "__main__":
    run()
