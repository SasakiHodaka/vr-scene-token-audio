"""Compare six fixed speech-target context encodings on a synthetic holdout."""
from datetime import datetime, timezone
from hashlib import sha256
import argparse
import json
from pathlib import Path
import statistics
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
from pc_live_context import PARTS, subject

DEFAULT_FIXTURE = ROOT / "docs" / "fixtures" / "speech-context-holdout-v3" / "cases.json"
MAX_AGE_S = 5.0
REPEATS = 100
CURRENT_WORDS = ("これ", "それ", "ここ", "今の", "今持って", "今作業", "作業中", "現在")
ISSUE_WORDS = ("入ら", "はまら", "嵌まら", "付かな", "つかな", "取付", "取り付け", "向き", "確認して", "見て", "ずれて", "固定でき")
PAST_WORDS = ("さっき", "前に", "前の", "過去", "拒否された", "失敗した")


def is_current(text):
    return any(word in text for word in CURRENT_WORDS)


def is_issue(text):
    return any(word in text for word in ISSUE_WORDS)


def is_past_failure(text):
    return any(word in text for word in PAST_WORDS) and any(
        word in text for word in ("拒否", "失敗", "失敗した"))


def valid_events(events, at_s, rejection_only=False):
    return [e for e in events if type(e.get("at_s")) in (int, float)
            and 0 <= at_s - e["at_s"] <= MAX_AGE_S
            and e.get("part") in PARTS
            and (not rejection_only or e.get("action") == "attachment_rejected")]


def unique_candidate(events, basis):
    parts = {event["part"] for event in events}
    if len(parts) != 1:
        return None
    event = max((e for e in events if e["part"] in parts), key=lambda e: e["at_s"])
    return {"part": event["part"], "basis": basis, "evidence_ids": [event["event_id"]]}


def make_summary(case):
    current = None
    target = case.get("current_target")
    if target and target.get("part") in PARTS:
        current = {"part": target["part"], "event_id": target["event_id"]}
    held_parts = [{"part": part, "event_id": event_id}
                  for part, event_id in case.get("held_parts", {}).items()]
    failures = valid_events(case.get("recent_rejections", []), case["at_s"], rejection_only=True)
    failure = None
    if len({e["part"] for e in failures}) == 1 and failures:
        latest = max(failures, key=lambda e: e["at_s"])
        failure = {"part": latest["part"], "event_id": latest["event_id"], "at_s": latest["at_s"]}
    return {"current_candidate": current, "held_parts": held_parts,
            "recent_failure_candidate": failure}


def mode_context(case, mode):
    if mode == "S1":
        return {}
    if mode == "S2":
        return {"current_target": case.get("current_target")}
    if mode == "S3":
        event = case.get("latest_operation")
        return {"latest_operation": event} if event else {}
    if mode == "S4":
        return {"held_parts": case.get("held_parts", {}),
                "recent_rejections": case.get("recent_rejections", [])}
    if mode == "S5":
        return {"summary": make_summary(case)}
    if mode == "S6":
        return {"operation_history": case.get("history", [])}
    raise ValueError(mode)


