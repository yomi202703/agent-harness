from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import process_reader
import work_marks


class Machine:

    def __init__(self, processes):
        self.held = {process.pid: process for process in processes}

    def all(self):
        return list(self.held.values())

    def read(self, pid):
        return self.held.get(pid)


def test_a_process_that_took_a_herdr_agents_pid_after_it_ended_is_not_taken_for_the_agent():
    line = "Read the file `start-brief-a.txt` now, all of it, and follow it as your instructions"
    entry = {"name": "w", "start_pid": 4242, "submitted_epoch": 1000.0, "launch_line": line}
    agent = process_reader.Process(4242, 1001.0, None, False, command=("claude", "--settings", "{}", line))
    other = process_reader.Process(4242, 5000.0, None, False, command=("/usr/bin/python3", "server.py"))
    unread = process_reader.Process(4242, 5000.0, None, False)
    assert work_marks.agent_pids_gone([entry], Machine([other]), seconds=0) == []
    for there in (agent, unread):
        assert work_marks.agent_pids_gone([entry], Machine([there]), seconds=0) == [
            "the agent w (pid 4242) is not seen gone"]
