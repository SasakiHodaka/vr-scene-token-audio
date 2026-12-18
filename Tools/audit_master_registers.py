"""Count the repository's distinct development/research registers without merging them."""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def extract_declared_parent_total(text: str) -> int | None:
    """Read the declared parent count from either legacy or current Japanese wording."""
    unit = chr(0x4ef6) + "|" + chr(0x8389) + chr(0xff76)
    pattern = r"(?m)^.{0,250}?(\d+)\s*(?:" + unit + ")"
    match = re.search(pattern, text)
    if match:
        return int(match.group(1))
    english = re.search(r"(\d+)(?:-item|\s+declared)?\s+parent", text, re.IGNORECASE)
    return int(english.group(1)) if english else None


def audit_registers(root: Path = ROOT) -> dict:
    development = (root / "docs/development-master-list-20261217.md").read_text(encoding="utf-8")
    research_checklist = (root / "docs/masters-checklist.md").read_text(encoding="utf-8")
    ledger_path = root / "docs/research-task-ledger-20261208.csv"
    with ledger_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    dev_done = len(re.findall(r"^\s*- \[x\]", development, re.MULTILINE | re.IGNORECASE))
    dev_open = len(re.findall(r"^\s*- \[ \]", development, re.MULTILINE))
    aggregate = re.search(r"(\d+)\s+checks?:\s*(\d+)\s+checked,\s*(\d+)\s+open", development, re.IGNORECASE)
    if aggregate:
        dev_total, dev_done, dev_open = map(int, aggregate.groups())
    else:
        dev_total = dev_done + dev_open
    checklist_total = re.search(r"(?m)^(\d+)/(\d+)。", research_checklist)
    ledger_ids = [row["ID"] for row in rows]
    ledger_statuses = Counter(row["状態"] for row in rows)
    declared_parent = extract_declared_parent_total(development)
    return {
        "schema": "master-register-audit/1",
        "registers_are_distinct": True,
        "development_master": {
            "declared_parent_total": declared_parent,
            "enumerated_checkbox_count": dev_total,
            "checked": dev_done,
            "open": dev_open,
            "unenumerated_parent_count": (declared_parent - dev_total)
                if declared_parent is not None else None,
        },
        "research_checklist": {
            "declared_checked": int(checklist_total.group(1)) if checklist_total else None,
            "declared_total": int(checklist_total.group(2)) if checklist_total else None,
            "checkbox_checked": len(re.findall(r"^\s*- \[x\]", research_checklist,
                                                re.MULTILINE | re.IGNORECASE)),
            "checkbox_open": len(re.findall(r"^\s*- \[ \]", research_checklist, re.MULTILINE)),
        },
        "research_task_ledger": {
            "rows": len(rows),
            "unique_ids": len(set(ledger_ids)),
            "first_id": ledger_ids[0] if ledger_ids else None,
            "last_id": ledger_ids[-1] if ledger_ids else None,
            "status_counts": dict(sorted(ledger_statuses.items())),
        },
        "crosswalk": {
            "development_checkbox_to_221_parent": "not_row_addressable_in_source",
            "development_master_to_224_ledger": "no_explicit_crosswalk",
            "research_checklist_to_ledger": "separate_register_no_explicit_crosswalk",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit_registers()
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
