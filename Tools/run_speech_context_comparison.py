"""Compare event-time speech context on one capture clock."""
import argparse
import copy
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from relation_scene_token import select
from run_unity_representation_comparison import state_only, write_csv
from unity_observation_pipeline import encode, key, load_json, produce, read_observations, speech_part


def context(snapshot, at, query):
    if snapshot["observation_gap"]:
        return None, []
    utterance = query["utterance"]
    target = select(snapshot, "refers_to", utterance, at)
    ids = target["evidence_ids"]
    if query["kind"] == "target":
        return target["value"], ids
    if query["kind"] == "phase":
        cell = snapshot["process_states"].get(target["value"])
        return (cell["value"], ids + [cell["evidence_id"]]) if cell else (None, ids)
    part = speech_part(snapshot, utterance, at)
    ids = sorted(set(ids + part["evidence_ids"]))
    cell = snapshot["state_end"].get(key("object", part["value"], "position"))
    if part["status"] != "known" or cell is None:
        return None, ids
    return {"part": part["value"], "position": cell["value"]}, ids + [cell["evidence_id"]]


def compare(rows, config, queries, repeats):
    packet = produce(rows, config)
    modes = {
        "raw_log": b"\n".join(encode(row) for row in rows) + b"\n",
        "state_only": encode(state_only(packet)),
        "scene_token": encode(packet),
        "indexed_log": encode({str(row["sequence"]): row for row in rows}),
    }
    answers = []
    for mode, wire in modes.items():
        for query in queries:
            durations = []
            for _ in range(repeats):
                started = perf_counter()
                seq = query["sequence"]
                if mode == "state_only":
                    value, ids, trace = None, [], False
                else:
                    if mode == "raw_log":
                        prefix = [row for line in wire.splitlines() if (row := load_json(line))["sequence"] <= seq]
                    elif mode == "indexed_log":
                        index = load_json(wire)
                        prefix = [index[str(index_id)] for index_id in range(1, seq + 1)]
                    else:
                        saved = load_json(wire)
                        prefix = [row for token in saved["tokens"] for row in token["events"] if row["sequence"] <= seq]
                    # All full-information modes use the same reducer at the
                    # same observation cutoff, including within a Token window.
                    at = prefix[-1]["observed_at_s"]
                    snapshot = produce(prefix, config)["tokens"][-1]["snapshot"]
                    value, ids = context(snapshot, at, query)
                    trace = bool(ids) and set(ids) <= {row["event_id"] for row in prefix}
                durations.append((perf_counter() - started) * 1000)
            expected = query["expected"]
            answers.append(dict(
                case=query["id"], mode=mode, cutoff_sequence=seq,
                expected=json.dumps(expected), actual=json.dumps(value), correct=int(value == expected),
                held=int(value is None), appropriate_hold=int(value is None and expected is None),
                expected_unknown=int(expected is None),
                traceable=int(trace), evidence_ids="|".join(ids),
                artifact_bytes=len(wire), median_ms=median(durations),
            ))
    return answers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("observations", "config", "scenarios", "output"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    source = read_observations(args.observations)
    config = load_json(args.config.read_bytes())
    answers = []
    for scenario in load_json(args.scenarios.read_bytes()):
        rows = copy.deepcopy(source)
        for fields in scenario["insert_before_session_end"]:
            marker = rows[-1]
            rows.insert(-1, dict(marker, **fields))
        for seq, row in enumerate(rows, 1):
            row["sequence"] = seq
        answers.extend(compare(rows, config, scenario["queries"], 30))
    write_csv(args.output, answers)


if __name__ == "__main__":
    main()
