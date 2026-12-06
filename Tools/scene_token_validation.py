"""Independent-query validation and equal-information representation controls.

Only this evaluator reads answers. Producers accept observations and sample times.
Full snapshots retain last-event provenance so history is not withheld from B0.
"""
import argparse
import copy
import hashlib
import math
import platform
import statistics
import time
from pathlib import Path

from offline_scene_token import (CONDITIONS, answer, encode, entity, equal, evaluate,
                                 generate, load_json, restore, validate)

FORMATS = ("scene_token", "event_log", "full_state")
TASKS = {"completion_confirmed", "latest_grab_failed", "part_matches_plan",
         "repeated_grab_attempt", "resumed_after_pause", "attachment_matches_plan", "speech_active"}


def schedule(document, interval):
    if not isinstance(interval, (int, float)) or isinstance(interval, bool) or not math.isfinite(interval) or interval <= 0:
        raise ValueError("Positive sample interval required")
    end = max((e["observed_at_s"] for e in document["events"]), default=0)
    if end/interval > 10000:
        raise ValueError("Too many sample frames")
    # Mandatory event checkpoints prevent transient events being denied to snapshots.
    return sorted({e["observed_at_s"] for e in document["events"]} |
                  {i*interval for i in range(math.floor(end/interval)+1)})


def produce(document, condition, representation, sample_times):
    if representation == "scene_token":
        return generate(document, condition)
    if representation == "event_log":
        # Intentionally unrestricted baseline: current AVSP is already an event log.
        validate(document)
        doc = copy.deepcopy(document)
        doc["events"] = [e for e in doc["events"] if e["domain"] in CONDITIONS[condition]]
        return {"condition": condition, "observations": doc}
    if representation != "full_state":
        raise ValueError("Invalid representation")
    projected = generate(document, condition)["observations"]
    state, snapshots, index = {}, [], 0
    events = projected["events"]
    # Also handle equal observed times by emitting each intermediate state.
    def capture(at):
        snapshots.append({"at_s": at, "entities": copy.deepcopy(list(state.values()))})
    for at in sample_times:
        emitted = False
        while index < len(events) and events[index]["observed_at_s"] <= at:
            e = events[index]
            key = (e["domain"], entity(e))
            record = state.setdefault(key, {"domain": e["domain"], "entity": entity(e), "facts": {}})
            record["facts"].update(copy.deepcopy(e["facts"]))
            record["last_event"] = {k: v for k, v in e.items() if k != "facts"}
            record["last_event"]["changed_fields"] = sorted(e["facts"])
            capture(e["observed_at_s"])
            emitted = True
            index += 1
        if not emitted or snapshots[-1]["at_s"] != at:
            capture(at)
    if index != len(events):
        raise ValueError("Sample schedule does not cover input")
    return {"condition": condition, "metadata": {k: v for k, v in projected.items() if k != "events"},
            "snapshots": snapshots}


def receive(wire, representation):
    if representation in ("scene_token", "event_log"):
        return restore(wire)
    if representation != "full_state":
        raise ValueError("Invalid representation")
    payload = load_json(wire)
    if set(payload) != {"condition", "metadata", "snapshots"} or payload["condition"] not in CONDITIONS:
        raise ValueError("Invalid full-state envelope")
    events, last_at = {}, -1
    for snapshot in payload["snapshots"]:
        at = snapshot["at_s"]
        if type(at) not in (int, float) or not math.isfinite(at) or at < last_at:
            raise ValueError("Invalid snapshot time")
        last_at = at
        keys = set()
        for record in snapshot["entities"]:
            meta = copy.deepcopy(record["last_event"])
            fields = meta.pop("changed_fields")
            e = {**meta, "facts": {k: record["facts"][k] for k in fields}}
            key = (record["domain"], record["entity"])
            if key in keys or e["domain"] != key[0] or entity(e) != key[1] or e["observed_at_s"] > at:
                raise ValueError("Invalid snapshot entity")
            keys.add(key)
            old = events.setdefault(e["event_id"], e)
            if old != e:
                raise ValueError("Conflicting snapshot event")
    doc = {**payload["metadata"], "events": sorted(events.values(), key=lambda e: e["sequence"])}
    validate(doc)
    if any(e["domain"] not in CONDITIONS[payload["condition"]] for e in doc["events"]):
        raise ValueError("Snapshot leaks excluded domain")
    return doc


