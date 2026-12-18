"""Measure HTTP application bytes for a completed Unity capture on loopback."""
import argparse
import io
import json
import secrets
from contextlib import redirect_stdout
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.request import ProxyHandler

import scene_token_live_preview as preview
from transport_study import summarize


class CountedStream:
    def __init__(self, stream):
        self.stream = stream
        self.size = 0

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def readline(self, *args):
        data = self.stream.readline(*args)
        self.size += len(data)
        return data

    def read(self, *args):
        data = self.stream.read(*args)
        self.size += len(data)
        return data

    def write(self, data):
        written = self.stream.write(data)
        self.size += written
        return written


def measure(path, config, archive, event_driven, interval, compact=False, derive=False, profile=False, burst_ms=0):
    secret = secrets.token_hex(16)
    counts = []
    reports = io.StringIO()
    bodies = []
    request_type = preview.Request

    def measured_request(*args, **kwargs):
        request = request_type(*args, **kwargs)
        if profile:
            bodies.append(request.data)
        return request

    class MeteredServer(preview.HTTPServer):
        def __init__(self, address, handler):
            class MeteredHandler(handler):
                def setup(self):
                    super().setup()
                    self.rfile = CountedStream(self.rfile)
                    self.wfile = CountedStream(self.wfile)

                def finish(self):
                    super().finish()
                    counts.append((self.rfile.size, self.wfile.size))

            super().__init__(address, MeteredHandler)

        def serve_forever(self):
            worker = Thread(target=super().serve_forever, args=(0.02,))
            worker.start()
            try:
                url = preview.endpoint(f"http://127.0.0.1:{self.server_port}")
                with redirect_stdout(reports):
                    preview.publish(path, config, url, secret, True, all_windows=True,
                                    delta_checkpoint=interval, event_driven=event_driven, compact_rows=compact,
                                    derive_state=derive, burst_ms=burst_ms)
            finally:
                self.shutdown()
                worker.join()

    # Scope instrumentation to this standalone process and bypass system proxies.
    opener = preview.build_opener(ProxyHandler({}), preview.NoRedirect())
    with (patch.object(preview, "HTTPServer", MeteredServer),
          patch.object(preview, "Request", measured_request),
          patch.object(preview, "build_opener", return_value=opener)):
        preview.serve(0, secret, archive_path=archive)
    updates = [json.loads(line) for line in reports.getvalue().splitlines()]
    if not updates or len(counts) != len(updates) or any(u["attempts"] != 1 for u in updates):
        raise ValueError("Comparison requires exactly one HTTP exchange per update")
    request = sum(pair[0] for pair in counts)
    response = sum(pair[1] for pair in counts)
    body = sum(u["payload_bytes"] for u in updates)
    return dict(updates=len(updates), sent_body_bytes=body, request_overhead_bytes=request-body,
                response_bytes=response, http_total_bytes=request+response,
                **(summarize(bodies, updates, counts) if profile else {}))


def compare(path, config, output, interval=None, *, compact=False, study=False, hybrid_burst_ms=5):
    rows = preview.read_observations(path)
    if not rows or rows[-1]["kind"] != "session_end":
        raise ValueError("A completed capture is required")
    output.mkdir(parents=True)
    results = {}
    if type(hybrid_burst_ms) is not int or not 1 <= hybrid_burst_ms <= 100:
        raise ValueError("Hybrid burst window must be 1..100 ms")
    modes = ["periodic", "event", "hybrid"]
    if compact or study:
        modes.extend(["periodic_columns", "event_columns"])
    if study:
        modes.extend(["periodic_derived", "event_derived"])
    for mode in modes:
        archive = output / (mode + ".jsonl")
        event_driven = not mode.startswith("periodic")
        result = measure(path, config, archive, event_driven, interval,
                         "_" in mode, mode.endswith("_derived"), study,
                         hybrid_burst_ms if mode == "hybrid" else 0)
        preview.archived_delivery(archive)
        events = [event for line in archive.read_bytes().splitlines()
                  for event in json.loads(line)["events"]]
        if events != rows:
            raise ValueError(f"{mode} archive differs from source")
        if "_" in mode:
            baseline = output / (mode.split("_")[0] + ".jsonl")
            if archive.read_bytes() != baseline.read_bytes():
                raise ValueError(f"{mode} differs from baseline archive")
            result["identical_archive"] = True
        results[mode] = dict(result, observations_replayed=len(events))
        if mode == "hybrid":
            results[mode]["coalescing_window_ms"] = hybrid_burst_ms
    results["delta_checkpoint"] = interval
    (output / "result.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--study", action="store_true", help="Compare verified state derivation and capture body breakdowns")
    parser.add_argument("--compare-columns", action="store_true")
    parser.add_argument("--delta-checkpoint", type=int)
    parser.add_argument("--hybrid-burst-ms", type=int, default=5)
    args = parser.parse_args()
    if args.delta_checkpoint is not None and args.delta_checkpoint < 1:
        parser.error("Checkpoint interval must be positive")
    print(compare(args.log, preview.load_json(args.config.read_bytes()), args.output, args.delta_checkpoint,
                  compact=args.compare_columns, study=args.study, hybrid_burst_ms=args.hybrid_burst_ms))
