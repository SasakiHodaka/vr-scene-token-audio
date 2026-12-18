"""Publish completed Unity observation windows to a PC preview over HTTP or TLS."""

import argparse
import base64
import hmac
import ipaddress
import json
import math
import os
import ssl
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from html import escape
from pathlib import Path
from time import perf_counter, sleep, time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

from scene_token_live_composition import project_handoff
from scene_token_judgment import execute
from scene_token_contract_composition import compose, digest, source_version
import scene_token_columns as columns
import scene_token_bursts as bursts
import scene_token_semantic_delivery as semantic
from scene_token_collaboration import consecutive_updates, export_frame, unity_frame
from scene_token_pc_preview import render_preview
from scene_token_coach import active_view, approve, authorized, confirm_target, render as render_coach
from scene_token_work_support import LiveWindows, publish as publish_local
from scene_token_support_dialogue import context as dialogue_context
from scene_token_projection_increment import projection_response
from scene_token_window_delta import SCHEMA as DELTA_SCHEMA, MissingBase, export_delta, restore_delta, work_checkpoint
from unity_observation_pipeline import Receiver, TOKEN, deliver, encode, key, load_json, produce, read_observations

LIMIT = 2 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class Latest:
    token = None
    page = None
    first_index = None
    skipped = ()
    skipped_updates = ()

    def __init__(self, archive=None):
        self.archive = archive

    def receive(self, token):
        frame = unity_frame(token)
        meta = token["metadata"]
        index = frame["index"]
        if type(index) is not int or index < 0 or ("update_sequence" not in frame and frame["at_s"] != index):
            raise ValueError("Unexpected window boundary")
        first = index if self.first_index is None else self.first_index
        skipped = self.skipped
        skipped_updates = self.skipped_updates
        update = meta.get("update_sequence")
        if self.token is None and update is not None and update > 1:
            skipped_updates += ((1, update - 1),)
        if self.token is not None:
            previous = self.token["metadata"]
            if any(meta[key] != previous[key] for key in ("session_id", "clock_id")):
                raise ValueError("Another session is already active")
            before = previous.get("update_sequence")
            if (before is None) != (update is None):
                raise ValueError("Cannot mix periodic windows and event updates")
            order, prior_order = (index, previous["index"]) if update is None else (update, before)
            if order == prior_order and token != self.token:
                raise ValueError("Conflicting contents for an existing update")
            if order <= prior_order:
                return False
            if (index < previous["index"] or meta["at_s"] < previous["at_s"]
                    or meta["last_sequence"] < previous["last_sequence"]):
                raise ValueError("Observation sequence or window moved backwards")
            if update is None and index > previous["index"] + 1:
                skipped += ((previous["index"] + 1, index - 1),)
            if update is not None:
                first_event = frame["events"][0]["sequence"]
                if first_event <= previous["last_sequence"]:
                    raise ValueError("Observation sequences overlap")
                if update > before + 1:
                    skipped_updates += ((before + 1, update - 1),)
                elif first_event != previous["last_sequence"] + 1:
                    raise ValueError("Consecutive updates are missing observations")
                if index == previous["index"]:
                    frame["events"] = self.receiver.tokens[-1]["events"] + frame["events"]
        delivery = {"contract": "W", "at_s": index, "indices": [index]}
        receiver = Receiver(encode({"schema": TOKEN, "metadata": meta, "tokens": [frame], "delivery": delivery}))
        page = render_preview(receiver, 5, live_history=(first, skipped) if update is None else None,
                              skipped_updates=skipped_updates).replace(
            '<meta charset="utf-8">', '<meta charset="utf-8"><meta http-equiv="refresh" content="1">', 1
        ).encode()
        if self.archive is not None:
            self.archive.write(encode(token) + b"\n")
            self.archive.flush()
        self.token, self.page = token, page
        self.first_index, self.skipped, self.skipped_updates = first, skipped, skipped_updates
        self.receiver, self.accepted_at = receiver, perf_counter()
        return True


    def audio_context(self, speaker, listener):
        receiver = self.receiver
        elapsed = perf_counter() - self.accepted_at
        if not receiver.ready or elapsed >= 1:
            return {}
        snapshot = receiver.snapshot
        active = [
            event for event in receiver.evidence.values()
            if event.get("kind") == "speech" and event.get("actor_id") == speaker
            and event.get("action") == "start"
            and 0 <= receiver.at - event["observed_at_s"] < 3
            and snapshot["state_end"].get(key("audio", speaker + "/" + event["utterance_id"], "speaking"),
                                          {}).get("evidence_id") == event["event_id"]
        ]
        if len(active) != 1:
            return {}
        event = active[0]
        utterance = event["utterance_id"]
        relevant = receiver.query({"kind": "relevant", "speech": utterance, "worker": listener})
        target = receiver.query({"kind": "target", "speech": utterance})
        if any(answer["status"] != "known" or not answer["trace_complete"] for answer in (relevant, target)):
            return {}
        remaining = min(1, event["observed_at_s"] + 3 - receiver.at) - elapsed
        if remaining <= 0:
            return {}
        return dict(speakerId=speaker, listenerId=listener, utteranceId=utterance, processId=target["value"],
                    evidenceId="|".join(sorted(set(relevant["evidence_ids"] + target["evidence_ids"] +
                                                  [event["event_id"]]))),
                    relevant=relevant["value"], remainingSeconds=remaining)


def loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def endpoint(value):
    url = urlsplit(value)
    if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
            or url.path not in {"", "/"} or url.query or url.fragment):
        raise ValueError("Use a server origin without a path, credentials, query or fragment")
    if url.scheme == "http" and not loopback(url.hostname):
        raise ValueError("Use HTTPS for a separate PC")
    return value.rstrip("/") + "/token"


class CompositionSource:
    """Use only closed windows from the host's Unity observation log."""
    def __init__(self, path, config):
        self.path = path
        self.config = config
        self.signature = None
        self.packet = None
        self.index = -1
        self.views = {}
        self.pending = False

    def view(self, coverage):
        stat = self.path.stat()
        signature = (stat.st_size, stat.st_mtime_ns)
        if signature != self.signature:
            try:
                rows = read_observations(self.path)
            except ValueError:
                if self.packet is None:
                    raise
                self.pending = True
            else:
                packet = produce(rows, self.config)
                index = (len(packet["tokens"]) - 1 if rows[-1]["kind"] == "session_end"
                         else math.ceil(rows[-1]["observed_at_s"]) - 1)
                self.packet, self.index, self.signature = packet, index, signature
                self.pending = False
                self.views.clear()
        if self.index < 0:
            raise ValueError("No closed observation window")
        if coverage not in self.views:
            delivery = deliver(self.packet, {"full": "F", "latest": "W"}[coverage], self.index)
            self.views[coverage] = Receiver(encode(delivery))
        return self.views[coverage]