def work_answer(document, reference):
    """Fixed, shared decision rules; None means insufficient observations."""
    events = [e for e in document["events"] if e["sequence"] <= reference["at_sequence"]]
    args, kind = reference["args"], reference["kind"]
    if kind == "speech_active":
        return answer(document, dict(at_sequence=reference["at_sequence"], domain="audio",
                                    entity=args["speaker_id"]+"/"+args["utterance_id"], field="speaking"))
    operations = [e for e in events if e["domain"] == "operation"]
    process = [e for e in events if e["domain"] == "process" and e["facts"]["process_id"] == args.get("process_id")]
    if kind == "completion_confirmed":
        states = [e["facts"]["state"] for e in process if "state" in e["facts"]]
        return states[-1] == "completed" if states and states[-1] is not None else None
    if kind == "latest_grab_failed":
        relevant = [e for e in operations if e["facts"]["object_id"] == args["object_id"]
                    and e["facts"].get("event") in ("grab", "grab_failed")]
        return relevant[-1]["facts"]["event"] == "grab_failed" if relevant else None
    if kind == "part_matches_plan":
        grabs = [e for e in operations if e["facts"].get("event") == "grab"]
        return grabs[-1]["facts"]["object_id"] == args["planned_object_id"] if grabs else None
    if kind == "repeated_grab_attempt":
        relevant = [e for e in operations if e["facts"]["object_id"] == args["object_id"]
                    and e["facts"].get("event") in ("grab", "grab_failed")]
        return len(relevant) > 1 if relevant else None
    if kind == "resumed_after_pause":
        states = [e["facts"]["state"] for e in process if "state" in e["facts"]]
        if not states:
            return None
        return any(a == "paused" and b == "started" for a, b in zip(states, states[1:]))
    if kind == "attachment_matches_plan":
        relevant = [e for e in operations if e["facts"]["object_id"] == args["object_id"]
                    and e["facts"].get("event") in ("attach", "detach")]
        if not relevant:
            return None
        last = relevant[-1]["facts"]
        if last["event"] == "detach":
            return False
        return last["target_id"] == args["planned_target_id"] if last.get("target_id") is not None else None
    raise ValueError("Unknown task")


def score(actual, expected):
    known = [(a, b) for a, b in zip(actual, expected) if b is not None]
    hits = sum(equal(a, b) for a, b in known)
    answered = sum(a is not None for a, _ in known)
    return {"correct": hits, "total": len(known), "accuracy": hits/len(known) if known else None,
            "answered": answered, "coverage": answered/len(known) if known else None,
            "selective_accuracy": hits/answered if answered else None,
            "unknown_expected": len(expected)-len(known),
            "unsupported_claims": sum(a is not None for a, b in zip(actual, expected) if b is None)}


def load_truth(path, document):
    truth = load_json(path.read_text(encoding="utf-8-sig"))
    if truth["session_id"] != document["session_id"] or truth["provenance"] != document["provenance"]:
        raise ValueError("Truth identity/provenance mismatch")
    if truth["annotation_status"] not in ("author_draft", "independently_reviewed"):
        raise ValueError("Annotation status required")
    if truth["annotation_status"] == "independently_reviewed" and not truth.get("review_evidence"):
        raise ValueError("Independent review evidence required")
    ids = set()
    for q in truth["tasks"]:
        if set(q) != {"query_id", "at_sequence", "kind", "args", "expected", "rationale"} or q["kind"] not in TASKS:
            raise ValueError("Invalid task")
        if not isinstance(q["query_id"], str) or not q["query_id"] or q["query_id"] in ids:
            raise ValueError("Invalid/duplicate task ID")
        if type(q["at_sequence"]) is not int or q["at_sequence"] < 1 or type(q["expected"]) not in (bool, type(None)):
            raise ValueError("Invalid task checkpoint/answer")
        if not isinstance(q["rationale"], str) or not q["rationale"].strip():
            raise ValueError("Task rationale required")
        required = {"completion_confirmed": {"process_id"}, "latest_grab_failed": {"object_id"},
                    "part_matches_plan": {"planned_object_id"}, "repeated_grab_attempt": {"object_id"},
                    "resumed_after_pause": {"process_id"}, "attachment_matches_plan": {"object_id", "planned_target_id"},
                    "speech_active": {"speaker_id", "utterance_id"}}[q["kind"]]
        if set(q["args"]) != required or any(not isinstance(v, str) or not v.strip() for v in q["args"].values()):
            raise ValueError("Invalid public task arguments")
        ids.add(q["query_id"])
    if not ids:
        raise ValueError("Tasks required")
    return truth


