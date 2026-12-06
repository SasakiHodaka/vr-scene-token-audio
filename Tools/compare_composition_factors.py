"""Controlled composition-factor comparisons against the same alternatives."""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

from scene_token_contract_composition import compose, digest, normalize, representations
from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations

def compare(receiver, requests):
    selected = compose(receiver, requests)
    alternatives = [representations(receiver, normalize(request))[0] for request in requests]

    def generic_batches():
        for batch in product(*(list(options.values()) or [None] for options in alternatives)):
            fragments = {digest(f): f for f in batch if f is not None}
            refs = [digest(f) if f is not None else None for f in batch]
            yield len(encode({"fragments": fragments, "judgments": refs}))

    size = len(encode({"fragments": selected["fragments"], "judgments": selected["judgments"]}))
    generic_size = min(generic_batches())
    return {"selected": [d["selected"] for d in selected["decisions"]],
            "judgment_ids": selected["judgments"], "bytes": size,
            "generic_minimum_bytes": generic_size, "decisions": selected["decisions"]}


def main(source, design, output):
    spec = load_json(design.read_bytes())
    packet = produce(read_observations(source), {})
    rows = []
    for case in spec["cases"]:
        delivery = deliver(packet, case["coverage"], case["at"])
        if delivery is None:
            raise ValueError("Unapplicable delivery case")
        result = compare(Receiver(encode(delivery)), case["requests"])
        rows.append({"id": case["id"], "factor": case["factor"], **result})
    with output.open("xb") as fh:
        fh.write(encode({"provenance": spec["provenance"], "rows": rows,
                         "source_sha256": sha256(source.read_bytes()).hexdigest(),
                         "design_sha256": sha256(design.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "design", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    main(args.source, args.design, args.output)
