"""Forward-only development pilot on a single complete Unity observation stream."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from unity_observation_pipeline import present, read_observations

TASKS = ("next_action", "stall_proxy", "unexpected_target")
STALL_S = 10.0


def summary(trials, task):
    outcomes = [trial[task] for trial in trials]
    scored = [r for r in outcomes if "actual" in r]
    result = dict(anchors=len(trials), eligible=len(scored),
                  excluded=dict(Counter(r["excluded"] for r in outcomes if "excluded" in r)))
    if task != "next_action":
        result["positive"] = sum(r["actual"] for r in scored)
    for method in ("baseline", "online"):
        answered = [r for r in scored if r[method] is not None]
        correct = sum(r[method] == r["actual"] for r in answered)
        stats = dict(answered=len(answered), correct=correct,
                     accuracy=correct / len(answered) if answered else None,
                     coverage=len(answered) / len(scored) if scored else None,
                     lead_s_if_correct=[r["lead_s"] for r in answered if r[method] == r["actual"]])
        if task != "next_action":
            negative = [r for r in answered if not r["actual"]]
            false = sum(r[method] for r in negative)
            stats.update(false_alarms=false, false_positive_rate=false / len(negative) if negative else None)
        result[method] = stats
    result["baseline_correct_on_online_subset"] = sum(
        r["baseline"] == r["actual"] for r in scored if r["online"] is not None)
    return result


def online(targets):
    """Feed one observation per send, retaining counts and only the pending trial."""
    active = set()
    counts = defaultdict(Counter)
    pending = None

    def predict(task, action, baseline):
        local = counts[task, action]
        samples = local or counts[task, None]
        ranked = samples.most_common()
        support = sum(samples.values())
        return dict(baseline=baseline, online=ranked[0][0] if ranked else None,
                    support=support, majority_share=ranked[0][1] / support if support else None,
                    context="action" if local else "global")

    def resolve(task, actual, at):
        pending[task].update(actual=actual, lead_s=round(at - pending["at_s"], 6))
        for context in (pending["action"], None):
            counts[task, context][actual] += 1

    while True:
        row = yield pending
        kind = row["kind"]
        at = row["observed_at_s"]
        if kind == "gap":
            raise ValueError("Cannot score across observation gaps")
        if kind in ("operation", "process") and row.get("known") is not True:
            raise ValueError("Unknown work observations")
        reset = kind == "operation"
        if kind == "process":
            phase = row["process_id"]
            if not present(phase) or row["process_state"] not in ("started", "completed", "not_started"):
                raise ValueError("Unknown phase state")
            started = row["process_state"] == "started"
            reset = (phase in active) != started
            (active.add if started else active.discard)(phase)

        if pending and "stall_proxy" in pending and "actual" not in pending["stall_proxy"] and "excluded" not in pending["stall_proxy"]:
            deadline = pending["at_s"] + STALL_S
            if at >= deadline:
                resolve("stall_proxy", True, deadline)
            elif reset:
                resolve("stall_proxy", False, at)

        if kind != "operation":
            continue
        action = row["action"]
        if action not in ("grab", "release", "attach", "detach"):
            raise ValueError("Unknown operation")
        if pending:
            resolve("next_action", action, at)
            if action != "attach":
                pending["unexpected_target"]["excluded"] = "next_action_not_attach"
            elif row.get("object_id") not in targets or not present(row.get("target_id")):
                pending["unexpected_target"]["excluded"] = "missing_declared_or_observed_target"
            else:
                resolve("unexpected_target", row["target_id"] != targets[row["object_id"]], at)
        pending = dict(sequence=row["sequence"], at_s=at, action=action,
                       next_action=predict("next_action", action, action),
                       stall_proxy=predict("stall_proxy", action, False) if active else dict(excluded="no_active_phase"),
                       unexpected_target=predict("unexpected_target", action, False))


def evaluate(rows, targets=None):
    """Targets must be supplied before replay, with one valid destination per part."""
    if targets is None:
        targets = {}
    if not isinstance(targets, dict) or any(not present(k) or not present(v) for k, v in targets.items()):
        raise ValueError("Expected a part to single destination mapping")
    stream = online(targets)
    pending = next(stream)
    trials = []
    for row in rows:
        pending = stream.send(row)
        if row["kind"] == "operation":
            trials.append(pending)

    if pending:
        for task in TASKS:
            if "actual" not in pending[task] and "excluded" not in pending[task]:
                pending[task]["excluded"] = "right_censored"
    return dict(observations=len(rows), duration_s=rows[-1]["observed_at_s"] - rows[0]["observed_at_s"],
                stall_threshold_s=STALL_S, declared_targets=targets,
                metrics={task: summary(trials, task) for task in TASKS}, trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--targets", type=Path, help="Predeclared fixed part-to-target JSON mapping")
    args = parser.parse_args()
    targets = json.loads(args.targets.read_text(encoding="utf-8-sig")) if args.targets else {}
    digest = sha256(args.log.read_bytes()).hexdigest()
    rows = read_observations(args.log)
    if [r["kind"] for r in rows if r["kind"] in ("session_start", "session_end")] != ["session_start", "session_end"] or (
            rows[0]["kind"] != "session_start" or rows[-1]["kind"] != "session_end"):
        raise ValueError("One complete session required")
    result = evaluate(rows, targets)
    if digest != sha256(args.log.read_bytes()).hexdigest():
        raise ValueError("Capture changed during replay")
    result.update(source_sha256=digest, mode=rows[0]["execution_mode"], session_id=rows[0]["session_id"])
    args.output.mkdir(parents=True)
    (args.output / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result["metrics"]))


if __name__ == "__main__":
    main()
