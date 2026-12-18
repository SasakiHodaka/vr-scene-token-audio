"""Local, session-scoped mono PCM transport. No recording files or cloud recognition."""
import base64
from collections import OrderedDict, deque
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import subprocess
from datetime import datetime, timezone
from threading import Condition, Thread
from time import perf_counter, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4
import wave

RATE=16000
VOICE_TTL_SECONDS={"conversation":3.0,"support":5.0}
VAD_RMS_THRESHOLD=int(os.environ.get("SCENE_TOKEN_VAD_RMS_THRESHOLD", "420"))
VAD_END_SILENCE_FRAMES=int(os.environ.get("SCENE_TOKEN_VAD_END_SILENCE_FRAMES", "3"))
VAD_PREROLL_BYTES=RATE*2//3


def review_caption(text):
    """Only suggest a correction. The speaker may actually mean a person's name."""
    from pc_live_context import subject
    text = text[:240]
    candidate = None
    if text.count("上田") == 1 and not subject(text) and not any(
            label in text for label in ("上板", "脚", "upper-board", "magnetic-leg", "上田さん", "上田様")):
        candidate = text.replace("上田", "上板")
    return dict(text=text, candidate=candidate,
                needs_check=candidate is not None or subject(text) is None or "上田" in text)


def wav_bytes(pcm):
    data=BytesIO()
    with wave.open(data,"wb") as f:
        f.setparams((1,2,RATE,0,"NONE","NONE"))
        f.writeframes(pcm)
    return data.getvalue()


def recognize(pcm, server_url=None):
    audio=wav_bytes(pcm)
    from run_scene_token_session import asr_command
    from run_scene_token_session import asr_backend
    if asr_backend()=="whisper.cpp" and server_url:
        boundary="SceneToken"+uuid4().hex
        fields=[("language","ja"),("response_format","json"),("temperature","0.0")]
        chunks=[]
        for name,value in fields:
            chunks.extend((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode(),))
        chunks.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode()))
        chunks.extend((audio,b"\r\n",f"--{boundary}--\r\n".encode()))
        request=Request(server_url.rstrip("/")+"/inference",data=b"".join(chunks),
                        headers={"Content-Type":f"multipart/form-data; boundary={boundary}"},method="POST")
        with urlopen(request,timeout=60) as response:
            result=json.loads(response.read().decode("utf-8"))
        return str(result.get("text", "")).strip()
    data=BytesIO()
    run=subprocess.run(asr_command("ja-JP"),input=audio,capture_output=True,timeout=90)
    return run.stdout.decode("utf-8-sig").strip() if run.returncode==0 else ""


