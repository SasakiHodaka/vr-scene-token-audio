"""Single-case development probe for integrated Scene Token layer ablation.

Gold annotations are read only after candidate generation. This is a diagnostic
probe, not an independent efficacy evaluation.
"""
import argparse
from copy import deepcopy
import json
import statistics
import time
from pathlib import Path

import pc_support_loop
from scene_token_integrated import canonical_json, validate_integrated, tagged
from scene_token_integrated_receiver import candidate_for_fact, process
from scene_token_detail_protocol import (apply_detail_response, fulfill_from_archive,
                                         make_detail_request, wire_bytes)


LAYER_ORDER = ("base", "history_summary", "situation_dependent", "on_demand_detail")


def project_through(token, layer_count):
    if type(layer_count) is not int or not 1 <= layer_count <= 4:
        raise ValueError("layer_count must be from 1 through 4")
    result = deepcopy(token)
    for layer_name in LAYER_ORDER[layer_count:]:
        layer = result["layers"][layer_name]
        for key, value in list(layer.items()):
            if isinstance(value, dict) and "status" in value:
                layer[key] = tagged(status="not_acquired")
    validate_integrated(result)
    return result


def _legacy_fact(source):
    fact = pc_support_loop.facts(source)
    if not fact or fact.get("kind") != "question" or not fact.get("part"):
        return fact
    speech_context = source.get("f2", {}).get("speech_context", {})
    recent = speech_context.get("recent_rejections", [])
    for failure in reversed(recent):
        if (failure.get("part") == fact["part"]
                and type(failure.get("at_s")) in (int, float)
                and 0 <= source["at_s"] - failure["at_s"] <= 5):
            fact["related_failure"] = deepcopy(failure)
            fact["evidence"] = list(dict.fromkeys(fact["evidence"] + [failure["event_id"]]))
            break
    fact["input_basis"] = "pc-support/1"
    return fact


def _measure(function, repeats=40):
    durations = []
    value = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        value = function()
        durations.append((time.perf_counter_ns() - start) / 1e6)
    return value, statistics.median(durations)