def resolve(text, context, at_s, mode):
    explicit = subject(text)
    if explicit:
        return {"part": explicit, "basis": "explicit", "evidence_ids": []}
    if mode == "S1":
        return None

    if mode == "S2":
        target = context.get("current_target")
        if is_current(text) and is_issue(text) and target and target.get("part") in PARTS:
            return {"part": target["part"], "basis": "current-target",
                    "evidence_ids": [target["event_id"]]}
        return None

    if mode == "S3":
        event = context.get("latest_operation")
        if event and is_current(text) and event.get("part") in PARTS and at_s - event["at_s"] <= MAX_AGE_S:
            return {"part": event["part"], "basis": "latest-operation",
                    "evidence_ids": [event["event_id"]]}
        return None

    if mode == "S4":
        held = context.get("held_parts", {})
        if is_current(text) and is_issue(text):
            recent = valid_events(context.get("recent_rejections", []), at_s, rejection_only=True)
            rejection_parts = {event["part"] for event in recent}
            if len(held) == 1:
                part, event_id = next(iter(held.items()))
                if rejection_parts and rejection_parts != {part}:
                    return None
                return {"part": part, "basis": "held", "evidence_ids": [event_id]}
            if held:
                return None
            return unique_candidate(recent, "recent-rejection")
        return None

    if mode == "S5":
        summary = context.get("summary", {})
        strong_current = any(word in text for word in ("今の", "今持って", "今作業", "作業中", "現在"))
        if is_past_failure(text):
            candidate = summary.get("recent_failure_candidate")
            if candidate:
                return {"part": candidate["part"], "basis": "failure-summary",
                        "evidence_ids": [candidate["event_id"]]}
            return None
        if is_current(text) and is_issue(text):
            held = summary.get("held_parts", [])
            failure = summary.get("recent_failure_candidate")
            if len(held) > 1:
                return None
            if len(held) == 1:
                candidate = held[0]
                if failure and failure["part"] != candidate["part"] and not strong_current:
                    return None
                return {"part": candidate["part"], "basis": "held-summary",
                        "evidence_ids": [candidate["event_id"]]}
            candidate = summary.get("current_candidate")
            if candidate:
                if held and held[0]["part"] != candidate["part"]:
                    return None
                if failure and failure["part"] != candidate["part"] and not strong_current:
                    return None
                return {"part": candidate["part"], "basis": "current-summary",
                        "evidence_ids": [candidate["event_id"]]}
            candidate = summary.get("recent_failure_candidate")
            if candidate:
                return {"part": candidate["part"], "basis": "failure-summary",
                        "evidence_ids": [candidate["event_id"]]}
        return None

    if mode == "S6":
        events = valid_events(context.get("operation_history", []), at_s)
        if is_past_failure(text):
            return unique_candidate(events, "history-rejection") if all(
                e.get("action") == "attachment_rejected" for e in events) else unique_candidate(
                    [e for e in events if e.get("action") == "attachment_rejected"], "history-rejection")
        if is_current(text) and is_issue(text):
            grabs = [e for e in events if e.get("action") in ("grab", "move", "rotate", "attach")]
            if grabs:
                event = max(grabs, key=lambda e: e["at_s"])
                return {"part": event["part"], "basis": "history-current-operation",
                        "evidence_ids": [event["event_id"]]}
            return unique_candidate([e for e in events if e.get("action") == "attachment_rejected"],
                                    "history-rejection")
    return None


def compact_bytes(case, context):
    payload = {"utterance": {"id": case["id"], "at_s": case["at_s"], "text": case["text"]},
               "scene_token": {"speech_context": context}}
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))


def validate_cases(cases):
    for case in cases:
        events = [*case.get("history", []), *case.get("recent_rejections", [])]
        if case.get("latest_operation"):
            events.append(case["latest_operation"])
        by_id = {event.get("event_id"): event for event in events if event.get("event_id")}
        for part, event_id in case.get("held_parts", {}).items():
            root = by_id.get(event_id)
            if not root or root.get("part") != part or root.get("action") != "grab":
                raise ValueError(f"{case['id']}: held part does not reference a matching grab event")
        target = case.get("current_target")
        if target:
            root = by_id.get(target.get("event_id"))
            if not root or root.get("part") != target.get("part"):
                raise ValueError(f"{case['id']}: current target does not reference a matching event")
        if any(event.get("action") != "attachment_rejected"
               for event in case.get("recent_rejections", [])):
            raise ValueError(f"{case['id']}: rejection list contains a non-rejection event")


