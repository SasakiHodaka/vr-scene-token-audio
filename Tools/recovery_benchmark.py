"""Process-level recovery benchmark for the pc delivery journal.

Run with: python -X utf8 -B Tools/recovery_benchmark.py [--runs 20]
Failures are modeled by suppressing delivery writes to the receiver process.
"""
import argparse
import json
import math
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
from pc_recovery import RecoveryStore


def snapshot(session, sequence):
    return {
        "schema": "pc-support/1", "session_id": session, "clock_id": "bench-clock",
        "coordinate_frame": "bench-frame", "at_s": float(sequence), "sequence": sequence,
        "version": f"v{sequence}", "valid": True,
        "scene": {"points": [{"name": f"item-{i}", "xyz": [sequence, i, -sequence]}
                               for i in range(3)]},
        "rotation": {f"item-{i}": [{"x": 0, "y": 0, "z": 0, "w": 1}]
                     for i in range(3)},
        "attachments": {f"item-{i}": [{"attached": i == 0, "target_id": "anchor"}]
                        for i in range(3)},
    }


class Process:
    def __init__(self, strict=False):
        command = [sys.executable, "-X", "utf8", "-B", str(ROOT / "Tools" / "pc_receiver.py")]
        if strict:
            command.append("--strict-history")
        self.p = subprocess.Popen(command,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", bufsize=1)

    def deliver(self, row):
        raw = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        start = time.perf_counter_ns()
        self.p.stdin.write(raw + "\n"); self.p.stdin.flush()
        answer = self.p.stdout.readline()
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if not answer:
            raise RuntimeError(f"receiver exited: {self.p.stderr.read()}")
        return json.loads(answer), len(raw.encode("utf-8")) + 1 + len(answer.encode("utf-8")), elapsed

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.close(); self.p.wait(timeout=5)
        self.p.stdout.close()
        self.p.stderr.close()


def verify(result, snap):
    expected = {"positions": {p["name"]: p["xyz"] for p in snap["scene"]["points"]},
                "rotation": {k: v[0] for k, v in snap["rotation"].items()},
                "attached": {k: v[0]["target_id"] for k, v in snap["attachments"].items()
                             if v[0]["attached"]}}
    if result.get("error") or result.get("state") != expected:
        raise AssertionError(f"state mismatch: {result}")


def stats(values):
    ordered = sorted(values)
    return {"mean": round(statistics.mean(values), 4), "median": round(statistics.median(values), 4),
            "p95": round(ordered[math.ceil(.95 * len(ordered)) - 1], 4), "max": round(max(values), 4)}


def run_case(name, run, root):
    folder = root / f"{name}-{run:03d}"
    folder.mkdir(parents=True)
    store = RecoveryStore(folder / "sender.jsonl")
    session = f"{name}-{run}-{uuid.uuid4().hex}"
    rows = [store.save(snapshot(session, n)) for n in range(1, 7)]
    timings, byte_counts = [], []
    receiver = Process(strict=True)
    try:
        if name == "normal":
            started = time.perf_counter_ns()
            for row in rows:
                out, size, elapsed = receiver.deliver(row); verify(out, row["snapshot"])
                timings.append(elapsed); byte_counts.append(size)
            total_ms = (time.perf_counter_ns() - started) / 1e6
            return {"duration_ms": total_ms, "bytes": sum(byte_counts), "history": 6}

        # Establish a checkpoint. Delivery suppression simulates an unavailable link.
        first, _, _ = receiver.deliver(rows[0]); verify(first, rows[0]["snapshot"])
        if name == "restart_replay":
            for row in rows[1:3]:
                out, _, _ = receiver.deliver(row); verify(out, row["snapshot"])
            receiver.close(); receiver = Process(strict=True)
            checkpoint = 0
        elif name == "final_missing":
            for row in rows[1:5]:
                out, _, _ = receiver.deliver(row); verify(out, row["snapshot"])
            checkpoint = 5
        else:  # intermediate gap: miss #3, suppress #4..#6 until gap repaired
            for row in rows[1:2]:
                out, _, _ = receiver.deliver(row); verify(out, row["snapshot"])
            # Simulated outage from detection point; no messages are sent to receiver.
            checkpoint = 2

        # Verify that a later state cannot cross the missing delivery, then replay from #3.
        detection_start = None
        detection_bytes = detection_ms = 0
        if name == "intermediate_gap":
            detection_start = time.perf_counter_ns()
            rejected, detection_bytes, detection_ms = receiver.deliver(rows[3])
            if "error" not in rejected:
                raise AssertionError("intermediate gap was not rejected")
        # Start recovery timer at detection; resend full journal state after the checkpoint.
        started = detection_start or time.perf_counter_ns()
        ack, size, _ = receiver.deliver({"schema":"pc-checkpoint/1"})
        byte_counts.append(size)
        if ack["received"] != checkpoint:
            raise AssertionError("unexpected delivery checkpoint")
        pending = store.resume(ack)
        for row in pending:
            out, size, elapsed = receiver.deliver(row)
            verify(out, row["snapshot"])
            timings.append(elapsed); byte_counts.append(size)
        final, size, _ = receiver.deliver({"schema":"pc-checkpoint/1"})
        byte_counts.append(size)
        if final["received"] != len(rows) or store.resume(final):
            raise AssertionError("incomplete recovery")
        duration = (time.perf_counter_ns() - started) / 1e6
        if detection_bytes:
            byte_counts.append(detection_bytes)
            timings.append(detection_ms)
        # A fresh process check replays the complete journal from zero and compares every state.
        check = Process(strict=name == "intermediate_gap")
        try:
            for row in store.pending_after(0):
                out, _, _ = check.deliver(row); verify(out, row["snapshot"])
        finally:
            check.close()
        return {"duration_ms": duration, "bytes": sum(byte_counts), "history": 6}
    finally:
        receiver.close()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--runs", type=int, default=20); args = ap.parse_args()
    if args.runs < 20: ap.error("--runs must be at least 20")
    logs = ROOT / "SceneTokenLogs"; logs.mkdir(exist_ok=True)
    outdir = logs / f"recovery-benchmark-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    outdir.mkdir()
    results = {}
    for case in ("normal", "restart_replay", "final_missing", "intermediate_gap"):
        samples = [run_case(case, i, outdir) for i in range(args.runs)]
        for i, sample in enumerate(samples):
            (outdir / f"{case}-{i:03d}.json").write_text(json.dumps(sample, ensure_ascii=False) + "\n", encoding="utf-8")
        results[case] = {"runs": args.runs, "bytes": stats([x["bytes"] for x in samples]),
                         "duration_ms": stats([x["duration_ms"] for x in samples])}
    summary = {"runs_per_condition": args.runs, "receiver": "Tools/pc_receiver.py subprocess per session",
               "journal": "complete six-snapshot sender state per trial", "results": results,
               "raw_data": str(outdir.relative_to(ROOT))}
    (outdir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
