"""Single-command PC launcher for a Scene Token collaboration session.

Run with ``python -B Tools/pc_system.py``. Ctrl+C closes the HTTP session,
voice/ASR worker, and integrated receiver in the same process cleanup path.
"""
import argparse
from datetime import datetime
from pathlib import Path
from threading import Event
import json
from urllib.request import urlopen

import pc_support_loop as support
import study_task_information as study


def local_ai_readiness(enabled, timeout=1.5):
    if not enabled:
        return {"status":"disabled", "endpoint":"http://127.0.0.1:11434"}
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=timeout) as response:
            document = json.loads(response.read().decode("utf-8"))
        installed = {row.get("name") for row in document.get("models", [])
                     if isinstance(row, dict)}
        import local_agent_team as team
        required = {team.CODER, team.REVIEWER}
        missing = sorted(required - installed)
        return {"status":"ready" if not missing else "models_missing",
                "endpoint":"http://127.0.0.1:11434", "required_models":sorted(required),
                "missing_models":missing}
    except Exception as exc:
        return {"status":"unreachable", "endpoint":"http://127.0.0.1:11434",
                "error_type":type(exc).__name__}


class SceneTokenSystem:
    def __init__(self, *, port=0, host="127.0.0.1", advertise_host=None,
                 no_ai=False, unity_live=False, resume_folder=None,
                 f2_order_tail=None, session_factory=None):
        self.port, self.host, self.advertise_host = port, host, advertise_host
        self.no_ai, self.unity_live = no_ai, unity_live
        self.resume_folder = Path(resume_folder) if resume_folder else None
        self.f2_order_tail = f2_order_tail or support.F2_ORDER_TAIL
        self.session_factory = session_factory or support.Session
        self.app = None
        self.endpoint = None
        self.start_document = None

    def start(self):
        if self.app is not None:
            raise RuntimeError("Scene Token system is already started")
        folder = self.resume_folder or study.ROOT / "SceneTokenLogs" / datetime.now().strftime(
            "pc-loop-%Y%m%d-%H%M%S-%f")
        unity_folder = folder / "unity" if self.unity_live else None
        app = self.session_factory(folder, None if self.no_ai else support.qwen,
                                   unity=unity_folder, f2_order_tail=self.f2_order_tail,
                                   resume=bool(self.resume_folder))
        try:
            if unity_folder:
                unity_folder.mkdir(exist_ok=self.resume_folder is not None)
            endpoint = app.start(self.port, self.host, self.advertise_host)
            # Session.start restores and replays the archived rows on resume.
            # Sending the synthetic trial a second time would corrupt sequence continuity.
            if not self.unity_live and not self.resume_folder:
                app.send(app.trial.observations)
            self.app, self.endpoint = app, endpoint
            feature_state = {
                "ai_enabled": app.infer is not None,
                "local_ai": local_ai_readiness(app.infer is not None),
                "whisper_ready": bool(app.voice.whisper_url),
                "unity_live": bool(unity_folder),
                "audio_relay": True,
                "integrated_receiver": app.integrated_receiver is not None,
                "session_resumed": bool(self.resume_folder),
                "checkpoint_status": app.resume_checkpoint_status,
            }
            if app.remote_host:
                self.start_document = {
                    "session_url": endpoint + "/?key=" + app.access_key,
                    "learner_url": endpoint + "/learner?key=" + app.access_key,
                    "unity_endpoint": endpoint, "access_key": app.access_key,
                    "session_folder": str(folder), "features": feature_state,
                }
            else:
                self.start_document = {
                    "session_url": endpoint + "/", "learner_url": endpoint + "/learner",
                    "unity_endpoint": endpoint, "session_folder": str(folder),
                    "features": feature_state,
                }
            return self.start_document
        except BaseException:
            app.stop()
            raise

    def close(self):
        app, self.app = self.app, None
        if app is not None:
            app.stop()

    def run(self):
        document = self.start()
        print(json.dumps(document, ensure_ascii=False), flush=True)
        try:
            Event().wait()
        finally:
            self.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--host", choices=("127.0.0.1", "localhost", "0.0.0.0"),
                        default="127.0.0.1")
    parser.add_argument("--advertise-host")
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--unity-live", action="store_true")
    parser.add_argument("--resume-folder", type=Path)
    parser.add_argument("--f2-order-tail", type=int, default=support.F2_ORDER_TAIL)
    args = parser.parse_args(argv)
    if args.f2_order_tail < 1:
        parser.error("--f2-order-tail must be positive")
    SceneTokenSystem(port=args.port, host=args.host, advertise_host=args.advertise_host,
                     no_ai=args.no_ai, unity_live=args.unity_live,
                     resume_folder=args.resume_folder, f2_order_tail=args.f2_order_tail).run()


if __name__ == "__main__":
    main()
