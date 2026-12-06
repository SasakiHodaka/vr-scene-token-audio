"""Compare raw replay, sequence-indexed observations, snapshots and Scene Token."""
import argparse
import copy
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import tracemalloc

from scene_token_composition_view import project, state_field
from unity_observation_pipeline import Receiver, deliver, encode, key, load_json, produce, read_observations


def state_only(packet):
    projected = copy.deepcopy(packet)
    for token in projected["tokens"]:
        snapshot = token["snapshot"]
        roots = {cell["evidence_id"] for cell in snapshot["state_end"].values()}
        snapshot["evidence"] = {key: value for key, value in snapshot["evidence"].items() if key in roots}
        snapshot["relations"] = {}
        token["events"] = []
    return projected


def measured(action, repeats):
    durations = []
    for _ in range(repeats):
        start = perf_counter()
        output = action()
        durations.append((perf_counter() - start) * 1000)
    return output, median(durations)


def indexed_observations(records):
    return {str(record["sequence"]): record for record in records}


def restore_index(wire, config):
    index = load_json(wire)
    return produce([index[str(sequence)] for sequence in range(1, len(index) + 1)], config)


def purpose_fields(query):
    kind = query["kind"]
    if kind == "state":
        field = state_field(key(query["domain"], query["entity"], query["field"]))
        if field:
            return {field}
    if kind in {"history", "count", "reattachments"}:
        return {"operation", "history"}
    if kind == "attachment_count":
        return {"work"}
    if kind in {"target", "speech_part", "assigned", "relevant"}:
        return {"relations", "work"}
    if kind == "speech_context":
        return {"speech", "relations", "operation", "work", "history"}
    raise ValueError(f"No declared purpose projection for {query}")


def boundary_for(packet, question):
    return len(packet["tokens"]) - 1 if question["at_s"] == "final" else question["at_s"]


def project_batch(packet, questions):
    fields_by_boundary = {}
    for question in questions:
        boundary = boundary_for(packet, question)
        fields_by_boundary.setdefault(boundary, set()).update(purpose_fields(question["query"]))
    return {str(boundary): project(deliver(packet, "F", boundary), fields)
            for boundary, fields in fields_by_boundary.items()}