def serve(port, secret, host="127.0.0.1", certificate=None, private_key=None, catalog=None,
          source=None, coach=False, baseline=False, archive_path=None):
    latest = Latest()
    tls = None
    if certificate and private_key:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(certificate, private_key)
    elif certificate or private_key or not loopback(host):
        raise ValueError("Remote listening requires both --cert and --key")
    browser_credential = b"Basic " + base64.b64encode(f"viewer:{secret}".encode())

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content=b"", content_type="text/plain; charset=utf-8", challenge=False):
            self.send_response(status)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            if challenge:
                self.send_header("WWW-Authenticate", 'Basic realm="Scene Token Preview"')
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            url = urlsplit(self.path)
            if baseline and source is not None and url.path in ("/baseline", "/baseline/frame"):
                credential = self.headers.get("Authorization", "").encode()
                if not hmac.compare_digest(credential, browser_credential):
                    self.reply(401, challenge=True)
                    return
                try:
                    with source.path.open("rb") as observation_log:
                        if load_json(observation_log.readline()).get("support_condition") != "baseline":
                            self.reply(409)
                            return
                    if url.path.endswith("/frame"):
                        frame = source.path.with_name("baseline-camera.jpg")
                        if not 0 <= time() - frame.stat().st_mtime <= 3:
                            self.reply(503)
                            return
                        with frame.open("rb") as stream:
                            body = stream.read(LIMIT + 1)
                        if not body.startswith(b"\xff\xd8") or len(body) > LIMIT:
                            self.reply(503)
                            return
                        self.reply(200, body, "image/jpeg")
                    else:
                        self.reply(200, b"""<!doctype html><meta charset="utf-8">
                            <title>Fixed workspace camera</title><h1>Fixed workspace camera</h1>
                            <img id="view" alt="Workspace camera"><p id="status">Waiting for camera</p>
                            <script>const v=document.getElementById('view'),s=document.getElementById('status');
                            function next(){v.src='/baseline/frame?t='+Date.now();}
                            v.onload=()=>{s.textContent='';setTimeout(next,200)};
                            v.onerror=()=>{s.textContent='Waiting for a fresh camera frame';setTimeout(next,500)};
                            next();</script>""", "text/html; charset=utf-8")
                except (OSError, ValueError):
                    self.reply(503)
                return
            if baseline:
                self.reply(404)
                return
            if coach and source is not None and url.path in ("/coach", "/coach/status"):
                credential = self.headers.get("Authorization", "").encode()
                if not hmac.compare_digest(credential, browser_credential):
                    self.reply(401, challenge=True)
                elif url.path == "/coach":
                    self.reply(200, render_coach().encode("utf8"), "text/html; charset=utf-8")
                else:
                    try:
                        self.reply(200, encode(active_view(source.path)), "application/json")
                    except (OSError, ValueError, KeyError):
                        self.reply(503)
                return
            if url.path in ("/judgment", "/judgment/evidence"):
                auth = self.headers.get("Authorization", "").encode()
                if tls and not any(hmac.compare_digest(auth, credential) for credential in
                                   (browser_credential, f"Bearer {secret}".encode())):
                    self.reply(401, challenge=True)
                    return
                if latest.token is None:
                    self.reply(503)
                    return
                values = parse_qs(url.query)
                if any(len(v) != 1 or len(v[0]) > 256 for v in values.values()):
                    self.reply(400)
                    return
                request = {k: v[0] for k, v in values.items()}
                version = f"{latest.receiver.meta['session_id']}/{latest.receiver.at}"
                if url.path.endswith("/evidence"):
                    root = latest.receiver.evidence.get(request.get("id"))
                    if request.get("version") != version or root is None:
                        self.reply(404)
                    else:
                        self.reply(200, encode(root), "application/json")
                    return
                request.update(coverage="latest", catalog=catalog)
                try:
                    payload, answer, selection_ns = execute(latest.receiver, request)
                except (KeyError, ValueError):
                    self.reply(400)
                    return
                if perf_counter() - latest.accepted_at >= 5:
                    answer.update(status="hold", value=None, reason="latest-preview-window-expired")
                result = {"version": version, "selection": payload["selection"], "answer": answer}
                self.log_message("judgment window=%s question=%s mode=%s status=%s",
                                 latest.receiver.at, request["q"], request.get("mode", "purpose"), answer["status"])
                if request.get("format") == "html":
                    links = "".join(
                        f'<li><a href="/judgment/evidence?{escape(urlencode({"id": root, "version": version}))}">'
                        f'{escape(root)}</a></li>' for root in answer["evidence_ids"]
                        if root in latest.receiver.evidence
                    )
                    self.reply(200, ("<!doctype html><meta charset=utf-8><a href='/'>作業状況</a>"
                                     "<h1>構成選択と判断結果</h1><pre>"
                                     + escape(json.dumps(result, ensure_ascii=False, indent=2))
                                     + "</pre><h2>受信済みの元記録</h2><ul>" + links + "</ul>").encode(),
                               "text/html; charset=utf-8")
                else:
                    self.reply(200, encode({**result, "selection_ns": selection_ns}), "application/json")
                return
            if url.path == "/composition/handoff":
                provided = self.headers.get("Authorization", "").encode()
                if not hmac.compare_digest(provided, f"Bearer {secret}".encode()):
                    self.reply(401)
                    return
                if latest.token is None:
                    self.reply(503)
                    return
                values = parse_qs(url.query)
                required = {"worker", "process", "version", "deadline"}
                optional = {"root", "joining", "audit", "mode", "reference"}
                if (not required <= values.keys() or not values.keys() <= required | optional
                        or any(len(value) != 1 or len(value[0]) > 128 for value in values.values())):
                    self.reply(400)
                    return
                try:
                    result = project_handoff(latest.receiver, {key: value[0] for key, value in values.items()},
                                             perf_counter() - latest.accepted_at)
                except ValueError:
                    self.reply(400)
                else:
                    self.reply(200, encode(result), "application/json")
                return
            if url.path == "/audio-context":
                provided = self.headers.get("Authorization", "").encode()
                if not hmac.compare_digest(provided, f"Bearer {secret}".encode()):
                    self.reply(401)
                    return
                query = parse_qs(url.query)
                if set(query) != {"speaker", "listener"} or any(len(values) != 1 for values in query.values()):
                    self.reply(400)
                    return
                context = latest.audio_context(query["speaker"][0], query["listener"][0]) if latest.token else {}
                self.reply(200, encode(context), "application/json")
                return
            if self.path != "/":
                self.reply(404)
            elif tls and not hmac.compare_digest(self.headers.get("Authorization", "").encode(), browser_credential):
                self.reply(401, challenge=True)
            elif latest.page is None:
                self.reply(503, b'<!doctype html><meta http-equiv="refresh" content="1">'
                           b'<p>Waiting for a completed observation window</p>', "text/html; charset=utf-8")
            else:
                self.reply(200, latest.page, "text/html; charset=utf-8")

        def do_POST(self):
            if baseline:
                self.reply(404)
                return
            if coach and source is not None and self.path in ("/coach/approve", "/coach/confirm"):
                if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), browser_credential):
                    self.reply(401, challenge=True)
                    return
                if self.headers.get("X-Scene-Token-Coach") != "1":
                    self.reply(403)
                    return
                try:
                    size = int(self.headers.get("Content-Length", ""))
                    if not 0 < size <= 4096:
                        self.reply(413)
                        return
                    self.connection.settimeout(5)
                    request = load_json(self.rfile.read(size))
                    view = active_view(source.path)
                    if view.get("read_only"):
                        self.reply(403)
                        return
                    if self.path == "/coach/confirm":
                        path = source.path.with_name("coach-confirmation.json")
                        if path.exists():
                            self.reply(409)
                            return
                        command = confirm_target(view, request)
                        publish_local(path, command)
                        self.reply(202, encode({"id": command["id"]}), "application/json")
                        return
                    path = source.path.with_name("coach-command.json")
                    previous = load_json(path.read_bytes()) if path.exists() else None
                    if authorized(previous, view) and previous["id"] != view["handled"]:
                        self.reply(409)
                        return
                    command = approve(view, request)
                    publish_local(path, command)
                    self.reply(202, encode({"id": command["id"]}), "application/json")
                except (OSError, ValueError, KeyError, TypeError):
                    self.reply(409)
                return
            if self.path not in ("/token", "/composition/request", "/composition/root",
                                 "/composition/projection", "/dialogue/context", "/dialogue/received"):
                self.reply(404)
                return
            provided = self.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(provided, f"Bearer {secret}".encode()):
                self.reply(401)
                return
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 < size <= LIMIT:
                    self.reply(413)
                    return
                self.connection.settimeout(5)
                body = load_json(self.rfile.read(size))
                if self.path == "/token":
                    if body.get("schema") == columns.SCHEMA:
                        body = columns.restore(body, LIMIT)
                    if body.get("schema") in (DELTA_SCHEMA, semantic.SCHEMA):
                        try:
                            if body["schema"] == semantic.SCHEMA:
                                body = semantic.restore(body, latest.token, LIMIT)
                            else:
                                body = restore_delta(body, latest.token)
                        except MissingBase:
                            self.reply(409, b"missing-delta-base")
                            return
                        except semantic.INVALID:
                            self.reply(400)
                            return
                    latest.receive(body)
                    self.reply(204)
                    return
                if self.path == "/dialogue/received":
                    if latest.token is None:
                        self.reply(503, encode({"status": "hold", "reason": "no-received-window"}), "application/json")
                        return
                    receiver = latest.receiver
                    version = source_version(receiver)
                    if body.get("version", version) != version or perf_counter() - latest.accepted_at >= 5:
                        self.reply(409, encode({"status": "hold", "reason": "received-window-changed-or-expired",
                                                "version": version}), "application/json")
                        return
                    result = {"version": version, "context": dialogue_context(
                        receiver.packet, body.get("utterance_id"), body.get("purpose", "understand"))}
                    if "update_sequence" in latest.token["metadata"]:
                        result["missing_updates"] = latest.skipped_updates
                    self.reply(200, encode(result), "application/json")
                    return
                if source is None:
                    self.reply(404)
                    return
                started = perf_counter()
                receiver = source.view(body.get("coverage", "latest" if self.path == "/dialogue/context" else "full"))
                version = source_version(receiver)
                if source.pending:
                    self.reply(409, encode({"status": "hold", "reason": "source-update-incomplete",
                                            "version": version}), "application/json")
                    return
                if body.get("version") is not None and body["version"] != version:
                    self.reply(409, encode({"status": "hold", "reason": "source-version-changed",
                                            "version": version}), "application/json")
                    return
                if self.path == "/dialogue/context":
                    result = {"version": version, "context": dialogue_context(
                        receiver.packet, body.get("utterance_id"), body.get("purpose", "understand"))}
                elif self.path == "/composition/projection":
                    selected = projection_response(receiver.packet, body)
                    if selected is None:
                        self.reply(409, encode({"status": "hold", "reason": "projection-base-changed",
                                                "version": version}), "application/json")
                        return
                    result = {"version": version, **selected}
                elif self.path.endswith("/root"):
                    if body.get("version") != version:
                        self.reply(400)
                        return
                    record = receiver.evidence.get(body["id"])
                    if record is None or digest(record) != body["sha256"]:
                        self.reply(404)
                        return
                    result = {"version": version, "record": record}
                else:
                    result = compose(receiver, body["requests"])
                wire = encode(result)
                if len(wire) > LIMIT:
                    self.reply(413)
                    return
                self.log_message("composition window=%s response_bytes=%s elapsed_ms=%.3f",
                                 receiver.at, len(wire), (perf_counter()-started)*1000)
                self.reply(200, wire, "application/json")
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
                self.reply(400)

    with ExitStack() as stack:
        server = stack.enter_context(HTTPServer((host, port), Handler))
        if archive_path is not None:
            latest.archive = stack.enter_context(archive_path.open("xb"))
        if tls:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.serve_forever()


