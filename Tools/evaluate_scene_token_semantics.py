"""Evaluate intent, target and observation roots against independent utterance labels."""

import argparse
from collections import Counter
from functools import partial
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import re
from time import perf_counter_ns
from urllib.error import HTTPError
from urllib.parse import urlsplit

from scene_token_composition_view import project
from scene_token_model_http import probe_json, provider_options, request_json
from scene_token_question_knowledge import MODEL_INTENTS
from scene_token_question_projection import project_questions
from unity_observation_pipeline import (
    deliver, encode, load_json, ObservationTokenBuilder, produce, read_observations, state_roots,
)


def bounded_delivery(prefix, visible):
    builder = ObservationTokenBuilder(prefix[0], {})
    frame = builder.frame(0, prefix)
    snapshot = frame["snapshot"]
    visible_ids = {event["event_id"] for event in visible}
    for field in ("state_end", "process_states"):
        snapshot[field] = {key: cell for key, cell in snapshot[field].items()
                           if set(state_roots(cell)) <= visible_ids}
    snapshot["relations"] = {key: relation for key, relation in snapshot["relations"].items()
                             if relation["evidence_id"] in visible_ids}
    snapshot["evidence"] = {key: event for key, event in snapshot["evidence"].items() if key in visible_ids}
    frame["events"] = visible
    return {"metadata": builder.meta, "tokens": [frame], "delivery": {"at_s": 0}}


def compact_model_context(delivery, roots_by_id):
    snapshot = delivery["tokens"][-1]["snapshot"]
    observations = sorted(roots_by_id.values(), key=lambda event: event["sequence"])
    defaults = {name: observations[0][name] for name in ("schema", "source", "known")
                if observations and name in observations[0]
                and all(event.get(name) == observations[0][name] for event in observations)}
    inherited = {**delivery["metadata"], **defaults}
    return {
        "metadata": delivery["metadata"],
        "observation_defaults": defaults,
        "current_state": {name: value for name, value in snapshot.items() if name not in {"evidence", "process_states"}},
        "observations": [{name: value for name, value in event.items()
                          if name not in inherited or value != inherited[name]} for event in observations],
    }


