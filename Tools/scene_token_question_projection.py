"""Causal question projections from Scene Token events or normalized observations."""

import argparse
import math
import os
import re
from functools import partial
from pathlib import Path

from scene_token_question_knowledge import model_candidate, validate_knowledge
from scene_token_model_http import request_json, validate_endpoint
from unity_observation_pipeline import encode, load_json, read_observations


QUESTION = re.compile(
    r"(?:どこ|どちら|どの.{0,12}(?:口|位置)).{0,16}(?:付け|つけ|取り付|はめ|固定|接続|装着)"
    r"|(?:固定|装着|接続)(?:する|の).{0,8}(?:位置|場所).{0,12}(?:教え|どこ)"
)
OTHER_INTENTS = {
    "ask_progress": re.compile(r"(?:次の工程|進捗|どこまで).{0,16}(?:ですか|教え|確認|進んだ)"),
    "ask_orientation": re.compile(r"(?:向き|方向|角度).{0,16}(?:ですか|教え|合っています|どう)"),
    "ask_part_location": re.compile(r"(?:部品|工具).{0,16}(?:どこに(?:ある|あります)|見つかりません)"),
    "ask_failure_reason": re.compile(r"(?:なぜ|どうして).{0,18}(?:失敗|付かない|付かなかった)"),
    "ask_work_method": re.compile(r"(?:作業方法|操作方法|作業手順).{0,12}(?:教え|確認|ですか)"),
}
DEICTIC = re.compile(r"^\s*(?:これ|この部品)(?:は|を|、|\s)")
OPEN_QUESTION = re.compile(r"[？?]\s*$|(?:でしょうか|ですか|教えてください)[。\s]*$")
CLARIFICATION = "どの部品の取付先について質問していますか？"


