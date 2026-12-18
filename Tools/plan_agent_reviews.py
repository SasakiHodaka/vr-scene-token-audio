"""Plan changed Python function reviews against HEAD. Dry run unless --run."""
import argparse
import ast
import json
import subprocess
from datetime import datetime

import local_agent_team as team


def git(*args):
    return subprocess.check_output(["git", *args], cwd=team.ROOT)


def functions(text):
    """Compare exact function text, retaining order and class/module logic separately."""
    tree = ast.parse(text)
    lines = text.splitlines(True)
    found = {}

    classes = set()
    duplicate_classes = set()

    def visit(parent, prefix):
        for i, node in enumerate(parent.body):
            if isinstance(node, ast.ClassDef):
                path = prefix + node.name + "."
                if path in classes:
                    duplicate_classes.add(path)
                classes.add(path)
                visit(node, path)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                start = min([node.lineno] + [d.lineno for d in node.decorator_list])
                block = "".join(lines[start-1:node.end_lineno])
                key = prefix + node.name
                found[key] = None if key in found else block
                parent.body[i] = ast.Expr(value=ast.Constant(value=key))

    visit(tree, "")
    for key in found:
        if key.startswith(tuple(duplicate_classes)):
            found[key] = None
    return found, ast.dump(tree)


def changes(before, after):
    old, old_shell = functions(before)
    new, new_shell = functions(after)
    gaps = []
    selected = {}
    if old_shell != new_shell:
        gaps.append("Check module/class logic or definition ordering")
    for key in sorted(old.keys() - new.keys()):
        gaps.append("Removed " + key)
    for key, block in new.items():
        if block is None:
            gaps.append("Ambiguous " + key)
        elif old.get(key) != block:
            size = len(block.encode())
            if size > 12000:
                gaps.append("Too large " + key)
            else:
                selected[key] = size
    if before != after and not gaps and not selected:
        gaps.append("Only non-definition text changed")
    return selected, gaps


def plan(files):
    tracked = git("-c", "core.safecrlf=false", "diff", "--name-only", "--no-renames", "-z", "HEAD", "--", "Tools").split(b"\0")
    extra = git("ls-files", "--others", "--exclude-standard", "-z", "--", "Tools").split(b"\0")
    changed = {p.decode() for p in tracked + extra if p.endswith(b".py")}
    requested = set(files) if files else changed
    result = {}
    for name in sorted(requested):
        if name not in changed:
            result[name] = dict(symbols={}, gaps=["No changed Python file found"])
            continue
        try:
            current, digest = team.source(name, "scoped")
            original = ""
            tracked_file = bool(git("ls-tree", "HEAD", "--", name))
            if tracked_file:
                original = git("show", "HEAD:" + name).decode("utf-8-sig").replace("\r\n", "\n")
            symbols, gaps = changes(original, current)
            whole = not tracked_file and len(symbols) >= 2 and (team.ROOT / name).stat().st_size <= 12000
            result[name] = dict(symbols=symbols, gaps=gaps, sha256=digest,
                                review_scope="file" if whole else "definitions",
                                source_bytes=len(current.encode()))
        except FileNotFoundError:
            result[name] = dict(symbols={}, gaps=["Deleted file"])
        except (ValueError, SyntaxError, OSError, subprocess.CalledProcessError) as exc:
            result[name] = dict(symbols={}, gaps=[str(exc)])
    return result


def run(reports, limit):
    jobs = [(name, symbol) for name, report in reports.items() for symbol in ([None] if report.get("review_scope") == "file" else report["symbols"])]
    if not jobs or len(jobs) > limit:
        raise ValueError(f"Found {len(jobs)} jobs. Select files for 1 to {limit} jobs or adjust --limit")
    models = team.doctor()
    folder = team.LOGS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(folder, flush=True)
    team.save(folder / "plan.json", reports)
    team.save(folder / "models.json", models)
    results = {}
    usage = dict(input_tokens=0, output_tokens=0, reused_tokens=0, cache_hits=0, calls=0)
    for i, (name, symbol) in enumerate(jobs, 1):
        text, digest = team.source(name, symbol)
        if digest != reports[name]["sha256"]:
            raise ValueError("Changed since planning " + name)
        status = team.task(folder / str(i), name, text, "Find correctness defects and missing tests",
                           "review", digest, symbol=symbol, models=models)
        results[f"{name} {symbol or '[file]'}"] = status
        team.save(folder / "summary.json", results)
        record = json.loads((folder / str(i) / "status.json").read_text(encoding="utf8"))
        if "reviewer" in record or "failed_usage" in record:
            reply = record.get("reviewer") or record["failed_usage"]
            usage["cache_hits" if reply.get("cached") else "calls"] += 1
            for field in ("input_tokens", "output_tokens", "reused_tokens"):
                usage[field] += reply.get(field) or 0
        team.save(folder / "usage.json", usage)
    print(json.dumps(dict(results=results, usage=usage)))
    return int(any(v != "pending_human" for v in results.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--run", action="store_true", help="Run local reviews for explicitly named files")
    parser.add_argument("--limit", type=int, default=4, help="Maximum number of reviews per run")
    args = parser.parse_args()
    if args.run and not args.files:
        parser.error("--run needs explicit Tools/...py paths")
    reports = plan(args.files)
    print(json.dumps(reports, indent=2))
    if args.run:
        try:
            return run(reports, args.limit)
        except ValueError as exc:
            parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