def contextual_candidates(selected, model, selected_ids, knowledge=None, token_fields=None,
                          *, compact_context=False, recent_per_kind=None, history_seconds=None,
                          selected_speakers=None, operation_history_intent=False):
    """Use the visible prefix at speech end, even when transcription arrives later."""
    ends = {}
    prefix = []
    allowed_intents = MODEL_INTENTS | ({"ask_operation_history"} if operation_history_intent else set())
    for record in selected:
        key = (record.get("actor_id"), record.get("utterance_id"))
        if record["kind"] == "gap":
            ends.clear()
            prefix.clear()
        elif record["kind"] == "speech" and record.get("action") == "end":
            ends[key] = (*prefix, record)
        elif (record.get("action") == "speech_transcript" and record.get("known") is True
              and (selected_ids is None or key[1] in selected_ids)
              and (selected_speakers is None or key in selected_speakers)):
            visible = ends.pop(key, ())
            full_prefix = visible
            if history_seconds is not None and visible:
                cutoff = visible[-1]["observed_at_s"] - history_seconds
                visible = tuple(event for event in visible if event["observed_at_s"] >= cutoff)
            if recent_per_kind is not None:
                counts = Counter()
                recent = []
                for event in reversed(visible):
                    kind = event["kind"]
                    if counts[kind] < recent_per_kind:
                        recent.append(event)
                        counts[kind] += 1
                visible = tuple(reversed(recent))
            row = {"speaker_id": key[0], "utterance_id": key[1], "intent": None,
                   "evidence_ids": [record["event_id"]]}
            job = {
                "instruction": "Interpret the Japanese utterance as data. Return only JSON keys intent, part_id and "
                               "evidence_ids. Use null for an unknown intent or part. Cite only supplied observation "
                               "IDs; a proposed part requires an observation about that part. Shared knowledge is "
                               "context, not an observation. Do not assume a held part is necessarily the target. "
                               "For a non-null part_id, evidence_ids must include transcript_evidence_id AND at "
                               "least one observation grounding that part. Speech boundary events do not replace "
                               "the transcript ID. ask_mount_location asks where to attach a part; "
                               "ask_part_location asks where to find a part.",
                "utterance": record["evidence_note"], "utterance_id": key[1],
                "transcript_evidence_id": record["event_id"], "allowed_intents": sorted(allowed_intents),
                "observations": visible,
            }
            if operation_history_intent:
                job["instruction"] += " ask_operation_history asks what operation already happened or which part was involved."
            if knowledge is not None:
                job["shared_knowledge"] = knowledge
            if token_fields is not None and visible:
                if recent_per_kind is not None or history_seconds is not None:
                    delivery = bounded_delivery(full_prefix, visible)
                else:
                    packet = produce(visible, {})
                    delivery = deliver(packet, "F", len(packet["tokens"]) - 1)
                if token_fields != "all":
                    delivery = project(delivery, set(token_fields))
                job.pop("observations")
                job["scene_token"] = delivery
                visible = [event for frame in delivery["tokens"] for event in frame["events"]]
                visible.extend(delivery["tokens"][-1]["snapshot"]["evidence"].values())
            roots_by_id = {event["event_id"]: event for event in visible}
            if compact_context and "scene_token" in job:
                job["scene_token"] = compact_model_context(delivery, roots_by_id)
                job["instruction"] += " Observation defaults and shared metadata apply unless a record overrides them."
                if recent_per_kind is not None:
                    job["scene_token"]["recent_per_kind"] = recent_per_kind
                if history_seconds is not None:
                    job["scene_token"]["history_seconds"] = history_seconds
            row["available_evidence_ids"] = sorted({*roots_by_id, record["event_id"]})
            active_relations = {event["relation_id"]: event for event in full_prefix if event["kind"] == "relation"}
            boundary = full_prefix[-1]["observed_at_s"] if full_prefix else None
            invalid_references = {
                event_id for event_id, event in roots_by_id.items()
                if event.get("relation_kind") in {"refers_to", "refers_to_part"} and (
                    event.get("subject_id") != key[1] or active_relations.get(event["relation_id"]) != event
                    or event.get("action") == "retract" or (
                        event.get("valid_until_s") is not None and boundary >= event["valid_until_s"]))
            }
            try:
                reply = model(job)
                if not isinstance(reply, dict) or set(reply) != {"intent", "part_id", "evidence_ids"}:
                    raise ValueError("invalid_model_reply")
                intent, part, roots = reply["intent"], reply["part_id"], reply["evidence_ids"]
                if intent is not None and (not isinstance(intent, str) or intent not in allowed_intents):
                    raise ValueError("invalid_model_intent")
                row["intent"] = intent
                if (not isinstance(roots, list) or any(not isinstance(root, str) or
                        (root not in roots_by_id and root != record["event_id"]) for root in roots)):
                    raise ValueError("invalid_model_evidence")
                if part is not None:
                    if invalid_references.intersection(roots):
                        raise ValueError("invalid_model_target_evidence")
                    if record["event_id"] not in roots or not isinstance(part, str) or not any(
                            root in roots_by_id and (
                                roots_by_id[root].get("object_id") == part
                                or (roots_by_id[root].get("relation_kind") == "refers_to_part"
                                    and roots_by_id[root].get("subject_id") == key[1]
                                    and roots_by_id[root].get("target_id") == part
                                    and active_relations.get(roots_by_id[root]["relation_id"]) == roots_by_id[root]
                                    and roots_by_id[root].get("action") != "retract"))
                            for root in roots):
                        raise ValueError("invalid_model_target_evidence")
                    row["inferred_target"] = {"part_id": part, "source": "external_model",
                                              "evidence_ids": sorted(set(roots))}
                else:
                    row["model_reason"] = "model_abstained"
            except (OSError, KeyError, IndexError, TypeError):
                row["model_reason"] = "model_error"
            except ValueError as error:
                reasons = {"invalid_model_reply", "invalid_model_intent", "invalid_model_evidence",
                           "invalid_model_target_evidence"}
                row["model_reason"] = str(error) if str(error) in reasons else "model_error"
            yield row
        prefix.append(record)


