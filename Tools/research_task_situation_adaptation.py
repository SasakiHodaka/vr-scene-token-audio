"""Evaluate query-blind situation-based Scene Token selection and fallback retrieval."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import situation_token_policy as policy
import placement_study as study

DATA = ROOT / "docs/fixtures/situation-adaptation-holdout-v1"
MODES = ("A_full", "B_summary", "C_on_demand", "D_query_known", "E_situation", "F_situation_fetch")
QUERIES = ("last", "second")


def operations(case: dict) -> list[dict]:
    return sorted((event for event in case["events"] if event.get("kind") == "operation"),
                  key=lambda event: event["t"])


def wire(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def token(case: dict, layout: str, selected_records: list[dict] | None = None) -> dict:
    ops = operations(case)
    if len(ops) < 2:
        raise ValueError(f"case {case['id']} needs at least two operations")
    gaps = [b["t"] - a["t"] for a, b in zip(ops, ops[1:])]
    result = {"id": case["id"], "task": case["task"],
              "current_target": ops[-1]["target"],
              "history_summary": {"first_target": ops[0]["target"],
                                  "last_target": ops[-1]["target"],
                                  "max_gap_seconds": max(gaps, default=0)}}
    if layout == "full":
        result["event_history"] = case["events"]
    elif layout == "selected":
        # Keep the minimal order spine so a missing second-operation target never
        # forces a follow-up request; details remain incident-scoped below.
        result["operation_target_order"] = [event.get("target") for event in ops]
        result["selected_history"] = (selected_records if selected_records is not None
                                       else policy.select_detail_records(case["events"]))
    elif layout != "summary":
        raise ValueError(layout)
    return result


def retrieve_second(case: dict) -> tuple[str, int]:
    request = wire({"id": case["id"], "retrieve": "operation", "index": 1})
    event = operations(case)[1]
    response = wire({"id": case["id"], "operation": event})
    decoded = json.loads(response)
    if decoded["id"] != case["id"] or decoded["operation"] != event:
        raise ValueError("retrieved event validation failed")
    return event["target"], len(request) + len(response)


def run_query(case: dict, field: str, mode: str, selected: str,
              availability: str = "available",
              selected_records: list[dict] | None = None) -> dict:
    start = perf_counter_ns()
    query_size = len(wire({"id": case["id"], "field": field}))
    if mode == "A_full":
        layout = "full"
    elif mode in {"B_summary", "C_on_demand", "F_situation_fetch", "F2_item_fetch"}:
        layout = selected
    elif mode == "D_query_known":
        layout = "full" if field == "second" else "summary"
    elif mode == "E_situation":
        layout = selected
    else:
        raise ValueError(mode)
    packed = wire(token(case, layout, selected_records))
    decoded = json.loads(packed)
    if field == "last":
        predicted = decoded["history_summary"]["last_target"]
    elif "event_history" in decoded:
        full_operations = [event for event in decoded["event_history"]
                           if event.get("kind") == "operation"]
        predicted = full_operations[1]["target"]
    elif len(decoded.get("operation_target_order", [])) > 1:
        predicted = decoded["operation_target_order"][1]
    elif any(record.get("sequence") == 1 for record in decoded.get("selected_history", [])):
        predicted = next(record["target"] for record in decoded["selected_history"]
                         if record.get("sequence") == 1)
    else:
        predicted = None
    retrieval_requests = successful = extra_rtts = 0
    payload_bytes = len(packed)
    may_fetch = mode == "C_on_demand" and field == "second"
    may_fetch = may_fetch or (mode == "F_situation_fetch" and field == "second" and predicted is None)
    may_fetch = may_fetch or (mode == "F2_item_fetch" and field == "second" and predicted is None)
    if may_fetch:
        retrieval_requests = 1
        extra_rtts = 1
        if availability == "available":
            predicted, extra_bytes = retrieve_second(case)
            payload_bytes += extra_bytes
            successful = 1
        elif availability == "unavailable":
            payload_bytes += len(wire({"id": case["id"], "retrieve": "operation", "index": 1}))
            predicted = None
        elif availability == "late":
            _, extra_bytes = retrieve_second(case)
            payload_bytes += extra_bytes
            extra_rtts = 2
            predicted = None
        else:
            raise ValueError(availability)
    elapsed_us = (perf_counter_ns() - start) / 1000
    return {"predicted": predicted, "bytes": query_size + payload_bytes,
            "retrieval_requests": retrieval_requests, "successful_retrievals": successful,
            "extra_round_trips": extra_rtts, "elapsed_us": elapsed_us,
            "layout": layout}


def evaluate(cases: list[dict], answers: dict, availability: str = "available") -> dict:
    # Freeze E/F layout from observations before creating any query prediction.
    selected, selected_records, select_times = {}, {}, {}
    for case in cases:
        start_selection = perf_counter_ns()
        selected[case["id"]] = policy.select_layout(case["events"])
        selected_records[case["id"]] = policy.select_detail_records(case["events"])
        select_times[case["id"]] = (perf_counter_ns() - start_selection) / 1000
    modes = (*MODES, "F2_item_fetch")
    predictions = {mode: [] for mode in modes}
    all_rows = []
    for case in cases:
        for field in QUERIES:
            row = {"case": case["id"], "field": field}
            for mode in modes:
                chosen = ("selected" if mode == "F2_item_fetch" else
                          selected[case["id"]] if mode in {"E_situation", "F_situation_fetch"} else "summary")
                details = selected_records[case["id"]] if mode == "F2_item_fetch" else None
                result = run_query(case, field, mode, chosen, availability, details)
                row[mode] = result
                predictions[mode].append((case["id"], field, result["predicted"]))
            all_rows.append(row)

    totals = {}
    for mode in modes:
        rows = [row[mode] for row in all_rows]
        correct = sum(pred == answers[case_id][field]
                      for case_id, field, pred in predictions[mode])
        detail = [row for row, (_, field, _) in zip(rows, predictions[mode]) if field == "second"]
        basic = [row for row, (_, field, _) in zip(rows, predictions[mode]) if field == "last"]
        samples = sorted(row["elapsed_us"] for row in rows)
        totals[mode] = {
            "requests": len(rows), "correct": correct, "accuracy": correct / len(rows),
            "detail_correct": sum(r["predicted"] == answers[cid][field]
                                   for r, (cid, field, _) in zip(rows, predictions[mode]) if field == "second"),
            "basic_correct": sum(r["predicted"] == answers[cid][field]
                                 for r, (cid, field, _) in zip(rows, predictions[mode]) if field == "last"),
            "bytes": sum(row["bytes"] for row in rows),
            "retrieval_requests": sum(row["retrieval_requests"] for row in rows),
            "successful_retrievals": sum(row["successful_retrievals"] for row in rows),
            "extra_round_trips": sum(row["extra_round_trips"] for row in rows),
            "total_round_trips": len(rows) + sum(row["extra_round_trips"] for row in rows),
            "latency_us": {"mean": mean(samples), "median": median(samples),
                           "p95": samples[(len(samples)*95 + 99)//100 - 1], "maximum": samples[-1]},
        }

    # Score selection on queries only after all E/F decisions and outputs are frozen.
    detailed_queries = [(case["id"], "second") for case in cases]
    basic_queries = [(case["id"], "last") for case in cases]
    detail_selected = sum(selected[cid] == "full" for cid, _ in detailed_queries)
    basic_selected = sum(selected[cid] == "full" for cid, _ in basic_queries)
    selection = {"detail_query_count": len(detailed_queries),
                 "detail_queries_preselected_full": detail_selected,
                 "detail_query_selection_recall": detail_selected / len(detailed_queries),
                 "basic_query_count": len(basic_queries),
                 "basic_queries_overselected_full": basic_selected,
                 "basic_query_overselection_rate": basic_selected / len(basic_queries),
                 "selected_full_cases": [cid for cid, layout in selected.items() if layout == "full"],
                 "selected_summary_cases": [cid for cid, layout in selected.items() if layout == "summary"],
                 "selector_mean_us_per_case": mean(select_times.values()),
                 "selector_median_us_per_case": median(select_times.values()),
                 "selector_max_us_per_case": max(select_times.values())}
    return {"cases": len(cases), "availability": availability, "totals": totals,
            "selection": selection, "selected_layouts": selected,
            "selected_records": selected_records,
            "rows": all_rows}


def main() -> Path:
    case_path = DATA / "cases.json"
    cases = json.loads(case_path.read_text(encoding="utf-8"))
    # Apply and record the frozen, query-blind rule before reading the answer key.
    frozen_layouts = {case["id"]: policy.inspect_observations(case["events"]) for case in cases}
    answers = json.loads((DATA / "answers.json").read_text(encoding="utf-8"))
    if set(answers) != {case["id"] for case in cases}:
        raise ValueError("cases and separate answer key are not paired")
    available = evaluate(cases, answers, "available")
    faults = [evaluate(cases, answers, condition) for condition in ("unavailable", "late")]
    result = {
        "protocol": {
            "queries_per_case": list(QUERIES), "question_purpose_hidden_from_E_and_F_selection": True,
            "selection_rule": "full if observable failure/rejection, >=12s operation gap, phase transition, support request/speech cue, or repeated target; summary otherwise",
            "representations": {
                "A_full": "full event history on every query",
                "B_summary": "first/last target and max operation gap only",
                "C_on_demand": "summary then fetch the second operation when asked",
                "D_query_known": "ideal reference: choose full for second-operation query; summary for last-operation query",
                "E_situation": "choose full or summary from observed event sequence before the query",
                "F_situation_fetch": "E selection, then fetch omitted second operation if needed",
            },
            "unknown_query_and_answer_data": "answers loaded only after E/F layout decisions are complete",
            "round_trips": "logical count: one base query round trip; detail retrieval adds one; late simulation adds a second extra round trip",
            "timing": "local serialization, projection, decode and retrieval-message construction; excludes network, Unity and classifier deployment cost",
            "dataset_status": "reclassified as F2 item-selection development data after it informed field selection; not blind or real-world validation",
        },
        "cases": len(cases), "query_blind_layouts": frozen_layouts,
        "available_retrieval": available,
        "retrieval_faults": faults,
        "hashes": {p.name: sha256(p.read_bytes()).hexdigest()
                    for p in (case_path, DATA / "answers.json", Path(__file__), Path(policy.__file__))},
    }
    report_dir = ROOT / "SceneTokenLogs" / datetime.now().strftime("situation-adaptation-%Y%m%d-%H%M%S-%f")
    report_dir.mkdir(parents=True, exist_ok=False)
    output = report_dir / "report.json"
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    compact = {"report": output.relative_to(ROOT).as_posix(), "cases": len(cases),
               "available_retrieval": {"totals": available["totals"], "selection": available["selection"]},
               "faults": [{"availability": row["availability"], "totals": row["totals"],
                           "selection": row["selection"]} for row in faults],
               "classification": result["protocol"]["dataset_status"]}
    (report_dir / "summary.json").write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=False))
    return output


if __name__ == "__main__":
    main()