class QuestionState:
    """Replay observations in sequence. A gap invalidates carried state."""

    def __init__(self, knowledge=None, model=None, max_grab_age_s=None):
        self.knowledge = validate_knowledge(knowledge) if knowledge is not None else None
        self.model = model
        self.max_grab_age_s = max_grab_age_s
        self.reset()

    def reset(self):
        self.held = {}
        self.poses = {}
        self.phases = {}
        self.starts = {}
        self.ends = {}
        self.phase_parts = {}
        self.withdrawn_pairs = set()
        self.speech_links = {}

    def update(self, event):
        kind = event["kind"]
        action = event.get("action")
        actor = event.get("actor_id")
        part = event.get("object_id")
        utterance = event.get("utterance_id")
        if kind == "gap":
            self.reset()
        elif kind == "pose" and part and event.get("has_position") and event.get("known"):
            self.poses[part] = event
        elif kind == "operation":
            if action in ("release", "attach", "detach") or not actor or not event.get("known"):
                self.held.pop(part, None)
            elif action == "grab":
                self.held[part] = event
        elif kind == "process":
            self.phases[event["process_id"]] = event
        elif kind == "relation":
            relation_id = event["relation_id"]
            previous_link = self.speech_links.get(relation_id)
            if action == "retract" and previous_link:
                self.speech_links[relation_id] = {**previous_link, **event, "target_id": None,
                                                  "subject_id": previous_link["subject_id"],
                                                  "relation_kind": previous_link["relation_kind"]}
            elif event.get("relation_kind") in {"refers_to", "refers_to_part"}:
                self.speech_links[relation_id] = event
            prior = self.phase_parts.get(relation_id)
            if prior and (action == "retract" or event.get("target_id") != prior.get("target_id")
                          or not event.get("known")):
                self.withdrawn_pairs.add((prior["subject_id"], prior.get("target_id")))
            if action == "retract":
                self.phase_parts.pop(relation_id, None)
            elif event.get("relation_kind") == "uses_part":
                self.phase_parts[relation_id] = event
        elif kind == "speech" and action == "start":
            self.starts[(actor, utterance)] = (
                event, {part_id for part_id, grab in self.held.items() if grab["actor_id"] == actor}
            )
        elif kind == "speech" and action == "end":
            self.ends[(actor, utterance)] = (
                self.starts.pop((actor, utterance), (None, set())), event,
                [grab for grab in self.held.values() if grab["actor_id"] == actor],
                dict(self.poses), dict(self.phases), list(self.phase_parts.values()), set(self.withdrawn_pairs),
                [link for link in self.speech_links.values() if link["subject_id"] == utterance],
            )
        elif kind == "native" and action == "speech_transcript":
            return self.project(event, self.ends.pop((actor, utterance), None))
        return None

    def project(self, transcript, context):
        utterance = transcript.get("evidence_note") or ""
        if not transcript.get("known"):
            return None
        intent = "ask_mount_location" if QUESTION.search(utterance) else next(
            (intent for intent, pattern in OTHER_INTENTS.items() if pattern.search(utterance)), None
        )
        infer_intent = intent is None and self.model is not None and bool(OPEN_QUESTION.search(utterance))
        if intent is None and not infer_intent:
            return None
        row = dict(utterance_id=transcript["utterance_id"], speaker_id=transcript["actor_id"],
                   observed_at_s=transcript["observed_at_s"], intent=intent,
                   target_status="unavailable", target=None, highlight=None, analysis=None,
                   clarification=CLARIFICATION, evidence_ids=[transcript["event_id"]])
        if not context:
            return row
        (start, starting_parts), end, grabs, poses, phases, relations, withdrawn, links = context
        if not start:
            return row
        continuous = {
            grab["object_id"]: grab for grab in grabs
            if grab["object_id"] in starting_parts and grab["sequence"] < start["sequence"]
            and (self.max_grab_age_s is None
                 or start["observed_at_s"] - grab["observed_at_s"] <= self.max_grab_age_s)
        }
        parts = self.knowledge["parts"] if self.knowledge else {}
        named = {part for part, entry in parts.items() if any(alias in utterance for alias in entry["aliases"])}
        phase_links = [link for link in links if link["relation_kind"] == "refers_to"]
        part_links = [link for link in links if link["relation_kind"] == "refers_to_part"]
        boundary = end["observed_at_s"]
        phase, phase_roots = linked_target(phase_links, boundary)
        linked_part, link_roots = linked_target(part_links, boundary)
        # Expired phase-part observations cannot authorize shared-knowledge fallback.
        expired = [link for link in relations if not relation_current(link, boundary)]
        withdrawn = withdrawn | {(link["subject_id"], link.get("target_id")) for link in expired}
        relations = [link for link in relations if relation_current(link, boundary)]
        if phase is not None:
            row["observed_phase_link"] = {"process_id": phase, "evidence_ids": phase_roots}
        part = None
        if part_links:
            if linked_part is None or (named and linked_part not in named):
                row.update(target_status="ambiguous", evidence_ids=[*row["evidence_ids"], *link_roots])
                return row
            part, source = linked_part, "observed_reference"
        elif intent == "ask_progress":
            return row
        elif len(named) == 1 and not infer_intent:
            candidate = next(iter(named))
            explicit_subject = any(utterance.lstrip().startswith((alias + "は", alias + "を"))
                                   for alias in parts[candidate]["aliases"])
            if explicit_subject and (candidate in poses or candidate in continuous):
                part, source = candidate, "work_knowledge_alias"
        elif (intent != "ask_part_location" and not named and not infer_intent and DEICTIC.search(utterance)
              and len(grabs) == len(starting_parts) == len(continuous) == 1):
            part, source = next(iter(continuous)), "observed_hold"
        elif self.model and (not named or infer_intent):
            options = {
                candidate: {
                    "aliases": parts.get(candidate, {}).get("aliases", []),
                    "held_through_question": candidate in continuous,
                    "observation_ids": [
                        transcript["event_id"],
                        *(e["event_id"] for e in (poses.get(candidate), continuous.get(candidate)) if e),
                    ],
                } for candidate in poses.keys() | continuous.keys()
                if candidate in parts or candidate in continuous
            }
            suggestion, reason = model_candidate(self.model, transcript, options, infer_intent=infer_intent)
            row["model_reason"] = reason
            if suggestion:
                row["inferred_target"] = {**suggestion, "source": "external_model"}
            return row
        if part is None:
            return row
        grab = continuous.get(part)
        roots = [start["event_id"], end["event_id"]]
        if source == "observed_hold":
            roots.append(grab["event_id"])
        elif source == "observed_reference":
            roots.extend(link_roots)
        elif part in poses:
            roots.append(poses[part]["event_id"])
        else:
            roots.append(grab["event_id"])
        row.update(target_status="candidate", target=part, clarification=None)
        row["evidence_ids"].extend(roots)
        row["inferred_target"] = dict(part_id=part, status="candidate", source=source,
                                      evidence_ids=list(row["evidence_ids"]))
        if source == "work_knowledge_alias":
            row["inferred_target"]["knowledge_version"] = self.knowledge["version"]
        if part in poses:
            pose = poses[part]
            row["highlight"] = dict(part_id=part, position=pose["position"],
                                    coordinate_frame=pose["coordinate_frame"],
                                    observed_at_s=pose["observed_at_s"],
                                    evidence_ids=list(dict.fromkeys([*row["evidence_ids"], pose["event_id"]])))
        matches = {r["subject_id"] for r in relations if r.get("known") and r.get("target_id") == part}
        entry = parts.get(part)
        if entry:
            explicit_parts = {r.get("target_id") for r in relations
                              if r.get("known") and r["subject_id"] == entry["phase"]}
            conflict_roots = [r["event_id"] for r in relations if r.get("known") and (
                (r["subject_id"] == entry["phase"] and part not in explicit_parts)
                or (r.get("target_id") == part and r["subject_id"] != entry["phase"])
            )]
            if conflict_roots:
                row["knowledge_conflict"] = dict(part_id=part, phase_id=entry["phase"],
                                                 knowledge_version=self.knowledge["version"],
                                                 evidence_ids=sorted(conflict_roots))
            if (not explicit_parts and not matches and not conflict_roots
                    and (entry["phase"], part) not in withdrawn):
                matches.add(entry["phase"])
            if not conflict_roots and matches == {entry["phase"]}:
                row["mount_candidate"] = dict(mount_id=entry["mount"], phase_id=entry["phase"],
                                              knowledge_version=self.knowledge["version"], basis=entry["basis"],
                                              evidence_ids=list(row["evidence_ids"]), status="candidate")
        active = [phase for phase in phases.values() if phase.get("known")
                  and phase.get("process_state") == "started" and phase["process_id"] in matches]
        if len(active) == 1 and grab:
            phase = active[0]
            roots = [r["event_id"] for r in relations if r.get("known") and r.get("target_id") == part
                     and r["subject_id"] == phase["process_id"]]
            row["analysis"] = dict(process_id=phase["process_id"], process_state="started",
                                   part_id=part, operation="grab",
                                   evidence_ids=[phase["event_id"], grab["event_id"], *roots])
            if not roots:
                row["analysis"].update(relation_source="work_knowledge",
                                       knowledge_version=self.knowledge["version"], basis=entry["basis"])
        return row


