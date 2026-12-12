import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT / "scripts", ROOT / "harness/workers/scripts"):
    sys.path.insert(0, str(directory))
import lane_tests


def test_a_lane_test_that_spins_past_its_limit_is_stopped_and_reported_as_past_its_cpu_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(lane_tests, "dirty", lambda worktree: "")
    began = time.monotonic()
    result = lane_tests.run_one(dict(id="one", ground="g", expected="e", command="while :; do :; done",
                                     limit_seconds=1), tmp_path, dict(PATH="/usr/bin:/bin"))
    assert not result["passed"] and "it passed its CPU-time limit of 1 seconds and was stopped" in result["output"]
    assert time.monotonic() - began < 30


def test_the_hook_that_running_agents_still_name_exits_at_once_and_refuses_nothing(tmp_path):
    hook = tmp_path / "harness/hooks/load_wait.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(ROOT / "harness/hooks/load_wait.py", hook)
    done = subprocess.run([sys.executable, str(hook)], input=json.dumps(dict(tool_name="Bash")), text=True,
                          capture_output=True, timeout=30)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
