"""Exploratory follow-up. Remove non-speech cues from the frozen transfer cases."""
from collections import Counter
import json
from datetime import datetime

from transfer_study import DATA, ROOT, local, mark, wire


if __name__ == "__main__":
    cases = json.loads((DATA/"cases.json").read_bytes())
    # Preserve schema and prompt so only field contents differ.
    variants = {
        "without_focus": [dict(c,focus=None) for c in cases],
        "speech_only": [dict(c,focus=None,ops=[],motion=[],socket_x=None) for c in cases],
    }
    predictions = {name:local(rows) for name,rows in variants.items()}
    labels = json.loads((DATA/"answers.json").read_bytes())
    for name, outputs in predictions.items():
        for row, result in zip(cases, outputs, strict=True):
            result["id"] = row["id"]
            result["status"] = mark(result["answer"]["referent"] or None, labels[row["id"]]["referent"])
        print(name, Counter(o["status"] for o in outputs))
    path = ROOT/"SceneTokenLogs"/datetime.now().strftime("speech-transfer-%Y%m%d-%H%M%S-%f.json")
    path.write_bytes(wire(predictions))
    print(path)
