"""Purpose-scoped live projection receiver for the local Fusion comparison."""

from base64 import b64decode
from http.server import BaseHTTPRequestHandler, HTTPServer
from hmac import compare_digest
from io import BytesIO
import wave

from scene_token_composition_view import project
from scene_token_projection_increment import apply_increment, fingerprint, make_increment
from scene_token_question_projection import project_questions
from unity_observation_pipeline import encode, load_json


def hint_event(event):
    return (event["kind"] in {"speech", "operation", "relation", "process", "gap"}
            or event.get("action") in {"speech_transcript", "persona_reply"})


def hint_projection(delivery, part=None):
    base = project(delivery, set())
    return {**base, "delivery": {**base["delivery"], "scope": "purpose-events", "complete": False},
            "tokens": [{**frame, "events": [event for event in original["events"] if hint_event(event)
                        or (part is not None and event["kind"] == "pose" and event.get("object_id") == part)]}
                       for frame, original in zip(base["tokens"], delivery["tokens"], strict=True)]}


def events(packet):
    return [event for frame in packet["tokens"] for event in frame["events"]]


def serve(port, secret, archive):
    packet = None
    pending_part = None
    audio_session = None

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value=None):
            data = encode(value) if value is not None else b""
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200 if self.path == "/" else 404)

        def do_POST(self):
            nonlocal packet, pending_part, audio_session
            if not compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {secret}".encode()):
                self.reply(401)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 2 * 1024 * 1024:
                    self.reply(413)
                    return
                self.connection.settimeout(3)
                data = load_json(self.rfile.read(size))
                if self.path == "/audio":
                    session = data["session_id"]
                    turn = data["turn"]
                    if (not isinstance(turn, str) or not turn.isascii() or not turn.isdecimal() or len(turn) != 3
                        or data["actor"] not in {"persona-learner", "persona-expert"}
                        or (audio_session is not None and audio_session != session)
                        or (packet is not None and packet["metadata"]["session_id"] != session)):
                        raise ValueError("Invalid audio route or session")
                    audio = b64decode(data["pcm_wav"], validate=True)
                    with wave.open(BytesIO(audio)) as wav:
                        if wav.getnframes() <= 0 or wav.getnframes() / wav.getframerate() > 15:
                            raise ValueError("Audio must be a bounded PCM clip")
                        if len(wav.readframes(wav.getnframes())) != wav.getnframes() * wav.getsampwidth() * wav.getnchannels():
                            raise ValueError("Audio data was incomplete")
                    with archive.with_name(f"received-speech-{turn}.wav").open("xb") as stream:
                        stream.write(audio)
                    audio_session = session
                    self.reply(204)
                    return
                if self.path == "/projection":
                    if data["delivery"]["scope"] != "purpose-events" or data["delivery"]["complete"] is not False:
                        raise ValueError("Full coverage is outside this receiver's endpoint")
                    if audio_session is not None and data["metadata"]["session_id"] != audio_session:
                        raise ValueError("Projection does not match the audio session")
                    if any(not hint_event(event) for event in events(data)) or any(
                        frame["snapshot"].get(key) for frame in data["tokens"]
                        for key in ("state_end", "process_states", "relations", "evidence")
                    ):
                        raise ValueError("Unrequested content in initial projection")
                    if packet is not None and (any(data["metadata"][key] != packet["metadata"][key]
                        for key in ("session_id", "clock_id")) or data["delivery"]["at_s"] < packet["delivery"]["at_s"]):
                        raise ValueError("Projection session or boundary regressed")
                    packet, pending_part = data, None
                elif self.path == "/position-request" and packet is not None:
                    question = next((q for q in reversed(project_questions(events(packet)))
                                     if q["speaker_id"] == "persona-learner" and q["target"]), None)
                    if question is None:
                        self.reply(409)
                        return
                    pending_part = question["target"]
                    self.reply(200, {"part": pending_part, "base": fingerprint(packet)})
                    return
                elif self.path == "/increment" and pending_part is not None:
                    if any(section["sections"] or any(event["kind"] != "pose" or event.get("object_id") != pending_part
                           for event in section["events"]) for section in data["updates"]):
                        raise ValueError("Only positions for the requested part may be added")
                    packet = apply_increment(packet, data)
                    pending_part = None
                else:
                    self.reply(409)
                    return
                with archive.open("ab") as stream:
                    stream.write(encode(packet) + b"\n")
                self.reply(204)
            except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError):
                self.reply(400)

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()


def position_increment(expected, accepted, request):
    if request["base"] != fingerprint(accepted):
        raise ValueError("Requested position did not match the current projection")
    return make_increment(accepted, hint_projection(expected, request["part"]))
