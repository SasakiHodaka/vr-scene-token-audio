"""Run reproducible synthetic PC approval/delivery loops against local Ollama."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
from pathlib import Path
from time import monotonic, sleep
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pc_guidance
import pc_support_loop
import local_agent_team
from scene_token_integrated_receiver import process as receive_independently


def load_panel_definition():
    fixture = ROOT / "docs" / "fixtures" / "assembly-panel-kit-dev-v1.json"
    return pc_guidance.assembly_definition_from_dict(
        json.loads(fixture.read_text(encoding="utf-8")))


def run_case(name, definition):
    with tempfile.TemporaryDirectory(prefix=f"pc-ollama-{name}-") as directory:
        session = pc_support_loop.Session(Path(directory) / "session",
                                          infer=pc_support_loop.qwen,
                                          assembly_definition=definition)
        try:
            session.start()
            trial = session.trial
            session.send(trial.observations)
            step = definition.steps[0]
            trial.command(f"grab {step.part}")
            session.send(trial.observations)
            # The simulator emits synchronized position/orientation evidence
            # and a rejected attempt at the definition-correct mount.
            trial.command("misalign")
            session.send(trial.observations)

            deadline = monotonic() + 90
            while session.ai == "pending" and monotonic() < deadline:
                sleep(.05)
            if session.ai == "pending":
                raise TimeoutError(f"{name}: Ollama inference exceeded 90 seconds")
            if not session.candidate:
                raise RuntimeError(f"{name}: no safe assistance candidate; ai={session.ai}")
            candidate = json.loads(json.dumps(session.candidate, ensure_ascii=False))
            source_token = json.loads(json.dumps(session.integrated_token, ensure_ascii=False))
            independent_pre = receive_independently(source_token)
            if (independent_pre["restored"]["session_id"] != source_token["identity"]["session_id"]
                    or independent_pre["support_candidate"]["status"] != "candidate"):
                raise AssertionError(f"{name}: independent receiver did not restore the pending support case")
            event_rows = [json.loads(line) for line in
                          (session.folder / "events.jsonl").read_text(encoding="utf-8").splitlines()
                          if line]
            inference = next(row for row in reversed(event_rows) if row.get("kind") == "inference")
            ai_trace = inference.get("ai_trace") or {}
            model_choice = session.ai
            decision = session.decide({"version": session.version, "action": "approve"})
            hint = decision["hint"]
            delivery = session._unity_support_delivery(session.token, hint)
            if (model_choice != "check_socket" or session.ai != "decided"
                    or delivery.get("status") != "guide" or not delivery.get("has_positions")
                    or not delivery.get("dialogue_text")
                    or delivery.get("support_id") != hint["id"]):
                raise AssertionError(f"{name}: approved novice delivery was incomplete")

            trial.command(f"mount {step.mount}")
            session.send(trial.observations)
            if not session.support_record or session.support_record.get("result") != "attached_after_approval":
                raise AssertionError(f"{name}: approved support did not link to observed attachment")
            final_token = json.loads(json.dumps(session.integrated_token, ensure_ascii=False))
            independent = receive_independently(final_token)
            if (independent["restored"]["session_id"] != final_token["identity"]["session_id"]
                    or independent["restored"]["sequence"] != final_token["identity"]["sequence"]):
                raise AssertionError(f"{name}: independent receiver did not restore the final token")
            result = {"scenario": name,
                      "provenance": "synthetic_pc_workbench; local_ollama; no physical work observed",
                      "model": local_agent_team.REVIEWER,
                      "provider": "Ollama http://127.0.0.1:11434/api/chat",
                      "model_choice": model_choice,
                      "candidate_text_source": "validated_deterministic_guidance; not free-form model text",
                      "inference_elapsed_ms": inference.get("elapsed_ms"),
                      "assembly_definition_ref": {
                          "definition_id": definition.definition_id,
                          "version": definition.version},
                      "scene_token_before_approval": source_token,
                      "input_event_count": len(trial.observations),
                      "independent_pre_approval_receiver": {
                          "sequence": independent_pre["sequence"],
                          "support_candidate": independent_pre["support_candidate"]},
                      "ai_candidate": candidate,
                      "ai_inference_trace": ai_trace,
                      "expert_decision": {"action": "approve", "support_id": hint["id"],
                                          "evidence_ids": hint["evidence"]},
                      "learner_delivery": delivery,
                      "observed_result": dict(result=session.support_record["result"],
                                               result_event_id=session.support_record.get("result_event_id"),
                                               target_part=session.support_record.get("target_part")),
                      "final_scene_token": final_token,
                      "independent_receiver": {"sequence": independent["sequence"],
                                               "restored_layers": sorted(independent["restored"]),
                                               "support_candidate_status": independent[
                                                   "support_candidate"]["status"]}}
            return result
        finally:
            session.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "docs" / "ollama-pc-e2e-smoke-20261218.json")
    args = parser.parse_args(argv)
    out = args.output
    if out.exists():
        parser.error(f"refusing to overwrite existing smoke evidence: {out}")
    started_utc = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    drone = pc_guidance.drone_assembly_definition()
    panel = load_panel_definition()
    results = [run_case("drone", drone), run_case("panel-kit", panel)]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"schema": "pc-ollama-e2e-smoke/1",
                               "provenance": "development smoke; synthetic PC workbench; not research evaluation",
                               "started_utc": started_utc,
                               "finished_utc": datetime.now(timezone.utc).isoformat(
                                   timespec="seconds").replace("+00:00", "Z"),
                               "runtime": {"python": platform.python_version(),
                                           "platform": platform.platform(),
                                           "model": local_agent_team.REVIEWER,
                                           "endpoint": "http://127.0.0.1:11434/api/chat"},
                               "scenarios": results}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(json.dumps({"artifact": str(out),
                      "scenarios": [{"scenario": row["scenario"],
                                     "model": row["model"],
                                     "model_choice": row["model_choice"],
                                     "ai": row["ai_candidate"].get("origin"),
                                     "delivery_status": row["learner_delivery"].get("status"),
                                     "result": row["observed_result"]["result"]}
                                    for row in results]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
