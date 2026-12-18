"""Train and test an opt-in, session-separated Scene Token policy from reviewed labels."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from unity_observation_pipeline import encode, key, load_json

SCHEMA = "scene-token-learned-policy/1"
LABELS = {
    "composition": tuple(f"C{i}" for i in range(1, 7)),
    "support_needed": ("yes", "no"),
    "action": ("clarify", "hint", "direct", "status", "hold"),
}


def context_key(token, task, skill="unknown", *, part=None, personal=False):
    meta = token["metadata"]
    snapshot = token["tokens"][-1]["snapshot"]
    state = snapshot["state_end"].get(key("process", task, "state"), {}).get("value")
    context = [meta["execution_mode"], meta.get("support_condition"), state, skill]
    if personal:
        action = snapshot["state_end"].get(key("operation", part, "last_action"), {}).get("value")
        context.extend([task, action])
    return encode(context).decode("utf8")


def reviewed_rows(rows, *, personal=False):
    for row in rows:
        annotation = row.get("training_annotation")
        if annotation is None:
            continue
        token = row["token"]
        meta = token["metadata"]
        if any(row[field] != meta[field] for field in ("session_id", "clock_id")):
            raise ValueError("Training row and Token identities differ")
        context = row.get("personal_learning_context" if personal else "learning_context")
        if context is None:
            continue  # Older exports may replace the decision Token with a later display boundary.
        mode, condition, _, skill, *scope = load_json(context)
        if len(scope) != (2 if personal else 0):
            raise ValueError("Invalid learning context scope")
        if (mode, condition) != (meta["execution_mode"], meta.get("support_condition")):
            raise ValueError("Learning context does not match the Token metadata")
        if skill not in ("unknown", "novice", "experienced"):
            raise ValueError("Unsupported learning context skill")
        yield row["session_id"], context, annotation["labels"]


def train(rows, learner_id=None):
    if learner_id is not None:
        if not learner_id.strip():
            raise ValueError("Learner ID must be a nonempty pseudonym")
        rows = [row for row in rows if row.get("learner_id") == learner_id]
    training_sessions = {row["session_id"] for row in rows}
    groups = {}
    for session, context, labels in reviewed_rows(rows, personal=learner_id is not None):
        for field, choices in LABELS.items():
            if field not in labels:
                continue
            label = labels[field]
            if label not in choices:
                raise ValueError(f"Unsupported reviewed label for {field}")
            groups.setdefault(context, {}).setdefault(field, {}).setdefault(session, set()).add(label)
    rules = {}
    for context, fields in groups.items():
        for field, sessions in fields.items():
            votes = set().union(*sessions.values())
            if len(sessions) >= 2 and len(votes) == 1:
                rules.setdefault(context, {})[field] = next(iter(votes))
    if not rules:
        raise ValueError("No policy rule has agreement across two reviewed sessions")
    return {"schema": SCHEMA, "training_sessions": sorted(training_sessions), "rules": rules,
            **({"learner_id": learner_id} if learner_id is not None else {})}


def load_policy(path):
    raw = path.read_bytes()
    policy = load_json(raw)
    if policy.get("schema") != SCHEMA or not isinstance(policy.get("rules"), dict):
        raise ValueError("Unsupported policy artifact")
    if "learner_id" in policy and (not isinstance(policy["learner_id"], str) or not policy["learner_id"].strip()):
        raise ValueError("Invalid personal policy learner ID")
    sessions = policy.get("training_sessions")
    if not isinstance(sessions, list) or not all(isinstance(session, str) for session in sessions):
        raise ValueError("A policy must identify its training sessions")
    for entry in policy["rules"].values():
        if not isinstance(entry, dict) or any(field not in LABELS or label not in LABELS[field]
                                               for field, label in entry.items()):
            raise ValueError("Invalid policy rule")
    return policy, sha256(raw).hexdigest()


def evaluate(policy, rows):
    if "learner_id" in policy and any(row.get("learner_id") != policy["learner_id"] for row in rows):
        raise ValueError("Test captures belong to another learner")
    if set(policy["training_sessions"]) & {row["session_id"] for row in rows}:
        raise ValueError("Test captures overlap with training captures")
    counts = {field: Counter(correct=0, wrong=0, abstained=0) for field in LABELS}
    for _, context, labels in reviewed_rows(rows, personal="learner_id" in policy):
        for field in LABELS.keys() & labels.keys():
            predicted = policy["rules"].get(context, {}).get(field)
            status = "abstained" if predicted is None else "correct" if predicted == labels[field] else "wrong"
            counts[field][status] += 1
    return {"counts": counts, "test_sessions": sorted({row["session_id"] for row in rows})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("train", "evaluate"))
    parser.add_argument("dataset", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--learner-id", help="Train using only reviewed episodes of this learner")
    args = parser.parse_args()
    source = args.dataset.read_bytes()
    rows = [load_json(line) for line in source.splitlines() if line.strip()]
    if args.command == "train":
        policy = train(rows, args.learner_id)
        policy["training_sha256"] = sha256(source).hexdigest()
        with args.model.open("xb") as output:
            output.write(encode(policy) + b"\n")
    else:
        policy, digest = load_policy(args.model)
        print(encode({"model_sha256": digest, **evaluate(policy, rows)}).decode("utf8"))


if __name__ == "__main__":
    main()