def summarize(rows, mode):
    n = len(rows)
    answered = [r for r in rows if r[mode]["part"] is not None]
    correct = sum(r[mode]["part"] == r["expected"] for r in rows)
    gold_targets = sum(r["expected"] is not None for r in rows)
    true_targets = sum(r[mode]["part"] is not None and r[mode]["part"] == r["expected"]
                       for r in rows)
    wrong = sum(r[mode]["part"] is not None and r[mode]["part"] != r["expected"] for r in rows)
    appropriate_abstain = sum(r[mode]["part"] is None and r["expected"] is None for r in rows)
    wrong_abstain = sum(r[mode]["part"] is None and r["expected"] is not None for r in rows)
    ref_rows = [r for r in answered if r[mode]["evidence_ids"]]
    ref_ok = sum(r["reference_valid"][mode] for r in ref_rows)
    latencies = [r["latency_us"][mode] for r in rows]
    ordered = sorted(latencies)
    return {"exact_accuracy": round(correct / n, 4), "correct": correct, "total": n,
            "gold_target_cases": gold_targets, "correct_target_resolutions": true_targets,
            "target_precision": round(true_targets / len(answered), 4) if answered else None,
            "target_recall": round(true_targets / gold_targets, 4) if gold_targets else None,
            "coverage": round(len(answered) / n, 4), "wrong_target_count": wrong,
            "appropriate_abstentions": appropriate_abstain, "wrong_abstentions": wrong_abstain,
            "event_reference_cases": len(ref_rows), "event_reference_valid": ref_ok,
            "payload_bytes_sum": sum(r["payload_bytes"][mode] for r in rows),
            "payload_bytes_mean": round(statistics.mean(r["payload_bytes"][mode] for r in rows), 2),
            "resolver_median_us": round(statistics.median(latencies), 3),
            "resolver_p95_us": round(ordered[max(0, int(len(ordered) * .95 + .999999) - 1)], 3),
            "resolver_max_us": round(max(latencies), 3)}


def reference_is_valid(case, answer):
    if not answer["evidence_ids"]:
        return None
    events = [*case.get("history", [])]
    if case.get("latest_operation"):
        events.append(case["latest_operation"])
    events.extend(case.get("recent_rejections", []))
    by_id = {event.get("event_id"): event for event in events if event.get("event_id")}
    for evidence_id in answer["evidence_ids"]:
        event = by_id.get(evidence_id)
        if not event or event.get("part") != answer["part"]:
            return False
        basis = answer["basis"]
        if basis in ("current-target", "current-summary") and (
                event.get("part") != case.get("current_target", {}).get("part")
                or event.get("event_id") != case.get("current_target", {}).get("event_id")):
            return False
        if basis in ("held", "held-summary") and event.get("action") != "grab":
            return False
        if (basis in ("recent-rejection", "failure-summary", "history-rejection")
                and event.get("action") != "attachment_rejected"):
            return False
        if basis == "latest-operation" and event.get("event_id") != case.get("latest_operation", {}).get("event_id"):
            return False
        if basis == "history-current-operation" and event.get("action") not in ("grab", "move", "rotate", "attach"):
            return False
    return True


def embedded_event_support(mode, case, evidence_id):
    """Whether the selected payload contains enough event fields to check its cited ID."""
    if mode == "S3":
        event = case.get("latest_operation")
        return bool(event and event.get("event_id") == evidence_id
                    and event.get("part") in PARTS and event.get("action"))
    if mode == "S4":
        return any(event.get("event_id") == evidence_id and event.get("part") in PARTS
                   and event.get("action") for event in case.get("recent_rejections", []))
    if mode == "S6":
        return any(event.get("event_id") == evidence_id and event.get("part") in PARTS
                   and event.get("action") for event in case.get("history", []))
    # S2/S5 carry part plus a reference only; they need a shared event table to validate provenance.
    return False