def benchmark(document, truth, interval=1., repeats=20):
    validate(document)
    if type(repeats) is not int or not 1 <= repeats <= 1000:
        raise ValueError("Invalid repetitions")
    times = schedule(document, interval)
    # Expected/rationale never cross the receiver API boundary.
    references = [{k: q[k] for k in ("at_sequence", "kind", "args")} for q in truth["tasks"]]
    rows, wires, decoded, actuals = {}, {}, {}, {}
    variants = [(c, r) for c in CONDITIONS for r in FORMATS]
    for repeat in range(-3, repeats):
        for condition, representation in (variants if repeat % 2 == 0 else list(reversed(variants))):
            key = condition + "/" + representation
            t0 = time.perf_counter_ns()
            payload = produce(document, condition, representation, times)
            t1 = time.perf_counter_ns()
            wire = encode(payload)
            t2 = time.perf_counter_ns()
            restored = receive(wire, representation)
            t3 = time.perf_counter_ns()
            actual = [work_answer(restored, q) for q in references]
            t4 = time.perf_counter_ns()
            if repeat >= 0:
                rows.setdefault(key, []).append([(t1-t0)/1e6, (t2-t1)/1e6, (t3-t2)/1e6, (t4-t3)/1e6, (t4-t0)/1e6])
            wires[key], decoded[key], actuals[key] = wire, restored, actual
    result = {"provenance": document["provenance"], "session_id": document["session_id"],
              "annotation_status": truth["annotation_status"], "sample_interval_s": interval,
              "sample_schedule_count": len(times), "repeats": repeats, "warmups": 3,
              "variants": {}}
    for condition, representation in variants:
        key = condition + "/" + representation
        expected_projection = generate(document, condition)["observations"]
        expected = [q["expected"] for q in truth["tasks"]]
        stats = score(actuals[key], expected)
        stats["tasks_by_kind"] = {kind: score(
            [a for a, q in zip(actuals[key], truth["tasks"]) if q["kind"] == kind],
            [q["expected"] for q in truth["tasks"] if q["kind"] == kind]) for kind in sorted(TASKS)}
        stats.update(payload_bytes_utf8=len(wires[key]),
                     projected_roundtrip_exact=decoded[key] == expected_projection,
                     answers=[{"query_id": q["query_id"], "actual": a, "expected": q["expected"]}
                              for q, a in zip(truth["tasks"], actuals[key])],
                     timing_samples_ms=rows[key],
                     timing_ms={name: {"median": statistics.median(row[j] for row in rows[key]),
                                       "p95": sorted(row[j] for row in rows[key])[math.ceil(.95*repeats)-1]}
                                for j, name in enumerate(("generate_validate", "encode", "decode_validate", "query", "total"))})
        result["variants"][key] = stats
    result["event_log_wire_identical"] = all(wires[c+"/scene_token"] == wires[c+"/event_log"] for c in CONDITIONS)
    result["representations_agree"] = all(actuals[c+"/scene_token"] == actuals[c+"/event_log"] == actuals[c+"/full_state"] for c in CONDITIONS)
    return result, wires


