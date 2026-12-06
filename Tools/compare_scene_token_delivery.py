"""Measure snapshot, shared-evidence and delta delivery on a saved HTTP archive."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from scene_token_collaboration import export_frame, unity_frame
from scene_token_window_delta import FRAME_METADATA, MAPS, decode_window, encode_window, work_checkpoint
from unity_observation_pipeline import TOKEN, encode, load_json




def sections(token):
    metadata = {key: value for key, value in token["metadata"].items() if key != "evidence"}
    metadata.update(schema=token["schema"], references=token["references"])
    return dict(state=token["state"], events=token["events"], relations=token["relations"],
                evidence=token["metadata"]["evidence"], metadata=metadata)


def single_loss(rows):
    """One omitted window; later deltas are unusable until a checkpoint or repair."""
    next_checkpoint = None
    losses = []
    for row in reversed(rows):
        index = row["index"]
        losses.append({
            "omitted_window": index,
            "next_checkpoint": next_checkpoint,
            "windows_until_resync": None if next_checkpoint is None else next_checkpoint - index,
            "unusable_windows_including_loss": (len(rows) if next_checkpoint is None else next_checkpoint) - index,
            "retransmit_delta_bytes_with_retained_base": row["variants"]["delta"]["bytes"],
            "retransmit_full_bytes_without_base": row["variants"]["current"]["bytes"],
        })
        if row["checkpoint"]:
            next_checkpoint = index
    return list(reversed(losses))


def measure(path, checkpoint, *, work_events=False):
    totals, duplicates = Counter(), Counter()
    variants = ("current", "shared_evidence", "delta")
    summaries = {name: Counter() for name in variants}
    restored_bases = {}
    restored_context = {}
    previous = None
    prior_evidence = set()
    rows = []
    with path.open("rb") as stream:
        for line in stream:
            payload = line.rstrip(b"\r\n")
            token = load_json(payload)
            frame = unity_frame(token)
            if frame["index"] != len(rows):
                raise ValueError("Expected a contiguous archive starting at zero")
            detail = {name: len(encode(value)) for name, value in sections(token).items()}
            detail["wrapper_net"] = len(payload) - sum(detail.values())
            totals.update(detail)
            before = previous["snapshot"] if previous else {}
            for name in MAPS:
                duplicates[name] += len(encode({
                    key: value for key, value in frame["snapshot"][name].items()
                    if before.get(name, {}).get(key) == value
                })) - 2
            evidence = frame["snapshot"]["evidence"]
            duplicates["evidence_previously_in_snapshot"] += len(encode({
                eid: record for eid, record in evidence.items() if eid in prior_evidence
            })) - 2
            prior_evidence.update(evidence)
            base = None if (frame["index"] % checkpoint == 0
                            or (work_events and work_checkpoint(frame))) else previous
            context = {key: value for key, value in token["metadata"].items() if key not in FRAME_METADATA}
            row = {"index": frame["index"], "checkpoint": base is None, "sections": detail, "variants": {}}
            for name in variants:
                started = perf_counter_ns()
                if name == "current":
                    wire = payload
                else:
                    window = encode_window(frame, base, delta=name == "delta")
                    window["references"] = token["references"]
                    if base is None or restored_context.get(name) != context:
                        window["context"] = context
                    wire = encode(window)
                encode_ns = perf_counter_ns() - started
                started = perf_counter_ns()
                compressed = gzip.compress(wire, compresslevel=6, mtime=0)
                gzip_ns = perf_counter_ns() - started
                started = perf_counter_ns()
                unpacked = load_json(gzip.decompress(compressed))
                restored = (unity_frame(unpacked) if name == "current"
                            else decode_window(unpacked, restored_bases.get(name)))
                if name != "current":
                    if "context" in unpacked:
                        restored_context[name] = unpacked["context"]
                    restored_token = export_frame({"schema": TOKEN, "metadata": restored_context[name]},
                                                  restored, unpacked["references"])
                    if restored_token != token:
                        raise ValueError(f"{name} changed collaboration Token metadata or content")
                decode_ns = perf_counter_ns() - started
                if restored != frame:
                    raise ValueError(f"{name} changed the frame")
                restored_bases[name] = restored
                values = dict(bytes=len(wire), gzip_bytes=len(compressed), encode_ns=encode_ns,
                              gzip_ns=gzip_ns, gunzip_decode_ns=decode_ns)
                row["variants"][name] = values
                summaries[name].update(values)
            rows.append(row)
            previous = frame
    if not rows:
        raise ValueError("Empty receiver archive")
    return {"archive": str(path), "archive_sha256": sha256(path.read_bytes()).hexdigest(),
            "checkpoint_every_windows": checkpoint, "sections": totals, "repeated_entries_bytes": duplicates,
            "checkpoint_on_work_events": work_events,
            "totals": summaries, "windows": rows, "single_loss": single_loss(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint", type=int, default=10)
    parser.add_argument("--checkpoint-on-work-events", action="store_true")
    args = parser.parse_args()
    if args.checkpoint < 1:
        parser.error("--checkpoint must be positive")
    report = measure(args.archive, args.checkpoint, work_events=args.checkpoint_on_work_events)
    with args.output.open("xb") as stream:
        stream.write(encode(report))
    print(report["totals"])


if __name__ == "__main__":
    main()