class WhisperCppService:
    """One local CUDA model instance, kept loaded while the PC collaboration session runs."""
    def __init__(self):
        self.process=None
        self.url=None

    def start(self):
        from run_scene_token_session import asr_backend
        if asr_backend()!="whisper.cpp":
            return 0.0
        external=os.environ.get("SCENE_TOKEN_WHISPER_SERVER_URL", "").strip()
        if external:
            self.url=external.rstrip("/")
            recognize(b"\0\0"*(RATE//4),self.url)
            return 0.0
        cli=Path(os.environ.get("SCENE_TOKEN_WHISPER_CPP", "")).resolve()
        model=Path(os.environ.get("SCENE_TOKEN_WHISPER_MODEL", "")).resolve()
        server=Path(os.environ.get("SCENE_TOKEN_WHISPER_SERVER", str(cli.with_name("whisper-server.exe")))).resolve()
        if not cli.is_file() or not model.is_file() or not server.is_file():
            raise FileNotFoundError("Set valid whisper.cpp CLI/server and multilingual model paths")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        self.url=f"http://127.0.0.1:{port}"
        self.process=subprocess.Popen([str(server),"-m",str(model),"--host","127.0.0.1",
                                       "--port",str(port),"-t",os.environ.get("SCENE_TOKEN_WHISPER_THREADS","8")],
                                      cwd=str(server.parent),stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        deadline=perf_counter()+float(os.environ.get("SCENE_TOKEN_WHISPER_STARTUP_TIMEOUT","120"))
        while perf_counter()<deadline:
            if self.process.poll() is not None:
                raise RuntimeError("whisper-server exited before readiness")
            try:
                with urlopen(self.url+"/",timeout=1) as response:
                    if response.status==200:
                        break
            except (OSError,URLError):
                sleep(.25)
        else:
            self.close()
            raise TimeoutError("whisper-server did not become ready")
        started=perf_counter()
        recognize(b"\0\0"*(RATE//4),self.url)
        return (perf_counter()-started)*1000

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process=None


class Voice:
    def __init__(self, app):
        self.app=app
        self.cv=Condition()
        self.queues={k:deque(maxlen=24) for k in ("coach","learner")}
        # A real LRU prevents a hot stream from losing its deduplication window
        # merely because other short-lived streams were opened later.
        self.stream_sequences=OrderedDict()
        self.asr_queues={k:deque(maxlen=8) for k in ("coach","learner")}
        self.clips={}
        self.busy=set()
        self.whisper=WhisperCppService()
        self.whisper_url=None

    def start(self):
        elapsed=self.whisper.start()
        self.whisper_url=self.whisper.url
        if self.whisper_url:
            self.app.log("asr_backend_ready",backend="whisper.cpp",url=self.whisper_url,
                         warmup_ms=elapsed,gpu_requested=True)
        return elapsed

    def close(self):
        with self.cv:
            for queue in self.asr_queues.values():
                queue.clear()
            self.cv.notify_all()
            deadline=perf_counter()+10
            while self.busy and perf_counter()<deadline:
                self.cv.wait(timeout=min(.1,deadline-perf_counter()))
        self.whisper.close()

    def _drain_asr(self, role):
        while True:
            with self.cv:
                queue=self.asr_queues[role]
                if not queue:
                    self.busy.discard(role)
                    self.cv.notify_all()
                    return
                item=queue.popleft()
            self.transcript(role,item["source_version"],bytes(item["pcm"]),
                            first_chunk_received_utc=item["first_chunk_received_utc"],
                            last_chunk_received_utc=item["last_chunk_received_utc"],
                            client_audio_interval=item.get("client_audio_interval"))

    def transcript(self, role, version, pcm, first_chunk_received_utc=None, last_chunk_received_utc=None,
                   client_audio_interval=None):
        start=perf_counter()
        started_utc=datetime.now(timezone.utc).isoformat()
        try:
            text=recognize(pcm,self.whisper_url)
            completed_utc=datetime.now(timezone.utc).isoformat()
            elapsed_ms=(perf_counter()-start)*1000
            from run_scene_token_session import asr_backend
            backend=asr_backend()
            with self.app.lock:
                stale=self.app.version!=version
                self.app.log("asr",role=role,backend=backend,version=version,stale=stale,
                             recognized=bool(text),started_utc=started_utc,
                             completed_utc=completed_utc,elapsed_ms=elapsed_ms)
            if text:
                # A finalized learner transcript becomes an observed speech event
                # in the current stream even if the scene advanced during ASR.
                # The source version is retained so later reasoning can see its age.
                self.app.commit_asr_transcript(role,version,text,pcm,started_utc,
                                               completed_utc,elapsed_ms,
                                               first_chunk_received_utc=first_chunk_received_utc,
                                               last_chunk_received_utc=last_chunk_received_utc,
                                               client_audio_interval=client_audio_interval)
        except (OSError,URLError,subprocess.TimeoutExpired,TimeoutError):
            self.app.log("asr_error",role=role)
        except Exception as exc:
            self.app.log("asr_error",role=role,error_type=type(exc).__name__)

    def _support_context_unchanged(self, message):
        """Allow position-only updates for the same active support case."""
        support_id=message.get("support_id")
        part=message.get("part")
        if not support_id or type(message.get("source_sequence")) is not int:
            return False
        with self.app.lock:
            record=self.app.support_record
            if (not record or record.get("support_id")!=support_id
                    or (part and part!=record.get("target_part"))):
                return False
            if (record.get("support_plan") or {}).get("correction"):
                return False  # Moving changes a numeric displacement.
            later=self.app.rows[message["source_sequence"]:]
        for row in later:
            if row.get("kind")=="pose" and row.get("object_id")==record.get("target_part"):
                continue
            if (row.get("kind")=="native" and row.get("action") in
                    ("object_position","object_orientation")
                    and row.get("object_id")==record.get("target_part")):
                continue
            return False
        return True

    def route(self, name, body):
        role=body["role"]
        if role not in ("coach", "learner"):
            raise ValueError("Unknown voice role")
        other={"coach":"learner","learner":"coach"}[role]
        if name=="listen":
            with self.cv:
                q=self.queues[role]
                timeout=body.get("timeout_s",2)
                if type(timeout) not in (int,float) or not 0<=timeout<=2:
                    raise ValueError("Voice listen timeout must be between 0 and 2 seconds")
                self.cv.wait_for(lambda:q or self.app.closed,timeout=timeout)
                while q:
                    t,message=q.popleft()
                    with self.app.lock:
                        current=message.get("version")==self.app.version
                    delivery_kind=message.get("kind","conversation")
                    fresh=perf_counter()-t<VOICE_TTL_SECONDS[delivery_kind]
                    context_unchanged=(delivery_kind=="support" and not current
                                       and self._support_context_unchanged(message))
                    # Conversation remains useful after work state advances. Only support
                    # audio is bound to the state version that justified the instruction.
                    if fresh and (current or delivery_kind=="conversation" or context_unchanged):
                        if not current and delivery_kind=="conversation":
                            message["xyz"]=message["evidence"]=message["part"]=None
                        if context_unchanged:
                            message["state_compatible"]=True
                            message["compatible_version"]=self.app.version
                            message["xyz"]=message["evidence"]=None
                        self.app.log("voice_delivery",role=role,elapsed_ms=1000*(perf_counter()-t))
                        return message
                    self.app.log("voice_packet_dropped",role=role,
                                 reason=("stale_support" if not current and delivery_kind=="support"
                                         else "expired"),
                                 stream_id=message.get("stream_id"),sequence=message.get("sequence"))
                return {}
        raw=base64.b64decode(body["pcm"],validate=True)
        if len(raw)>16000 or len(raw)%2:
            raise ValueError("Expected at most 500 ms of mono PCM16")
        stream_id=body.get("stream_id")
        sequence=body.get("sequence")
        if (stream_id is None) != (sequence is None):
            raise ValueError("Voice stream ID and sequence must be sent together")
        if stream_id is not None and (not isinstance(stream_id,str) or not stream_id or len(stream_id)>80
                                      or type(sequence) is not int or sequence<1):
            raise ValueError("Invalid voice stream identity")
        capture=body.get("capture")
        if capture is not None:
            if (not isinstance(capture,dict) or capture.get("sample_rate_hz")!=RATE
                    or type(capture.get("start_sample")) is not int
                    or type(capture.get("end_sample")) is not int
                    or capture["start_sample"]<0 or capture["end_sample"]-capture["start_sample"]!=len(raw)//2
                    or not isinstance(capture.get("observation_clock_id"),str)
                    or type(capture.get("observed_at_s")) not in (int,float)
                    or type(capture.get("duration_s")) not in (int,float)
                    or not 0<capture["duration_s"]<=.5):
                raise ValueError("Invalid source microphone timing")
        with self.app.lock:
            if (body.get("kind", "conversation") != "conversation"
                    or perf_counter() - self.app.voice_versions.get(body["version"], -float("inf"))
                       > VOICE_TTL_SECONDS["conversation"]):
                self.app.check(body["version"])
            token=self.app.token
            delivery_kind=body.get("kind","conversation")
            if delivery_kind not in VOICE_TTL_SECONDS:
                raise ValueError("Voice kind must be conversation or support")
            part=body.get("part")
            point=next((p for p in token["scene"]["points"] if p["name"]==part),None)
            if part and not point:
                raise ValueError("No observed position for voice")
            # Keep the user's selected target distinct from observed spatial audio.
            message=dict(pcm=body["pcm"],version=body["version"],role=role,
                         kind=delivery_kind,
                         source_sequence=token["sequence"],
                         part=part,selected_part=part,observed_part=point["name"] if point else None,
                         xyz=point["xyz"] if point else None,evidence=point["id"] if point else None)
            if delivery_kind=="support":
                support_id=body.get("support_id")
                if support_id is not None and (not isinstance(support_id,str) or len(support_id)>100):
                    raise ValueError("Invalid support audio identity")
                message["support_id"]=support_id
            if stream_id is not None:
                message.update(stream_id=stream_id,sequence=sequence)
            if capture is not None:
                message["capture"]=capture
        with self.cv:
            if stream_id is not None:
                key=(role,stream_id)
                previous=self.stream_sequences.get(key,0)
                if sequence<=previous:
                    self.stream_sequences.move_to_end(key)
                    return {"ok":True,"duplicate":True,"sequence":sequence}
                gap=sequence-previous-1
                if gap:
                    message["gap_before"]=gap
                    self.app.log("voice_packet_gap",role=role,stream_id=stream_id,
                                 expected_sequence=previous+1,received_sequence=sequence,
                                 dropped_packets=gap)
                    # Do not concatenate PCM across a missing packet: the resulting
                    # waveform would splice unrelated syllables and corrupt VAD/ASR.
                    if role in self.clips:
                        self.clips.pop(role,None)
                        self.app.log("asr_capture_gap",role=role,stream_id=stream_id,
                                     discarded_partial=True,dropped_packets=gap)
                self.stream_sequences[key]=sequence
                self.stream_sequences.move_to_end(key)
                if len(self.stream_sequences)>64:
                    self.stream_sequences.popitem(last=False)
            if raw:
                message["queued_at_utc"]=datetime.now(timezone.utc).isoformat()
                queue=self.queues[other]
                if len(queue)==queue.maxlen:
                    _,dropped=queue.popleft()
                    if queue:
                        next_message=queue[0][1]
                        next_message["gap_before"]=next_message.get("gap_before",0)+1
                    self.app.log("voice_queue_overflow",recipient=other,
                                 dropped_role=role,dropped_stream_id=dropped.get("stream_id"),
                                 dropped_sequence=dropped.get("sequence"),
                                 capacity=queue.maxlen)
                queue.append((perf_counter(),message))
                self.cv.notify_all()
            if body.get("asr"):
                clip=self.clips.get(role)
                discontinuity=None
                if clip is not None and clip.get("stream_id")!=stream_id:
                    discontinuity="stream_changed"
                previous_interval=clip.get("client_audio_interval") if clip else None
                if (discontinuity is None and capture is not None and previous_interval
                        and previous_interval.get("start_sample") is not None
                        and previous_interval.get("observation_clock_id") is not None):
                    if (capture["observation_clock_id"]!=previous_interval["observation_clock_id"]
                            or capture["start_sample"]!=previous_interval.get("end_sample")):
                        discontinuity="sample_clock_discontinuity"
                if discontinuity is not None:
                    self.clips.pop(role,None)
                    self.app.log("asr_capture_gap",role=role,stream_id=stream_id,
                                 discarded_partial=True,reason=discontinuity)
                    clip=None
                rms=(sum(sample*sample for sample in memoryview(raw).cast("h"))/max(1,len(raw)//2))**.5
                if clip is None:
                    clip={"source_version":body["version"],"stream_id":stream_id,"pcm":bytearray(),
                          "first_chunk_received_utc":datetime.now(timezone.utc).isoformat(),
                          "client_audio_interval":{"clock":capture.get("clock") if capture else None,
                              "observation_clock_id":capture.get("observation_clock_id") if capture else None,
                              "start_sample":capture.get("start_sample") if capture else None,
                              "start_observed_at_s":(capture.get("observed_at_s")-capture.get("duration_s")) if capture else None,
                              "end_sample":capture.get("end_sample") if capture else None,
                              "end_observed_at_s":capture.get("observed_at_s") if capture else None,
                              "mapping":capture.get("mapping") if capture else None},
                          "active":False,"silence_frames":0}
                if capture is not None:
                    clip["client_audio_interval"].update(end_sample=capture["end_sample"],
                        end_observed_at_s=capture["observed_at_s"])
                if not clip["active"]:
                    clip["pcm"].extend(raw)
                    if len(clip["pcm"])>VAD_PREROLL_BYTES:
                        trimmed=len(clip["pcm"])-VAD_PREROLL_BYTES
                        del clip["pcm"][:-VAD_PREROLL_BYTES]
                        if capture and clip["client_audio_interval"].get("start_sample") is not None:
                            offset=trimmed//2
                            clip["client_audio_interval"]["start_sample"]+=offset
                            clip["client_audio_interval"]["start_observed_at_s"]+=offset/RATE
                    if rms>=VAD_RMS_THRESHOLD:
                        clip["active"]=True
                        clip["silence_frames"]=0
                else:
                    clip["pcm"].extend(raw)
                    clip["silence_frames"]=(clip["silence_frames"]+1 if rms<VAD_RMS_THRESHOLD else 0)
                voiced_end=clip["active"] and clip["silence_frames"]>=VAD_END_SILENCE_FRAMES
                flush=bool(body.get("end")) or voiced_end or len(clip["pcm"])>=RATE*2*6
                if flush:
                    self.clips.pop(role,None)
                    if clip["pcm"]:
                        queue=self.asr_queues[role]
                        if len(queue)==queue.maxlen:
                            queue.popleft()
                            self.app.log("asr_queue_overflow",role=role,dropped_oldest=True)
                        queue.append({"source_version":clip["source_version"],"pcm":bytes(clip["pcm"]),
                                      "first_chunk_received_utc":clip["first_chunk_received_utc"],
                                      "last_chunk_received_utc":datetime.now(timezone.utc).isoformat(),
                                      "client_audio_interval":clip["client_audio_interval"]})
                        if role not in self.busy:
                            self.busy.add(role)
                            Thread(target=self._drain_asr,args=(role,),daemon=True).start()
                else:
                    self.clips[role]=clip
            else:
                # ASR was disabled mid-utterance; discard that speaker's partial audio.
                self.clips.pop(role,None)
        return {"ok":True}
