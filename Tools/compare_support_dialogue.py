"""Compare six information views on frozen dialogue and short synthetic rollouts."""

import argparse
import csv
from pathlib import Path

from run_support_context_simulation import ASSIST, EXPERTS, LEARNERS, STRENGTH, draw, encode, support_text
from unity_observation_pipeline import load_json

VIEWS = {
    "S1": ("speech",),
    "S2": ("speech", "work"),
    "S3": ("speech", "work", "relations", "spatial_operation"),
    "S4": ("speech", "work", "profile"),
    "S5": ("speech", "work", "relations", "spatial_operation", "profile", "trend"),
}


def project(snapshot, view):
    if view == "S6":
        fields = ["speech", "work"]
        if snapshot["work"]["error"] or "迷っています" in snapshot["speech"]["learner"]:
            fields.append("relations")
            fields.append("profile")
            if snapshot["phase"] == "practice":
                fields.append("trend")
    else:
        fields = VIEWS[view]
    return {field: snapshot[field] for field in fields if field in snapshot}


def choose(data, phase, mentor, method, revised=True):
    """Use conversational cues explicitly, while separating assertion from observation."""
    speech = data["speech"]
    if "前提を確認します" in speech["learner"]:
        return "watch", "self_check_announced"
    missing_context = "relations" not in data if revised else "work" not in data
    if ("前提が未完了です" in speech["expert"] and missing_context
            and data.get("work", {}).get("prerequisite_complete") is not True):
        return "hint", "reported_prerequisite"
    if not data.get("work", {}).get("error") and "迷っています" not in speech["learner"]:
        return "watch", "no_blocker_reported"
    if "work" not in data or "relations" not in data:
        return "question", "confirm_context"
    if phase == "first":
        return "explain", "demonstration"
    if method == "evidence_first":
        if not data["work"].get("prerequisite_complete"):
            return "hint", "prerequisite_check"
        if data.get("profile", {}).get("previous_success"):
            return "watch", "previous_independent_success"
        return "question", "identify_part"
    if data.get("trend", {}).get("prior_errors", 0) >= 2:
        return "question", "repeated_errors"
    if data.get("profile", {}).get("previous_success"):
        return "watch", "previous_independent_success"
    return EXPERTS[mentor][0], "mentor_style"


def inspect(snapshot, view, method, revised=True):
    data = project(snapshot, view)
    action, reason = choose(data, snapshot["phase"], snapshot["mentor"], method, revised)
    wording = ("熟練者が挙げた前提を、手順表で確かめてみましょう。"
               if reason == "reported_prerequisite" else support_text(action, reason, data))
    return data, action, reason, wording


def fixed_rows(cases, revised=True):
    for case in cases:
        for method in ("staged", "evidence_first"):
            for view in (*VIEWS, "S6"):
                data, action, reason, wording = inspect(case, view, method, revised)
                yield dict(case=case["id"], method=method, view=view, expected=case["expected"][method],
                           action=action, correct=int(action == case["expected"][method]), reason=reason,
                           advice=wording, fields="|".join(data), payload_bytes=len(encode(data)),
                           explicit_claim_from_missing_context=int(action == "explain" and "relations" not in data))


def dialogue_rows(seed):
    for learner, (baseline, initiative, question_rate, _) in LEARNERS.items():
        for mentor in EXPERTS:
            for view in (*VIEWS, "S6"):
                skill = baseline
                previous_success = False
                failures = 0
                for index, phase in enumerate(("first", "practice", "independent"), 1):
                    error_draw, _, question_draw, initiative_draw, success_draw, _ = draw(seed, learner, "motor", index)
                    error = error_draw > skill
                    self_check = error and initiative_draw < initiative
                    asks = error and not self_check and question_draw < question_rate
                    speech = ("作業前の前提を確認します。" if self_check
                              else "次の操作に迷っています。" if asks else "作業を進めます。")
                    state = dict(
                        speech={"learner": speech, "expert": "何を確認したか説明してください。"},
                        work={"error": error, "prerequisite_complete": not error},
                        relations={"target": "motor-bracket", "requires": "mount-checked"},
                        spatial_operation={"relative_side": "right", "last_operation": "attempt_attach"},
                        profile={"previous_success": previous_success}, trend={"prior_errors": failures},
                        phase=phase, mentor=mentor,
                    )
                    if phase == "independent":
                        action, wording = "watch", ""
                    else:
                        _, action, _, wording = inspect(state, view, "staged")
                    benefit = ASSIST[action] * EXPERTS[mentor][1]
                    success = not error or self_check or success_draw < benefit
                    independent = success and action == "watch"
                    if phase != "independent" and success:
                        skill = min(0.97, skill + (0.035 if independent else 0.02))
                    failures = failures + 1 if not success else 0
                    previous_success = independent
                    yield dict(seed=seed, learner=learner, mentor=mentor, view=view, phase=phase, utterance=speech,
                               expert_utterance=state["speech"]["expert"], action=action, advice=wording,
                               stuck=int(error), self_check=int(self_check), asked=int(asks),
                               support_strength=STRENGTH[action], success=int(success), failure=int(not success),
                               independent_success=int(independent))


def dump(path, rows):
    rows = list(rows)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases = load_json(args.fixture.read_bytes())
    print(dump(args.output / "fixed.csv", fixed_rows(cases)), "frozen comparisons")
    dump(args.output / "fixed-before.csv", fixed_rows(cases, revised=False))
    print(dump(args.output / "rollouts.csv", (row for seed in (771, 772, 773) for row in dialogue_rows(seed))),
          "synthetic turns")


if __name__ == "__main__":
    main()
