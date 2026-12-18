"""Compare speech-evidence retention and F2 order-spine growth on development fixtures."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
from scene_token_evidence import EvidenceCache, evidence_package, normalize_event, root_digest

FIXTURE = ROOT / "docs/fixtures/speech-context-holdout-v3/cases.json"
S5_RUN = ROOT / "SceneTokenLogs/speech-context-compare-20261216-074659-af16cae5/cases.json"
ORDER_FIXTURE = ROOT / "docs/fixtures/situation-adaptation-holdout-v4/cases.json"
MAX_ROOT_AGE_S = 5.0


def packed_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))


def evidence_id(answer):
    ids = answer.get("evidence_ids", []) if answer else []
    return ids[0] if ids else None


def source_events(case):
    events = [*case.get("history", []), *case.get("recent_rejections", [])]
    if case.get("latest_operation"):
        events.append(case["latest_operation"])
    indexed = {}
    for event in events:
        if not (event.get("part") or event.get("object_id")):
            continue
        event = dict(event, known=True)
        indexed[event["event_id"]] = normalize_event(event)
    return indexed


def f2_spine_for(task_case):
    targets = [event["target"] for event in task_case["events"] if event.get("kind") == "operation"]
    ids = [f"{task_case['id']}/e{i}" for i, event in enumerate(
        (event for event in task_case["events"] if event.get("kind") == "operation"), 1)]
    return {task_case["task"]: {"targets": targets, "evidence_ids": ids}}


def integrate(case, result, root, mode, spine):
    package = evidence_package(result, dict(root, known=True) if root else None, mode)
    context = {"current_candidate": None, "held_parts": [], "recent_failure_candidate": None}
    # The saved S5 inputs contain the query-independent summary used for the selected result.
    # It is carried beside, not substituted by, its proof representation.
    f2_summary = case.get("summary", context)
    return {"schema": "pc-scene-token-view/1",
            "observation": {"f2": {"schema": "scene-token-f2-operations/2",
                                     "target_order": spine,
                                     "speech_summary": f2_summary,
                                     "speech_resolution": package,
                                     "utterance": {"id": case["id"], "at_s": case["at_s"],
                                                   "text": case["text"]}}}}


def evidence_valid(result, root):
    if not result or result.get("part") is None or not result.get("evidence_ids"):
        return True
    return (root is not None and root["event_id"] == result["evidence_ids"][0]
            and root["part"] == result["part"])


def cache_simulation(cases, results, indexes, spines, hit_rate, fetch_success,
                     *, stale=False, reorder=False, reconnect=False, expire=False):
    referenced = [(i, evidence_id(answer)) for i, answer in enumerate(results)
                  if answer.get("part") is not None and evidence_id(answer)]
    cache = EvidenceCache()
    roots = [(i, eid, indexes[i][eid]) for i, eid in referenced]
    preload_n = int(len(roots) * hit_rate)
    preload = roots[:preload_n]
    if reconnect:
        preload = []
    if reorder:
        preload = list(reversed(preload))
    for index, event_id, root in preload:
        cache.put("session-a", dict(root, known=True))
    if stale and preload:
        _, event_id, root = preload[0]
        altered = dict(root, known=True, action="tampered_" + root["action"])
        cache.put("session-a", altered)

    out_rows = []
    total_bytes = 0
    requests = responses = hits = misses = stale_count = expired_count = 0
    for index, case in enumerate(cases):
        answer = results[index]
        event_id = evidence_id(answer)
        root = indexes[index].get(event_id) if event_id else None
        cache_status = "not-needed"
        request_bytes = response_bytes = 0
        if answer.get("part") is not None and event_id:
            now = case["at_s"] + (MAX_ROOT_AGE_S + 1 if expire else 0)
            result = cache.get("session-b" if reconnect else "session-a", event_id,
                              now_s=now, expected_digest=root_digest(root))
            cache_status = result["status"]
            if cache_status == "hit":
                hits += 1
            else:
                misses += 1
                stale_count += cache_status in ("stale", "conflict")
                expired_count += cache_status == "expired"
                request = {"request": "event-root", "session_id": "session-a", "event_id": event_id}
                request_bytes = packed_size(request)
                requests += 1
                if fetch_success and not expire:
                    response = {"session_id": "session-a", "root": dict(root)}
                    response_bytes = packed_size(response)
                    responses += 1
                    cache.replace_verified("session-a", dict(root, known=True))
                    cache_status = "recovered"
                else:
                    answer = {"part": None, "basis": "evidence-unavailable", "evidence_ids": []}
                    cache_status = "unavailable"

        mode = "cache"
        envelope = integrate(case, answer, root, mode, spines[index])
        size = packed_size(envelope)
        total_bytes += size + request_bytes + response_bytes
        out_rows.append({"id": case["id"], "expected": case["expected_part"],
                         "prediction": answer.get("part"), "cache_status": cache_status,
                         "token_bytes": size, "request_bytes": request_bytes,
                         "response_bytes": response_bytes})
    exact = sum(row["prediction"] == row["expected"] for row in out_rows)
    wrong = sum(row["prediction"] is not None and row["prediction"] != row["expected"] for row in out_rows)
    return {"hit_rate_requested": hit_rate, "fetch_success": fetch_success,
            "stale_injection": stale, "out_of_order_delivery": reorder,
            "new_session_after_reconnect": reconnect, "root_age_exceeded": expire,
            "exact_accuracy": round(exact / len(cases), 4), "correct": exact, "total": len(cases),
            "wrong_targets": wrong, "cache_hits": hits, "cache_misses": misses,
            "stale_or_conflicting": stale_count, "expired": expired_count,
            "logical_round_trips": requests, "successful_responses": responses,
            "query_and_response_payload_bytes": sum(r["request_bytes"] + r["response_bytes"] for r in out_rows),
            "integrated_scene_token_bytes": sum(r["token_bytes"] for r in out_rows),
            "total_payload_bytes": total_bytes, "cases": out_rows}


def spine_growth():
    rows = []
    for count in (10, 100, 1000, 10000):
        spine = {}
        for index in range(count):
            part = f"part-{index % 32:02d}"
            entry = spine.setdefault(part, {"targets": [], "evidence_ids": []})
            entry["targets"].append(f"target-{index % 24:02d}")
            entry["evidence_ids"].append(f"stress-session/e{index + 1}")
        payload = {"schema": "scene-token-f2-operations/2", "target_order": spine}
        started = time.perf_counter_ns()
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        first_us = (time.perf_counter_ns() - started) / 1000
        samples = []
        for _ in range(30):
            started = time.perf_counter_ns()
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
            samples.append((time.perf_counter_ns() - started) / 1000)
        rows.append({"operations": count, "bytes": len(encoded), "bytes_per_operation": round(len(encoded) / count, 3),
                     "serialize_first_us": round(first_us, 2),
                     "serialize_median_us_30": round(statistics.median(samples), 2),
                     "serialize_p95_us_30": round(sorted(samples)[28], 2)})
    return rows


def main():
    fixture_bytes = FIXTURE.read_bytes()
    fixture = json.loads(fixture_bytes)
    saved = json.loads(S5_RUN.read_text(encoding="utf-8"))
    result_cases = saved
    case_by_id = {row["id"]: row for row in fixture["cases"]}
    order_fixture = json.loads(ORDER_FIXTURE.read_text(encoding="utf-8"))
    order_cases = order_fixture
    cases, results, indexes, spines, roots = [], [], [], [], []
    for index, row in enumerate(result_cases):
        original = case_by_id[row["id"]]
        answer = row["S5"]
        event_index = source_events(original)
        event_id = evidence_id(answer)
        root = event_index.get(event_id) if event_id else None
        if not evidence_valid(answer, root):
            raise ValueError(f"Evidence mismatch for {row['id']}")
        cases.append({**original, "summary": row["context_payloads"]["S5"]["summary"]})
        results.append(answer)
        indexes.append(event_index)
        spines.append(f2_spine_for(order_cases[index % len(order_cases)]))
        if root and all(existing["event_id"] != root["event_id"] for existing in roots):
            roots.append(root)

    formats = {}
    for mode in ("reference", "self-contained", "cache"):
        sizes = [packed_size(integrate(case, answer, indexes[i].get(evidence_id(answer)),
                                       mode, spines[i]))
                 for i, (case, answer) in enumerate(zip(cases, results))]
        formats[mode] = {"exact_accuracy_with_roots_available": round(sum(
            a.get("part") == c["expected_part"] for a, c in zip(results, cases)) / len(cases), 4),
            "wrong_targets": sum(a.get("part") is not None and a.get("part") != c["expected_part"]
                                 for a, c in zip(results, cases)),
            "integrated_f2_plus_speech_bytes": sum(sizes),
            "mean_bytes_per_case": round(statistics.mean(sizes), 2),
            "root_mode": mode}

    root_store_bytes = packed_size({"session_id": "session-a", "roots": roots})
    cache_runs = {
        "warm_100": cache_simulation(cases, results, indexes, spines, 1.0, True),
        "warm_50_fetch_success": cache_simulation(cases, results, indexes, spines, .5, True),
        "cold_fetch_success": cache_simulation(cases, results, indexes, spines, 0.0, True),
        "cold_fetch_failure": cache_simulation(cases, results, indexes, spines, 0.0, False),
        "stale_cache_recovered": cache_simulation(cases, results, indexes, spines, 1.0, True, stale=True),
        "out_of_order_cache_delivery": cache_simulation(cases, results, indexes, spines, 1.0, True, reorder=True),
        "new_session_reconnect_fetch_success": cache_simulation(cases, results, indexes, spines, 0.0, True, reconnect=True),
        "new_session_reconnect_fetch_failure": cache_simulation(cases, results, indexes, spines, 0.0, False, reconnect=True),
        "old_reference_expired": cache_simulation(cases, results, indexes, spines, 1.0, True, expire=True)}

    runs = {"reference_no_external_ledger": cache_simulation(cases, results, indexes, spines, 0.0, False),
            "self_contained": formats["self-contained"], **cache_runs}
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    out = ROOT / "SceneTokenLogs" / f"speech-evidence-{run_id}"
    out.mkdir(parents=True)
    report = {"schema": "speech-evidence-retention/1", "run_id": run_id,
              "data_origin": "development-only re-evaluation of the previously inspected 20-case synthetic speech set, paired with the existing synthetic F2 order-spine fixture for serialization stress only",
              "fixture_sha256": sha256(fixture_bytes).hexdigest(),
              "s5_result_sha256": sha256(S5_RUN.read_bytes()).hexdigest(),
              "order_fixture_sha256": sha256(ORDER_FIXTURE.read_bytes()).hexdigest(),
              "root_modes": formats, "unique_referenced_roots": len(roots),
              "one_time_root_store_sync_bytes": root_store_bytes,
              "root_store_amortized_bytes_per_20_cases": round(root_store_bytes / len(cases), 2),
              "cache_scenarios": {name: {k: v for k, v in value.items() if k != "cases"}
                                  for name, value in cache_runs.items()},
              "reference_no_external_ledger": {k: v for k, v in runs["reference_no_external_ledger"].items()
                                                if k != "cases"},
              "operation_spine_growth": spine_growth(),
              "scope": {"bytes": "UTF-8 compact JSON payload only; excludes transport headers, compression and network timing",
                        "cache": "deterministic in-process fault injection; no real cache server or network",
                        "accuracy": "S5 outputs on a development set already examined during policy fixes; not an independent evaluation",
                        "F2 pairing": "synthetic F2 target-order fixture is paired by row for serialization stress, not from the same trials"}}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "cases.json").write_text(json.dumps({"root_modes": formats, "cache_scenarios": cache_runs,
                                                "spine_growth": report["operation_spine_growth"]},
                                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out.relative_to(ROOT)), **report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