def evaluate(source, config, questions, repeats, *, purpose=False, batches=1, memory=False):
    raw = source.read_bytes()
    records = read_observations(source)
    builders = {
        "raw_log": lambda: raw,
        "indexed_log": lambda: encode(indexed_observations(records)),
        "state_only": lambda: encode(state_only(produce(records, config))),
        "scene_token": lambda: encode(produce(records, config)),
    }
    if purpose:
        builders["purpose_token"] = lambda: encode(project_batch(produce(records, config), questions))
    rows, summaries = [], []
    for mode, build in builders.items():
        wire, construction_ms = measured(build, repeats)

        def restore(payload):
            if mode == "raw_log":
                return produce([load_json(line) for line in payload.splitlines() if line.strip()], config)
            if mode == "indexed_log":
                return restore_index(payload, config)
            return load_json(payload)

        def answer_all(restored, receivers=None):
            answers = []
            if receivers is None:
                receivers = {}
            for question in questions:
                query = question["query"]
                if mode == "state_only" and query["kind"] not in ("state",):
                    answers.append({"status": "unavailable", "value": None, "evidence_ids": [], "trace_complete": None})
                    continue
                if mode == "purpose_token":
                    boundary = max(map(int, restored)) if question["at_s"] == "final" else question["at_s"]
                else:
                    boundary = boundary_for(restored, question)
                if boundary not in receivers:
                    delivery = restored[str(boundary)] if mode == "purpose_token" else deliver(restored, "F", boundary)
                    receivers[boundary] = Receiver(encode(delivery))
                answers.append(receivers[boundary].query(query))
            return answers

        restored, restore_ms = measured(lambda: restore(wire), repeats)
        answers, query_ms = measured(lambda: answer_all(restored), repeats)
        end_to_end, total_ms = measured(lambda: answer_all(restore(build())), repeats)
        if end_to_end != answers:
            raise ValueError(f"Non-repeatable answers for {mode}")

        def repeated_batches():
            restored = restore(build())
            receivers = {}
            for _ in range(batches):
                actual = answer_all(restored, receivers)
            return actual

        _, cumulative_ms = measured(repeated_batches, repeats)
        peak = None
        if memory:
            tracemalloc.start()
            try:
                repeated_batches()
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        mode_rows = []
        for question, actual in zip(questions, answers, strict=True):
            expected = question["expected"]
            correct = all(expected[key] == actual[key] for key in ("status", "value"))
            ids = actual["evidence_ids"]
            mode_rows.append({
                "mode": mode, "question": question["id"], "expected_status": expected["status"],
                "actual_status": actual["status"], "expected_value": json.dumps(expected["value"]),
                "actual_value": json.dumps(actual["value"]), "correct": int(correct),
                "false_assertion": int(actual["status"] == "known" and not correct),
                "evidence_ids": "|".join(ids), "traceable": int(bool(ids) and actual["trace_complete"] is True),
            })
        rows.extend(mode_rows)
        known = [row for row in mode_rows if row["expected_status"] == "known"]
        summaries.append({
            "mode": mode, "correct": sum(row["correct"] for row in mode_rows),
            "questions": len(mode_rows), "known_recovered": sum(row["correct"] for row in known),
            "known_expected": len(known), "known_traceable": sum(row["correct"] and row["traceable"] for row in known),
            "false_assertions": sum(row["false_assertion"] for row in mode_rows),
            "held": sum(row["actual_status"] != "known" for row in mode_rows),
            "artifact_bytes": len(wire), "construction_median_ms": construction_ms,
            "gzip_bytes": len(gzip.compress(wire, compresslevel=6, mtime=0)),
            "restore_median_ms": restore_ms, "query_batch_median_ms": query_ms,
            "total_batch_median_ms": total_ms,
            "cumulative_batches": batches, "cumulative_median_ms": cumulative_ms,
            "traced_peak_python_bytes": peak,
        })
    return rows, summaries


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "config", "questions", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--purpose", action="store_true", help="Include request-selected Token delivery")
    parser.add_argument("--batches", type=int, default=1, help="Number of query batches sharing one restore")
    parser.add_argument("--memory", action="store_true", help="Measure traced Python allocation peak separately")
    args = parser.parse_args()
    if args.repeats < 1 or args.batches < 1:
        parser.error("--repeats and --batches must be positive")
    config = load_json(args.config.read_bytes())
    questions = load_json(args.questions.read_bytes())["questions"]
    rows, summaries = evaluate(args.observations, config, questions, args.repeats, purpose=args.purpose,
                               batches=args.batches, memory=args.memory)
    args.output.mkdir(parents=True)
    write_csv(args.output / "answers.csv", rows)
    write_csv(args.output / "summary.csv", summaries)
    (args.output / "protocol.json").write_bytes(encode({
        "repeats": args.repeats, "delivery": "full local artifacts",
        "config_bytes": args.config.stat().st_size, "external_history": "not used",
        "inputs": {name: {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}
                   for name, path in (("observations", args.observations), ("config", args.config),
                                      ("questions", args.questions))},
        "known_traceable_denominator": "all expected-known questions",
        "timing_scope": "in memory; shared source read and validation excluded; total measured in a single pass",
        "index_scope": "sequence index; full replay to materialize receiver state; no query-specific index",
        "compression_scope": "gzip level 6, artifact only; no network measurement",
        "purpose_scope": ("union of requested fields per boundary; expectations used only after restore"
                          if args.purpose else None),
        "reuse_scope": "one build and restore; receiver at each requested boundary reused across batches",
        "memory_scope": ("tracemalloc Python allocations during cumulative path; not process RSS"
                         if args.memory else None),
    }))
    for summary in summaries:
        print(summary)


if __name__ == "__main__":
    main()