def archived_delivery(path):
    frames = []
    metadata = None
    next_sequence = 1
    next_update = 1
    update_mode = None
    with path.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                raise ValueError("Incomplete archived window")
            token = load_json(line)
            frame = unity_frame(token)
            current = token["metadata"]
            update = frame.pop("update_sequence", None)
            if update_mode is None:
                update_mode = update is not None
            if update_mode != (update is not None):
                raise ValueError("Archive mixes periodic windows and event updates")
            index = frame["index"]
            if update_mode:
                if (update != next_update or type(index) is not int or index < 0
                        or (frames and index < frames[-1]["index"])):
                    raise ValueError("The archive is missing event updates or has an invalid window")
                next_update += 1
            elif index != len(frames) or frame["at_s"] != len(frames):
                raise ValueError("The archive does not contain an uninterrupted prefix from window zero")
            if metadata is not None and (any(current[key] != metadata[key] for key in ("session_id", "clock_id"))
                                         or current["last_sequence"] < metadata["last_sequence"]):
                raise ValueError("Archived capture identity or observation sequence changed")
            observed = [event["sequence"] for event in frame["events"]]
            if (observed != list(range(next_sequence, next_sequence + len(observed)))
                    or current["last_sequence"] != next_sequence + len(observed) - 1):
                raise ValueError("Archived window is missing observation events")
            next_sequence += len(observed)
            metadata = current
            frames.append(frame)
    if not frames:
        raise ValueError("Empty receiver archive")
    if update_mode:
        records = [event for frame in frames for event in frame["events"]]
        packet = produce(records, metadata)
        if packet["tokens"][-1]["snapshot"] != frames[-1]["snapshot"]:
            raise ValueError("Replayed observations do not reproduce the latest snapshot")
        return deliver(packet, "F", packet["tokens"][-1]["index"])
    return deliver({"schema": TOKEN, "metadata": metadata, "tokens": frames},
                   "F", frames[-1]["index"])


