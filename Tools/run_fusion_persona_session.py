"""Drive a single persistent Fusion Play session over local atomic JSON files."""

import argparse
from dataclasses import asdict, replace
from json import JSONDecodeError
import math
import os
from random import Random
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

from fusion_persona_policy import (
    GUIDANCE, Persona, choose_guidance, choose_part, goal_choices, goal_destination, goal_question, matching_ports,
    point_distance,
)
from scene_token_question_projection import project_questions
from scene_token_model_http import provider_options, request_json
from unity_observation_pipeline import deliver, encode, load_json, produce, read_observations


class PersonaSession:
    def __init__(self, folder, editor, delivery_bridge=None, speech_output=None):
        self.folder = folder
        self.editor = editor
        self.sequence = 0
        self.journal = folder.parent / "persona-actions.jsonl"
        self.delivery_bridge = delivery_bridge
        self.speech_output = speech_output
        self.session_id = self.wait_for(folder / "ready.json", 120)["sessionId"]

    def wait_for(self, path, timeout):
        deadline = time.monotonic() + timeout
        report_path = self.folder / "report.json"
        while not path.is_file():
            if path != report_path and report_path.is_file():
                try:
                    report = load_json(report_path.read_bytes())
                except (JSONDecodeError, UnicodeDecodeError):
                    # Unity writes its report in place. Poll again if the write is still in progress.
                    report = {}
                if report.get("state") == "failed":
                    raise RuntimeError(f"Unity failed while waiting for {path.name}: {report.get('error') or 'see unity.log'}")
            if self.editor.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError(f"Unity did not publish {path.name}; see {self.folder.parent / 'unity.log'}")
            time.sleep(.05)
        return load_json(path.read_bytes())

    def command(self, action, **fields):
        self.sequence += 1
        request = dict(id=f"{self.sequence:03d}", action=action, **fields)
        identifier = request["id"]
        path = self.folder / f"request-{identifier}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(encode(request))
        tmp.replace(path)
        reply = self.wait_for(self.folder / f"result-{identifier}.json", 25)
        if (reply["sessionId"] != self.session_id or reply["id"] != identifier
                or reply["action"] != action or reply["status"] != "executed"):
            raise ValueError("Unity response does not match the request")
        with self.journal.open("ab") as output:
            output.write(encode({"request": request, "result": reply}) + b"\n")
        if action == "Speak" and self.speech_output is not None:
            self.speech_output(request, reply)
        return reply

    def received_question(self, contract, utterance, *, reply_to=None, model=None):
        records = read_observations(self.folder / "observations.jsonl")
        packet = produce(records, {})
        at = len(packet["tokens"]) - 1
        # Wait for the sender clock to reach the last published token boundary.
        time.sleep(max(0, math.ceil(records[-1]["observed_at_s"]) - records[-1]["observed_at_s"]))
        received = deliver(packet, contract, at)
        if received is None:
            return None
        if self.delivery_bridge is not None:
            received = self.delivery_bridge(packet, received)
        (self.folder.parent / f"expert-delivery-{utterance}.json").write_bytes(encode(received))
        received_events = [event for token in received["tokens"] for event in token["events"]]
        if reply_to:
            transcript = next((event for event in received_events if event.get("kind") == "native"
                               and event.get("action") == "speech_transcript"
                               and event.get("utterance_id") == utterance and event.get("actor_id") == "persona-learner"), None)
            reply = next((event for event in received_events if event.get("action") == "persona_reply"
                          and event.get("utterance_id") == utterance and event.get("subject_id") == reply_to), None)
            if transcript and reply and reply.get("object_id") not in (None, "", "unknown", "not_applicable"):
                return {"target": reply["object_id"], "target_status": "candidate",
                        "source": "learner_self_report", "utterance_id": utterance,
                        "evidence_ids": [transcript["event_id"], reply["event_id"]]}
            return None
        if model is None:
            return next((q for q in project_questions(received_events) if q["utterance_id"] == utterance), None)
        # Only run the model for the current request; earlier transcripts remain ordinary context.
        def infer_current(job):
            if job["utterance_id"] != utterance:
                return {"part_id": None, "evidence_ids": [], **({"intent": "other"} if "allowed_intents" in job else {})}
            return model(job)

        return next((q for q in project_questions(received_events, model=infer_current)
                     if q["utterance_id"] == utterance), None)