def run_suite(suite_path, output, repeats=20, interval=1.):
    suite_path, output = Path(suite_path).resolve(), Path(output).resolve()
    manifest = load_json(suite_path.read_text(encoding="utf-8-sig"))
    if manifest["suite_version"] != "avsp-validation/1" or not manifest["cases"]:
        raise ValueError("Invalid suite")
    if output.exists():
        raise FileExistsError(output)
    cases, file_hashes, pending = [], {}, []
    identities = set()
    for case in manifest["cases"]:
        paths = [suite_path.parent / case[k] for k in ("observations", "truth")]
        if any(output == p.resolve() or output in p.resolve().parents for p in paths+[suite_path]):
            raise ValueError("Output may not contain source files")
        doc = validate(load_json(paths[0].read_text(encoding="utf-8-sig")))
        truth = load_truth(paths[1], doc)
        if doc["session_id"] in identities:
            raise ValueError("Duplicate suite session")
        identities.add(doc["session_id"])
        if doc["provenance"] != "synthetic":
            raise ValueError("This development suite must be synthetic; measured runs remain separate")
        result, wires = benchmark(doc, truth, interval, repeats)
        structural, _ = evaluate(doc, truth["state_queries"], repeats=1, warmups=0)
        result["state_reconstruction"] = {c: {k: row[k] for k in (
            "within_condition_state_accuracy", "shared_audio_spatial_state_accuracy",
            "required_correct", "required_total", "unsupported_domain_known_queries")}
            for c, row in structural["conditions"].items()}
        cases.append(result)
        pending.append((doc["session_id"], wires))
        for path in paths:
            file_hashes[str(path.relative_to(suite_path.parent))] = hashlib.sha256(path.read_bytes()).hexdigest()
    summary = {}
    for key in cases[0]["variants"]:
        group = [c["variants"][key] for c in cases]
        total, correct, answered = [sum(g[k] for g in group) for k in ("total", "correct", "answered")]
        summary[key] = {"correct": correct, "total": total, "accuracy": correct/total if total else None,
                        "answered": answered, "coverage": answered/total if total else None,
                        "selective_accuracy": correct/answered if answered else None,
                        "payload_bytes_utf8": sum(g["payload_bytes_utf8"] for g in group),
                        "macro_scenario_accuracy": statistics.mean(g["accuracy"] for g in group if g["accuracy"] is not None),
                        "mean_scenario_total_ms_median": statistics.mean(g["timing_ms"]["total"]["median"] for g in group),
                        "all_projected_roundtrips_exact": all(g["projected_roundtrip_exact"] for g in group)}
    state_summary = {}
    for condition in CONDITIONS:
        state_summary[condition] = {}
        for metric in ("within_condition_state_accuracy", "shared_audio_spatial_state_accuracy"):
            entries = [c["state_reconstruction"][condition][metric] for c in cases]
            hits, total = [sum(row[k] for row in entries) for k in ("correct", "total")]
            state_summary[condition][metric] = {"correct": hits, "total": total,
                                                 "accuracy": hits/total if total else None}
    incremental = {}
    for left, right in (("C1", "C2"), ("C2", "C3")):
        before, after = summary[left+"/scene_token"], summary[right+"/scene_token"]
        added = after["correct"]-before["correct"]
        cost = after["payload_bytes_utf8"]-before["payload_bytes_utf8"]
        incremental[left+"_to_"+right] = {"additional_correct_tasks": added, "additional_bytes": cost,
                                           "bytes_per_additional_correct_task": cost/added if added > 0 else None}
    report = {"suite_version": manifest["suite_version"], "provenance": "synthetic", "platform": platform.platform(),
              "python": platform.python_version(), "source_sha256": file_hashes,
              "manifest_sha256": hashlib.sha256(suite_path.read_bytes()).hexdigest(),
              "independent_human_validation_completed": False,
              "research_effect_demonstrated": False, "cases": cases, "summary": summary,
              "state_reconstruction_summary": state_summary, "incremental_information_cost": incremental}
    output.mkdir(parents=True)
    for session, wires in pending:
        # Source IDs are not used as paths.
        prefix = str(next(i for i, c in enumerate(cases) if c["session_id"] == session))
        folder = output / prefix
        folder.mkdir()
        for key, wire in wires.items():
            (folder / (key.replace("/", "-")+".json")).write_bytes(wire)
            (folder / (key.replace("/", "-")+"-restored.json")).write_bytes(encode(receive(wire, key.split("/")[1])))
    (output / "report.json").write_bytes(encode(report))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=20)
    p.add_argument("--sample-interval", type=float, default=1.)
    args = p.parse_args()
    result = run_suite(args.suite, args.output, args.repeats, args.sample_interval)
    print(encode(result["summary"]).decode("utf-8"))
