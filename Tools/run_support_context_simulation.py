"""Paired, synthetic support-context experiment. No human or model-API data."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter_ns


LEARNERS = {
    "misses_prerequisite": (0.25, 0.35, 0.70, 0.75),
    "confuses_target": (0.40, 0.45, 0.55, 0.35),
    "self_checks": (0.65, 0.80, 0.25, 0.50),
}
EXPERTS = {
    "direct": ("explain", 0.92),
    "questioning": ("question", 0.76),
    "verifying": ("prompt", 0.84),
}
TASKS = {
    "wiring": ("board-installed", "board-connector", 0.08, [0.2, 0.0, 0.4]),
    "motor": ("mount-checked", "motor-bracket", 0.15, [-0.3, 0.1, 0.2]),
}
FIELDS = ("speech", "work", "relations", "profile", "trend")
PROFILES = {f"C{n}": FIELDS[:n] for n in range(1, 6)}
PROFILES.update({f"C5_without_{name}": tuple(x for x in FIELDS if x != name) for name in FIELDS})
PROFILES.update({"raw_log": FIELDS, "indexed_log": FIELDS})
STRENGTH = {"watch": 0, "prompt": 1, "question": 2, "hint": 3, "explain": 4}
ASSIST = {"watch": 0.0, "prompt": 0.10, "question": 0.18, "hint": 0.34, "explain": 0.56}
MESSAGES = {
    "watch": "",
    "prompt": "作業手順をもう一度確認してみよう。",
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def observations(world):
    values = {
        "speech": {"asked": world["asked"], "utterance": "Which check comes next?" if world["asked"] else None},
        "work": {"prerequisite_complete": world["ready"], "error": world["error"]},
        "relations": {"target": world["target"], "requires": world["prerequisite"], "assigned": "learner",
                      "position_m": world["position"]},
        "profile": {"previous_success": world["previous_success"], "previous_action": world["previous_action"],
                    "baseline_independent": world["baseline_independent"]},
        "trend": {"prior_errors": world["prior_errors"]},
    }
    return [
        {"field": name, "value": value, "at": world["attempt"], "evidence_id": f'{world["attempt"]}/{name}'}
        for name, value in values.items()
    ]


def transmit(records, profile, missing):
    if profile == "adaptive_context":
        fields = FIELDS[:3]
        # Sender uses only the current recorded error to select extra context.
        if next(row["value"]["error"] for row in records if row["field"] == "work"):
            fields = FIELDS
    else:
        fields = PROFILES[profile]
    selected = [
        row for row in records
        if row["field"] in fields and not (missing and row["field"] == "relations")
    ]
    if profile == "raw_log":
        return b"".join(encode(row) + b"\n" for row in selected)
    index = {row["field"]: row for row in selected}
    if profile == "indexed_log":
        return encode(index)
    return encode({"schema": "support-context/1", "observations": index})


def restore(wire, profile):
    if profile == "raw_log":
        return {row["field"]: row for line in wire.splitlines() if (row := json.loads(line))}
    decoded = json.loads(wire)
    return decoded if profile == "indexed_log" else decoded["observations"]


def choose(data, policy, expert, attempt):
    if not data.get("work", {}).get("error") and not data.get("speech", {}).get("asked"):
        return "watch", "no_observed_need"
    if "work" not in data or "relations" not in data:
        return "question", "confirm_context"
    if policy in {"always_explain", "always_hint"}:
        return {"always_explain": "explain", "always_hint": "hint"}[policy], "fixed_policy"
    if policy == "expert_default":
        return EXPERTS[expert][0], "expert_preference"
    if attempt == 1:
        return "explain", "first_demonstration"
    if data.get("trend", {}).get("prior_errors", 0) >= 2:
        action = "question" if policy == "trend_escalation" else "hint"
        return action, "repeated_errors"
    if data.get("profile", {}).get("previous_success"):
        return "prompt", "fade_after_independent_success"
    return "hint", "offer_check"


def expected_action(world, policy, expert, missing):
    # Evaluate against simulator ground truth, including known delivery loss.
    if not world["error"] and not world["asked"]:
        return "watch"
    if missing:
        return "question"
    if policy in {"always_explain", "always_hint"}:
        return {"always_explain": "explain", "always_hint": "hint"}[policy]
    if policy == "expert_default":
        return EXPERTS[expert][0]
    if world["attempt"] == 1:
        return "explain"
    if policy == "trend_escalation" and world["prior_errors"] >= 2:
        return "question"
    if world["previous_success"] and world["prior_errors"] < 2:
        return "prompt"
    return "hint"


def draw(seed, learner, task, attempt):
    rng = Random(f"support-context/1:{seed}:{learner}:{task}:{attempt}")
    return [rng.random() for _ in range(6)]


def support_text(action, reason, data):
    if reason == "confirm_context":
        return "どの部品と工程について確認していますか？"
    if action in MESSAGES:
        return MESSAGES[action]
    ready = data["work"]["prerequisite_complete"]
    if action == "explain":
        relation = data["relations"]
        if ready:
            return f'対象は {relation["target"]} です。部品の表示と照合しよう。'
        return f'前提工程 {relation["requires"]} を完了してから作業しよう。'
    if action == "question":
        return "対象部品はどう見分けられる？" if ready else "作業前にどの工程の完了を確認する？"
    return "部品と作業手順の表示を見比べよう。" if ready else "手順の前提工程欄を確認しよう。"


def trial(seed, learner, expert, task, profile, policy, missing, learning, *,
          persona_shift=0, growth_model="original", tasks=TASKS):
    skill, initiative, question_rate, prerequisite_bias = LEARNERS[learner]
    skill = min(0.95, max(0.05, skill + persona_shift))
    initiative = min(0.95, max(0.05, initiative + persona_shift))
    question_rate = min(0.95, max(0.05, question_rate - persona_shift))
    prerequisite, target, difficulty, position = tasks[task]
    other_task = list(tasks)[(list(tasks).index(task) + 1) % len(tasks)]
    previous_success = False
    previous_action = "watch"
    prior_errors = 0
    baseline_independent = None
    for attempt in range(7):
        stage = "pre" if attempt == 0 else "transfer" if attempt == 6 else "post" if attempt == 5 else "practice"
        if stage == "transfer":
            prerequisite, target, difficulty, position = tasks[other_task]
        error_draw, type_draw, question_draw, initiative_draw, success_draw, correction_draw = draw(
            seed, learner, task, attempt
        )
        probability = max(0.05, skill - difficulty)
        error = error_draw >= probability
        ready = not (error and type_draw < prerequisite_bias)
        autonomous_check = error and initiative_draw < initiative
        asked = error and not autonomous_check and question_draw < question_rate
        world = dict(attempt=attempt, ready=ready, error=error, asked=asked, target=target, position=position,
                     prerequisite=prerequisite, previous_success=previous_success,
                     previous_action=previous_action, prior_errors=prior_errors,
                     baseline_independent=baseline_independent)
        records = observations(world)
        started = perf_counter_ns()
        wire = transmit(records, profile, missing)
        restored = restore(wire, profile)
        data = {key: row["value"] for key, row in restored.items()}
        if stage == "practice" and policy != "no_support":
            action, reason = choose(data, policy, expert, attempt)
            expected = expected_action(world, policy, expert, missing)
        else:
            action = expected = "watch"
            reason = "assessment_without_support"
        elapsed_us = (perf_counter_ns() - started) / 1000
        message = support_text(action, reason, data)
        boost = 0.0 if reason == "confirm_context" else ASSIST[action] * EXPERTS[expert][1]
        self_corrected = autonomous_check and correction_draw < skill
        success = not error or self_corrected or (boost > 0 and success_draw < boost)
        independent = success and action == "watch"
        if stage == "pre":
            baseline_independent = independent
        if stage == "practice":
            gain = (0.035 if independent or self_corrected else 0.02 if success else 0)
            if growth_model == "practice_only":
                gain = 0.025
            elif growth_model == "instruction":
                gain = (0.045 if action == "explain" else 0.025) if success else 0
            skill = min(0.97, skill + learning * gain)
            previous_success = independent
            previous_action = action
            prior_errors = prior_errors + 1 if error and not success else 0
        target_matches = data.get("relations", {}).get("target") == target
        expected_fields = {row["field"]: row for row in records}
        correct_fields = sum(row == expected_fields.get(key) for key, row in restored.items())
        yield dict(seed=seed, learner=learner, expert=expert, task=task, profile=profile, policy=policy,
                   attempt=attempt, stage=stage, relation_missing=int(missing), learning=learning,
                   error=int(error), stuck_seconds=(4 if self_corrected else 8 if success else 15) if error else 0,
                   retry=int(error and success), asked=int(asked), autonomous_check=int(autonomous_check),
                   task_context=other_task if stage == "transfer" else task, initial_probability=round(max(0.05, LEARNERS[learner][0] + persona_shift - tasks[task][2]), 3),
                   action=action, strength=STRENGTH[action], expected_action=expected,
                   correct_action=int(action == expected), unnecessary=int(STRENGTH[action] > STRENGTH[expected]),
                   direct_answer=int(action == "explain"), reason=reason, support_text=message, success=int(success),
                   independent=int(independent), target_correct=int(target_matches),
                   context_correct=correct_fields, context_total=len(records),
                   traceable=correct_fields, evidence_ids="|".join(row["evidence_id"] for row in restored.values()),
                   payload=wire.decode(), bytes=len(wire), processing_us=elapsed_us)


def summarize(rows, dimensions):
    groups = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in dimensions)
        groups[key].append(row)
    result = []
    for key, group in sorted(groups.items()):
        counts = {name: sum(row[name] for row in group) for name in (
            "error", "autonomous_check", "asked", "retry", "success", "independent", "correct_action",
            "unnecessary", "direct_answer", "context_correct", "context_total", "traceable",
        )}
        result.append(dict(zip(dimensions, key),
                           rows=len(group), **counts, mean_strength=mean(row["strength"] for row in group),
                           mean_stuck_seconds=mean(row["stuck_seconds"] for row in group),
                           mean_bytes=mean(row["bytes"] for row in group),
                           median_processing_us=median(row["processing_us"] for row in group)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, default=30)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    rows = [
        row
        for condition in product(range(args.seeds), LEARNERS, EXPERTS, TASKS, PROFILES,
                                 ("expert_default", "adaptive"), (False, True), (0, 1))
        for row in trial(*condition)
    ]
    with (args.output / "trials.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    dimensions = ("profile", "policy", "relation_missing", "learning", "stage")
    aggregate = summarize(rows, dimensions)
    for filename, table in (
        ("metrics.csv", aggregate),
        ("metrics_by_learner_task.csv", summarize(rows, dimensions + ("learner", "task"))),
    ):
        with (args.output / filename).open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, table[0])
            writer.writeheader()
            writer.writerows(table)
    report = {
        "schema": "support-context-experiment/1", "synthetic": True,
        "seeds": list(range(args.seeds)), "profiles": PROFILES, "tasks": TASKS,
        "learners": LEARNERS, "experts": EXPERTS, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "rows": len(rows), "summary": aggregate,
    }
    (args.output / "summary.json").write_bytes(encode(report) + b"\n")
    print(f"{len(rows)} synthetic attempts")


if __name__ == "__main__":
    main()