def collaborate(session, contract, *, persona=Persona(), learner=choose_part, expert=choose_guidance,
                ask_question=None, choose_destination=None, interpret_question=None):
    excluded = set()
    episodes = []
    goals = tuple(persona.connector_goals)
    initial_persona = persona
    goal_index = 0
    phase_ids = tuple(persona.sdk_goal_phase_ids)
    phase_gate_stop = None
    for _ in range(initial_persona.placement_limit):
        if goals:
            if goal_index >= len(goals):
                break
            persona = replace(initial_persona, connector_goals=(), sdk_goal_phase_ids=(),
                              goal_connector_tag=goals[goal_index])
        view = session.command("Observe")
        if phase_ids:
            phase = phase_ids[goal_index]
            statuses = {task["taskId"]: task["status"] for task in view.get("phases", ())}
            predecessors = list(dict.fromkeys(item for item in phase_ids[:goal_index] if item != phase))
            blocked = {item: statuses.get(item) for item in predecessors if statuses.get(item) != "Succeeded"}
            if blocked or statuses.get(phase) not in {"Started", "ReadyToStart"}:
                phase_gate_stop = {"goal_index": goal_index, "phase_id": phase, "status": statuses.get(phase),
                                   "unfinished_predecessors": blocked}
                break
        choices = goal_choices(view, excluded, persona)
        if not persona.connector_knowledge:
            choices = {part: tuple({k: v for k, v in point.items() if k not in {"tags", "accepts"}}
                                   for point in pair) for part, pair in choices.items()}
        selected = learner(choices, persona)
        if selected is None:
            break
        source, _ = choices[selected]
        operation = session.command("Grab", partId=selected, pointId=source["id"])
        if operation["heldPart"] != selected:
            raise RuntimeError("Grab callback did not confirm the selected part")
        session.command("Wait", seconds=1.05)
        if ask_question:
            question_text = ask_question(persona, operation)
        elif persona.goal_connector_tag is not None:
            question_text = goal_question(persona, operation, selected)
        else:
            question_text = persona.question
        spoken = session.command("Speak", actor="persona-learner", text=question_text)
        utterance = f"persona-{spoken['id']}"
        question = (session.received_question(contract, utterance, model=interpret_question) if interpret_question
                    else session.received_question(contract, utterance))
        first_decision = guidance = expert(question)
        reply = session.command("Speak", actor="persona-expert", text=GUIDANCE[guidance], replyTo=utterance)
        retries = 0
        while guidance == "clarify" and retries < 2:
            view = session.command("Observe")
            held = view["heldPart"]
            name = next((item["label"] for item in view["visibleParts"] if item["id"] == held), "手元の部品")
            reply_to = f"persona-{reply['id']}"
            spoken = session.command("Speak", actor="persona-learner", text=f"{name}についてです。",
                                      partId=held, replyTo=reply_to)
            utterance = f"persona-{spoken['id']}"
            question = session.received_question(contract, utterance, reply_to=reply_to)
            guidance = expert(question)
            reply = session.command("Speak", actor="persona-expert", text=GUIDANCE[guidance], replyTo=utterance)
            retries += 1
        view = session.command("Observe")
        # The source point can become occupied while held; select from visible, free destination points.
        destinations = [point for point in view["visiblePoints"]
                        if point["partId"] != selected and not point["occupied"]
                        and (not persona.connector_knowledge or matching_ports(source, point))]
        target = None
        if guidance == "geometry_hint" and destinations:
            if choose_destination:
                target = choose_destination(persona, GUIDANCE[guidance], destinations)
            elif persona.goal_connector_tag is not None:
                target = goal_destination(persona, source, destinations)
            else:
                target = destinations[0]
        if target is not None:
            session.command("MoveHand", pointId=target["id"], vector={"x": 0, "y": persona.alignment_error_m, "z": 0})
        release = session.command("Release")
        attempts = 1
        while target is not None and release.get("attached") is False and attempts <= persona.retry_limit:
            view = session.command("Observe")
            free_points = {point["id"] for point in view["visiblePoints"] if not point["occupied"]}
            if view["heldPart"] not in (None, "") or not {source["id"], target["id"]} <= free_points:
                break
            retry_question = session.command("Speak", actor="persona-learner",
                                             text="取付がうまくいきませんでした。向きを確認できますか？",
                                             partId=selected, replyTo=utterance)
            retry_utterance = f"persona-{retry_question['id']}"
            retry_context = session.received_question(contract, retry_utterance, reply_to=utterance)
            retry_guidance = expert(retry_context)
            session.command("Speak", actor="persona-expert", text=GUIDANCE[retry_guidance], replyTo=retry_utterance)
            if retry_guidance not in {"geometry_hint", "orientation_hint"}:
                break
            grabbed = session.command("Grab", partId=selected, pointId=source["id"])
            if grabbed["heldPart"] != selected:
                raise RuntimeError("Grab callback did not confirm the retry part")
            session.command("MoveHand", pointId=target["id"], vector={"x": 0, "y": 0, "z": 0})
            release = session.command("Release")
            attempts += 1
        if release.get("attached") and persona.rework_after_attachment:
            session.command("Detach", pointId=source["id"])
        episodes.append({"question": question, "initial_guidance": first_decision, "guidance": GUIDANCE[guidance],
                         "clarification_turns": retries, "attachment_attempts": attempts if target else 0,
                         "unity_attempts": attempts,
                         **({"goal_index": goal_index, "goal_connector_tag": goals[goal_index]} if goals else {}),
                         "mount_selected": target is not None, "selected_part": selected})
        if goals and release.get("attached") is True and not persona.rework_after_attachment:
            goal_index += 1
            excluded.clear()
        else:
            excluded.add(selected)
            if target is not None:
                excluded.add(target["partId"])
    session.command("Finish")
    return {"episodes": episodes, "contract": contract, "goal": initial_persona.goal,
            **({"sdk_phase_gate_stop": phase_gate_stop} if phase_ids else {}),
            **({"goals_completed_from_unity_callbacks": goal_index, "goal_count": len(goals)} if goals else {})}


