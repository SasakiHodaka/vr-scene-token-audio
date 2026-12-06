"""Compare local delivery policies without changing the collaboration v1 format."""

import argparse
import csv
from itertools import chain
from pathlib import Path
from time import perf_counter_ns

from scene_token_collaboration import SCHEMA, validate
from unity_observation_pipeline import encode, load_json


MODES = ("full", "delta", "reference", "hybrid")
CHECKPOINT = 5
DELIVERY_SCHEMA = "collaboration-evidence-delivery/1"


def merge(cache, rows):
    for identifier, row in rows.items():
        if cache.setdefault(identifier, row) != row:
            raise ValueError("Observation contents changed for an existing identity")


def evidence(token):
    return token["metadata"]["evidence"]


def delivered_wires(tokens, mode):
    sent = {}
    wires = []
    for token in tokens:
        observations = evidence(token)
        index = token["metadata"]["index"]
        current = {event["event_id"]: event for event in token["events"]}
        complete = mode == "full" or (mode == "hybrid" and index % CHECKPOINT == 0)
        if complete:
            wires.append(encode(token))
            merge(sent, observations)
            merge(sent, current)
            continue
        # A transmitted event also carries its observation. Deduplicate it in
        # the same window before accounting for the extra evidence payload.
        inline = {} if mode == "reference" else {
            key: row for key, row in observations.items() if key not in sent and key not in current
        }
        wires.append(encode(dict(token, schema=DELIVERY_SCHEMA,
                                 metadata=dict(token["metadata"], evidence=inline))))
        merge(sent, inline)
        merge(sent, current)
    return wires


def required(token):
    groups = chain(token["state"].values(), (token["relations"],))
    return {cell["evidence_id"] for group in groups for cell in group.values()}


def compare(mode, wires, source, store, transmitted, arrived):
    started = perf_counter_ns()
    cache = {}
    target = source["metadata"]["index"]
    missing = required(source)
    latest = -1
    for index in arrived:
        token = load_json(wires[index])
        merge(cache, evidence(token))
        merge(cache, {row["event_id"]: row for row in token["events"]})
        latest = max(latest, index)
        if index == target:
            # Evaluate at arrival, before late windows can seed the cache.
            cache = {key: row for key, row in cache.items()
                     if row["observed_at_s"] <= token["metadata"]["at_s"]}
            missing = required(token) - cache.keys()
            break
    else:
        raise ValueError("Target window was not delivered")
    request = response = b""
    fetch_started = perf_counter_ns()
    if missing:
        request = encode({"session_id": token["metadata"]["session_id"], "evidence_ids": sorted(missing)})
        response = encode({"evidence": {key: store[key] for key in sorted(missing)}})
        merge(cache, load_json(response)["evidence"])
    fetch_us = (perf_counter_ns() - fetch_started) / 1000 if missing else 0
    rebuilt = dict(token, schema=SCHEMA,
                   metadata=dict(token["metadata"], evidence={key: cache[key] for key in sorted(required(token))}))
    validate(rebuilt)
    primary = sum(len(wires[i]) for i in transmitted)
    return dict(
        mode=mode, index=target, latest_index=max(arrived), processed_index_at_target=latest,
        sent_windows=len(transmitted), received_before_target=arrived.index(target) + 1,
        target_bytes=len(wires[target]), primary_bytes=primary, request_bytes=len(request),
        response_bytes=len(response), total_bytes=primary + len(request) + len(response),
        roots=len(required(token)), missing_before_fetch=len(missing), roots_after_fetch=len(required(rebuilt)),
        exact_before_fetch=int(not missing and rebuilt == source), exact_after_fetch=int(rebuilt == source),
        local_fetch_us=fetch_us, local_receive_us=(perf_counter_ns() - started) / 1000,
        cache_json_bytes=len(encode(cache)),
    )


def scenarios(target):
    sent = list(range(target + 1))
    yield "full_prefix", None, sent, sent
    yield "join", None, [target], [target]
    for missing in range(1, target):
        yield "lost", missing, sent, [i for i in sent if i != missing]
    if target > 1:
        yield "reversed", None, sent, list(reversed(sent))


def run(root):
    audit, comparisons = [], []
    for dataset in ("automation", "archive"):
        paths = sorted((root / dataset).glob("*.json"), key=lambda p: int(p.stem))
        if not paths:
            raise ValueError(f"No v1 windows for {dataset}")
        raw = [path.read_bytes() for path in paths]
        tokens = [load_json(wire) for wire in raw]
        store, past_roots = {}, set()
        for index, (token, wire) in enumerate(zip(tokens, raw)):
            validate(token)
            if token["metadata"]["index"] != index or required(token) != evidence(token).keys():
                raise ValueError("Expected contiguous windows and a complete root dictionary")
            roots = evidence(token)
            current = {row["event_id"]: row for row in token["events"]}
            audit.append(dict(dataset=dataset, index=index, total_bytes=len(wire),
                              evidence_bytes=len(encode(roots)), roots=len(roots),
                              repeated_prior=len(roots.keys() & past_roots),
                              repeated_in_events=len(roots.keys() & current.keys())))
            past_roots.update(roots)
            merge(store, roots)
            merge(store, current)
        for mode in MODES:
            started = perf_counter_ns()
            wires = delivered_wires(tokens, mode)
            encoding_us = (perf_counter_ns() - started) / 1000
            if mode == "full" and wires != raw:
                raise ValueError("Full delivery does not match saved v1 byte for byte")
            for target, token in enumerate(tokens):
                for case, lost, transmitted, arrived in scenarios(target):
                    result = compare(mode, wires, token, store, transmitted, arrived)
                    comparisons.append(dict(dataset=dataset, scenario=case, lost=lost,
                                            stream_encoding_us=encoding_us, **result))
    return audit, comparisons


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Directory containing automation and archive v1 Token folders")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit, comparisons = run(args.root)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "audit.csv", audit)
    write_csv(args.output / "comparisons.csv", comparisons)
    print(f"{len(audit)} windows, {len(comparisons)} delivery comparisons")


if __name__ == "__main__":
    main()
