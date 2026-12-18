"""Compare a task-agnostic character-ngram baseline against the existing intent rules."""

import argparse
from collections import Counter
from hashlib import sha256
from math import sqrt
from pathlib import Path
import re

from evaluate_scene_token_retrieval import causal_inputs
from scene_token_question_projection import OPEN_QUESTION, OTHER_INTENTS, QUESTION
from unity_observation_pipeline import encode, load_json, read_observations


def features(text):
    clean = re.sub(r"[\W_]+", "", text.casefold())
    grams = Counter(clean[start:start + width] for width in (2, 3) for start in range(len(clean) - width + 1))
    scale = sqrt(sum(value * value for value in grams.values())) or 1
    return {key: value / scale for key, value in grams.items()}


def predict(text, examples):
    if not OPEN_QUESTION.search(text):
        return None, 0
    query = features(text)
    scores = sorted((max(sum(query.get(key, 0) * value for key, value in sample.items()) for sample in samples), label)
                    for label, samples in examples.items())
    confidence, candidate = scores[-1]
    # Fixed conservative thresholds applied equally across tasks.
    return (candidate if confidence >= .12 and confidence - scores[-2][0] >= .02 else None), confidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("development", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = load_json(args.development.read_bytes())
    training = {label: [features(text) for text in examples] for label, examples in raw.items()}
    observation_path = args.holdout / "observations.jsonl"
    design = args.holdout / "design.json"
    if design.is_file():
        labels = load_json(design.read_bytes())["labels"]
        requests = [{key: label[key] for key in ("speaker_id", "utterance_id")} for label in labels]
        paths = [observation_path, design]
    else:
        paths = [args.holdout / name for name in ("requests.json", "labels.json", "observations.jsonl")]
        requests, labels = [load_json(path.read_bytes()) for path in paths[:2]]
    observations = read_observations(observation_path)
    references = {(label["speaker_id"], label["utterance_id"]): label["intent"] for label in labels}
    rows = []
    for request in requests:
        _, _, _, transcript, _ = causal_inputs(observations, request)
        text = transcript["evidence_note"]
        if any(text in examples for examples in raw.values()):
            raise ValueError("Development and evaluation contain identical utterances")
        old = "ask_mount_location" if QUESTION.search(text) else next(
            (intent for intent, pattern in OTHER_INTENTS.items() if pattern.search(text)), None)
        candidate, confidence = predict(text, training)
        key = request["speaker_id"], request["utterance_id"]
        rows.append({"utterance_id": key[1], "expected": references[key], "existing": old, "candidate": candidate,
                     "similarity": confidence})
    with args.output.open("xb") as stream:
        stream.write(encode({"scope": "lexical method probe; no external model, target or action inference",
                             "inputs": {str(path): sha256(path.read_bytes()).hexdigest() for path in [args.development, *paths]},
                             "rows": rows}))


if __name__ == "__main__":
    main()