def point_coordinates(point, field, axes):
    vector = point.get(field)
    if vector is None:
        return None
    return [round(vector[axis], 4) for axis in axes]


def model_policies(model, generate=None, *, compact=False):
    def learner(choices, persona):
        if not choices:
            return None
        if compact:
            actions = {str(index): (part, pair) for index, (part, pair) in enumerate(choices.items(), 1)}
            candidates = []
            for action, (_, (source, target)) in actions.items():
                distance = point_distance(source, target)
                candidates.append({"action": action, "source_xyz_m": point_coordinates(source, "position", "xyz"),
                                   "distance_m": round(distance, 4) if math.isfinite(distance) else None})
            reply = model({"instruction": "Choose a visible part. Return one supplied action ID as JSON.",
                           "goal": persona.goal, "allowed_actions": list(actions), "visible_candidates": candidates})
            return actions[reply["action"]][0]
        result = model({
            "instruction": "Select a visible part to advance the assembly goal. Return an action ID as JSON.",
            "goal": persona.goal, "visible_candidates": choices, "allowed_actions": list(choices),
        })
        return result["action"]

    def expert(question):
        choices = sorted({"clarify", choose_guidance(question)})
        result = model({
            "instruction": "Select a suitable response. Return only an action ID as JSON.",
            "received_question": question, "allowed_actions": choices,
            "shared_work_knowledge": "部品と取付口の形状を比べて候補を確認できる。",
        })
        return result["action"]

    def ask_question(persona, view):
        visible_parts = view["visibleParts"]
        if compact:
            visible_parts = [{"id": part["id"], "label": part.get("label")}
                             for part in visible_parts if part["id"] == view["heldPart"]]
        job = {
            "instruction": ("Ask a short question in Japanese about your work in the observed situation. "
                            "Return a JSON object with only the key question."),
            "goal": persona.goal, "held_part_id": view["heldPart"],
            "visible_parts": visible_parts, "observed_phases": view["phases"],
        }
        try:
            reply = generate(job)
            text = reply["question"] if isinstance(reply, dict) and set(reply) == {"question"} else None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            text = None
        return text.strip() if isinstance(text, str) and text.strip() and len(text) <= 500 else persona.question

    def choose_destination(persona, guidance, destinations):
        if compact:
            actions = {str(index): point for index, point in enumerate(destinations, 1)}
            candidates = [{"action": action, "xyz_m": point_coordinates(point, "position", "xyz"),
                           "rotation_xyzw": point_coordinates(point, "rotation", "xyzw"),
                           **({"tags": point["tags"], "accepts": point["accepts"]} if persona.connector_knowledge else {})}
                          for action, point in actions.items()]
            reply = model({"instruction": "Choose a visible destination or hold. Return a supplied action ID as JSON.",
                           "goal": persona.goal, "guidance": guidance, "allowed_actions": [*actions, "hold"],
                           "visible_destinations": candidates})
            return actions.get(reply["action"])
        choices = {point["id"]: point for point in destinations}
        allowed = list(choices) + ["hold"]
        result = model({
            "instruction": "Choose a visible destination to advance the goal, or hold. Return an action ID as JSON.",
            "goal": persona.goal, "guidance": guidance, "allowed_actions": allowed,
            "visible_destinations": [
                point if persona.connector_knowledge else {k: v for k, v in point.items() if k not in {"tags", "accepts"}}
                for point in destinations
            ],
        })
        return choices.get(result["action"])

    policies = {"learner": learner, "expert": expert, "choose_destination": choose_destination}
    if generate is not None:
        policies["ask_question"] = ask_question
        policies["interpret_question"] = generate
    return policies


