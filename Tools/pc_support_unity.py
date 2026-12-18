"""Attach the PC coach to a dedicated Unity recorder directory without another worker."""
from pathlib import Path
from time import sleep
import argparse
import subprocess
import pc_support_loop as loop


def follow(path, scripted=False, browser=False):
    folder = path.parent
    marker = folder/"support-worker.active"
    app = loop.Session(folder/"pc-loop", None if scripted else loop.qwen, folder)
    with marker.open("x", encoding="ascii") as output:
        output.write("pc-loop")
    client = None
    try:
        url = app.start()
        print(url, flush=True)
        seen = 0
        while True:
            size = path.stat().st_size
            if size == seen or not path.read_bytes().endswith(b"\n"):
                sleep(.04)
                continue
            rows = loop.study.read_observations(path)
            if (scripted or browser) and rows[0]["execution_mode"] != "unity_pc_automation":
                raise ValueError("Test fixture only")
            seen = size
            if len(rows) == len(app.rows):
                continue
            current = app.send(rows)
            if browser and client is None:
                client = subprocess.Popen(["node",Path(__file__).with_suffix(".cjs"),url,folder/"coach-ready"])
            if scripted and app.fact and app.fact["kind"] == "rejected":
                app.request("decision",dict(**current,action="direct",text="Check the socket"))
            if rows[-1]["kind"] == "session_end":
                if client and client.wait(timeout=3):
                    raise RuntimeError("Browser verification failed")
                break
    finally:
        if client and client.poll() is None:
            client.terminate()
        app.stop()
        if marker.read_text()=="pc-loop":
            marker.unlink()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--scripted-test",action="store_true")
    mode.add_argument("--browser-test",action="store_true")
    args=parser.parse_args()
    follow(args.path,args.scripted_test,args.browser_test)
