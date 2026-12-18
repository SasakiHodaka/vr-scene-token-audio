"""Launch a synthetic, versioned two-phase Session for expert priority UI checks."""
from pathlib import Path
from threading import Event
from uuid import uuid4
import json

import pc_guidance
import pc_support_loop
from pc_support_loop import Session


def definition():
    parts = (
        pc_guidance.AssemblyPart("magnetic-leg", "leg-socket", "install-leg",
                                 (0, 0, 0), (0, 0, 0, 1)),
        pc_guidance.AssemblyPart("upper-board", "board-slot", "install-board",
                                 (0, 0, 0), (0, 0, 0, 1)),
        pc_guidance.AssemblyPart("safety-pin", "pin-slot", "secure-pin",
                                 (1.2, 0, 0), (0, 0, 0, 1)),
    )
    mounts = (
        pc_guidance.AssemblyMount("leg-socket", (0, 0, 0), (0, 0, 0, 1)),
        pc_guidance.AssemblyMount("board-slot", (1, 0, 0), (0, 0, 0, 1)),
        pc_guidance.AssemblyMount("pin-slot", (1.2, 0, 0), (0, 0, 0, 1)),
    )
    steps = (
        pc_guidance.AssemblyStep("install-leg", "magnetic-leg", "leg-socket",
                                 required_tools=("hex-driver",)),
        pc_guidance.AssemblyStep("install-board", "upper-board", "board-slot",
                                 ("install-leg",)),
        pc_guidance.AssemblyStep("secure-pin", "safety-pin", "pin-slot"),
    )
    return pc_guidance.AssemblyDefinition(
        "scene-token-assembly-definition/1", "simulated_workbench", "m",
        parts, steps, mounts, "priority-browser-kit", "dev-1", tools=("hex-driver",))


def main():
    # Keep the synthetic browser scene fresh long enough for manual UI checks;
    # production Sessions keep the normal 10-second evidence window.
    pc_support_loop.SUPPORT_FAILURE_FRESHNESS_WINDOW_S = 120
    folder = Path(__file__).resolve().parents[1] / "SceneTokenLogs" / (
        "priority-browser-" + uuid4().hex[:12])
    # Deterministic stub returns the conflicting action; the loop must still
    # suppress it when the DAG ranks another failure above the trigger.
    session = Session(folder, infer=lambda fact: "check_socket", assembly_definition=definition())
    endpoint = session.start()
    try:
        session.send(session.trial.observations)
        session.trial.emit("native", action="attachment_rejected",
                           object_id="upper-board", target_id="leg-socket")
        session.trial.emit("native", action="attachment_rejected",
                           object_id="magnetic-leg", target_id="board-slot")
        session.send(session.trial.observations)
        print(json.dumps({"session_url": endpoint + "/", "learner_url": endpoint + "/learner",
                          "session_folder": str(folder), "provenance": "synthetic PC fixture",
                          "expected_priority": "upper-board prerequisite_blocked before magnetic-leg active_phase",
                          "expected_tool_readiness": "install-leg / magnetic-leg: hex-driver 未観測",
                          "expected_ready_step": "secure-pin：safety-pin → pin-slot",
                          "expected_prerequisite_gap": "install-board：不足 install-leg"}),
              flush=True)
        Event().wait()
    finally:
        session.stop()


if __name__ == "__main__":
    main()
