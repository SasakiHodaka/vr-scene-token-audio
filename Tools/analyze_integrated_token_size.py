"""Break down serialized sizes in an already generated integrated Scene Token."""
import argparse
import json
from pathlib import Path


def analyze(document_path):
    doc = json.loads(Path(document_path).read_text(encoding="utf-8"))
    token = doc.get("token", doc)
    encode = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    deduplicated = json.loads(json.dumps(token))
    metadata = deduplicated.get("extensions", {}).get("source_metadata", {})
    duplicated_evidence_bytes = len(encode(metadata["evidence"])) if isinstance(metadata, dict) and "evidence" in metadata else 0
    if isinstance(metadata, dict):
        metadata.pop("evidence", None)
        deduplicated["extensions"]["evidence_location"] = "layers.on_demand_detail.evidence"
    return {"schema": token.get("schema"),
            "recorded_token_bytes": doc.get("token_bytes"),
            "canonical_total_bytes": len(encode(token)),
            "deduplicated_extension_variant_bytes": len(encode(deduplicated)),
            "duplicated_evidence_bytes_removed": duplicated_evidence_bytes,
            "top_level_bytes": {key: len(encode(value)) for key, value in token.items()},
            "layer_field_bytes": {layer: {key: len(encode(value)) for key, value in fields.items()}
                                  for layer, fields in token["layers"].items()},
            "measurement": "UTF-8 compact JSON for each subtree; subtree bytes include repeated braces/commas and do not sum exactly to the whole token"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("token_document")
    parser.add_argument("--output")
    args = parser.parse_args()
    result = analyze(args.token_document)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(text, end="")
