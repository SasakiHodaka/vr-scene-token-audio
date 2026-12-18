"""Reproduce the paired exploratory comparison in docs/e1-pc-plan.md."""
import json
import random
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import product
from pathlib import Path

import study_task_information as study

SEED = 20261215
PROFILES = ("state", "history", "summary", "summary_count")
DOCS = study.ROOT / "docs"


def cases():
    rng = random.Random(SEED)
    for _ in range(2):
        flags = list(product((False, True), repeat=5))
        rng.shuffle(flags)
        for bits in flags:
            yield bits, rng.choice([0, 90, 180]), rng.choice(["Which socket?", "Ready?"])


def scenario(case, protocol, shared):
    (reject, wait, leg, board, detach), yaw, question = case
    commands = protocol["start"][:-1] + ["ask " + question]
    if reject:
        commands.append("mount board-slot")
    if wait:
        commands.append("wait 12")
    if leg:
        commands.extend(["release", "grab magnetic-leg"])
    commands.extend(["mount leg-socket", "grab upper-board"])
    if board:
        commands.extend(["release", "grab upper-board"])
    commands.extend(["move 1 1 0", f"rotate {yaw}", "mount board-slot"])
    if detach:
        commands.extend(["detach upper-board", "grab upper-board", "mount board-slot"])
    state = dict(shared, yaw=yaw, question=question)
    del state["detached"]
    truth = dict(state=state, events=dict(rejected=reject, pause=wait, detached=detach),
                 counts=dict(grabs=3 + leg + board + detach, board_grabs=1 + board + detach))
    return commands + ["end"], truth


def answers(data):
    result = study.decode(data)
    if isinstance(data.get("history"), list):
        result["board_grabs"] = sum(e[:2] == ["grab", "upper-board"] for e in data["history"])
    return result


def score(actual, expected):
    def matches(value, target):
        # bool is an int subclass in Python, but these labels are distinct.
        if isinstance(value, bool) != isinstance(target, bool):
            return False
        return value == target
    return Counter("missing" if k not in actual else "correct" if matches(actual[k], v) else "wrong"
                   for k, v in expected.items())


def replay(name, commands):
    trial = study.Trial(name)
    for command in commands:
        trial.command(command)
    if not trial.closed or trial.held or trial.installed != {
            "magnetic-leg": "leg-socket", "upper-board": "board-slot"}:
        raise ValueError(f"Incomplete assembly {name}")
    return trial.observations


def run(folder):
    folder.mkdir(parents=True)
    inputs = [DOCS / f for f in ("e1-pc-plan.md", "pc-rework-protocol.json", "pc-rework-answers.json")]
    inputs += [Path(__file__), Path(study.__file__), Path(study.__file__).with_name("pc_rework_trial.py")]
    hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in inputs}
    protocol, labels = [json.loads(p.read_text(encoding="utf-8-sig")) for p in inputs[1:3]]
    totals = {p: Counter() for p in PROFILES}
    forecast = {}
    trials = []
    for i, case in enumerate(cases()):
        name = f"pc{i:03}"
        commands, truth = scenario(case, protocol, labels["shared"])
        rows = replay(name, commands)
        (folder / (name + ".jsonl")).write_bytes(b"".join(study.encode(r) + b"\n" for r in rows))
        packet = study.produce(rows, {})
        record = dict(name=name, commands=commands, truth=truth, profiles={})
        for profile in PROFILES:
            raw = study.encode(study.project(rows, packet, profile))
            actual = answers(json.loads(raw))
            results = Counter(bytes=len(raw))
            for group, expected in truth.items():
                for key, count in score(actual, expected).items():
                    results[group + "_" + key] += count
            totals[profile].update(results)
            record["profiles"][profile] = dict(scores=results, answers=actual)
        metrics = study.evaluate(rows, {"magnetic-leg": "leg-socket", "upper-board": "board-slot"})["metrics"]
        record["forecast"] = metrics
        for task, stats in metrics.items():
            total = forecast.setdefault(task, Counter())
            total["eligible"] += stats["eligible"]
            total["matched_baseline"] += stats["baseline_correct_on_online_subset"]
            for method in ("baseline", "online"):
                for key in ("correct", "answered"):
                    total[method + "_" + key] += stats[method][key]
        trials.append(record)
    result = dict(seed=SEED, hashes=hashes, totals=totals, forecast=forecast, trials=trials)
    (folder / "results.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(totals, forecast)


if __name__ == "__main__":
    dest = study.ROOT / "SceneTokenLogs" / datetime.now().strftime("e1-%Y%m%d-%H%M%S-%f")
    print(dest, flush=True)
    run(dest)
