"""PC-only Unity HTTP fixture, real saved WAV, Whisper and local model. No Editor."""
import base64
import json
from pathlib import Path
from time import sleep
from uuid import uuid4
from verify_pc_whisper_ollama_support import configure_local_whisper, read_pcm, wait_until, SceneTokenSystem


def run():
    configure_local_whisper()
    pcm, duration = read_pcm(Path("SceneTokenLogs/field-audio-20261125/training-voice.wav"))
    runner = SceneTokenSystem(port=0, unity_live=True)
    runner.start()
    app=runner.app
    folder=app.folder
    sid="pc-fixture-"+uuid4().hex
    report=dict(simulated_unity=True,session=sid,duration_s=duration,approvals=[])
    sequence=0

    def emit(kind, **fields):
        nonlocal sequence
        sequence+=1
        row=dict(schema="unity-scene-observation/1",session_id=sid,clock_id=sid+"/unity-monotonic",
                 coordinate_frame="unity_world",execution_mode="unity_runtime_unverified",
                 source="integration_smoke_input",known=True,sequence=sequence,event_id=f"{sid}/{sequence}",
                 observed_at_s=sequence*.05,kind=kind,**fields)
        return app.request("unity-observation",row)

    try:
        emit("session_start")
        emit("operation",action="grab",actor_id="learner",object_id="magnetic-leg")
        for i, start in enumerate(range(0,len(pcm),6400)):
            chunk=pcm[start:start+6400]
            app.request("voice",dict(role="learner",stream_id=sid,sequence=i+1,asr=True,
                        end=start+len(chunk)==len(pcm),version=app.version,
                        pcm=base64.b64encode(chunk).decode(),
                        capture=dict(clock="saved-pcm",sample_rate_hz=16000,start_sample=start//2,
                                     end_sample=(start+len(chunk))//2,duration_s=len(chunk)/32000,
                                     observation_clock_id=sid+"/unity-monotonic",observed_at_s=sequence*.05,
                                     mapping="uncalibrated PC replay")))
            assert app.request("listen",dict(role="coach",timeout_s=0))["sequence"]==i+1
            sleep(len(chunk)/32000)
        assert wait_until(lambda:app.token["event"].get("recognized_text"),20,"ASR")
        report["asr"]=app.token["event"]
        for _ in range(2):
            for part,x in (("magnetic-leg",-.35),("leg-socket",0)):
                emit("pose",object_id=part,position=dict(x=x,y=0,z=0),has_position=True)
            emit("native",action="attachment_rejected",object_id="magnetic-leg",target_id="leg-socket")
            assert wait_until(lambda:app.candidate,30,"Qwen")
            candidate=app.candidate
            app.request("decision",dict(action="approve",version=app.version))
            delivery=app.request("unity-support-poll",{})
            assert delivery["sequence"]==sequence and delivery["token_sequence"]==sequence+3
            assert delivery["status"]=="guide"
            report["approvals"].append(dict(candidate=candidate,delivery=delivery))
        emit("operation",action="attach",actor_id="learner",object_id="magnetic-leg",target_id="leg-socket")
        report["outcome"]=app.support_record["result"]
        assert report["outcome"]=="attached_after_approval"
        version=app.version
    finally:
        runner.close()
    runner=SceneTokenSystem(port=0,unity_live=True,resume_folder=folder)
    try:
        runner.start()
        app=runner.app
        assert app.version==version and len(app.unity_rows)==sequence
        report.update(checkpoint=app.resume_checkpoint_status,history=len(app.support_history))
        emit("operation",action="release",actor_id="learner",object_id="magnetic-leg")
        report["resumed_sequence"]=app.token["sequence"]
    finally:
        runner.close()
    path=folder/"pc-unity-fixture.json"
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(path, report["asr"]["recognized_text"], report["checkpoint"], report["outcome"])


if __name__=="__main__":
    run()
