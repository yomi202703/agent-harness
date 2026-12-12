import json
from pathlib import Path
import random
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT / "scripts", ROOT / "harness/farm", ROOT / "harness/workers/scripts"):
    sys.path.insert(0, str(directory))
import integrate
import lane_tests
import load_gate
import todo_v3

THRESHOLD = 20.0
SPACING = 15


class Machine:

    def __init__(self, directory):
        self.now, self.reading = 1_000_000.0, 0.0
        self.gate = load_gate.Gate(directory, THRESHOLD, SPACING, load=lambda: self.reading,
                                   clock=lambda: self.now)
        self.waiting, self.let_go = [], []

    def arrive(self):
        place = self.gate.arrive()
        assert (place is None) == (self.reading < THRESHOLD and not self.waiting), \
            "only a command that arrives on an empty line under the threshold begins at once"
        if place is not None:
            self.waiting.append(place)

    def look(self, chance):
        for place in chance.sample(self.waiting, len(self.waiting)):
            if self.gate.turn(place):
                assert self.reading < THRESHOLD, "a command was let go over the threshold"
                assert place is self.waiting[0], "a command was let go before one that waited before it arrived"
                if self.let_go:
                    assert self.now - self.let_go[-1] >= SPACING, "two were let go closer than the spacing"
                self.let_go.append(self.now)
                self.waiting.remove(place)


def test_the_release_lets_none_go_over_the_threshold_nor_two_within_the_spacing_and_every_waiting_one_in_the_end(
        tmp_path):
    released = died = 0
    for seed in range(100):
        chance = random.Random(seed)
        machine = Machine(tmp_path / str(seed))
        for _ in range(chance.randint(5, 40)):
            machine.now += chance.choice((0.1, 1, 1, 5, SPACING - 0.1, SPACING, 40))
            machine.reading = chance.choice((0.0, THRESHOLD - 0.01, THRESHOLD + 0.01, 60.0, THRESHOLD))
            for _ in range(chance.choice((0, 0, 0, 1, 3))):
                machine.arrive()
            if machine.waiting and chance.random() < 0.1:
                machine.waiting.pop(chance.randrange(len(machine.waiting))).held.close()
                died += 1
            machine.look(chance)
        machine.reading = THRESHOLD - 0.01
        for _ in range(len(machine.waiting)):
            machine.now += SPACING
            before = len(machine.waiting)
            machine.look(chance)
            machine.look(chance)
            assert len(machine.waiting) == before - 1, f"seed {seed}: no waiting command took its turn"
        assert not machine.waiting
        released += len(machine.let_go)
    assert released > 300 and died > 100


def test_a_waiting_command_looks_until_the_load_has_fallen_and_only_then_begins(tmp_path):
    machine = Machine(tmp_path)
    readings = iter((THRESHOLD + 1,) * 4)
    looked = []

    def sleep(seconds):
        looked.append(seconds)
        machine.now += seconds
        machine.reading = next(readings, THRESHOLD - 1)

    machine.reading = THRESHOLD + 1
    load_gate.wait(machine.gate, sleep=sleep)
    assert len(looked) == 5 and machine.reading < THRESHOLD
    assert not list(machine.gate.line.iterdir())


def waits_for(monkeypatch, wait):
    monkeypatch.delenv(load_gate.INSIDE_A_RUN, raising=False)
    monkeypatch.setattr(load_gate, "wait", wait)


def lane_test(tmp_path, command, limit):
    return lane_tests.run_one(dict(id="one", ground="g", expected="e", command=command, limit_seconds=limit),
                              tmp_path, dict(PATH="/usr/bin:/bin"))


@pytest.mark.parametrize("run", ("lane test", "acceptance", "gate"))
def test_each_run_of_the_harness_waits_for_the_load_before_its_command_begins(tmp_path, monkeypatch, run):
    log = tmp_path / "log"
    waits_for(monkeypatch, lambda: log.open("a").write("waited\n"))
    command = f"echo began >> {log}"
    monkeypatch.setattr(lane_tests, "dirty", lambda worktree: "")
    monkeypatch.setattr(todo_v3, "acceptance_command", lambda root, row: command)
    monkeypatch.setattr(integrate._todo_v3(), "main_check_command", lambda repo, main: command)

    if run == "lane test":
        assert lane_test(tmp_path, command, 30)["passed"]
    elif run == "acceptance":
        assert todo_v3.run_acceptance(tmp_path, dict(id="row"))[0] == 0
    else:
        integrate.run_common_check(tmp_path, "main", tmp_path, "0" * 40)

    assert log.read_text().split() == ["waited", "began"]


def test_a_lane_tests_time_limit_does_not_count_the_wait_for_the_load(tmp_path, monkeypatch):
    waits_for(monkeypatch, lambda: time.sleep(2.5))
    monkeypatch.setattr(lane_tests, "dirty", lambda worktree: "")
    assert lane_test(tmp_path, "sleep 0.1", 2)["passed"]


@pytest.mark.parametrize("name", ("claude-settings.json", "codex-hooks.json"))
def test_both_hook_templates_wait_for_the_load_before_every_shell_command_and_never_time_out_first(name):
    groups = json.loads((ROOT / "harness/config" / name).read_text())["hooks"]["PreToolUse"]
    found = [(group["matcher"], hook) for group in groups for hook in group["hooks"]
             if hook["command"].endswith("/harness/hooks/load_wait.py")]
    (matcher, hook), = found
    assert "Bash" in matcher.split("|")
    assert hook["timeout"] >= 7 * 24 * 3600
