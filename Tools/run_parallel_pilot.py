"""Fixed PC pilot. Run checks, replay comparisons, forecast and offline expert view."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"SceneTokenLogs/unity-observation-automation-v1-final"
TESTS = """test_local_agent_team test_plan_agent_reviews test_agent_queue test_codex_usage_snapshot
test_compare_preview_http test_scene_token_columns test_unity_observation_pipeline
test_semantic_delivery test_expert_replay_3d test_forecast_pilot""".split()


def main():
    source = DATA/"source-observations.jsonl"
    config = DATA/"config.json"
    inputs = {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (source,config)}
    if inputs != {
        "source-observations.jsonl":"3ce8d6433dc1850aa4e10b90c2b25932d860128390ea99a0b9c23425dc4b0c6e",
        "config.json":"36a1d23eb7875b1ea673cf6eb398ca80edc9a23bfc444a1fed856043736cf815",
    }:
        raise ValueError("Expected the fixed automated Unity capture and config")
    folder = ROOT/"SceneTokenLogs"/datetime.now().strftime("integrated-%Y%m%d-%H%M%S-%f")
    folder.mkdir()
    print(folder,flush=True)
    def run(name,args,cwd=ROOT):
        with (folder/(name+".log")).open("xb") as log:
            subprocess.run([sys.executable,"-B",*args],cwd=cwd,stdout=log,stderr=subprocess.STDOUT,
                           check=True,timeout=300)
    run("tests",["-m","unittest",*TESTS],ROOT/"Tools/tests")
    summary = {"sha256":inputs,"test_modules":TESTS,"http":{}}
    for interval in (1,4,10):
        out = folder/str(interval)
        run("http-"+str(interval),["Tools/compare_preview_http.py",source,config,out,
                                   "--delta-checkpoint",str(interval),"--study"])
        result = json.loads((out/"result.json").read_bytes())
        summary["http"][interval] = {name:row["http_total_bytes"] for name,row in result.items()
                                     if isinstance(row,dict)}
        if len(summary["http"][interval])!=6 or any(
                result[name]["observations_replayed"]!=23 or ("_" in name and not result[name]["identical_archive"])
                for name in summary["http"][interval]):
            raise ValueError("Fixed comparison failed")
    run("forecast",["Tools/forecast_pilot.py",source,folder/"forecast"])
    summary["forecast"] = json.loads((folder/"forecast/result.json").read_bytes())["metrics"]
    run("expert",["Tools/expert_replay_3d.py",folder/"4/event_derived.jsonl",folder/"expert.html"])
    if any(hashlib.sha256(f.read_bytes()).hexdigest()!=inputs[f.name] for f in (source,config)):
        raise ValueError("Fixed inputs changed")
    (folder/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
    print("PC pilot passed")


if __name__=="__main__":
    main()
