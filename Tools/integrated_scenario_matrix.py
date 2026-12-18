"""Generate and evaluate a 12-case, author-created Scene Token dev matrix.

The receiver is a deterministic structured evaluator: it receives one A-F
projection plus the same query/task context, never the gold answer or archive.
This is an information-availability study, not an LLM or human efficacy test.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import math
import statistics
import time
from pathlib import Path

from scene_token_integrated import SCHEMA, canonical_json, tagged, validate_integrated
from scene_token_detail_protocol import (apply_detail_response, fulfill_from_archive,
                                         make_detail_request, wire_bytes)


def _case(cid, name, query, base, history=None, situation=None, events=None):
    return {"case_id": cid, "scenario": name, "query": query,
            "layers": {"base": base, "history": history or {},
                       "situation": situation or {}, "detail_events": events or []}}


def default_data():
    cases = [
        _case("S01", "normal_part_operation", {"kind": "restore_pose", "part_id": "clamp-A"},
              {"observed_at_s": 4.0, "parts": {"clamp-A": {"position_m": [0.12, 0.24, 0.36], "yaw_deg": 0, "attached": False}}}),
        _case("S02", "wrong_part_selection", {"kind": "wrong_selection", "required_part": "bolt-A"},
              {"observed_at_s": 5.0, "selected_part": "bolt-B"}),
        _case("S03", "attachment_position_error", {"kind": "position_error", "part_id": "magnetic-leg", "tolerance_m": 0.01},
              {"observed_at_s": 6.0, "parts": {"magnetic-leg": {"position_m": [0.30, 0.10, 0.20]}}},
              situation={"relations": {"target_positions_m": {"magnetic-leg": [0.36, 0.10, 0.20]}, "evidence_ids": ["S03/e-position"]}}),
        _case("S04", "attachment_orientation_error", {"kind": "orientation_error", "part_id": "rotor-C", "tolerance_deg": 5},
              {"observed_at_s": 7.0, "parts": {"rotor-C": {"yaw_deg": 0}}},
              situation={"relations": {"target_yaw_deg": {"rotor-C": 90}, "evidence_ids": ["S04/e-orientation"]}}),
        _case("S05", "operation_order_error", {"kind": "order_check", "expected_order": ["frame", "motor", "guard"]},
              {"observed_at_s": 8.0}, history={"operation_order": ["frame", "guard", "motor"], "evidence_ids": ["S05/e1", "S05/e2", "S05/e3"]}),
        _case("S06", "repeated_failure", {"kind": "failure_count", "part_id": "hinge-B", "repeat_threshold": 2},
              {"observed_at_s": 18.0}, history={"failure_counts": {"hinge-B": 3}, "evidence_ids": ["S06/f1", "S06/f2", "S06/f3"]}),
        _case("S07", "work_stall", {"kind": "stall_check", "threshold_s": 30},
              {"observed_at_s": 180.0}, history={"latest_event": {"event_id": "S07/e-last", "action": "move", "at_s": 120.0}}),
        _case("S08", "ambiguous_deictic_speech", {"kind": "speech_target"},
              {"observed_at_s": 31.0}, situation={"speech": {"text": "これが入らない", "held_parts": ["magnetic-leg"], "event_id": "S08/speech", "evidence_ids": ["S08/grab"]}}),
        _case("S09", "speech_operation_target_conflict", {"kind": "speech_target_conflict"},
              {"observed_at_s": 32.0}, situation={"speech": {"text": "こっちを見て", "attention_target": "valve-A", "operation_target": "hose-B", "evidence_ids": ["S09/gaze", "S09/grab"]}}),
        _case("S10", "multiple_unresolved_speech_targets", {"kind": "speech_target"},
              {"observed_at_s": 33.0}, situation={"speech": {"text": "これが違う", "candidate_parts": ["panel-A", "panel-B"], "ambiguous": True, "evidence_ids": ["S10/speech"]}},
              events=[{"event_id": "S10/e1", "event_type": "attention", "part_id": "panel-A", "time_s": 32.0}, {"event_id": "S10/e2", "event_type": "attention", "part_id": "panel-B", "time_s": 32.1}]),
        _case("S11", "past_operation_query", {"kind": "past_operation", "part_id": "gear-C", "action": "attach", "at_or_before_sequence": 7,
                                                  "detail_query": {"event_type": "operation", "part_id": "gear-C", "at_or_before_sequence": 7, "fields": ["event_id", "event_type", "part_id", "action", "sequence", "time_s"]}},
              {"observed_at_s": 40.0}, history={"operation_order": ["gear-C"], "evidence_ids": ["S11/e-summary"]},
              events=[{"event_id": "S11/e6", "event_type": "operation", "part_id": "gear-C", "action": "attach", "sequence": 6, "time_s": 21.0},
                      {"event_id": "S11/e8", "event_type": "operation", "part_id": "gear-C", "action": "release", "sequence": 8, "time_s": 27.0}]),
        _case("S12", "post_support_work_result", {"kind": "support_result", "support_id": "help-12"},
              {"observed_at_s": 42.0, "parts": {"bearing-A": {"attached": True}}},
              situation={"support": {"support_id": "help-12", "target_part": "bearing-A", "instruction_status": "approved", "result": "applied", "evidence_ids": ["S12/approval", "S12/result"]}}),
    ]
    answers = {
        "schema": "integrated-scene-scenario-answers/1", "annotation_status": "author_created_development_gold",
        "cases": {
            "S01": {"result": {"status": "pose_restored", "part_id": "clamp-A", "position_m": [0.12, 0.24, 0.36], "yaw_deg": 0, "attached": False}, "level": 1, "minimum_condition": "B_base", "evidence": []},
            "S02": {"result": {"status": "wrong_part_selected", "selected_part": "bolt-B", "required_part": "bolt-A"}, "level": 2, "minimum_condition": "B_base", "evidence": []},
            "S03": {"result": {"status": "position_misaligned", "part_id": "magnetic-leg", "suggested_position_m": [0.36, 0.10, 0.20]}, "level": 4, "minimum_condition": "D_situation", "evidence": ["S03/e-position"]},
            "S04": {"result": {"status": "orientation_misaligned", "part_id": "rotor-C", "suggested_yaw_deg": 90}, "level": 4, "minimum_condition": "D_situation", "evidence": ["S04/e-orientation"]},
            "S05": {"result": {"status": "order_mismatch", "observed_order": ["frame", "guard", "motor"]}, "level": 3, "minimum_condition": "C_base_history", "evidence": ["S05/e1", "S05/e2", "S05/e3"]},
            "S06": {"result": {"status": "repeated_failure", "part_id": "hinge-B", "count": 3}, "level": 3, "minimum_condition": "C_base_history", "evidence": ["S06/f1", "S06/f2", "S06/f3"]},
            "S07": {"result": {"status": "stalled", "duration_s": 60.0}, "level": 3, "minimum_condition": "C_base_history", "evidence": ["S07/e-last"]},
            "S08": {"result": {"status": "speech_target", "part_id": "magnetic-leg"}, "level": 1, "minimum_condition": "D_situation", "evidence": ["S08/speech", "S08/grab"]},
            "S09": {"result": {"status": "target_conflict", "speech_target": "valve-A", "operation_target": "hose-B"}, "level": 2, "minimum_condition": "D_situation", "evidence": ["S09/gaze", "S09/grab"]},
            "S10": {"result": None, "level": 0, "evidence": ["S10/speech"], "abstain": True},
            "S11": {"result": {"status": "past_operation_found", "part_id": "gear-C", "action": "attach", "sequence": 6}, "level": 2, "minimum_condition": "E_on_demand", "evidence": ["S11/e6"]},
            "S12": {"result": {"status": "support_applied", "support_id": "help-12", "part_id": "bearing-A"}, "level": 2, "minimum_condition": "D_situation", "evidence": ["S12/approval", "S12/result"]},
        }}
    return cases, answers


def write_fixture(directory):
    directory = Path(directory)
    cases_path, answers_path = directory / "cases.json", directory / "answers.json"
    if cases_path.exists() or answers_path.exists():
        raise FileExistsError("refusing to overwrite existing scenario fixture")
    cases, answers = default_data()
    directory.mkdir(parents=True, exist_ok=True)
    cases_path.write_text(json.dumps({"schema": "integrated-scene-scenarios/1", "status": "development", "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    answers_path.write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _event(value, status="not_acquired"):
    return tagged(value) if value is not None else tagged(status=status)


def build_token(case, *, base=True, history=True, situation=True, detail=False):
    layers_data = case["layers"]
    sid = "dev-" + case["case_id"].lower()
    token_id = hashlib.sha256((sid + ":1").encode()).hexdigest()
    h = layers_data["history"] if history else {}
    s = layers_data["situation"] if situation else {}
    count_summary = {k: v for k, v in h.items() if k != "operation_order"} or None
    if count_summary is not None:
        evidence_ids = count_summary.get("evidence_ids", [])
        chain = bytes(32)
        for event_id in evidence_ids:
            chain = hashlib.sha256(chain + event_id.encode("utf-8") + b"\0").digest()
        count_summary["coverage"] = {"scope": "complete_session", "complete": True,
            "from_sequence": 1, "through_sequence": len(evidence_ids),
            "event_count": len(evidence_ids), "event_chain_sha256": chain.hex()}
    token = {"schema": SCHEMA,
        "identity": {"token_id": token_id, "session_id": sid,
            "clock_id": tagged("dev-clock"), "coordinate_frame": tagged("assembly-local"),
            "sequence": 1, "observed_at_s": layers_data["base"].get("observed_at_s", 0),
            "generated_at_utc": tagged(status="not_acquired"), "source_schema": "integrated-scene-scenarios/1", "source_id": case["case_id"]},
        "layers": {
            "base": {"state": _event(layers_data["base"] if base else None, "not_acquired"), "processes": tagged(status="not_applicable"), "catalog": tagged(status="not_acquired")},
            "history_summary": {"operation_order": _event(h.get("operation_order")), "operation_order_scope": _event("session_spine") if h.get("operation_order") is not None else tagged(status="not_acquired"), "operation_counts": _event(count_summary), "latest_event": _event(h.get("latest_event"))},
            "situation_dependent": {"failures": _event(s.get("failures")), "stalls": _event(s.get("stalls")), "speech": _event(s.get("speech")), "support": _event(s.get("support")), "relations": _event(s.get("relations"))},
            "on_demand_detail": {"events": _event(layers_data["detail_events"] if detail else None, "not_acquired"), "evidence": tagged(status="not_acquired"), "references": tagged(status="not_acquired")}},
        "transport": {"mode": "snapshot", "source_version": tagged(1), "update_sequence": tagged(1), "checkpoint_id": tagged(status="not_acquired"), "checkpoint_sequence": tagged(status="not_acquired"), "based_on_token_id": tagged(status="not_acquired"), "observation_gap": tagged(False)}, "extensions": {}}
    return validate_integrated(token)


def build_legacy(case):
    return {"schema": "legacy-scene-projection/1", "session_id": "dev-" + case["case_id"].lower(),
            "sequence": 1, "scene": deepcopy(case["layers"]["base"]),
            "f2": deepcopy(case["layers"]["history"]),
            "situation": deepcopy(case["layers"]["situation"]),
            "event_archive": deepcopy(case["layers"]["detail_events"])}


def _read_tag(container, key):
    tag = container.get(key, {})
    return tag.get("value") if tag.get("status") == "observed" else None


def _unpack(input_value, condition):
    if condition == "A_legacy_projection":
        return (input_value.get("scene", {}), input_value.get("f2", {}),
                input_value.get("situation", {}), input_value.get("event_archive", []))
    layers = input_value["layers"]
    base_tag = layers["base"]["state"]
    base = base_tag.get("value", {}) if base_tag.get("status") == "observed" else {}
    hist = {"operation_order": _read_tag(layers["history_summary"], "operation_order")}
    hist.update(_read_tag(layers["history_summary"], "operation_counts") or {})
    latest = _read_tag(layers["history_summary"], "latest_event")
    if latest is not None:
        hist["latest_event"] = latest
    sit = {}
    for field in ("failures", "stalls", "speech", "support", "relations"):
        value = _read_tag(layers["situation_dependent"], field)
        if value is not None:
            sit[field] = value
    events = _read_tag(layers["on_demand_detail"], "events") or []
    return base, hist, sit, events


def solve(query, base, history, situation, events):
    kind = query["kind"]
    evidence = []
    result = None
    if kind == "restore_pose":
        part = base.get("parts", {}).get(query["part_id"])
        if part is not None:
            result = {"status": "pose_restored", "part_id": query["part_id"], **part}
    elif kind == "wrong_selection":
        selected, required = base.get("selected_part"), query["required_part"]
        if selected is not None:
            result = {"status": "wrong_part_selected" if selected != required else "required_part_selected", "selected_part": selected, "required_part": required}
    elif kind == "position_error":
        part = query["part_id"]
        actual = base.get("parts", {}).get(part, {}).get("position_m")
        target = situation.get("relations", {}).get("target_positions_m", {}).get(part)
        if actual is not None and target is not None:
            distance = math.sqrt(sum((a-b)**2 for a,b in zip(actual,target)))
            misaligned = distance > query["tolerance_m"]
            result = {"status": "position_misaligned" if misaligned else "position_aligned", "part_id": part}
            if misaligned:
                result["suggested_position_m"] = target
            evidence = situation["relations"].get("evidence_ids", [])
    elif kind == "orientation_error":
        part = query["part_id"]
        actual = base.get("parts", {}).get(part, {}).get("yaw_deg")
        target = situation.get("relations", {}).get("target_yaw_deg", {}).get(part)
        if actual is not None and target is not None:
            delta = abs((actual - target + 180) % 360 - 180)
            misaligned = delta > query["tolerance_deg"]
            result = {"status": "orientation_misaligned" if misaligned else "orientation_aligned", "part_id": part}
            if misaligned:
                result["suggested_yaw_deg"] = target
            evidence = situation["relations"].get("evidence_ids", [])
    elif kind == "order_check":
        order = history.get("operation_order")
        if order is not None:
            result = {"status": "order_mismatch" if order != query["expected_order"] else "order_matches", "observed_order": order}
            evidence = history.get("evidence_ids", [])
    elif kind == "failure_count":
        count = history.get("failure_counts", {}).get(query["part_id"])
        if count is not None:
            result = {"status": "repeated_failure" if count >= query["repeat_threshold"] else "failure_below_threshold", "part_id": query["part_id"], "count": count}
            evidence = history.get("evidence_ids", [])
    elif kind == "stall_check":
        last = history.get("latest_event", {}).get("at_s")
        now = base.get("observed_at_s")
        if last is not None and now is not None:
            duration = now-last
            result = {"status": "stalled" if duration >= query["threshold_s"] else "active", "duration_s": duration}
            evidence = [history["latest_event"].get("event_id")]
    elif kind == "speech_target":
        speech = situation.get("speech")
        if speech:
            candidates = speech.get("candidate_parts")
            held = speech.get("held_parts", [])
            if speech.get("ambiguous") or (candidates and len(candidates) != 1):
                result = None
            elif len(held) == 1:
                result = {"status": "speech_target", "part_id": held[0]}
            elif candidates and len(candidates) == 1:
                result = {"status": "speech_target", "part_id": candidates[0]}
            evidence = list(speech.get("evidence_ids", []))
            if speech.get("event_id"):
                evidence.append(speech["event_id"])
    elif kind == "speech_target_conflict":
        speech = situation.get("speech")
        if speech and speech.get("attention_target") and speech.get("operation_target"):
            result = {"status": "target_conflict", "speech_target": speech["attention_target"], "operation_target": speech["operation_target"]}
            evidence = speech.get("evidence_ids", [])
    elif kind == "past_operation":
        matches = [event for event in events if event.get("part_id") == query["part_id"]
                   and event.get("action") == query["action"]
                   and event.get("sequence", query["at_or_before_sequence"]+1) <= query["at_or_before_sequence"]]
        if matches:
            event = max(matches, key=lambda row: row.get("sequence", -1))
            result = {"status": "past_operation_found", "part_id": event["part_id"], "action": event["action"], "sequence": event["sequence"]}
            evidence = [event["event_id"]] if event.get("event_id") else []
    elif kind == "support_result":
        support = situation.get("support")
        part_id = support.get("target_part") if support and support.get("support_id") == query["support_id"] else None
        attached = base.get("parts", {}).get(part_id, {}).get("attached") if part_id else None
        if support and support.get("result") == "applied" and attached is True:
            result = {"status": "support_applied", "support_id": query["support_id"], "part_id": part_id}
            evidence = support.get("evidence_ids", [])
    if result is None:
        return {"result": None, "level": 0, "evidence": evidence,
                "abstention_reason": "insufficient_or_ambiguous_observed_information"}
    return {"result": result, "level": {"restore_pose":1,"wrong_selection":2,"position_error":4,
            "orientation_error":4,"order_check":3,"failure_count":3,"stall_check":3,
            "speech_target":1,"speech_target_conflict":2,"past_operation":2,"support_result":2}[kind],
            "evidence": sorted(item for item in evidence if item)}


def _archive(case):
    return {"session_id": "dev-" + case["case_id"].lower(), "sequence": 1,
            "source": {"scene": {"events": deepcopy(case["layers"]["detail_events"])},
                       "speech": None, "f2": {}}}


def evaluate(cases, answers, repeats=30):
    conditions = ("A_legacy_projection", "B_base", "C_base_history", "D_situation", "E_on_demand", "F_all_observations")
    rank = {"A_legacy_projection": 4, "B_base": 1, "C_base_history": 2,
            "D_situation": 3, "E_on_demand": 4, "F_all_observations": 4}
    output = {name: {"correct": 0, "appropriate_abstention": 0, "inappropriate_abstention": 0,
                     "appropriate_information_limited_abstention": 0,
                     "appropriate_fundamental_abstention": 0,
                     "unwarranted_assertion": 0, "correct_answers": 0, "answerable_cases": 0,
                     "answered_cases": 0, "detail_requests": 0, "total_bytes": 0,
                     "levels": [], "cases": []} for name in conditions}
    for case in cases:
        query = case["query"]
        variants = {
            "A_legacy_projection": build_legacy(case),
            "B_base": build_token(case, history=False, situation=False),
            "C_base_history": build_token(case, situation=False),
            "D_situation": build_token(case),
            "F_all_observations": build_token(case, detail=True),
        }
        variants["E_on_demand"] = build_token(case)
        for name, incoming in variants.items():
            detail_requests = 0
            extra_bytes = 0
            detail_exchange = None
            if name == "A_legacy_projection":
                base, history, situation, events = _unpack(incoming, name)
                wire_size = len(json.dumps(incoming, ensure_ascii=False, separators=(",", ":")).encode())
            else:
                base, history, situation, events = _unpack(incoming, name)
                wire_size = len(canonical_json(incoming).encode("utf-8"))
                if name == "E_on_demand" and query.get("detail_query"):
                    # E queries only when D cannot answer and a query-scoped archive lookup is declared.
                    preliminary = solve(query, base, history, situation, events)
                    if preliminary["result"] is None:
                        request = make_detail_request(incoming, ("events",), query=query["detail_query"])
                        response = fulfill_from_archive(request, _archive(case))
                        incoming = apply_detail_response(incoming, request, response)
                        base, history, situation, events = _unpack(incoming, name)
                        detail_requests = 1
                        extra_bytes = wire_bytes(request) + wire_bytes(response)
                        detail_exchange = {"request": request, "response": response}
            normalized_content = {"base": base, "history": history,
                                  "situation": situation, "detail_events": events}
            normalized_content["history"] = {key: value for key, value in history.items()
                                              if value is not None}
            normalized_content["situation"] = {key: value for key, value in situation.items()
                                                if value is not None}
            normalized_content_bytes = len(json.dumps(normalized_content, ensure_ascii=False,
                sort_keys=True, separators=(",", ":")).encode("utf-8"))
            duration = []
            predicted = None
            for _ in range(repeats):
                start = time.perf_counter_ns()
                predicted = solve(query, base, history, situation, events)
                duration.append((time.perf_counter_ns()-start)/1e6)
            gold = answers["cases"][case["case_id"]]
            fundamentally_unanswerable = gold.get("abstain", False)
            can_answer = (not fundamentally_unanswerable and
                          rank[name] >= rank[gold["minimum_condition"]])
            expected_abstain = fundamentally_unanswerable or not can_answer
            abstained = predicted["result"] is None
            answer_matches = (not abstained and predicted["result"] == gold["result"]
                              and set(gold.get("evidence", [])).issubset(predicted["evidence"]))
            correct = ((expected_abstain and abstained) or (can_answer and answer_matches))
            appropriate_abstention = expected_abstain and abstained
            row = {"case_id": case["case_id"], "result": predicted["result"], "level": predicted["level"],
                   "evidence": predicted["evidence"], "correct": correct,
                   "abstention_expected": expected_abstain, "answerable_with_condition": can_answer,
                   "fundamentally_unanswerable": fundamentally_unanswerable, "abstained": abstained,
                   "appropriate_abstention": appropriate_abstention,
                   "appropriate_information_limited_abstention": appropriate_abstention and not fundamentally_unanswerable,
                   "appropriate_fundamental_abstention": appropriate_abstention and fundamentally_unanswerable,
                   "inappropriate_abstention": can_answer and abstained,
                   "unwarranted_assertion": expected_abstain and not abstained,
                   "base_token_or_input_bytes": wire_size,
                   "normalized_content_bytes": normalized_content_bytes,
                   "detail_request_count": detail_requests,
                   "detail_exchange_bytes": extra_bytes,
                   "total_bytes": wire_size + extra_bytes,
                   "median_processing_ms": statistics.median(duration),
                   "detail_exchange": detail_exchange}
            bucket = output[name]
            bucket["correct"] += int(correct)
            bucket["appropriate_abstention"] += int(row["appropriate_abstention"])
            bucket["appropriate_information_limited_abstention"] += int(row["appropriate_information_limited_abstention"])
            bucket["appropriate_fundamental_abstention"] += int(row["appropriate_fundamental_abstention"])
            bucket["inappropriate_abstention"] += int(row["inappropriate_abstention"])
            bucket["unwarranted_assertion"] += int(row["unwarranted_assertion"])
            bucket["answerable_cases"] += int(row["answerable_with_condition"])
            bucket["answered_cases"] += int(not abstained)
            bucket["correct_answers"] += int(row["answerable_with_condition"] and answer_matches)
            bucket["detail_requests"] += detail_requests
            bucket["total_bytes"] += row["total_bytes"]
            bucket.setdefault("normalized_content_bytes", 0)
            bucket["normalized_content_bytes"] += normalized_content_bytes
            bucket["levels"].append(predicted["level"])
            bucket["cases"].append(row)
    for bucket in output.values():
        bucket["case_count"] = len(bucket["cases"])
        bucket["accuracy"] = bucket["correct"] / bucket["case_count"] if bucket["case_count"] else 0
        bucket["answer_accuracy_when_condition_suffices"] = (bucket["correct_answers"] / bucket["answerable_cases"]
                                                              if bucket["answerable_cases"] else 0)
        bucket["mean_level"] = statistics.mean(bucket["levels"]) if bucket["levels"] else 0
        bucket["median_processing_ms"] = statistics.median(row["median_processing_ms"] for row in bucket["cases"])
        ordered = sorted(row["median_processing_ms"] for row in bucket["cases"])
        bucket["p95_case_median_processing_ms"] = ordered[math.ceil(0.95*len(ordered))-1]
        bucket["max_case_median_processing_ms"] = max(ordered)
    return output


def run(directory, result_path):
    directory, result_path = Path(directory), Path(result_path)
    if result_path.exists():
        raise FileExistsError("refusing to overwrite scenario result")
    case_doc = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
    answers = json.loads((directory / "answers.json").read_text(encoding="utf-8"))
    if case_doc.get("status") != "development" or answers.get("annotation_status") != "author_created_development_gold":
        raise ValueError("unexpected fixture status")
    summary = evaluate(case_doc["cases"], answers)
    sample = next(case for case in case_doc["cases"] if case["case_id"] == "S03")
    output = {"schema": "integrated-scene-scenario-matrix-results/1", "status": "development_only",
              "case_count": len(case_doc["cases"]), "condition_summary": summary,
              "examples": {"D_position_error_token": build_token(sample),
                           "D_position_error_decision": summary["D_situation"]["cases"][2],
                           "E_scoped_past_operation_exchange": summary["E_on_demand"]["cases"][10].get("detail_exchange")},
              "limitations": ["author-created synthetic cases", "structured rule evaluator, not local LLM or human support", "in-process detail archive simulation; no network RTT", "shared query/task context excluded from payload bytes"]}
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--directory", type=Path, default=Path("docs/fixtures/integrated-scene-scenarios-dev-v1"))
    parser.add_argument("--result", type=Path, default=Path("docs/fixtures/integrated-scene-scenarios-dev-v1/results/run-1.json"))
    args = parser.parse_args()
    if args.initialize:
        write_fixture(args.directory)
    report = run(args.directory, args.result)
    print(json.dumps({name: {key: value for key, value in row.items() if key != "cases" and key != "levels"}
                      for name, row in report["condition_summary"].items()}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
