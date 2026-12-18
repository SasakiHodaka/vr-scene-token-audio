"""Summarize matched, provider-backed Scene Token comparisons from saved reports."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median

from unity_observation_pipeline import encode, load_json, read_observations


PAIRS = (("model_full_context", "model_target_context"), ("history_full", "history_purpose"))


def audit_failure(score, call, labels, source):
    if score["intent_matches"] and score["target_outcome"] in {"correct", "appropriate_hold"}:
        if score["satisfies_annotated_root_groups"] is not False:
            return None
    job = call["input"]
    packet = job.get("scene_token", {})
    visible = list(job.get("observations", packet.get("observations", [])))
    for frame in packet.get("tokens", []):
        visible.extend(frame["events"])
        visible.extend(frame["snapshot"].get("evidence", {}).values())
    visible_by_id = {event["event_id"]: event for event in visible}
    present_ids = {job.get("transcript_evidence_id"), *visible_by_id}
    groups = labels.get((score["speaker_id"], score["utterance_id"]), {}).get("required_root_groups", [])
    missing = [group for group in groups if not present_ids.intersection(group)]
    reply = call.get("output") or {}
    cited = reply.get("evidence_ids", []) if isinstance(reply, dict) else []
    cited = {item for item in cited if isinstance(item, str)} if isinstance(cited, list) else set()
    end = next((event for event in source.values() if event.get("kind") == "speech"
                and event.get("action") == "end" and event.get("actor_id") == score["speaker_id"]
                and event.get("utterance_id") == score["utterance_id"]), None)
    reason = score["model_reason"]
    findings = []
    if missing:
        findings.append("annotated_observation_roots_missing")
        if source and any(not set(group).intersection(source) for group in missing):
            findings.append("annotation_group_not_found_in_source")
        if any(group and all(source.get(root, {}).get("kind") == "relation" for root in group)
               for group in missing):
            findings.append("annotated_relation_missing")
        duration = packet.get("history_seconds")
        if end is not None and duration is not None and any(group and all(
            root in source and source[root]["observed_at_s"] < end["observed_at_s"] - duration
            for root in group) for group in missing):
            findings.append("annotated_group_before_time_window")
        limit = packet.get("recent_per_kind")
        if end is not None and limit is not None:
            tail_counts = Counter()
            older_roots = set()
            for event in reversed(tuple(source.values())):
                if event["sequence"] > end["sequence"]:
                    continue
                kind = event["kind"]
                if tail_counts[kind] >= limit:
                    older_roots.add(event["event_id"])
                tail_counts[kind] += 1
            if any(group and set(group) <= older_roots for group in missing):
                findings.append("annotated_group_before_per_kind_history_cutoff")
    if reason in {"invalid_model_evidence", "invalid_model_target_evidence"} or score["satisfies_annotated_root_groups"] is False:
        findings.append("evidence_selection_failed")
        if job.get("transcript_evidence_id") not in cited:
            findings.append("transcript_id_not_cited")
        if any(visible_by_id.get(root, {}).get("relation_kind") == "refers_to_part"
               and visible_by_id[root].get("subject_id") != score["utterance_id"] for root in cited):
            findings.append("cited_relation_to_another_utterance")
    if score["available_annotated_root_groups"] == score["annotated_root_groups"] > 0 and (
        not score["intent_matches"] or score["target_outcome"] in {"wrong_target", "information_hold"}
    ):
        findings.append("mismatch_with_annotated_roots_available")
    return {"findings": findings, "missing_groups": missing, "model_reason": reason,
            "intent_matches": score["intent_matches"], "target_outcome": score["target_outcome"],
            "expected_target": score["expected_target"], "model_output": call.get("output"),
            "visible_observation_ids": sorted(visible_by_id)}


def verified_labels(inputs):
    for name, digest in inputs.items():
        path = Path(name)
        if path.suffix != ".json" or not path.is_file():
            continue
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            continue
        labels = load_json(raw).get("labels")
        if labels is not None:
            return {(row["speaker_id"], row["utterance_id"]): row for row in labels}
    return {}


def verified_source(inputs):
    for name, digest in inputs.items():
        path = Path(name)
        if path.suffix == ".jsonl" and path.is_file() and sha256(path.read_bytes()).hexdigest() == digest:
            return {row["event_id"]: row for row in read_observations(path)}
    return {}


def measurements(rows):
    scores = [score for score, _, _ in rows]
    calls = [call for _, call, _ in rows]
    usage = [call.get("usage", {}) for call in calls]
    times = [item["total_time"] * 1000 for item in usage if item.get("total_time") is not None]
    return {"cases": len(rows), "intent_matches": sum(row["intent_matches"] for row in scores),
            "api_calls": len(calls),
            "target_outcomes": dict(Counter(row["target_outcome"] for row in scores)),
            "model_reasons": dict(Counter(row["model_reason"] for row in scores if row["model_reason"])),
            "required_roots_cited": sum(row["satisfies_annotated_root_groups"] is True for row in scores),
            "annotated_root_groups": sum(row["annotated_root_groups"] for row in scores),
            "available_root_groups": sum(row["available_annotated_root_groups"] for row in scores),
            "input_bytes": sum(call["input_bytes"] for call in calls),
            "api_usage": {key: sum(item.get(key, 0) for item in usage) for key in ("prompt_tokens", "completion_tokens")},
            "provider_response_ms_median": median(times) if times else None,
            "provider_response_time_samples": len(times),
            "backend_fingerprints": sorted({call["system_fingerprint"] for call in calls
                                            if call.get("system_fingerprint")})}


def summarize(paths):
    cohorts = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    excluded = Counter()
    for path in paths:
        try:
            report = load_json(path.read_bytes())
        except (OSError, ValueError):
            excluded["unreadable_report"] += 1
            continue
        if not isinstance(report, dict) or "runs" not in report:
            continue
        for run in report["runs"]:
            if run["engine"] != "external_context":
                continue
            condition = run["condition"]
            design = {key: value for key, value in run.get("condition_design", {}).items()
                      if key not in {"id", "token_fields"}}
            by_utterance = defaultdict(list)
            for call in run["measured_model_calls"]:
                by_utterance[call["input"]["utterance_id"]].append(call)
            for score in run["scores"]:
                calls = by_utterance[score["utterance_id"]]
                if len(calls) != 1 or not calls[0].get("response_model"):
                    excluded["missing_or_ambiguous_provider_response"] += 1
                    continue
                call = calls[0]
                job = call["input"]
                inputs = {str(Path(name).resolve()): digest for name, digest in report["inputs"].items()}
                fixed = {"provenance": report["provenance"], "inputs": inputs,
                         "provider": report["provider_host"], "model": report["model_id"],
                         "response_model": call["response_model"], "settings": report["model_settings"],
                         "format": run.get("compact_format"), "design": design,
                         "instruction_sha256": sha256(job["instruction"].encode("utf-8")).hexdigest()}
                utterance = score["speaker_id"], score["utterance_id"]
                cohorts[encode(fixed)][utterance][condition].append((score, call, str(path)))
    results = []
    for identity, cases in sorted(cohorts.items()):
        fixed = load_json(identity)
        labels = verified_labels(fixed["inputs"])
        source = verified_source(fixed["inputs"])
        groups = []
        for left, right in PAIRS:
            paired = {left: [], right: []}
            unmatched = []
            for (speaker, utterance), variants in sorted(cases.items()):
                a, b = variants.get(left, []), variants.get(right, [])
                if not a and not b:
                    continue
                if len(a) != 1 or len(b) != 1:
                    unmatched.append({"speaker_id": speaker, "utterance_id": utterance,
                                      "responses": {left: len(a), right: len(b)}})
                    continue
                paired[left].append(a[0])
                paired[right].append(b[0])
            if not paired[left] and not unmatched:
                continue
            groups.append({"conditions": {name: measurements(rows) for name, rows in paired.items()},
                           "unmatched": unmatched,
                           "failures": [{"condition": name, "utterance_id": score["utterance_id"], "source": path, **audit}
                                        for name, rows in paired.items() for score, call, path in rows
                                        if (audit := audit_failure(score, call, labels, source)) is not None]})
        extra = {name: measurements(rows) for name in sorted({name for row in cases.values() for name in row}
                                                              - {name for pair in PAIRS for name in pair})
                 if (rows := [item for row in cases.values() for item in row.get(name, [])])}
        results.append({"cohort": fixed, "design_labels_available": len(labels), "pairs": groups, "extra_conditions": extra})
    paired_cases = sum(next(iter(pair["conditions"].values()))["cases"]
                       for cohort in results for pair in cohort["pairs"])
    return {"paired_cases": paired_cases, "excluded": dict(excluded), "cohorts": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = summarize(sorted(args.reports.glob("*.json")))
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
