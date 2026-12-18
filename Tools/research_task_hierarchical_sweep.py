"""Sweep Scene Token history-query frequency across four information layouts."""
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
import placement_study as study

DATA = ROOT / "docs/fixtures/order-ablation-development-v1"
PROFILES = ("full", "summary", "on_demand", "adaptive")


def query_bytes(case_id: str, field: str) -> int:
    return len(study.wire({"id": case_id, "field": field}))


def fetch_bytes(case_id: str, event: list) -> int:
    request = study.wire({"id": case_id, "retrieve": "second"})
    response = study.wire({"id": case_id, "second": event})
    return len(request) + len(response)


def run_request(case: dict, answers: dict, field: str, profile: str,
                availability: str = "available") -> dict:
    if profile not in PROFILES:
        raise ValueError(profile)
    if field not in ("last", "second"):
        raise ValueError(field)
    start = perf_counter_ns()
    query_size = query_bytes(case["id"], field)
    detail = field == "second"
    retrievals = successful = extra_round_trips = 0

    if profile == "full" or (profile == "adaptive" and detail):
        packet = study.wire(study.project(case, "full"))
        decoded, _ = study.decode(json.loads(packet))
        predicted = decoded.get(field)
        token_size = len(packet)
    else:
        packet = study.wire(study.project(case, "summary"))
        decoded, _ = study.decode(json.loads(packet))
        predicted = decoded.get(field)
        token_size = len(packet)
        if profile == "on_demand" and detail:
            retrievals = 1
            extra_round_trips = 1
            if availability == "available":
                reply_size = fetch_bytes(case["id"], case["ops"][1])
                # The receiver validates the returned event before using its target.
                event = json.loads(study.wire(case["ops"][1]))
                predicted = event[2]
                token_size += reply_size
                successful = 1
            elif availability == "late":
                # Model a response that misses the declared one-extra-RTT deadline.
                # The eventual response still consumes bytes but cannot answer in time.
                token_size += fetch_bytes(case["id"], case["ops"][1])
                extra_round_trips = 2
                predicted = None
            elif availability == "unavailable":
                token_size += len(study.wire({"id": case["id"], "retrieve": "second"}))
                predicted = None
            else:
                raise ValueError(availability)

    elapsed_us = (perf_counter_ns() - start) / 1000
    return {
        "correct": predicted == answers[case["id"]][field],
        "bytes": query_size + token_size,
        "base_round_trips": 1,
        "extra_round_trips": extra_round_trips,
        "retrieval_requests": retrievals,
        "successful_retrievals": successful,
        "elapsed_us": elapsed_us,
    }


def summarize(cases: list[dict], answers: dict, detail_percent: int,
              availability: str = "available") -> dict:
    if not 0 <= detail_percent <= 100:
        raise ValueError("detail_percent must be in [0, 100]")
    request_count = 100
    detail_count = detail_percent
    fields = ["second"] * detail_count + ["last"] * (request_count - detail_count)
    totals = {p: {"correct": 0, "requests": request_count, "bytes": 0,
                  "base_round_trips": 0, "extra_round_trips": 0,
                  "retrieval_requests": 0, "successful_retrievals": 0,
                  "latency_us": []} for p in PROFILES}
    for index, field in enumerate(fields):
        case = cases[index % len(cases)]
        for profile in PROFILES:
            row = run_request(case, answers, field, profile, availability)
            total = totals[profile]
            total["correct"] += int(row["correct"])
            for key in ("bytes", "base_round_trips", "extra_round_trips",
                        "retrieval_requests", "successful_retrievals"):
                total[key] += row[key]
            total["latency_us"].append(row["elapsed_us"])
    for profile, total in totals.items():
        samples = sorted(total.pop("latency_us"))
        total["accuracy"] = total["correct"] / total["requests"]
        total["latency_us"] = {
            "mean": mean(samples), "median": median(samples),
            "p95": samples[94], "maximum": samples[-1],
        }
        total["total_round_trips"] = total["base_round_trips"] + total["extra_round_trips"]
    return {"detail_query_percent": detail_percent, "availability": availability,
            "requests_per_profile": request_count, "results": totals}


def main() -> Path:
    case_path, answer_path = DATA / "cases.json", DATA / "answers.json"
    cases = json.loads(case_path.read_text(encoding="utf-8"))
    answers = json.loads(answer_path.read_text(encoding="utf-8"))
    sweep = [summarize(cases, answers, p) for p in range(0, 101, 10)]
    fault_cases = [
        summarize(cases, answers, 50, mode)
        for mode in ("available", "unavailable", "late")
    ]
    result = {
        "protocol": {
            "profiles": {
                "full": "send full operation history on every request",
                "summary": "send first/last/max-gap summary; no retrieval",
                "on_demand": "send summary; retrieve second operation when requested (two-way detail exchange)",
                "adaptive": "select full history for declared history queries, summary for basic queries",
            },
            "detail_query_rates_percent": list(range(0, 101, 10)),
            "requests_per_rate_and_profile": 100,
            "request_bytes": "common user query counted for all profiles; retrieval request and reply counted for on_demand",
            "round_trips": "one base round trip per request; on_demand adds one when detail is requested",
            "processing_time": "local serialization, projection, decode, and retrieval-message construction; excludes network and Unity",
            "adaptive_assumption": "query purpose is known before token composition; classification cost/error is not included",
            "data_status": "post-hoc synthetic development fixture, not blind independent evaluation",
        },
        "cases": len(cases),
        "sweep": sweep,
        "retrieval_faults_at_50_percent_detail_queries": fault_cases,
        "hashes": {p.name: sha256(p.read_bytes()).hexdigest()
                    for p in (case_path, answer_path, Path(__file__), Path(study.__file__))},
    }
    report_dir = ROOT / "SceneTokenLogs" / datetime.now().strftime("hierarchical-sweep-%Y%m%d-%H%M%S-%f")
    report_dir.mkdir(parents=True, exist_ok=False)
    report_path = report_dir / "report.json"
    report_path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    compact = {
        "report": report_path.relative_to(ROOT).as_posix(),
        "sweep": [{"detail_query_percent": row["detail_query_percent"],
                   "results": {p: {k: v for k, v in row["results"][p].items()
                                   if k in ("accuracy", "bytes", "total_round_trips", "retrieval_requests", "successful_retrievals", "latency_us")}
                              for p in PROFILES}} for row in sweep],
        "retrieval_faults_50_percent": [{"availability": row["availability"],
            "on_demand": {k: row["results"]["on_demand"][k] for k in
                          ("accuracy", "bytes", "extra_round_trips", "retrieval_requests", "successful_retrievals")}}
            for row in fault_cases],
        "classification": result["protocol"]["data_status"],
    }
    (report_dir / "summary.json").write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=False))
    return report_path


if __name__ == "__main__":
    main()