def evaluate(cases):
    modes = ["S1", "S2", "S3", "S4", "S5", "S6"]
    rows = []
    for case in cases:
        contexts = {mode: mode_context(case, mode) for mode in modes}
        outputs, latencies = {}, {}
        for mode in modes:
            start = time.perf_counter_ns()
            outputs[mode] = resolve(case["text"], contexts[mode], case["at_s"], mode)
            latencies[mode] = (time.perf_counter_ns() - start) / 1000
        repeated = {mode: [] for mode in modes}
        for _ in range(REPEATS):
            for mode in modes:
                start = time.perf_counter_ns()
                resolve(case["text"], contexts[mode], case["at_s"], mode)
                repeated[mode].append((time.perf_counter_ns() - start) / 1000)
        for mode in modes:
            latencies[mode] = statistics.median(repeated[mode])
        all_events = case.get("history", [])
        if case.get("latest_operation"):
            all_events = [*all_events, case["latest_operation"]]
        if case.get("recent_rejections"):
            all_events = [*all_events, *case["recent_rejections"]]
        available_ids = sorted({e["event_id"] for e in all_events if e.get("event_id")})
        reference_valid = {mode: reference_is_valid(case, outputs[mode] or {"part": None, "basis": "abstain", "evidence_ids": []})
                           for mode in modes}
        rows.append({"id": case["id"], "text": case["text"], "expected": case["expected_part"],
                     "available_event_ids": available_ids,
                     "context_payloads": contexts,
                     "reference_valid": reference_valid,
                     "payload_bytes": {m: compact_bytes(case, contexts[m]) for m in modes},
                     "latency_us": latencies,
                     **{m: outputs[m] or {"part": None, "basis": "abstain", "evidence_ids": []}
                        for m in modes}})

    no_ref = {}
    for mode in modes:
        answers = []
        for case, row in zip(cases, rows):
            answer = row[mode]["part"]
            if row[mode]["evidence_ids"] and not all(
                    embedded_event_support(mode, case, eid) for eid in row[mode]["evidence_ids"]):
                answer = None
            answers.append(answer)
        no_ref[mode] = {"exact_accuracy": round(sum(a == r["expected"] for a, r in zip(answers, rows)) / len(rows), 4),
                        "wrong_target_count": sum(a is not None and a != r["expected"] for a, r in zip(answers, rows)),
                        "correct_abstentions": sum(a is None and r["expected"] is None for a, r in zip(answers, rows)),
                        "forced_abstentions_due_to_missing_event_table": sum(
                            bool(row[mode]["part"] is not None and row[mode]["evidence_ids"]
                                 and not embedded_event_support(mode, case, eid))
                            for case, row in zip(cases, rows)
                            for eid in row[mode]["evidence_ids"])}

    return {"conditions": {mode: summarize(rows, mode) for mode in modes},
            "without_event_reference_table": no_ref,
            "payload_scope": "UTF-8 compact JSON for utterance id/time/text and the mode-specific speech context only; excludes base Scene Token, transport framing, compression, and network RTT",
            "latency_scope": f"Local Python resolver only; median over {REPEATS} calls per case; excludes context construction, Token generation, ASR, transport, AI, and Unity",
            "max_context_age_s": MAX_AGE_S, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args()
    fixture_path = args.fixture if args.fixture.is_absolute() else ROOT / args.fixture
    fixture_bytes = fixture_path.read_bytes()
    fixture = json.loads(fixture_bytes)
    validate_cases(fixture["cases"])
    result = evaluate(fixture["cases"])
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    out = ROOT / "SceneTokenLogs" / f"speech-context-compare-{run_id}"
    out.mkdir(parents=True)
    report = {"schema": "speech-context-comparison/1", "run_id": run_id,
              "data_origin": fixture["data_origin"],
              "fixture_sha256": sha256(fixture_bytes).hexdigest(),
              "protocol_sha256": sha256((ROOT / "docs" / "speech-context-comparison-v2-protocol.md").read_bytes()).hexdigest(),
              "policy_sha256": sha256(Path(__file__).read_bytes()).hexdigest(), **result}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "cases.json").write_text(json.dumps(result["cases"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out.relative_to(ROOT)), **{k: v for k, v in report.items()
                      if k not in ("cases", "conditions", "without_event_reference_table")},
                      "conditions": result["conditions"],
                      "without_event_reference_table": result["without_event_reference_table"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
