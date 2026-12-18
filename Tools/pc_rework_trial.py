"""Scriptable assembly trials driven by a versioned, generic assembly DAG."""
import argparse
import math
from pathlib import Path

from run_persona_workbench_simulation import Workbench, encode, run
from pc_guidance import (AssemblyDefinition, AssemblyMount, AssemblyPart, AssemblyStep,
                         completed_assembly_phases as derive_completed_phases,
                         drone_assembly_definition, next_ready_steps)


def default_definition():
    return drone_assembly_definition()


def completed_phases(definition, installed):
    return derive_completed_phases(definition, installed)


class Trial(Workbench):
    """A reversible workbench simulation; dependency rules come from its definition."""
    def __init__(self, session, definition=None):
        self.definition = definition or default_definition()
        if not isinstance(self.definition, AssemblyDefinition):
            raise TypeError("definition must be a validated AssemblyDefinition")
        super().__init__(session, steps=self.definition.steps)
        self.offset = 0
        self.closed = False
        self.emit("session_start")
        for i, part in enumerate(self.definition.parts):
            self.pose(i, 0, 1, object_id=part.part)
        for step in self.definition.steps:
            self.emit("relation", action="add", relation_kind="uses_part",
                      relation_id=f"step-part/{step.phase}", subject_id=step.phase,
                      target_id=step.part)
        ready = next_ready_steps(self.definition, ())
        if ready:
            self.process(ready[0], "started")
        self._sync_phase_index()

    def emit(self, kind, **fields):
        eid = super().emit(kind, **fields)
        self.observations[-1]["observed_at_s"] += self.offset
        return eid

    def _sync_phase_index(self):
        """Compatibility projection for old CLI/tests; never used to authorize work."""
        complete = completed_phases(self.definition, self.installed)
        count = 0
        for step in self.definition.steps:
            if step.phase not in complete:
                break
            count += 1
        self.phase_index = count

    def restore(self, rows):
        """Rebuild the trial's dynamic state from its complete observation archive."""
        if not rows:
            raise ValueError("Cannot restore an empty trial")
        self.observations = [dict(row) for row in rows]
        self.closed = any(row.get("kind") == "session_end" for row in rows)
        self.held = None
        self.installed = {}
        for row in rows:
            if row.get("kind") != "operation":
                continue
            action, part = row.get("action"), row.get("object_id")
            if action in ("grab", "grasp"):
                self.held = part
            elif action in ("release", "attach", "detach"):
                self.held = None
            if action == "attach" and part and row.get("target_id"):
                self.installed[part] = row["target_id"]
            elif action == "detach" and part:
                self.installed.pop(part, None)
        self.offset = (max(0.0, rows[-1]["observed_at_s"] - len(rows) / 4)
                       if rows[0].get("clock_id") == "simulation-clock" else 0)
        self._sync_phase_index()

    def _step_states(self):
        states = {}
        for row in self.observations:
            if row.get("kind") == "process":
                states[row.get("process_id")] = row.get("process_state")
        return states

    def _ready(self):
        # Logical readiness comes from the dependency graph; a physically attached
        # part whose prerequisites are currently invalid must not be offered for
        # installation again until an observed detach occurs.
        return [step for step in next_ready_steps(
            self.definition, completed_phases(self.definition, self.installed))
            if self.installed.get(step.part) is None]

    def _cascade_for(self, phase):
        affected = {phase}
        changed = True
        while changed:
            changed = False
            for step in self.definition.steps:
                if step.phase not in affected and any(dep in affected for dep in step.prerequisites):
                    affected.add(step.phase)
                    changed = True
        return [step for step in reversed(self.definition.steps) if step.phase in affected]

    def _mount_position(self, mount_id):
        mount = next((item for item in self.definition.mounts if item.mount == mount_id), None)
        return mount.position if mount else (0, 0, 0)

    def command(self, command):
        if self.closed:
            raise ValueError("Session closed")
        args = command.split()
        if not args:
            raise ValueError("Missing command")
        op, *values = args
        part = self.held
        parts = {item.part for item in self.definition.parts}
        mounts = {mount for step in self.definition.steps
                  for mount in (step.mount, *step.alternatives)}

        if op == "grab" and len(values) == 1 and values[0] in parts:
            self.grab(values[0])
        elif op == "release" and part and not values:
            self.emit("operation", action="release", actor_id="learner", object_id=part)
            self.held = None
        elif op in ("move", "rotate", "wait") and len(values) == (3 if op == "move" else 1):
            nums = list(map(float, values))
            if not all(math.isfinite(x) and abs(x) <= 360 for x in nums):
                raise ValueError("Invalid numeric argument")
            if op == "wait" and 0 < nums[0] <= 60:
                self.offset += nums[0]
            elif part and op == "move":
                self.pose(*nums, object_id=part)
            elif part and op == "rotate":
                angle = math.radians(nums[0]) / 2
                self.emit("native", action="object_orientation", object_id=part,
                          evidence_note=encode(dict(x=0, y=math.sin(angle), z=0,
                                                    w=math.cos(angle))).decode())
            else:
                raise ValueError("Select a part or wait 1..60 seconds")
        elif op == "mount" and part and len(values) == 1 and values[0] in mounts:
            target = values[0]
            step = next((item for item in self._ready()
                         if item.part == part and (target == item.mount or target in item.alternatives)), None)
            if step is None:
                self.pose(*self._mount_position(target), object_id=part)
                self.emit("native", action="attachment_rejected", object_id=part, target_id=target)
            else:
                self.pose(*self._mount_position(target), object_id=part)
                self.emit("operation", action="attach", actor_id="learner",
                          object_id=part, target_id=target)
                self.installed[part] = target
                self.emit("operation", action="release", actor_id="learner", object_id=part)
                self.held = None
                self.process(step, "completed")
                self._sync_phase_index()
        elif op == "next" and not values:
            states = self._step_states()
            candidates = [step for step in self._ready() if states.get(step.phase) != "started"]
            if not candidates:
                blocked = [step for step in self.definition.steps
                           if step.phase not in completed_phases(self.definition, self.installed)
                           and step not in self._ready()]
                if blocked:
                    self.emit("native", action="prerequisite_missing", object_id=blocked[0].part)
                elif not self._ready():
                    raise ValueError("Work already complete")
                else:
                    raise ValueError("No unstarted prerequisite-ready step")
            else:
                self.process(candidates[0], "started")
        elif op == "misalign" and part and not values and self._ready():
            step = next((item for item in self._ready() if item.part == part), self._ready()[0])
            start = len(self.observations)
            target = step.mount
            for name, x, yaw in ((part, -.025, 90), (target, 0, 0)):
                self.pose(x, 0, 0, object_id=name)
                angle = math.radians(yaw) / 2
                self.emit("native", action="object_orientation", object_id=name,
                          evidence_note=encode(dict(x=0, y=math.sin(angle), z=0,
                                                    w=math.cos(angle))).decode())
            self.emit("native", action="attachment_rejected", object_id=part, target_id=target)
            for row in self.observations[start:]:
                row["observed_at_s"] = self.observations[-1]["observed_at_s"]
        elif op == "detach" and not part and len(values) == 1:
            selected = next((step for step in self.definition.steps
                             if step.part == values[0]
                             and self.installed.get(step.part) in (step.mount, *step.alternatives)), None)
            if selected is None:
                raise ValueError("Part is not attached at its declared mount")
            # A simulation command is an observation of only the selected part.
            # Dependent phases may become logically invalid, but their physical
            # attachments remain present until separately observed to be removed.
            self.emit("operation", action="detach", actor_id="learner",
                      object_id=selected.part, target_id=self.installed.pop(selected.part))
            self.process(selected, "not_started")
            self.process(selected, "started")
            self._sync_phase_index()
        elif op == "ask" and values:
            self.say("learner", f"q{len(self.observations)}", " ".join(values))
        elif op == "end" and not values and not part and len(completed_phases(self.definition, self.installed)) == len(self.definition.steps):
            self.emit("session_end")
            self.closed = True
        else:
            raise ValueError("Invalid command for current state")

    def save(self, folder):
        if not self.closed:
            raise ValueError("Incomplete trial")
        folder.mkdir(parents=True)
        path = folder / "observations.jsonl"
        path.write_bytes(b"".join(encode(row) + b"\n" for row in self.observations))
        run(path, folder / "replay")
        return path


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    t = Trial(args.output.name)
    print(t.definition.steps)
    print("grab PART | move X Y Z | rotate YAW | release | mount TARGET | next | detach PART | wait SEC | ask TEXT | end")
    while not t.closed:
        try:
            t.command(input(f"completed={sorted(completed_phases(t.definition, t.installed))} held={t.held} installed={t.installed} > "))
        except ValueError as err:
            print(err)
    print(t.save(args.output))
