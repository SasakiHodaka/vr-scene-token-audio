"""Export a validated observation log as an immutable regression fixture."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

from unity_observation_pipeline import read_observations


def export_fixture(source, output):
    source=Path(source)
    output=Path(output)
    if output.suffix.lower()!=".jsonl":
        raise ValueError("Fixture output must use a .jsonl suffix")
    metadata_path=output.with_suffix(".meta.json")
    if output.resolve()==source.resolve():
        raise ValueError("Fixture output cannot replace its source log")
    if output.exists() or metadata_path.exists():
        raise FileExistsError("Refusing to overwrite fixture or metadata")

    rows=read_observations(source)
    raw=source.read_bytes()
    digest=sha256(raw).hexdigest()
    modes=sorted({row["execution_mode"] for row in rows})
    if len(modes)!=1:
        raise ValueError("Fixture must contain exactly one declared execution mode")
    metadata={"schema":"development-observation-fixture/1",
        "source_name":source.name,"execution_mode":modes[0],
        "source_sha256":digest,"fixture_sha256":digest,"byte_count":len(raw),
        "observation_count":len(rows),
        "identity":{"session_id":rows[0]["session_id"],"clock_id":rows[0]["clock_id"],
                    "coordinate_frame":rows[0]["coordinate_frame"]},
        "sequence_range":[rows[0]["sequence"],rows[-1]["sequence"]],
        "observed_time_range_s":[rows[0]["observed_at_s"],rows[-1]["observed_at_s"]],
        "kind_counts":dict(Counter(row["kind"] for row in rows)),
        "source_labels":sorted({row["source"] for row in rows if row.get("source")}),
        "physical_event_timing":"not asserted by this exporter",
        "human_operation_verified":False,
        "created_at_utc":datetime.now(timezone.utc).isoformat()}

    output.parent.mkdir(parents=True,exist_ok=True)
    metadata_bytes=(json.dumps(metadata,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    output.write_bytes(raw)
    try:
        metadata_path.write_bytes(metadata_bytes)
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return metadata


def main(argv=None):
    parser=argparse.ArgumentParser(description="Validate and export a Scene Token observation fixture")
    parser.add_argument("source",type=Path)
    parser.add_argument("--output",required=True,type=Path,help="new .jsonl fixture path; existing files are protected")
    args=parser.parse_args(argv)
    try:
        report=export_fixture(args.source,args.output)
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