def group_attempts(episodes, attempts):
    """Bind each question episode to its contiguous Unity attempts."""
    groups = []
    cursor = 0
    for episode in episodes:
        count = episode.get("unity_attempts", 1)
        if type(count) is not int or count < 1:
            raise ValueError("Invalid Unity attempt count")
        group = attempts[cursor:cursor + count]
        if len(group) != count or any(attempt["objectId"] != episode["selected_part"] for attempt in group):
            raise ValueError("Unity attempts disagree with the episode part or count")
        groups.append(group)
        cursor += count
    if cursor != len(attempts):
        raise ValueError("Unassigned Unity attempts")
    return groups


def evaluate_session(output):
    """Evaluate recorded cooperation using Unity's private result after the trial."""
    unity = output / "unity"
    summary = load_json((output / "summary.json").read_bytes())
    report = load_json((unity / "report.json").read_bytes())
    trial, = report["results"]
    records = read_observations(unity / "observations.jsonl")
    roots = {event["event_id"] for event in records}
    actions = [load_json(line) for line in (output / "persona-actions.jsonl").read_bytes().splitlines()]
    if len(actions) != summary["commands"] or any(
        row["request"]["id"] != row["result"]["id"] or not set(row["result"]["evidenceIds"]) <= roots
        for row in actions
    ):
        raise ValueError("Action journal links do not match the recorded observations")
    episodes = summary["episodes"]
    attempts = trial["operations"]
    groups = group_attempts(episodes, attempts)
    targets = [(episode["question"] or {}).get("target") for episode in episodes]
    deliveries = list(output.glob("expert-delivery-*.json"))
    command_results = [row["result"] for row in actions]
    observed_phases = {}
    phase_transitions = []
    for record in records:
        if record["kind"] != "process" or record.get("known") is not True:
            continue
        phase, status = record["process_id"], record["process_state"]
        if phase in observed_phases and observed_phases[phase] != status:
            phase_transitions.append({"phase": phase, "before": observed_phases[phase], "after": status,
                                      "observation_id": record["event_id"]})
        observed_phases[phase] = status
    return {
        "session_id": summary["session_id"], "contract": summary["contract"],
        "question_items": len(episodes),
        "correct_targets": sum(candidate == group[0]["objectId"] for candidate, group in zip(targets, groups)),
        "wrong_targets": sum(candidate is not None and candidate != group[0]["objectId"]
                             for candidate, group in zip(targets, groups)),
        "unresolved_targets": targets.count(None),
        "clarification_turns": sum(episode["clarification_turns"] for episode in episodes),
        "correct_mount_observed": sum(attempt["attachedToRequestedTarget"] for attempt in attempts),
        "unity_attempts": len(attempts),
        "episodes_with_retry": sum(len(group) > 1 for group in groups),
        "retry_recoveries": sum(len(group) > 1 and not group[0]["attachedToRequestedTarget"]
                                and any(attempt["attachedToRequestedTarget"] for attempt in group[1:])
                                for group in groups),
        "observed_phases": observed_phases,
        "phase_transitions": phase_transitions,
        "distinct_parts": len({attempt["objectId"] for attempt in attempts}),
        "question_delivery_json_bytes": sum(path.stat().st_size for path in deliveries),
        "unity_work_elapsed_s": command_results[-1]["finishedAt"] - command_results[0]["startedAt"],
        "between_unity_commands_s": sum(
            current["startedAt"] - previous["finishedAt"]
            for previous, current in zip(command_results, command_results[1:])
        ),
        "unity_command_elapsed_s": sum(
            result["finishedAt"] - result["startedAt"] for result in command_results
        ),
    }


