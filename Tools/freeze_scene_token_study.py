"""Create/verify an immutable SHA-256 manifest for a Scene Token study fixture."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILES = (
    "Tools/integrated_scenario_matrix.py",
    "Tools/scene_token_detail_protocol.py",
    "Tools/scene_token_integrated.py",
    "docs/fixtures/scene-token-integrated-v1.schema.json",
    "docs/fixtures/integrated-scene-scenarios-dev-v3/cases.json",
    "docs/fixtures/integrated-scene-scenarios-dev-v3/answers.json",
    "docs/fixtures/integrated-scene-scenarios-dev-v3/README.md",
    "docs/fixtures/integrated-scene-scenarios-dev-v3/results/run-1.json",
    "Tools/tests/test_integrated_scenario_matrix.py",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create(manifest_path, files=DEFAULT_FILES, study_status="author-created synthetic development evaluation; not an independent third-party evaluation"):
    manifest_path = Path(manifest_path)
    if manifest_path.exists():
        raise FileExistsError(f"refusing to overwrite frozen manifest: {manifest_path}")
    rows = []
    for rel in files:
        path = ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(path)
        rows.append({"path": rel.replace("\\", "/"), "sha256": digest(path), "bytes": path.stat().st_size})
    doc = {
        "schema": "scene-token-study-freeze/1",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_status": study_status,
        "scoring_protocol": "integrated_scenario_matrix.evaluate; exact match + evidence subset; shared answerable-case coverage is computed separately",
        "files": rows,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc


def verify(manifest_path):
    doc = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    failures = []
    for row in doc["files"]:
        path = ROOT / row["path"]
        if not path.is_file():
            failures.append({"path": row["path"], "error": "missing"})
        elif digest(path) != row["sha256"]:
            failures.append({"path": row["path"], "error": "sha256 mismatch"})
    return {"ok": not failures, "checked": len(doc["files"]), "failures": failures}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "verify"))
    parser.add_argument("--manifest", type=Path, default=Path("docs/fixtures/integrated-scene-scenarios-dev-v3/frozen-manifest.json"))
    parser.add_argument("--files", nargs="*", default=None,
                        help="repository-relative files to freeze; defaults to the development study inputs/results")
    parser.add_argument("--study-status", default="author-created synthetic development evaluation; not an independent third-party evaluation")
    args = parser.parse_args()
    result = create(args.manifest, args.files or DEFAULT_FILES, args.study_status) if args.action == "freeze" else verify(args.manifest)
    print(json.dumps(result if args.action == "verify" else {"files": len(result["files"]), "manifest": str(args.manifest)}, indent=2))
    if args.action == "verify" and not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