def publication_frames(path, config, follow, all_windows=False, *, event_driven=False, burst_ms=0):
    if burst_ms and (not event_driven or not 1 <= burst_ms <= 100):
        raise ValueError("Burst grouping needs event-driven delivery and 1..100 ms")
    if event_driven and not (follow and all_windows):
        raise ValueError("Event-driven publication requires follow and all windows")
    if not follow:
        rows = read_observations(path)
        packet = produce(rows, config)
        frames = packet["tokens"]
        if rows[-1]["kind"] != "session_end":
            frames = frames[:-1]
        for frame in frames if all_windows else frames[-1:]:
            yield packet, frame
        return
    emitted = 0
    windows = LiveWindows(config, event_driven=event_driven)
    with path.open("rb") as stream:
        while not windows.closed:
            if path.stat().st_size < stream.tell():
                raise ValueError("Capture was truncated during publication")
            frames = windows.read(stream)
            if burst_ms:
                # LiveWindows returns at the first event. Drain available rows only,
                # stopping at urgent work or the read cap.
                available = path.stat().st_size
                while (frames and len(frames)<64 and not windows.closed and stream.tell()<available
                       and not any(e["kind"] in bursts.URGENT for e in frames[-1]["events"])):
                    more = windows.read(stream)
                    if not more:
                        break
                    frames.extend(more)
                frames = [bursts.merge(group, emitted+i) for i,(group,_) in
                          enumerate(bursts.groups(frames, burst_ms),1)]
                emitted += len(frames)
            for frame in frames if all_windows else frames[-1:]:
                yield {"schema": TOKEN, "metadata": windows.builder.meta}, frame
            if not windows.closed and not (burst_ms and frames and stream.tell()<path.stat().st_size):
                sleep(.05 if event_driven else .25)