def run(editor, project, output, contract, *, seed=None, delivery_bridge=None, speech_output=None, **policies):
    if seed is not None:
        if "learner" in policies:
            raise ValueError("Seeded local learner cannot replace an explicit learner policy")
        policies["learner"] = seeded_learner(seed)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    folder = output / "unity"
    with subprocess.Popen([
        str(editor.resolve()), "-batchmode", "-projectPath", str(project.resolve()),
        "-executeMethod", "PcAssemblyBatch.Run", "-pcAssemblyOutput", str(folder),
        "-pcAssemblyProbe", "false", "-pcAssemblyPersona", "-logFile", str(output / "unity.log"),
    ]) as process:
        try:
            session = PersonaSession(folder, process, delivery_bridge, speech_output)
            collaboration = collaborate(session, contract, **policies)
            report = session.wait_for(folder / "report.json", 25)
            if process.wait(timeout=25) or report["state"] != "completed":
                raise RuntimeError(f"Unity capture did not complete; see {output / 'unity.log'}")
        finally:
            if process.poll() is None:
                process.terminate()
    records = read_observations(folder / "observations.jsonl")
    packet = produce(records, {})
    if [event for token in packet["tokens"] for event in token["events"]] != records:
        raise ValueError("Scene Token did not preserve the complete session")
    result, = report["results"]
    summary = {**collaboration, "session_id": session.session_id, "commands": session.sequence,
               "observations": len(records), "tokens": len(packet["tokens"]),
               "local_learner_seed": seed, "persona": asdict(policies.get("persona", Persona())),
               "attached": result["attachedToRequestedTarget"],
               "progress_before": result["progressBefore"], "progress_after": result["progressAfter"]}
    (output / "token.json").write_bytes(encode(packet))
    (output / "summary.json").write_bytes(encode(summary))
    (output / "evaluation.json").write_bytes(encode(evaluate_session(output)))
    return summary


def seeded_learner(seed):
    """Sample from available parts in a reproducible order for local-policy trials."""
    random = Random(seed)

    def choose(choices, persona):
        if persona.goal_connector_tag is not None:
            return choose_part(choices, persona)
        return random.choice(sorted(choices)) if choices else None

    return choose


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--contract", choices=("F", "W", "R"), default="F")
    parser.add_argument("--model-url")
    parser.add_argument("--model")
    parser.add_argument("--groq-free-ledger", type=Path)
    parser.add_argument("--groq-wait", action="store_true")
    parser.add_argument("--ollama", action="store_true")
    parser.add_argument("--persona", type=Path)
    parser.add_argument("--seed", type=int, help="Sample visible parts with a seeded local learner")
    args = parser.parse_args()
    if bool(args.model_url) != bool(args.model):
        parser.error("--model-url and --model must be supplied together")
    if (args.groq_free_ledger or args.groq_wait or args.ollama) and not args.model_url:
        parser.error("Provider options require an endpoint and model")
    if args.seed is not None and args.model_url:
        parser.error("--seed applies to the local learner policy")
    policies = {}
    if args.persona:
        persona = Persona(**load_json(args.persona.read_bytes()))
        if not 1 <= persona.placement_limit <= 8 or abs(persona.alignment_error_m) > 1:
            parser.error("Persona placement limit or alignment error is outside the test range")
        policies["persona"] = persona
    if args.model_url:
        try:
            options = provider_options(args.model_url, args.model, os.environ.get("SCENE_TOKEN_MODEL_API_KEY"),
                                       groq_free_ledger=args.groq_free_ledger, groq_wait=args.groq_wait, ollama=args.ollama)
        except ValueError as error:
            parser.error(str(error))

        def generate(job):
            started = time.perf_counter_ns()
            exchange = {"requested_model": args.model, "provider_host": urlsplit(args.model_url).hostname, "input": job,
                        "settings": {"groq_reasoning_effort": "low" if args.groq_free_ledger else None,
                                     "max_output_tokens": 512}}
            try:
                reply = request_json(job, args.model_url, args.model, max_completion_tokens=512,
                                     record_response=exchange.update, **options)
                exchange["output"] = reply
                return reply
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                exchange["error"] = type(error).__name__
                raise
            finally:
                exchange["elapsed_ns"] = time.perf_counter_ns() - started
                with (args.output / "model-calls.jsonl").open("ab") as stream:
                    stream.write(encode(exchange) + b"\n")

        def choose(job):
            instruction = (job["instruction"] + ' Return exactly one JSON property named "action". '
                           'Its value must be a string copied from allowed_actions.')
            for suffix in ("", ' The previous response did not match the required {"action":"..."} shape.'):
                reply = generate({**job, "instruction": instruction + suffix})
                if (isinstance(reply, dict) and set(reply) == {"action"} and isinstance(reply["action"], str)
                        and reply["action"] in job["allowed_actions"]):
                    return reply
            raise ValueError("Provider returned an unsupported action after the format retry")

        policies.update(model_policies(choose, generate, compact=args.groq_free_ledger is not None))
    print(encode(run(args.editor, args.project, args.output, args.contract, seed=args.seed, **policies)).decode("utf-8"))
