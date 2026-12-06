"""Compare single-field removals using the local prerequisite-advice rule."""
import argparse
import copy
import csv
from pathlib import Path

from scene_token_advice_check import check_advice
from unity_observation_pipeline import Receiver, deliver, encode, load_json


VARIANTS = (
    ("full", "baseline"),
    ("process_state", "decision"),
    ("prerequisite_relation", "decision"),
    ("utterance_target", "not_used_by_rule"),
    ("observation_time", "not_used_by_rule"),
    ("evidence_id", "reporting_only"),
    ("process_evidence_record", "decision_and_trace"),
    ("relation_evidence_record", "decision_and_trace"),
    ("support_history_ref", "not_implemented_ref"),
    ("support_history_data", "not_implemented_lookup"),
)

EXPECTED = {"A": "applicable", "B": "stop", "C": "hold", "D": "hold", "E": "hold"}


def metrics(expected, actual, trace):
    return {
        "expected_decision": expected,
        "actual_decision": actual,
        "correct": int(actual == expected) if actual else "",
        "false_assertion": int(actual != expected and actual in ("applicable", "stop")) if actual else "",
        "unnecessary_confirmation": int(actual == "hold" and expected != "hold") if actual else "",
        "traceability": trace,
    }


def ablation_rows(case, packet, definition):
    baseline = Receiver(encode(packet))
    full_decision = check_advice(baseline, definition)["decision"]
    process = definition["prerequisite_process_id"]
    relation = definition["requires_relation_id"]
    state_key = encode(["process", process, "state"]).decode()
    for field, scope in VARIANTS:
        projected = copy.deepcopy(packet)
        snapshot = projected["tokens"][-1]["snapshot"]
        if field == "process_state":
            snapshot["process_states"].pop(process, None)
            snapshot["state_end"].pop(state_key, None)
        elif field == "prerequisite_relation":
            snapshot["relations"].pop(relation, None)
        elif field == "utterance_target":
            snapshot["relations"] = {
                key: value for key, value in snapshot["relations"].items()
                if value["kind"] != "refers_to"
            }
        elif field in ("process_evidence_record", "relation_evidence_record"):
            records = snapshot["state_end"] if field == "process_evidence_record" else snapshot["relations"]
            key = state_key if field == "process_evidence_record" else relation
            if key in records:
                # Keep the state, edge and IDs, while removing the observation
                # from both locations that the receiver can use to resolve it.
                root_id = records[key]["evidence_id"]
                snapshot["evidence"].pop(root_id, None)
                for token in projected["tokens"]:
                    token["events"] = [event for event in token["events"] if event["event_id"] != root_id]
        receiver = Receiver(encode(projected))
        verdict = check_advice(receiver, definition)
        ids = list(verdict["process_state_evidence_ids"])
        if verdict["relation_evidence_id"]:
            ids.append(verdict["relation_evidence_id"])
        if field == "evidence_id":
            ids.clear()
        missing_ids = [eid for eid in ids if eid not in receiver.evidence]
        if scope.startswith("not_"):
            trace = "not_evaluated"
            changed = ""
        else:
            trace = "missing" if missing_ids else "resolved" if ids else "no_ids"
            changed = int(verdict["decision"] != full_decision)
        actual = verdict["decision"] if not scope.startswith("not_") else ""
        yield {
            "case": case, "removed": field, "scope": scope, "baseline": full_decision,
            "decision": actual,
            "decision_changed": changed, "reason": verdict["reason"] if changed != "" else "",
            "state": verdict["process_state_status"],
            "relation_id": "" if field == "evidence_id" or changed == "" else verdict["relation_id"],
            "evidence_ids": "|".join(ids) if changed != "" else "",
            "trace": trace,
            "missing_evidence_ids": "|".join(missing_ids) if changed != "" else "",
            **metrics(EXPECTED[case], actual, trace),
        }


def supplemental_rows(incomplete_packet, packet, definition):
    """Controlled fixtures with independent expectations for new rule branches."""
    receiver = Receiver(encode(packet))
    state = receiver.query({
        "kind": "state", "domain": "process",
        "entity": definition["prerequisite_process_id"], "field": "state",
    })
    evidence = state["evidence_ids"]
    observation = receiver.evidence[evidence[0]]
    # Test inputs. A newer observation must postdate the advice request.
    requested_at = 2.22
    history = {"trial-fixture": {"failed_attempts": 2}}
    trial_id = "trial-fixture"
    target = definition["addressed_process_id"]
    incomplete = Receiver(encode(incomplete_packet))

    def targeted_advice(candidate):
        if candidate is None:
            return "hold"
        mapping = dict(definition, addressed_process_id=candidate)
        return check_advice(incomplete, mapping)["decision"]

    def timing(observed_at, process_state):
        if observed_at is None or observed_at < requested_at or process_state is None:
            return "hold"
        return "stop" if process_state == "completed" else "applicable"

    def repeated_support(ref, records):
        previous = records.get(ref)
        return "hint" if previous and previous["failed_attempts"] >= 2 else "check_question"

    cases = (
        ("F_ambiguous", "hold", (
            ("full", targeted_advice(None), []),
        )),
        ("G_target_confirmed", "applicable", (
            ("full", targeted_advice(target), ["fixture-target"]),
            ("utterance_target", targeted_advice(None), []),
        )),
        ("H_completed_while_waiting", "stop", (
            ("full", timing(observation["observed_at_s"], state["value"]), evidence),
            ("observation_time", timing(None, state["value"]), evidence),
            ("process_state", timing(observation["observed_at_s"], None), evidence),
        )),
        ("I_repeated_support", "hint", (
            ("full", repeated_support(trial_id, history), [trial_id]),
            ("support_history_ref", repeated_support(None, history), []),
            ("support_history_data", repeated_support(trial_id, {}), [trial_id]),
        )),
    )
    for case, expected, variants in cases:
        baseline = variants[0][1]
        for removed, actual, ids in variants:
            trace = "missing" if removed == "support_history_data" else "resolved" if ids else "no_ids"
            yield {
                "case": case, "removed": removed, "scope": "controlled_fixture",
                "baseline": baseline, "decision": actual, "decision_changed": int(actual != baseline),
                "reason": "", "state": "", "relation_id": "",
                "evidence_ids": "|".join(ids), "trace": trace,
                "missing_evidence_ids": "|".join(ids) if trace == "missing" else "",
                **metrics(expected, actual, trace),
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the A/B/C experiment fixtures")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    definition = load_json((args.directory / "advice-work-definition.json").read_bytes())
    rows = []
    for case, filename in (
        ("A", "case-A-token.json"), ("B", "case-B-marker-token.json"),
        ("C", "advice-case-C-token.json"), ("D", "case-A-token.json"), ("E", "case-A-token.json"),
    ):
        source = load_json((args.directory / filename).read_bytes())
        packet = deliver(source, "F", len(source["tokens"]) - 1)
        mapping = definition
        if case == "D":
            packet["tokens"][-1]["snapshot"]["relations"].pop(definition["requires_relation_id"], None)
        elif case == "E":
            mapping = dict(definition, addressed_process_id="P03")
        rows.extend(ablation_rows(case, packet, mapping))
        if case == "A":
            incomplete_packet = packet
        if case == "B":
            completed_packet = packet
    rows.extend(supplemental_rows(incomplete_packet, completed_packet, definition))
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