def publish(path, config, url, secret, follow, ca_file=None, all_windows=False, delta_checkpoint=None,
            checkpoint_on_work_events=False, *, event_driven=False, compact_rows=False, derive_state=False, burst_ms=0):
    context = ssl.create_default_context(cafile=ca_file) if url.startswith("https:") else None
    opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
    previous = None
    for packet, frame in publication_frames(path, config, follow, all_windows, event_driven=event_driven, burst_ms=burst_ms):
        generation_started = perf_counter()
        token = export_frame(packet, frame)
        full_payload = columns.wire(token, compact_rows, LIMIT)
        if derive_state:
            full_payload = semantic.shortest(token, None, full_payload, compact_rows, LIMIT)
        payload = full_payload
        checkpoint_index = frame.get("update_sequence", frame["index"])
        if (delta_checkpoint and previous is not None and checkpoint_index % delta_checkpoint
                and not (checkpoint_on_work_events and work_checkpoint(frame))
                and consecutive_updates(frame, previous["metadata"])):
            candidate = columns.wire(export_delta(token, previous), compact_rows, LIMIT)
            if derive_state:
                candidate = semantic.shortest(token, previous, candidate, compact_rows, LIMIT)
            if len(candidate) < len(full_payload):
                payload = candidate
        if len(payload) > LIMIT:
            raise ValueError(f"Window {frame['index']} exceeds the receiver payload limit")
        started = perf_counter()
        sent_bytes = 0
        used_delta = payload is not full_payload
        fallback = False
        for attempt in range(1, 4):
            request = Request(url, data=payload,
                              headers={"Content-Type": "application/json", "Authorization": f"Bearer {secret}"})
            sent_bytes += len(payload)
            try:
                with opener.open(request, timeout=5) as response:
                    if response.status != 204:
                        raise ValueError("Unexpected receiver response")
                break
            except (URLError, TimeoutError) as error:
                if (attempt < 3 and payload is not full_payload and isinstance(error, HTTPError)
                        and error.code == 409 and error.read(64) == b"missing-delta-base"):
                    payload = full_payload
                    if len(payload) > LIMIT:
                        raise ValueError(f"Full resync window {frame['index']} exceeds the payload limit") from error
                    fallback = True
                    continue
                if attempt == 3 or (isinstance(error, HTTPError) and error.code < 500):
                    raise
                sleep(0.25 * attempt)
        previous = token
        finished = perf_counter()
        report = {"index": frame["index"], "payload_bytes": len(payload), "attempts": attempt,
                  "delivery_round_trip_ms": round((finished - started) * 1000, 3)}
        if event_driven:
            report.update(update_sequence=frame["update_sequence"], token_id=token["metadata"]["token_id"])
        if delta_checkpoint:
            report.update(sent_body_bytes=sent_bytes, used_delta=used_delta, full_resync=fallback,
                          export_to_ack_ms=round((finished - generation_started) * 1000, 3))
        print(json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    sub = parser.add_subparsers(dest="action", required=True)
    receiver = sub.add_parser("serve")
    receiver.add_argument("--listen", default="127.0.0.1")
    receiver.add_argument("--cert", type=Path)
    receiver.add_argument("--key", type=Path)
    receiver.add_argument("--catalog", type=Path, help="Explicit part/target catalog for Q7–Q10")
    receiver.add_argument("--source-log", type=Path, help="Host Unity log for sender-side composition")
    receiver.add_argument("--source-config", type=Path)
    receiver.add_argument("--coach", action="store_true", help="Enable expert coaching at /coach")
    receiver.add_argument("--baseline", action="store_true", help="Enable the fixed workspace camera at /baseline")
    receiver.add_argument("--archive-received", type=Path, help="Save accepted windows to a new JSONL file")
    sender = sub.add_parser("publish")
    sender.add_argument("log", type=Path)
    sender.add_argument("--config", type=Path, required=True)
    sender.add_argument("--follow", action="store_true")
    sender.add_argument("--all-windows", action="store_true", help="Publish each closed window in order")
    sender.add_argument("--derive-state", action="store_true", help="Allow verified state reconstruction on an updated receiver")
    sender.add_argument("--burst-ms", type=int, default=0, help="Group already-read event updates within 1..100 ms, no added timer")
    sender.add_argument("--compact-rows", action="store_true", help="Use lossless observation columns with an updated receiver")
    sender.add_argument("--event-driven", action="store_true", help="Publish work events within the current window")
    sender.add_argument("--delta-checkpoint", type=int, help="Opt into deltas with a full window every N windows")
    sender.add_argument("--checkpoint-on-work-events", action="store_true")
    sender.add_argument("--server", help="Receiver origin, e.g. https://expert-pc:8765")
    sender.add_argument("--ca", type=Path)
    replay = sub.add_parser("replay-archive")
    replay.add_argument("archive", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "replay-archive":
        packet = archived_delivery(args.archive)
        with args.output.open("xb") as output:
            output.write(encode(packet))
        return
    secret = os.environ.get("SCENE_TOKEN_PREVIEW_SECRET")
    if not secret or len(secret) < 16 or not all(33 <= ord(c) <= 126 for c in secret):
        parser.error("Set SCENE_TOKEN_PREVIEW_SECRET to at least 16 printable ASCII characters without spaces")
    if args.action == "serve":
        if (args.coach and args.baseline) or ((args.coach or args.baseline) and not args.source_log):
            parser.error("Use --coach or --baseline with --source-log")
        source = (CompositionSource(args.source_log, load_json(args.source_config.read_bytes())
                                    if args.source_config else {}) if args.source_log else None)
        serve(args.port, secret, args.listen, args.cert, args.key,
              load_json(args.catalog.read_bytes()) if args.catalog else None, source, args.coach, args.baseline,
              args.archive_received)
    else:
        if args.event_driven and not (args.follow and args.all_windows):
            parser.error("--event-driven requires --follow and --all-windows")
        if args.delta_checkpoint is not None and (args.delta_checkpoint < 1 or not args.all_windows):
            parser.error("--delta-checkpoint requires a positive interval and --all-windows")
        if args.checkpoint_on_work_events and args.delta_checkpoint is None:
            parser.error("--checkpoint-on-work-events requires --delta-checkpoint")
        publish(args.log, load_json(args.config.read_bytes()), endpoint(args.server or f"http://127.0.0.1:{args.port}"),
                secret, args.follow, str(args.ca) if args.ca else None, args.all_windows, args.delta_checkpoint,
                args.checkpoint_on_work_events, event_driven=args.event_driven, compact_rows=args.compact_rows,
                derive_state=args.derive_state, burst_ms=args.burst_ms)


if __name__ == "__main__":
    main()
