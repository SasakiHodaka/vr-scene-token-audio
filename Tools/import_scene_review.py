"""Audit returned independent review records against the separate author key."""
import argparse
import ast
import csv
import json
from pathlib import Path


def parse_value(text):
    try:
        return json.loads(text)
    except ValueError:
        try:
            return ast.literal_eval(text)
        except (SyntaxError, ValueError):
            return text.strip()


def reconcile(answers, key):
    known = {item["review_id"]: item for item in key}
    seen, rows = set(), []
    for answer in answers:
        if None in answer:
            raise ValueError("Review row has extra columns")
        answer = {key: value or "" for key, value in answer.items()}
        identifier = answer["review_id"]
        if identifier not in known or identifier in seen:
            raise ValueError(f"Unknown or duplicated review ID: {identifier}")
        seen.add(identifier)
        if not answer["annotator"].strip():
            if any(value.strip() for k, value in answer.items() if k != "review_id"):
                raise ValueError(f"Missing annotator: {identifier}")
            continue
        for field in ("candidate_correct", "hold_appropriate"):
            if answer[field] not in ("yes", "no", "unknown", "na"):
                raise ValueError(f"Invalid label for {identifier}: {field}")
        expected = answer["expected_value"].strip()
        authored = known[identifier]["expected"]
        comparable = expected and expected.lower() not in ("unknown", "na")
        rows.append({**answer, "author_expected": authored, "expected_agrees":
                     parse_value(expected) == parse_value(authored) if comparable else None})
    return {"total": len(known), "submitted": len(rows),
            "comparable": sum(row["expected_agrees"] is not None for row in rows),
            "agreements": sum(row["expected_agrees"] is True for row in rows),
            "disagreements": [row for row in rows if row["expected_agrees"] is False],
            "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path)
    parser.add_argument("key", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.responses.open(encoding="utf-8-sig", newline="") as f:
        result = reconcile(csv.DictReader(f), json.loads(args.key.read_bytes()))
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f'{result["submitted"]}/{result["total"]} returned; {result["comparable"]} comparable')


if __name__ == "__main__":
    main()
