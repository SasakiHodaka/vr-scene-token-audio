"""Request Scene Token compositions and verify versioned evidence on the receiving PC."""
import argparse
import json
import os
import ssl
from time import perf_counter_ns
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, Request, build_opener

from attachment_representation import fingerprint, reconstruct, stamp
from scene_token_contract_composition import digest, judgment_value, resolve_references
from scene_token_live_preview import LIMIT, NoRedirect, endpoint
from unity_observation_pipeline import encode


class CompositionClient:
    def __init__(self, origin, secret, ca=None):
        self.origin = endpoint(origin).removesuffix("/token")
        self.secret = secret
        self.opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context(cafile=ca)))
        self.checkpoints = {}
        self.roots = {}

    def post(self, path, body):
        wire = encode(body)
        request = Request(self.origin + path, data=wire, headers={
            "Authorization": f"Bearer {self.secret}", "Content-Type": "application/json"})
        started = perf_counter_ns()
        try:
            with self.opener.open(request, timeout=10) as response:
                raw = response.read(LIMIT + 1)
        except HTTPError as exc:
            if exc.code != 409:
                raise
            raw = exc.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Composition response exceeds limit")
        return json.loads(raw), {"request_bytes": len(wire), "response_bytes": len(raw),
                                 "round_trip_ms": (perf_counter_ns()-started)/1e6}

    def query(self, requests, coverage="full"):
        outgoing = []
        for request in requests:
            part = request["subject"]
            cache = self.checkpoints.get(part) if request["purpose"] == "attachment" else None
            outgoing.append({**request, **({"cache_stamp": cache["stamp"],
                                           "cache_sha256": fingerprint(cache)} if cache else {})})
        response, transfer = self.post("/composition/request", {"coverage": coverage, "requests": outgoing})
        if response.get("status") == "hold":
            return {"version": response["version"], "decisions": [],
                    "results": [{"status": "hold", "reason": response["reason"]} for _ in requests],
                    "transfer": [transfer]}
        version = response["version"]
        results, transfers = [], [transfer]
        # Discard roots once the sender switches version. Attachment baselines
        # are reusable only when the next offer explicitly matches their hash.
        version_key = (version["session_id"], version["clock_id"], version["at"], version["sequence"])
        self.roots = {k: v for k, v in self.roots.items() if k[:4] == version_key}
        for request, identifier in zip(requests, response["judgments"], strict=True):
            if identifier is None:
                results.append({"status": "hold", "reason": "no-eligible-fragment"})
                continue
            fragment = response["fragments"][identifier]
            if digest(fragment) != identifier or fragment["version"] != version or (
                fragment["purpose"], fragment["subject"], fragment["proof"]
            ) != (request["purpose"], request["subject"], request["proof"]) or (
                request["purpose"] != "attachment" and fragment["precision"] != request["precision"]
            ):
                results.append({"status": "hold", "reason": "fragment-identity-mismatch"})
                continue
            if request["purpose"] == "attachment":
                part = request["subject"]
                target = stamp(version, version["at"], part)
                answer = reconstruct(fragment["attachment"], target, request["proof"], self.checkpoints.get(part))
                if answer["status"] == "known":
                    self.checkpoints[part] = {"stamp": target, "cell": {
                        "value": answer["value"], "evidence_id": answer["evidence_id"],
                        "observed_at_s": answer["observed_at_s"]}}
            elif request["proof"] == "reference":
                evidence = {}
                for eid, checksum in fragment["evidence"]["references"].items():
                    key = (*version_key, eid, checksum)
                    record = self.roots.get(key)
                    if record is None:
                        try:
                            response_root, transfer = self.post("/composition/root", {
                                "id": eid, "sha256": checksum, "version": version, "coverage": coverage})
                        except HTTPError as exc:
                            if exc.code != 404:
                                raise
                            continue
                        transfers.append(transfer)
                        record = response_root.get("record")
                        if response_root["version"] == version and record and digest(record) == checksum:
                            self.roots[key] = record
                        else:
                            record = None
                    if record:
                        evidence[eid] = record
                answer = resolve_references(fragment, version, evidence)
            else:
                answer = {"status": "known", "value": judgment_value(fragment), "evidence": fragment["evidence"]}
            results.append(answer)
        return {"version": version, "decisions": response["decisions"], "results": results, "transfer": transfers}

    def dialogue(self, utterance, purpose="understand"):
        response, transfer = self.post("/dialogue/context", {"utterance_id": utterance, "purpose": purpose})
        if response.get("status") == "hold":
            return {**response, "transfer": transfer}
        outer, received = response["version"], response["context"]
        if received["status"] == "ready":
            inner = received["version"]
            if (received["utterance_id"] != utterance or inner["at_s"] != outer["at"]
                or any(inner[k] != outer[k] for k in ("session_id", "clock_id", "sequence"))):
                raise ValueError("Dialogue response identity or version mismatch")
        return {**response, "transfer": transfer}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("requests", type=Path, nargs="?", help="JSON array, or array of arrays for consecutive batches")
    parser.add_argument("--dialogue", metavar="UTTERANCE_ID")
    parser.add_argument("--purpose", choices=("understand", "locate-part"), default="understand")
    parser.add_argument("--coverage", choices=("full", "latest"), default="full")
    parser.add_argument("--ca")
    args = parser.parse_args()
    secret = os.environ.get("SCENE_TOKEN_PREVIEW_SECRET")
    if not secret:
        parser.error("Set SCENE_TOKEN_PREVIEW_SECRET")
    client = CompositionClient(args.origin, secret, args.ca)
    if args.dialogue:
        if args.requests:
            parser.error("Use either requests JSON or --dialogue")
        print(json.dumps(client.dialogue(args.dialogue, args.purpose), ensure_ascii=False))
        raise SystemExit(0)
    if not args.requests:
        parser.error("Provide requests JSON or --dialogue")
    content = json.loads(args.requests.read_bytes())
    for batch in content if content and isinstance(content[0], list) else [content]:
        print(json.dumps(client.query(batch, args.coverage), ensure_ascii=False))
