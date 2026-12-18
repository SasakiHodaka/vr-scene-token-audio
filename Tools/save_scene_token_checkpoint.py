"""Save a local research checkpoint with a verified working tree and Git history."""

import argparse
from datetime import datetime
from hashlib import file_digest
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile


SECRET = re.compile(rb"(?<![A-Za-z0-9_])gsk_[A-Za-z0-9_-]{40,}|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")
HISTORICAL_SECRET = r"gsk_[A-Za-z0-9_-]{40,}|-----BEGIN ([A-Z0-9]+ )*PRIVATE KEY-----"
EVIDENCE_SUFFIXES = {".json", ".jsonl", ".log", ".csv", ".txt", ".xml", ".wav"}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def assert_no_secret(name, data):
    if SECRET.search(data):
        raise ValueError(f"Potential credential in {name}; no latest pointer was published")


def save(root, destination, evidence, ledger):
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / datetime.now().strftime("research-%Y%m%d-%H%M%S-%f")
    target.mkdir()
    state_before = git(root, "status", "--porcelain=v1", "--branch")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    names = set(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")) - {""}
    for path in evidence:
        resolved = (root / path).resolve(strict=True)
        if not resolved.is_relative_to(root / "SceneTokenLogs"):
            raise ValueError("Evidence must be inside SceneTokenLogs")
        candidates = resolved.rglob("*") if resolved.is_dir() else [resolved]
        names.update(item.relative_to(root).as_posix() for item in candidates
                     if item.is_file() and item.suffix.lower() in EVIDENCE_SUFFIXES)
    bundle = target / "history.bundle"
    if git(root, "log", "--all", "-G", HISTORICAL_SECRET, "--format=%H", "--no-patch"):
        raise ValueError("Potential credential in Git history; no bundle was created")
    git(root, "bundle", "create", str(bundle), "--all")
    git(root, "bundle", "verify", str(bundle))
    archive = target / "source-and-selected-evidence.zip"
    missing = []
    with ZipFile(archive, "w", ZIP_DEFLATED) as zip_file:
        for name in sorted(names):
            path = root / name
            if not path.resolve().is_relative_to(root):
                raise ValueError(f"File points outside the checkout: {name}")
            if not path.is_file():
                missing.append(name)
                continue
            data = path.read_bytes()
            assert_no_secret(name, data)
            zip_file.writestr(name, data)
    with ZipFile(archive) as zip_file:
        if zip_file.testzip() is not None:
            raise ValueError("Checkpoint archive failed integrity verification")
        members = len(zip_file.namelist())
    if ledger is not None:
        source_path = (root / ledger).resolve(strict=True)
        if not source_path.is_relative_to(root / "SceneTokenLogs"):
            raise ValueError("Ledger must be inside SceneTokenLogs")
        with sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True) as source:
            with sqlite3.connect(target / "groq-free-usage.sqlite") as copy:
                source.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise ValueError("SQLite backup failed integrity verification")
        assert_no_secret("groq-free-usage.sqlite", (target / "groq-free-usage.sqlite").read_bytes())
    staged = git(root, "diff", "--cached", "--binary")
    assert_no_secret("staged.patch", staged)
    if git(root, "status", "--porcelain=v1", "--branch") != state_before or git(root, "rev-parse", "HEAD").decode().strip() != head:
        raise ValueError("Checkout changed during checkpoint creation")
    (target / "worktree-status.txt").write_bytes(state_before)
    (target / "staged.patch").write_bytes(staged)
    (target / "RESTORE.txt").write_text(
        "Restore in a new directory. Clone history.bundle and check out the manifest head.\n"
        "Extract the ZIP over that checkout and reconcile manifest missing_files and staged.patch.\n"
        "Verify SHA-256 against manifest.json. The archived quota ledger is for inspection.\n", encoding="utf-8")
    manifest = {"head": head, "zip_members": members, "missing_files": missing,
                "sha256": {path.name: digest(path) for path in sorted(target.iterdir())}}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if any(digest(target / name) != checksum for name, checksum in manifest["sha256"].items()):
        raise ValueError("Checkpoint checksum verification failed")
    pointer = target / "latest.tmp"
    pointer.write_text(str(target) + "\n", encoding="utf-8")
    pointer.replace(destination / "LATEST-vr-scene-token-audio.txt")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    print(save(Path(__file__).resolve().parents[1], args.destination.resolve(), args.evidence, args.ledger))