def run(source_path, token_path, answers_path, output_path):
    paths = [Path(source_path), Path(token_path), Path(answers_path), Path(output_path)]
    source_file, token_file, answers_file, output = paths
    if output.exists():
        raise ValueError("Refusing to overwrite an existing result directory")
    source = json.loads(source_file.read_text(encoding="utf-8"))
    token = json.loads(token_file.read_text(encoding="utf-8"))
    validate_integrated(token)

    # The compatibility baseline receives the source form. Every proposed
    # variant below is passed only its projected integrated token.
    def run_legacy():
        fact = _legacy_fact(source)
        return {"fact": fact, "candidate": candidate_for_fact(fact)}

    legacy, legacy_ms = _measure(run_legacy)
    results = {"A_pc_support": {
        "input_bytes": len(json.dumps(source, ensure_ascii=False, separators=(",", ":")).encode("utf-8")),
        "fact": legacy["fact"],
        "candidate": legacy["candidate"],
        "median_processing_ms": legacy_ms,
        "input_basis": "pc-support/1"}}

    for name, count in (("B_base", 1), ("C_base_history", 2), ("D_through_situation", 3)):
        projected = project_through(token, count)
        wire = canonical_json(projected).encode("utf-8")
        result, median_ms = _measure(lambda p=projected: process(p))
        results[name] = {"input_bytes": len(wire),
                         "fact": result["interpretation"]["fact"],
                         "inferred_speech_target": result["interpretation"]["inferred_speech_target"],
                         "candidate": result["support_candidate"],
                         "missing_information": result["interpretation"]["missing_information"],
                         "median_processing_ms": median_ms,
                         "input_basis": "scene-token-integrated/1"}

    archive = {"session_id": source["session_id"], "sequence": source["sequence"],
               "source": source}
    # E starts with the same situation-visible projection as D, then obtains
    # details only through a correlated request/response. The receiver sees
    # the response-applied Token, never `archive` or `source`.
    e_base = project_through(token, 3)
    request = make_detail_request(e_base, ("events", "evidence"))
    response = fulfill_from_archive(request, archive)
    e_token = apply_detail_response(e_base, request, response)
    e_result, e_median = _measure(lambda: process(e_token))
    e_wire = canonical_json(e_base).encode("utf-8")
    e_total_bytes = len(e_wire) + wire_bytes(request) + wire_bytes(response)
    results["E_on_demand_detail"] = {
        "status": "evaluated_offline_protocol_probe",
        "request": request, "response": response,
        "initial_token_bytes": len(e_wire), "request_bytes": wire_bytes(request),
        "response_bytes": wire_bytes(response), "total_exchange_bytes": e_total_bytes,
        "effective_token_bytes": len(canonical_json(e_token).encode("utf-8")),
        "fact": e_result["interpretation"]["fact"],
        "candidate": e_result["support_candidate"],
        "missing_information": e_result["interpretation"]["missing_information"],
        "median_processing_ms": e_median, "input_basis": "integrated-token-plus-correlated-detail"}

    # F is one self-contained integrated Token containing every observation
    # available at this fixture's timestamp (not gold answers or future data).
    f_token = deepcopy(token)
    f_token["layers"]["on_demand_detail"]["events"] = tagged(source["scene"].get("events", []))
    f_token["layers"]["on_demand_detail"]["evidence"] = tagged(
        {"speech": source.get("speech"), "f2": source.get("f2")})
    f_token["layers"]["on_demand_detail"]["references"] = tagged(
        {"source_schema": source.get("schema"), "source_sequence": source.get("sequence")})
    validate_integrated(f_token)
    f_result, f_median = _measure(lambda: process(f_token))
    f_wire = canonical_json(f_token).encode("utf-8")
    results["F_all_observations"] = {
        "status": "evaluated_offline_full_observation_probe",
        "token_bytes": len(f_wire), "total_exchange_bytes": len(f_wire),
        "fact": f_result["interpretation"]["fact"],
        "candidate": f_result["support_candidate"],
        "missing_information": f_result["interpretation"]["missing_information"],
        "median_processing_ms": f_median, "input_basis": "integrated-token-with-all-fixture-observations"}

    # Read the separate answer file after running all receiver variants.
    gold = json.loads(answers_file.read_text(encoding="utf-8"))
    abstain_conditions = set(gold.get("expected_abstention_conditions", []))
    for condition, result in results.items():
        if "candidate" not in result:
            continue
        fact = result.get("fact") or {}
        has_target = bool(fact.get("part"))
        result["target_correct"] = has_target and fact.get("part") == gold["speech_target"]
        result["abstained"] = not has_target
        # This condition-specific key is authored in the separate gold file,
        # before the receiver's output is scored.
        expected_abstention = condition in abstain_conditions
        actual_abstention = result["candidate"].get("status") != "candidate"
        result["abstention_expected"] = expected_abstention
        result["abstention_appropriate"] = expected_abstention and actual_abstention
        result["incorrect_abstention"] = not expected_abstention and actual_abstention
        result["unwarranted_assertion"] = expected_abstention and not actual_abstention
        result["specificity_level"] = result["candidate"].get("specificity_level", 0)
        result["specificity_exact"] = (result["target_correct"] and
                                        result["specificity_level"] == gold["expected_specificity_level"])
        result["evidence_complete"] = set(gold["required_evidence_ids"]).issubset(
            set(result["candidate"].get("evidence_ids", [])))

    report = {"study": "integrated-token-layer-probe/1", "status": "development_probe",
              "annotation_status": "author_created_single_scenario",
              "claims": "Single synthetic case; E/F exercise an offline protocol harness, not live network retrieval or independent efficacy.",
              "results": results,
              "gold_source": {"file": answers_file.name, "purpose": gold["purpose"]}}
    output.mkdir(parents=True)
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("token")
    parser.add_argument("answers")
    parser.add_argument("output")
    args = parser.parse_args()
    report = run(args.source, args.token, args.answers, args.output)
    # Windows PowerShell may use a legacy console encoding; keep CLI output
    # portable even when archived observations contain unsupported glyphs.
    print(json.dumps(report["results"], ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
