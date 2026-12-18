"""Cross the same causal history selection with flat SQLite rows and v1 event windows."""

import argparse
from contextlib import closing
import gzip
from hashlib import sha256
from math import ceil
from pathlib import Path
import sqlite3
from time import perf_counter_ns

from evaluate_scene_token_retrieval import causal_inputs, select_history
from evaluate_scene_token_semantics import evaluate
from scene_token_composition_view import project
from unity_observation_pipeline import deliver, encode, load_json, produce, read_observations


def raw_rows(index, ids):
    placeholders = ",".join("?" for _ in ids)
    return [load_json(data) for (data,) in index.execute(
        f"SELECT body FROM observation WHERE id IN ({placeholders}) ORDER BY sequence", ids)]


def compare(records, requests, labels, config, capacity):
    results = []
    elapsed = perf_counter_ns()
    with closing(sqlite3.connect(":memory:")) as index:
        index.execute("CREATE TABLE observation (sequence INTEGER NOT NULL, id TEXT PRIMARY KEY, body BLOB NOT NULL)")
        index.executemany("INSERT INTO observation VALUES (?, ?, ?)",
                          ((row["sequence"], row["event_id"], encode(row)) for row in records))
        build_ns = perf_counter_ns() - elapsed
        for request in requests:
            key = request["speaker_id"], request["utterance_id"]
            label = labels[key]
            prefix, history, common, transcript, end = causal_inputs(records, request)
            started = perf_counter_ns()
            packet = produce(prefix, config)
            at = ceil(end["observed_at_s"])
            full = deliver(packet, "F", at)
            base = project(full, set())
            token_prepare_ns = perf_counter_ns() - started
            required = [set(group) for group in label["required_root_groups"]]
            for selection in ("unrestricted_archive", "world_query"):
                started = perf_counter_ns()
                selected = select_history(history, request, selection, packet, at, end["observed_at_s"])
                select_ns = perf_counter_ns() - started
                ids = {row["event_id"] for row in [*selected, *common]}
                expected = sorted([*selected, *common], key=lambda row: row["sequence"])
                condition = {"id": selection, "kinds": sorted({row["kind"] for row in [*expected, transcript]})}
                for layout in ("sqlite_rows", "token_event_windows"):
                    started = perf_counter_ns()
                    if layout == "sqlite_rows":
                        payload = {"metadata": full["metadata"], "transcript": transcript,
                                   "observations": raw_rows(index, sorted(ids))}
                    else:
                        payload = {"transcript": transcript, "token": {**base, "tokens": [
                            {**frame, "events": [row for row in original["events"] if row["event_id"] in ids]}
                            for frame, original in zip(base["tokens"], full["tokens"], strict=True)]}}
                    wire = encode(payload)
                    encode_ns = perf_counter_ns() - started
                    started = perf_counter_ns()
                    decoded = load_json(wire)
                    replay = (decoded["observations"] if layout == "sqlite_rows" else
                              [row for frame in decoded["token"]["tokens"] for row in frame["events"]])
                    if replay != expected or decoded["transcript"] != transcript:
                        raise ValueError("Representations must contain the same causal observations in the same order")
                    decode_ns = perf_counter_ns() - started
                    scoring = evaluate([*replay, decoded["transcript"]], [label], condition)
                    visible_ids = ids | {transcript["event_id"]}
                    results.append({"question": key[1], "selection": selection, "layout": layout,
                                    "observations": len(replay) + 1,
                                    "groups_present": sum(bool(group & visible_ids) for group in required),
                                    "groups_required": len(required), "json_bytes": len(wire),
                                    "gzip_bytes": len(gzip.compress(wire, compresslevel=6, mtime=0)),
                                    "fits_equal_serialized_byte_budget": len(wire) <= capacity,
                                    "selection_ns": select_ns, "encode_ns": encode_ns, "restore_ns": decode_ns,
                                    "token_prepare_ns_shared": token_prepare_ns,
                                    "rules_scoring_ns": scoring["elapsed_ns"], "rules_score": scoring["scores"][0]})
    return {"rows": results, "sender_sqlite_index_build_ns": build_ns, "serialized_byte_budget": capacity}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--capacity", type=int, default=4096)
    args = parser.parse_args()
    if args.capacity < 1:
        parser.error("capacity must be positive")
    paths = {name: args.fixture / file for name, file in {"records": "observations.jsonl", "requests": "requests.json",
                                                        "labels": "labels.json", "config": "config.json"}.items()}
    labels = {(row["speaker_id"], row["utterance_id"]): row for row in load_json(paths["labels"].read_bytes())}
    report = compare(read_observations(paths["records"]), load_json(paths["requests"].read_bytes()), labels,
                     load_json(paths["config"].read_bytes()), args.capacity)
    report["inputs"] = {name: sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
