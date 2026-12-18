"""Generate a two-person assembly session and pass it to the observation pipeline."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from random import Random

from unity_observation_pipeline import SCHEMA, SIMULATION_FRAME, SIMULATION_MODE, encode, run


@dataclass(frozen=True)
class Step:
    phase: str
    part: str
    name: str
    mount: str
    mount_name: str
    prerequisites: tuple = ()
    alternatives: tuple = ()
    repeatable: bool = False


STEPS = (
    Step("landing-leg", "magnetic-leg", "磁石付き脚", "leg-socket", "機体下の脚用取付口"),
    Step("upper-board", "upper-board", "上部基板", "board-slot", "機体上の基板用スロット",
         prerequisites=("landing-leg",)),
)


@dataclass(frozen=True)
class Learner:
    question_rate: float
    ambiguous_rate: float
    wrong_mount_rate: float


LEARNERS = {
    "novice": Learner(0.9, 0.9, 0.45),
    "practiced": Learner(0.5, 0.2, 0.15),
}
GUIDANCE = {
    "direct": "「{mount}」に取り付けてください。",
    "hint": "部品と取付位置の形状を比較してみましょう。",
    "question": "部品と同じ形の取付口はどこにありますか？",
}


def completed_phases_for(steps, installed):
    return {step.phase for step in steps
            if installed.get(step.part) in (step.mount, *getattr(step, "alternatives", ()))}


class Workbench:
    def __init__(self, session, steps=STEPS):
        self.session = session
        self.steps = tuple(steps)
        self.observations = []
        self.phase_index = 0
        self.held = None
        self.installed = {}

    def emit(self, kind, **fields):
        sequence = len(self.observations) + 1
        event_id = f"{self.session}/{sequence}"
        self.observations.append(dict(
            schema=SCHEMA, session_id=self.session, clock_id="simulation-clock",
            execution_mode=SIMULATION_MODE, coordinate_frame=SIMULATION_FRAME,
            sequence=sequence, event_id=event_id, observed_at_s=sequence / 4,
            kind=kind, source="persona_simulation", known=True, **fields,
        ))
        return event_id

    def process(self, step, state):
        self.emit("process", process_id=step.phase, process_state=state)

    def declare_step(self, step):
        self.emit("relation", action="add", relation_kind="uses_part",
                  relation_id=f"step-part/{step.phase}", subject_id=step.phase, target_id=step.part)

    def pose(self, x, y, z, **entity):
        return self.emit("pose", has_position=True, position=dict(x=x, y=y, z=z), **entity)

    def say(self, actor, utterance, message):
        fields = dict(actor_id=actor, utterance_id=utterance)
        self.emit("speech", action="start", **fields)
        self.emit("speech", action="end", **fields)
        return self.emit("native", action="speech_transcript", evidence_note=message, **fields)

    def grab(self, part):
        if self.held is not None or part in self.installed:
            raise ValueError("Part must be available before grabbing")
        self.held = part
        self.emit("operation", action="grab", actor_id="learner", object_id=part)

    def try_mount(self, target):
        completed = completed_phases_for(self.steps, self.installed)
        ready = [step for step in self.steps
                 if (step.phase not in completed or getattr(step, "repeatable", False))
                 and set(getattr(step, "prerequisites", ())) <= completed]
        step = next((candidate for candidate in ready
                     if candidate.part == self.held
                     and target in (candidate.mount, *getattr(candidate, "alternatives", ()))), None)
        if self.held is None:
            raise ValueError("Current step requires the learner to hold its part")
        mount_index = next((i for i, candidate in enumerate(self.steps)
                            if target in (candidate.mount, *getattr(candidate, "alternatives", ()))), 0)
        approach_id = self.pose(mount_index, 0, 0, object_id=self.held)
        expected = next((candidate for candidate in ready if candidate.part == self.held), None)
        accepted = step is not None
        if accepted:
            self.emit("operation", action="attach", actor_id="learner",
                      object_id=expected.part, target_id=target)
            self.installed[expected.part] = target
            self.emit("operation", action="release", actor_id="learner", object_id=expected.part)
            self.held = None
            self.process(step, "completed")
            self.phase_index = sum(1 for item in self.steps
                                   if item.phase in completed_phases_for(self.steps, self.installed))
        return dict(approach_event_id=approach_id,
                    part=expected.part if expected else self.held,
                    target=target, accepted=accepted)

def simulate(seed, learner_name, guidance):
    rng = Random(seed)
    learner = LEARNERS[learner_name]
    bench = Workbench(f"persona-{learner_name}-{guidance}-{seed}")
    questions = []
    attempts = []
    bench.pose(0, 0, -1, actor_id="learner")
    bench.pose(1, 0, -1, actor_id="expert")
    for index, step in enumerate(STEPS):
        bench.pose(index, 0, 1, object_id=step.part)
        bench.pose(index, 0, 0, object_id=step.mount)
        bench.declare_step(step)
        bench.process(step, "not_started")

    for index, step in enumerate(STEPS):
        asks = rng.random() < learner.question_rate
        ambiguous = rng.random() < learner.ambiguous_rate
        wrong_mount = rng.random() < learner.wrong_mount_rate
        bench.process(step, "started")
        bench.grab(step.part)
        if asks:
            utterance = f"question-{index + 1}"
            message = "これはどこに付けるの？" if ambiguous else f"{step.name}はどこに付けるの？"
            evidence = bench.say("learner", utterance, message)
            questions.append(dict(utterance_id=utterance, transcript_event_id=evidence,
                                  intent="ask_mount_location", part=bench.held,
                                  part_position=dict(x=index, y=0, z=1),
                                  phase=step.phase, correct_mount=step.mount))
            bench.say("expert", f"guidance-{index + 1}", GUIDANCE[guidance].format(mount=step.mount_name))
        if wrong_mount and (not asks or guidance != "direct"):
            wrong_target = STEPS[(index + 1) % len(STEPS)].mount
            attempts.append(bench.try_mount(wrong_target))
            bench.say("expert", f"correction-{index + 1}", f"「{step.mount_name}」を確認してください。")
        attempts.append(bench.try_mount(step.mount))

    return bench.observations, dict(
        schema="persona-workbench-reference/1", label_origin="simulator_state",
        seed=seed, learner=learner_name, guidance=guidance, questions=questions,
        attempts=attempts, final_attachments=bench.installed,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--learner", choices=LEARNERS, default="novice")
    parser.add_argument("--guidance", choices=GUIDANCE, default="hint")
    args = parser.parse_args()
    observations, reference = simulate(args.seed, args.learner, args.guidance)
    args.output.mkdir(parents=True, exist_ok=False)
    source = args.output / "observations.jsonl"
    source.write_bytes(b"".join(encode(record) + b"\n" for record in observations))
    (args.output / "simulation-reference.json").write_bytes(encode(reference))
    report = run(source, args.output / "scene-tokens")
    print(f"{report['observations']} observations, {report['tokens']} Scene Tokens")


if __name__ == "__main__":
    main()