def evaluate(records, labels, condition, model=None, knowledge=None, *, model_utterances=None, response_log=None):
    kinds = set(condition["kinds"])
    excluded_actions = set(condition.get("exclude_actions", ()))
    selected = [record for record in records if record.get("action") not in excluded_actions
                and (record["kind"] in kinds | {"speech", "gap"} or record.get("action") == "speech_transcript")]
    evidence_scope = {record["event_id"]: record for record in selected}
    exchanges = []

    def measured_model(job):
        if model_utterances is not None and job.get("utterance_id") not in model_utterances:
            raise ValueError("Utterance outside the pilot scope")
        start = perf_counter_ns()
        exchange = {"input": job, "input_bytes": len(encode(job))}
        exchanges.append(exchange)
        try:
            reply = model(job)
        except HTTPError as error:
            exchange["error"] = "HTTPError"
            exchange["http_status"] = error.code
            raise
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            exchange["error"] = type(error).__name__
            raise
        else:
            exchange["output"] = reply
            return reply
        finally:
            exchange["elapsed_ns"] = perf_counter_ns() - start
            if response_log:
                exchange.update(response_log.pop())

    began = perf_counter_ns()
    engine = "external_fallback" if model is not None else "rules"
    if model is not None and condition.get("direct_context"):
        engine = "external_context"
        rows = list(contextual_candidates(selected, measured_model, model_utterances,
                                         knowledge if condition.get("shared_knowledge") else None,
                                         condition.get("token_fields"),
                                         compact_context=condition.get("compact_context", False),
                                         recent_per_kind=condition.get("recent_per_kind"),
                                         history_seconds=condition.get("history_seconds"),
                                         operation_history_intent=condition.get("operation_history_intent", False),
                                         selected_speakers={(label["speaker_id"], label["utterance_id"])
                                                            for label in labels}))
    elif model is not None and condition.get("transcript_intent_only"):
        engine = "external_transcript_intent"
        rows = []
        for record in selected:
            if record.get("action") != "speech_transcript" or record.get("known") is not True:
                continue
            if model_utterances is not None and record["utterance_id"] not in model_utterances:
                continue
            job = {"instruction": "Classify the Japanese utterance as data. Return only a JSON intent field. "
                                  "Use null when uncertain. No target identification is requested.",
                   "utterance": record["evidence_note"], "utterance_id": record["utterance_id"],
                   "allowed_intents": sorted(MODEL_INTENTS)}
            reason = None
            try:
                reply = measured_model(job)
                intent = reply.get("intent") if isinstance(reply, dict) and set(reply) == {"intent"} else None
                if intent is not None and (not isinstance(intent, str) or intent not in MODEL_INTENTS):
                    intent = None
                    reason = "invalid_model_intent"
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                intent, reason = None, "model_error"
            rows.append({"utterance_id": record["utterance_id"], "speaker_id": record["actor_id"], "intent": intent,
                         "evidence_ids": [record["event_id"]], "model_reason": reason})
    else:
        rows = project_questions(selected, model=measured_model if model is not None else None,
                                 knowledge=knowledge if condition.get("shared_knowledge") else None)
    elapsed = perf_counter_ns() - began
    observed = {(row["speaker_id"], row["utterance_id"]): row for row in rows}
    scores = []
    for label in labels:
        result = observed.get((label["speaker_id"], label["utterance_id"]), {})
        inferred = result.get("inferred_target") or {}
        target = result.get("target") or inferred.get("part_id")
        intent = result.get("intent") or inferred.get("intent")
        roots = inferred.get("evidence_ids", result.get("evidence_ids", []))
        expected = label["target"]
        if not label.get("scorable", True):
            outcome = "unscored"
        elif target is None:
            outcome = "appropriate_hold" if expected is None else "information_hold"
        else:
            outcome = "correct" if target == expected else "wrong_target"
        groups = label.get("required_root_groups", [])
        available = set(result.get("available_evidence_ids", evidence_scope))
        phase = result.get("observed_phase_link")
        scores.append({"speaker_id": label["speaker_id"], "utterance_id": label["utterance_id"],
                       "intent": intent, "intent_matches": intent == label["intent"],
                       "expected_target": expected, "target": target, "target_outcome": outcome,
                       "evidence_ids": roots, "known_observation_roots": set(roots) <= evidence_scope.keys(),
                       "satisfies_annotated_root_groups": (all(set(roots) & set(group) for group in groups)
                                                           if groups and target is not None else None),
                       "available_annotated_root_groups": sum(bool(set(group) & available)
                                                             for group in groups),
                       "annotated_root_groups": len(groups),
                       "phase_link": phase,
                       "phase_matches": ((phase or {}).get("process_id") == label["phase"]
                                         if "phase" in label else None),
                       "model_reason": result.get("model_reason"),
                       "clarification": result.get("clarification"),
                       "candidate_only": inferred.get("source") == "external_model"})
    return {"condition": condition["id"], "condition_design": condition, "engine": engine,
            "compact_format": "observation-defaults/1" if condition.get("compact_context") else None,
            "source_subset_bytes": len(encode(selected)), "elapsed_ns": elapsed, "scores": scores,
            "summary": {"utterances": len(scores), "intent_matches": sum(row["intent_matches"] for row in scores),
                        "target_outcomes": dict(Counter(row["target_outcome"] for row in scores)),
                        "outcomes_with_model_reason": dict(Counter(
                            f"{row['target_outcome']}/{row['model_reason']}" for row in scores if row["model_reason"])),
                        "model_reasons": dict(Counter(row["model_reason"] for row in scores if row["model_reason"])),
                        "targets_with_required_roots": sum(row["satisfies_annotated_root_groups"] is True
                                                           for row in scores),
                        "annotated_root_groups": sum(row["annotated_root_groups"] for row in scores),
                        "available_root_groups": sum(row["available_annotated_root_groups"] for row in scores),
                        "model_attempts": len(exchanges),
                        "responses_with_provider_metadata": sum(bool(item.get("response_model") or item.get("http_status"))
                                                                for item in exchanges),
                        "model_input_bytes": sum(item["input_bytes"] for item in exchanges)},
            "measured_model_calls": exchanges}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "design", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--model-url")
    parser.add_argument("--model")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--reasoning-effort", choices=("none", "low", "medium", "high", "xhigh"))
    parser.add_argument("--max-completion-tokens", type=int)
    parser.add_argument("--utterance", action="append", help="Limit model calls and scoring to chosen utterance IDs")
    parser.add_argument("--condition", action="append", help="Run only the named design conditions")
    parser.add_argument("--compare-context", action="store_true",
                        help="Add full versus purpose-filtered causal context for direct model inference")
    parser.add_argument("--compact-context", action="store_true",
                        help="Present the same delivered observations once with the current state")
    parser.add_argument("--recent-per-kind", type=int,
                        help="Use this many latest pre-utterance observations per kind in both compact conditions")
    parser.add_argument("--history-seconds", type=float,
                        help="Limit the compact model context to this duration before speech end")
    parser.add_argument("--probe", action="store_true", help="Check JSON capability before any study input is sent")
    parser.add_argument("--groq-free-ledger", type=Path, help="Persistent local quota ledger for a confirmed Free account")
    parser.add_argument("--groq-wait", action="store_true", help="Wait up to 61 seconds for the local minute window")
    parser.add_argument("--ollama", action="store_true", help="Use the loopback Ollama request profile")
    args = parser.parse_args()
    if args.recent_per_kind is not None and (args.recent_per_kind < 1 or not args.compact_context):
        parser.error("--recent-per-kind must be positive and requires --compact-context")
    if args.history_seconds is not None and (not isfinite(args.history_seconds) or args.history_seconds < 0
                                             or not args.compact_context):
        parser.error("--history-seconds must be finite, nonnegative and requires --compact-context")
    if bool(args.model_url) != bool(args.model):
        parser.error("--model-url and --model must be supplied together")
    if (args.groq_free_ledger or args.groq_wait or args.ollama) and not args.model_url:
        parser.error("Provider options require an endpoint and model")
    if args.output.exists():
        parser.error("Output already exists; give the run a new output path")
    model = None
    response_log = []
    settings = {"temperature": args.temperature, "reasoning_effort": args.reasoning_effort,
                "max_completion_tokens": args.max_completion_tokens}
    if args.groq_free_ledger is not None:
        settings["reasoning_effort"] = args.reasoning_effort or "low"
        settings["max_completion_tokens"] = args.max_completion_tokens if args.max_completion_tokens is not None else 512
    if args.model_url:
        token = os.environ.get("SCENE_TOKEN_MODEL_API_KEY")
        if urlsplit(args.model_url).hostname == "api.openai.com" and not token:
            parser.error("SCENE_TOKEN_MODEL_API_KEY is required for the OpenAI endpoint")
        try:
            options = provider_options(args.model_url, args.model, token,
                                       groq_free_ledger=args.groq_free_ledger, groq_wait=args.groq_wait, ollama=args.ollama)
        except ValueError as error:
            parser.error(str(error))
        model = partial(request_json, url=args.model_url, model=args.model,
                        record_response=response_log.append, **options, **settings)
    probe = None
    if args.probe:
        if model is None:
            parser.error("--probe requires an endpoint and model")
        try:
            probe_json(model)
        except HTTPError as error:
            detail = ""
            try:
                payload = load_json(error.read(8192))
                code = payload["error"]["code"]
                if (isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{1,63}", code)
                        and (not token or token not in code)):
                    detail = f" ({code})"
            except (OSError, ValueError, KeyError, TypeError):
                pass
            parser.error(f"Model JSON compatibility probe returned HTTP {error.code}{detail}")
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            parser.error(f"Model JSON compatibility probe failed ({type(error).__name__})")
        probe = response_log.pop() if response_log else None
        print("Model JSON compatibility probe passed")
    records = read_observations(args.observations)
    design = load_json(args.design.read_bytes())
    knowledge = load_json(args.knowledge.read_bytes()) if args.knowledge else None
    selected_ids = set(args.utterance) if args.utterance else None
    labels = [label for label in design["labels"] if selected_ids is None or label["utterance_id"] in selected_ids]
    candidates = list(design["conditions"])
    if args.compare_context:
        all_kinds = sorted({record["kind"] for record in records})
        candidates.extend([
            {"id": "model_full_context", "kinds": all_kinds,
             "direct_context": True, "shared_knowledge": True, "token_fields": "all"},
            {"id": "model_target_context", "kinds": all_kinds,
             "direct_context": True, "shared_knowledge": True,
             "token_fields": ["space", "speech", "operation", "relations", "work", "history"]},
        ])
    conditions = [condition for condition in candidates
                  if not args.condition or condition["id"] in args.condition]
    if (not labels or not conditions or (selected_ids and selected_ids != {label["utterance_id"] for label in labels})
            or (args.condition and set(args.condition) != {condition["id"] for condition in conditions})):
        parser.error("Unknown utterance ID or condition")
    if args.compact_context:
        options = {key: value for key, value in {"recent_per_kind": args.recent_per_kind,
                                               "history_seconds": args.history_seconds}.items()
                   if value is not None}
        conditions = [{**condition, "compact_context": True, **options} for condition in conditions]
    runs = [evaluate(records, labels, condition, engine, knowledge, model_utterances=selected_ids,
                     response_log=response_log if engine else None)
            for condition in conditions for engine in ([None, model] if model else [None])]
    metered = [entry["usage"] for run in runs for entry in run["measured_model_calls"] if entry.get("usage")]
    if probe and probe.get("usage"):
        metered.append(probe["usage"])
    usage_totals = {key: sum(usage.get(key, 0) for usage in metered)
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens")} if metered else None
    report = {"provenance": design["provenance"], "model_id": args.model,
              "provider_host": urlsplit(args.model_url).hostname if args.model_url else None,
              "temperature": args.temperature,
              "model_settings": settings, "probe": probe, "api_usage_totals": usage_totals,
              "inputs": {str(path): sha256(path.read_bytes()).hexdigest()
                         for path in (args.observations, args.design, args.knowledge) if path is not None},
              "runs": runs}
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
