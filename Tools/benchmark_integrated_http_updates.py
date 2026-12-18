"""Run a repeated pose-update sequence through the existing PC HTTP receiver.

This is a localhost synthetic-workbench integration benchmark, not two-device
or Unity runtime performance evidence.
"""
import argparse
import json
import statistics
import tempfile
import time
import hashlib
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import pc_support_loop as loop  # noqa: E402


def run(count):
    if count < 1:
        raise ValueError("count must be positive")
    with tempfile.TemporaryDirectory(prefix="integrated-scene-http-bench-") as tmp:
        app = loop.Session(Path(tmp) / "session", infer=None)
        latencies = []
        try:
            app.start()
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            previous_state={"rev":-1,"version":None,"since":0,"expert_view_version":None,
                            "display_only":True,"forecast_id":None}
            initial_state=app.request("state",previous_state)
            previous_state["expert_view_version"] = initial_state["integrated_expert_view"]["version"]
            previous_state["forecast_id"] = initial_state.get("forecast_id")
            state_modes = ["snapshot"]
            for i in range(count):
                app.trial.command("move 0.001 0 0")
                started = time.perf_counter()
                app.send(app.trial.observations, compact_ack=True)
                latencies.append((time.perf_counter() - started) * 1000)
                current_state=app.request("state",previous_state)
                if current_state.get("integrated_expert_view") is not None:
                    state_modes.append("snapshot")
                    previous_state["expert_view_version"] = current_state["integrated_expert_view"]["version"]
                elif current_state.get("integrated_expert_delta") is not None:
                    state_modes.append("delta")
                    previous_state["expert_view_version"] = current_state["integrated_expert_delta"]["version"]
                elif current_state.get("expert_view_unchanged"):
                    state_modes.append("unchanged")
                previous_state={"rev":current_state["rev"],
                                "version":current_state["token"]["version"],
                                "since":current_state["token"]["sequence"],
                                "expert_view_version":previous_state["expert_view_version"],
                                "display_only":True,
                                "forecast_id":current_state.get("forecast_id",previous_state["forecast_id"])}
            logs = [json.loads(line) for line in (app.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            wire = [r for r in logs if r.get("kind") == "http" and r.get("route") in
                    ("integrated-token", "integrated-delta", "integrated-checkpoint")]
            state_wire=[r for r in logs if r.get("kind")=="http" and r.get("route")=="state"]
            capture_rows = [r for r in logs if r.get("kind") == "capture"]
            send_rows = [r for r in logs if r.get("kind") == "integrated_send_timing"]
            receive_rows = [r for r in logs if r.get("kind") == "integrated_receive_timing"]
            def timing_summary(values):
                values = sorted(values)
                if not values:
                    return {"count": 0, "mean_ms": None, "median_ms": None, "p95_ms": None, "max_ms": None}
                return {"count": len(values), "mean_ms": round(statistics.mean(values), 3),
                        "median_ms": round(statistics.median(values), 3),
                        "p95_ms": round(values[min(len(values)-1, int(len(values)*.95))], 3),
                        "max_ms": round(values[-1], 3)}
            stage_fields = {
                "token_projection": (capture_rows, "token_projection_ms"),
                "f2_composition": (capture_rows, "f2_composition_ms"),
                "f2_incremental_update": (capture_rows, "incremental_f2_update_ms"),
                "capture_total": (capture_rows, "capture_total_ms"),
                "incremental_packet_update": (capture_rows, "incremental_packet_update_ms"),
                "adapter": (send_rows, "adapter_ms"),
                "delta_checkpoint_build": (send_rows, "delta_checkpoint_build_ms"),
                "http_roundtrip_from_sender": (send_rows, "http_roundtrip_ms"),
                "http_encode": (wire, "encode_ms"),
                "receiver_delta_and_parent_check": (receive_rows, "delta_and_parent_check_ms"),
                "independent_receiver_process": (receive_rows, "receiver_process_ms"),
                "receiver_full_route": (receive_rows, "full_route_ms"),
            }
            sizes = {}
            for route in ("integrated-token", "integrated-delta", "integrated-checkpoint"):
                vals = [r["body_bytes"] for r in wire if r["route"] == route]
                request_vals = [r.get("request_body_bytes", 0) for r in wire if r["route"] == route]
                response_vals = [r.get("response_body_bytes", 0) for r in wire if r["route"] == route]
                sizes[route] = {"count": len(vals), "sum_request_bytes": sum(request_vals),
                                "sum_response_bytes": sum(response_vals),
                                "sum_request_response_bytes": sum(vals),
                                "mean_exchange_bytes": round(statistics.mean(vals), 1) if vals else None,
                                "max_exchange_bytes": max(vals) if vals else None}
            sorted_ms = sorted(latencies)
            reference_timing = {}
            reference_started = time.perf_counter()
            reference=loop.capture(app.rows, reference_timing)
            full_history_reference_ms = (time.perf_counter()-reference_started)*1000
            # `changes` is transport metadata, and `assembly_progress` is a
            # separately derived workflow view added after capture. Compare the
            # captured observation/token projection independently from both.
            source_projection={key:value for key,value in app.source.items()
                               if key not in ("changes", "assembly_progress")}
            projection_matches_full_replay=(reference==source_projection)
            if not projection_matches_full_replay:
                differences=[key for key in reference if reference[key]!=app.source.get(key)]
                raise AssertionError(f"Incremental capture differs from full-history reference: {differences}")
            report = {"schema": "integrated-scene-http-update-benchmark/1",
                      "status": "synthetic_pc_workbench_localhost_process_receiver",
                      "updates": count, "exchange_count": len(wire), "transport_sizes": sizes,
                      "http_exchange_total_bytes": sum(r["body_bytes"] for r in wire),
                      "state_poll_profile":"expert_browser_display_only_with_forecast_id",
                      "expert_browser_state_polls":{"count":len(state_wire),
                          "request_bytes":sum(r.get("request_body_bytes",0) for r in state_wire),
                          "response_bytes":sum(r.get("response_body_bytes",0) for r in state_wire),
                          "body_total_bytes":sum(r["body_bytes"] for r in state_wire)},
                      "expert_browser_state_delivery_modes":{
                          mode:state_modes.count(mode) for mode in ("snapshot","delta","unchanged")},
                      "system_body_total_bytes":sum(r["body_bytes"] for r in wire+state_wire),
                      "processing_breakdown": {name: timing_summary([r[key] for r in rows if key in r])
                                               for name, (rows, key) in stage_fields.items()},
                      "mean_send_to_receiver_ms": round(statistics.mean(latencies), 3),
                      "median_send_to_receiver_ms": round(statistics.median(latencies), 3),
                      "p95_send_to_receiver_ms": round(sorted_ms[min(len(sorted_ms)-1, int(len(sorted_ms)*.95))], 3),
                      "max_send_to_receiver_ms": round(max(latencies), 3),
                      "final_sequence": app.integrated_view["sequence"],
                      "incremental_capture_matches_full_replay": projection_matches_full_replay,
                      "full_history_reference": {
                          "capture_ms": round(full_history_reference_ms, 3),
                          "f2_composition_ms": reference_timing.get("f2_composition_ms")},
                      "final_state_sha256": hashlib.sha256(json.dumps(
                          app.integrated_token["layers"]["base"]["state"]["value"], ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(),
                      "checkpoint_count": sizes["integrated-checkpoint"]["count"],
                      "limitations": ["synthetic workbench inputs", "localhost only", "no Unity runtime or headset", "no network fault injection"]}
            return report
        finally:
            app.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--updates", type=int, default=1000)
    parser.add_argument("--output", default="docs/integrated-http-1000-update-20261216.json")
    args = parser.parse_args()
    output = ROOT / args.output
    if output.exists():
        raise FileExistsError(f"refusing to overwrite {output}")
    result = run(args.updates)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
