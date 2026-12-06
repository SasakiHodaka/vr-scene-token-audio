"""Run one approved Fusion assembly step and build separate persona views."""

import argparse
import math
import subprocess
from pathlib import Path

from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations


def prepare_step(plan, step_id):
    if plan.get("schemaVersion") != "unity-assembly-plan/1.0":
        raise ValueError("Unsupported Fusion plan")
    matches = [step for step in plan["steps"] if step["id"] == step_id]
    if len(matches) != 1:
        raise ValueError("Step must be uniquely declared in the approved plan")
    step = matches[0]
    if step["dependsOn"]:
        raise ValueError("A fresh one-step trial can only run a prerequisite-free step")
    required = ("id", "sourceTag", "targetTag")
    optional = ("sourcePathContains", "targetPathContains", "targetPointName")
    if any(not isinstance(step.get(key), str) or not step[key].strip() for key in required):
        raise ValueError("Step must name valid source and target selectors")
    command = {key: step[key] for key in (*required, *optional) if key in step}
    return {
        "schemaVersion": plan["schemaVersion"],
        "planId": f"{plan['planId']}/{step_id}",
        "requireAssemblyComplete": False,
        "steps": [{**command, "dependsOn": []}],
    }


def run_step(editor, project, approved_plan, step_id, output):
    plan = prepare_step(load_json(approved_plan.read_bytes()), step_id)
    if not editor.is_file() or not (project / "ProjectSettings/ProjectVersion.txt").is_file():
        raise ValueError("Unity Editor or Fusion project was not found")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    plan_path = output / "request.json"
    plan_path.write_bytes(encode(plan))
    result_dir = output / "unity"
    completed = subprocess.run([
        str(editor.resolve()), "-batchmode", "-projectPath", str(project.resolve()),
        "-executeMethod", "PcAssemblyBatch.Run", "-pcAssemblyProbe", "false",
        "-pcAssemblyOutput", str(result_dir), "-pcAssemblyPlan", str(plan_path),
        "-logFile", str(output / "unity.log"),
    ], timeout=900, check=False)
    report_path = result_dir / "report.json"
    if not report_path.is_file():
        raise RuntimeError(f"Unity exited {completed.returncode} without a report: {output / 'unity.log'}")
    report = load_json(report_path.read_bytes())
    if (completed.returncode or report.get("state") != "completed" or report.get("planId") != plan["planId"]
            or report.get("completedTrials") != 1 or report.get("dataOrigin") != "unity_pc_automation"):
        raise RuntimeError(f"Fusion step failed; see {report_path}")
    trial, = report["results"]
    operation, = trial["operations"]
    if operation["stepId"] != step_id or not operation["passed"]:
        raise RuntimeError("Unity did not confirm the requested operation")
    normalized = Path(trial["captureDirectory"]) / "observations.jsonl"
    observation = normalized if normalized.is_file() else result_dir / "trial-000/observations.ndjson"
    records = read_observations(observation)
    if records[0]["session_id"] != trial["sessionId"]:
        raise ValueError("Unity result and observation session disagree")
    packet = produce(records, {})
    if [event for token in packet["tokens"] for event in token["events"]] != records:
        raise ValueError("Scene Token conversion lost or reordered observations")
    (output / "token.json").write_bytes(encode(packet))
    result = {"step_id": step_id, "session_id": trial["sessionId"], "observation_count": len(records),
            "capture_execution_mode": records[0]["execution_mode"],
            "evidence_ids": operation["evidenceEventIds"], "state": "completed"}
    (output / "result.json").write_bytes(encode(result))
    return result


def novice_view(records, actor, forward, radius, field_of_view):
    """Use observed head pose and a configured forward vector; no Unity inventory."""
    length = math.hypot(*forward)
    if (not math.isfinite(length) or not length or not math.isfinite(radius) or radius <= 0
            or not math.isfinite(field_of_view) or not 0 < field_of_view <= 180):
        raise ValueError("Invalid novice view geometry")
    facing = [value / length for value in forward]
    head = None
    poses = {}
    held = set()
    for event in records:
        if event["kind"] == "gap":
            head = None
            poses.clear()
            held.clear()
        elif event["kind"] == "pose" and event.get("known") and event.get("has_position"):
            if event.get("actor_id") == actor:
                head = event["position"]
            elif event.get("object_id"):
                poses[event["object_id"]] = event
        elif event["kind"] == "operation":
            part = event["object_id"]
            if event.get("known") and event.get("actor_id") == actor and event["action"] == "grab":
                held.add(part)
            else:
                held.discard(part)
    visible = []
    if head:
        for part, event in poses.items():
            delta = [event["position"][axis] - head[axis] for axis in ("x", "y", "z")]
            distance = math.hypot(*delta)
            projection = sum(x * y for x, y in zip(delta, facing))
            if distance <= radius and projection >= distance * math.cos(math.radians(field_of_view / 2)):
                visible.append({"part_id": part, "position": event["position"], "evidence_id": event["event_id"]})
    return {"actor_id": actor, "head_observed": head is not None, "visible_parts": visible,
            "held_parts": sorted(held)}


def expert_view(delivered, allowed_requests):
    """Expose only approved queries against the receiver's serialized Token."""
    receiver = Receiver(encode(delivered))
    return [{"query": request, "answer": receiver.query(request)} for request in allowed_requests]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    step = modes.add_parser("step")
    for name in ("editor", "project", "approved_plan", "output"):
        step.add_argument(name, type=Path)
    step.add_argument("--step", required=True)
    novice = modes.add_parser("novice")
    novice.add_argument("observations", type=Path)
    novice.add_argument("--actor", required=True)
    novice.add_argument("--forward", type=float, nargs=3, required=True)
    novice.add_argument("--radius", type=float, default=2)
    novice.add_argument("--fov", type=float, default=90)
    novice.add_argument("--at-sequence", type=int)
    expert = modes.add_parser("expert")
    expert.add_argument("token", type=Path)
    expert.add_argument("queries", type=Path)
    expert.add_argument("--contract", choices=("F", "W", "R"), default="W")
    expert.add_argument("--at-s", type=int)
    args = parser.parse_args()
    if args.mode == "step":
        result = run_step(args.editor, args.project, args.approved_plan, args.step, args.output)
    elif args.mode == "novice":
        records = read_observations(args.observations)
        if args.at_sequence is not None:
            if not 1 <= args.at_sequence <= records[-1]["sequence"]:
                parser.error("Requested observation sequence is unavailable")
            records = [event for event in records if event["sequence"] <= args.at_sequence]
        result = novice_view(records, args.actor, args.forward, args.radius, args.fov)
    else:
        token = load_json(args.token.read_bytes())
        if "delivery" in token:
            parser.error("Supply a full capture Token to select a delivery contract")
        index = len(token["tokens"]) - 1 if args.at_s is None else args.at_s
        delivery = deliver(token, args.contract, index)
        if delivery is None:
            parser.error("Requested receive condition is unavailable")
        result = expert_view(delivery, load_json(args.queries.read_bytes()))
    print(encode(result).decode("utf-8"))


if __name__ == "__main__":
    main()
