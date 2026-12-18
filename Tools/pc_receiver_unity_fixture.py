import json
import subprocess
import sys
from pathlib import Path
import pc_support_loop
import study_task_information as study

trial = study.Trial('unity-test')
trial.command('grab magnetic-leg')
trial.command('rotate 90')
trial.command('mount leg-socket')
trial.command('grab upper-board')
token = pc_support_loop.capture(trial.observations)
subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('pc_receiver.py')), '--unity-out', sys.argv[1]],
               input=json.dumps(token) + '\n', text=True, capture_output=True, check=True)
