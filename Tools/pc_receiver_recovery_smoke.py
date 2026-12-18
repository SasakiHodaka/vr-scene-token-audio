"""Repeatable synthetic PC fault-injection smoke for the independent Token receiver."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import queue
import statistics
import tempfile
from time import perf_counter

import pc_support_loop as loop


def run(iterations=60, crash_every=10, output=None):
    if type(iterations) is not int or iterations < 1:
        raise ValueError("iterations must be a positive integer")
    if type(crash_every) is not int or crash_every < 1:
        raise ValueError("crash_every must be a positive integer")
    with tempfile.TemporaryDirectory(prefix="scene-token-receiver-recovery-") as directory:
        session = loop.Session(Path(directory) / "session", infer=None)
        session.start()
        samples = []
        injections = []
        timeout_index = min(iterations, max(1, iterations // 2 + 1))
        try:
            session.send(session.trial.observations)
            for index in range(1, iterations + 1):
                kind = None
                if index == timeout_index:
                    receiver = session.integrated_receiver

                    def timed_out(*_args, **_kwargs):
                        raise queue.Empty()

                    receiver.request = timed_out
                    kind = "response_timeout_injected"
                elif index % crash_every == 0:
                    receiver = session.integrated_receiver
                    receiver.process.kill()
                    kind = "process_exit"

                before_pid = session.integrated_receiver.process.pid
                before_sequence = session.token["sequence"]
                session.trial.emit("native", action="recovery_probe",
                                   object_id=f"probe-{index}")
                started = perf_counter()
                session.send(session.trial.observations)
                elapsed_ms = (perf_counter() - started) * 1000
                expected_sequence = before_sequence + 1
                restored_sequence = session.integrated_view.get("sequence")
                token_sequence = session.integrated_token["identity"]["sequence"]
                if (session.token["sequence"] != expected_sequence
                        or restored_sequence != expected_sequence
                        or token_sequence != expected_sequence):
                    raise AssertionError("receiver restoration lost or reordered a Token")
                restarted = session.integrated_receiver.process.pid != before_pid
                if kind and not restarted:
                    raise AssertionError(f"{kind} did not restart the independent receiver")
                samples.append({"iteration": index, "sequence": expected_sequence,
                                "elapsed_ms": round(elapsed_ms, 3),
                                "injection": kind, "receiver_restarted": restarted})
                if kind:
                    injections.append(kind)

            restart_events = [json.loads(line) for line in
                              (session.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()
                              if '"kind":"integrated_receiver_restarted"' in line]
            if len(restart_events) != len(injections):
                raise AssertionError("restart audit events do not match injected failures")
            latencies = [row["elapsed_ms"] for row in samples]
            ordered = sorted(latencies)
            result = {
                "schema": "pc-integrated-receiver-recovery-smoke/1",
                "provenance": "synthetic_pc_workbench; injected_process_exit_and_queue_timeout; no_physical_work",
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "work_definition": {"id": session.workflow_definition.definition_id,
                                    "version": session.workflow_definition.version},
                "iterations": iterations,
                "first_sequence": samples[0]["sequence"] if samples else session.token["sequence"],
                "final_sequence": session.token["sequence"],
                "injections": injections,
                "restart_audit_events": len(restart_events),
                "restoration_sequence_gaps": 0,
                "send_and_restore_latency_ms": {
                    "median": round(statistics.median(latencies), 3),
                    "p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * .95))], 3),
                    "max": round(max(latencies), 3)},
                "samples": samples,
                "limits": ["localhost PC process recovery only", "timeout is injected at the receiver call boundary",
                           "not a Quest, LAN/TLS, Unity frame-rate, or user-support measurement"]}
        finally:
            session.stop()
    if output:
        path = Path(output).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=60)
    parser.add_argument("--crash-every", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.iterations, args.crash_every, args.output)
    print(json.dumps({"schema": result["schema"], "iterations": result["iterations"],
                      "injections": result["injections"],
                      "restart_audit_events": result["restart_audit_events"],
                      "restoration_sequence_gaps": result["restoration_sequence_gaps"],
                      "send_and_restore_latency_ms": result["send_and_restore_latency_ms"],
                      "artifact": str(args.output) if args.output else None},
                     ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