def relation_current(link, boundary):
    expiry = link.get("valid_until_s")
    return link["action"] != "retract" and (expiry is None or boundary < expiry)


def linked_target(links, boundary):
    active = [link for link in links if relation_current(link, boundary)]
    values = {link.get("target_id") if link.get("known") is True else None for link in active}
    target = next(iter(values)) if len(values) == 1 and None not in values else None
    return target, [link["event_id"] for link in links]


def project_questions(records, **options):
    state = QuestionState(**options)
    return [projection for event in records if (projection := state.update(event)) is not None]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--token", action="store_true", help="Read a full Scene Token packet")
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--max-grab-age-s", type=float)
    parser.add_argument("--model-url")
    parser.add_argument("--model")
    args = parser.parse_args()
    if bool(args.model_url) != bool(args.model):
        parser.error("--model-url and --model must be supplied together")
    if args.max_grab_age_s is not None and (not math.isfinite(args.max_grab_age_s) or args.max_grab_age_s < 0):
        parser.error("--max-grab-age-s must be finite and nonnegative")
    model = None
    if args.model_url:
        validate_endpoint(args.model_url)
        model = partial(request_json, url=args.model_url, model=args.model,
                        token=os.environ.get("SCENE_TOKEN_MODEL_API_KEY"))
    knowledge = load_json(args.knowledge.read_bytes()) if args.knowledge else None
    if args.token:
        packet = load_json(args.input.read_bytes())
        if packet.get("delivery", {}).get("contract", "F") != "F":
            parser.error("Question replay requires full history")
        records = [event for token in packet["tokens"] for event in token["events"]]
    else:
        records = read_observations(args.input)
    result = project_questions(records, knowledge=knowledge, model=model, max_grab_age_s=args.max_grab_age_s)
    with args.output.open("xb") as output:
        output.write(encode(result))


if __name__ == "__main__":
    main()
