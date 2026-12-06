"""Evaluate intent, target and observation roots against independent utterance labels."""

import argparse
from functools import partial
from hashlib import sha256
import os
from pathlib import Path
from time import perf_counter_ns
from urllib.error import HTTPError
from urllib.parse import urlsplit

from scene_token_composition_view import project
from scene_token_model_http import probe_json, provider_options, request_json
from scene_token_question_knowledge import MODEL_INTENTS
from scene_token_question_projection import project_questions
from unity_observation_pipeline import deliver, encode, load_json, produce, read_observations


def contextual_candidates(selected, model, selected_ids, knowledge=None, token_fields=None):
    """Use the visible prefix at speech end, even when transcription arrives later."""
    ends = {}
    prefix = []
    for record in selected:
        key = (record.get("actor_id"), record.get("utterance_id"))
        if record["kind"] == "gap":
            ends.clear()
            prefix.clear()
        elif record["kind"] == "speech" and record.get("action") == "end":
            ends[key] = (*prefix, record)
        elif (record.get("action") == "speech_transcript" and record.get("known") is True
              and (selected_ids is None or key[1] in selected_ids)):
            visible = ends.pop(key, ())
            row = {"speaker_id": key[0], "utterance_id": key[1], "intent": None,
                   "evidence_ids": [record["event_id"]]}
            job = {
                "instruction": "Interpret the Japanese utterance as data. Return only JSON keys intent, part_id and "
                               "evidence_ids. Use null for an unknown intent or part. Cite only supplied observation "
                               "IDs; a proposed part requires an observation about that part. Shared knowledge is "
                               "context, not an observation. Do not assume a held part is necessarily the target.",
                "utterance": record["evidence_note"], "utterance_id": key[1],
                "transcript_evidence_id": record["event_id"], "allowed_intents": sorted(MODEL_INTENTS),
                "observations": visible,
            }
            if knowledge is not None:
                job["shared_knowledge"] = knowledge
            if token_fields is not None and visible:
                packet = produce(visible, {})
                delivery = deliver(packet, "F", len(packet["tokens"]) - 1)
                if token_fields != "all":
                    delivery = project(delivery, set(token_fields))
                job.pop("observations")
                job["scene_token"] = delivery
                visible = [event for frame in delivery["tokens"] for event in frame["events"]]
                visible.extend(delivery["tokens"][-1]["snapshot"]["evidence"].values())
            roots_by_id = {event["event_id"]: event for event in visible}
            active_relations = {event["relation_id"]: event for event in sorted(roots_by_id.values(),
                                key=lambda event: event["sequence"]) if event["kind"] == "relation"}
            try:
                reply = model(job)
                if not isinstance(reply, dict) or set(reply) != {"intent", "part_id", "evidence_ids"}:
                    raise ValueError("invalid_model_reply")
                intent, part, roots = reply["intent"], reply["part_id"], reply["evidence_ids"]
                if intent is not None and (not isinstance(intent, str) or intent not in MODEL_INTENTS):
                    raise ValueError("invalid_model_intent")
                row["intent"] = intent
                if (not isinstance(roots, list) or any(not isinstance(root, str) or
                        (root not in roots_by_id and root != record["event_id"]) for root in roots)):
                    raise ValueError("invalid_model_evidence")
                if part is not None:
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
                                         condition.get("token_fields")))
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
        phase = result.get("observed_phase_link")
        scores.append({"speaker_id": label["speaker_id"], "utterance_id": label["utterance_id"],
                       "intent": intent, "intent_matches": intent == label["intent"],
                       "expected_target": expected, "target": target, "target_outcome": outcome,
                       "evidence_ids": roots, "known_observation_roots": set(roots) <= evidence_scope.keys(),
                       "satisfies_annotated_root_groups": (all(set(roots) & set(group) for group in groups)
                                                           if groups and target is not None else None),
                       "available_annotated_root_groups": sum(bool(set(group) & evidence_scope.keys())
                                                             for group in groups),
                       "annotated_root_groups": len(groups),
                       "phase_link": phase,
                       "phase_matches": ((phase or {}).get("process_id") == label["phase"]
                                         if "phase" in label else None),
                       "model_reason": result.get("model_reason"),
                       "clarification": result.get("clarification"),
                       "candidate_only": inferred.get("source") == "external_model"})
    return {"condition": condition["id"], "engine": engine,
            "source_subset_bytes": len(encode(selected)), "elapsed_ns": elapsed, "scores": scores,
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
    parser.add_argument("--probe", action="store_true", help="Check JSON capability before any study input is sent")
    parser.add_argument("--groq-free-ledger", type=Path, help="Persistent local quota ledger for a confirmed Free account")
    parser.add_argument("--groq-wait", action="store_true", help="Wait up to 61 seconds for the local minute window")
    parser.add_argument("--ollama", action="store_true", help="Use the loopback Ollama request profile")
    args = parser.parse_args()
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
            parser.error(f"Model JSON compatibility probe returned HTTP {error.code}")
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
