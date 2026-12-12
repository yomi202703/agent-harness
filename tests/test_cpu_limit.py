from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cpu_limit

ROOT_PID, LAUNCHD = 100, 1


class Table:

    def __init__(self, chance):
        self.chance = chance
        self.parent, self.own, self.reaped, self.ended = {ROOT_PID: LAUNCHD}, {ROOT_PID: 0.0}, {ROOT_PID: 0.0}, set()
        self.next, self.used = ROOT_PID, 0.0
        self.rate = chance.choice((0.0, 0.25, 0.25, 1.0, 4.0))

    def event(self):
        running = sorted(set(self.parent) - self.ended)
        if not running:
            return
        kind = self.chance.choice(("appear", "use", "use", "use", "end", "reap", "reap"))
        pid = self.chance.choice(running)
        if kind == "appear":
            self.next += 1
            self.parent[self.next], self.own[self.next], self.reaped[self.next] = pid, 0.0, 0.0
        elif kind == "use":
            seconds = self.rate * self.chance.choice((1, 2, 3))
            self.own[pid] += seconds
            self.used += seconds
        elif kind == "end" and pid != ROOT_PID:
            self.ended.add(pid)
            for child, parent in self.parent.items():
                if parent == pid:
                    self.parent[child] = LAUNCHD
        elif kind == "reap":
            zombies = sorted(child for child, parent in self.parent.items() if parent == pid and child in self.ended)
            if zombies:
                child = self.chance.choice(zombies)
                self.reaped[pid] += self.own.pop(child) + self.reaped.pop(child)
                del self.parent[child]
                self.ended.remove(child)

    def descends(self, pid):
        while pid in self.parent and pid != ROOT_PID:
            pid = self.parent[pid]
        return pid == ROOT_PID

    def sum_of_the_running(self):
        return sum(self.own[pid] + self.reaped[pid] for pid in self.parent
                   if pid not in self.ended and self.descends(pid))

    def children(self, pid):
        return sorted(child for child, parent in self.parent.items() if parent == pid)

    def usage(self, pid):
        if pid not in self.parent:
            return None
        return cpu_limit.Usage(self.own[pid], self.reaped[pid], pid in self.ended)


class Run:

    pid = ROOT_PID

    def __init__(self, chance, limit):
        self.chance, self.limit = chance, limit
        self.table = Table(chance)
        self.began = self.now = 1000.0
        self.largest, self.stops_at = 0.0, ""
        self.ends_after = chance.choice((5.0, 60.0, 10_000.0))
        self.code = chance.choice((0, 1))
        self.waited = False

    def clock(self):
        return self.now

    def read_so_far(self):
        if not self.waited:
            return
        assert not self.stops_at, "the run was not stopped at the first reading that passed a limit"
        self.largest = max(self.largest, self.table.sum_of_the_running())
        if self.largest > self.limit:
            self.stops_at = "CPU-time"
        elif self.now - self.began >= 12 * self.limit:
            self.stops_at = "wall-clock"

    def wait(self, timeout):
        self.read_so_far()
        assert 0 <= timeout <= 1.0
        self.now += timeout + self.chance.choice((0.0, 0.0, 0.0, 0.25, 3.0))
        for _ in range(self.chance.randint(0, 6)):
            self.table.event()
        if self.now - self.began >= self.ends_after:
            return self.code
        self.waited = True
        raise subprocess.TimeoutExpired("test", timeout)


def test_over_generated_readings_the_run_stops_at_the_first_one_past_either_limit_and_names_it():
    seen = {"CPU-time": 0, "wall-clock": 0, "": 0}
    for seed in range(1500):
        chance = random.Random(seed)
        limit = chance.randint(1, 20)
        run = Run(chance, limit)
        ended = cpu_limit.wait(run, limit, processes=run.table, clock=run.clock)
        if not ended.passed:
            run.waited = False
        else:
            run.read_so_far()
        seen[run.stops_at] += 1
        assert ended.cpu_seconds == run.largest, f"seed {seed}: the CPU time is the largest sum read"
        assert ended.cpu_seconds <= run.table.used
        assert ended.wall_seconds == run.now - run.began
        if run.stops_at == "CPU-time":
            assert ended.code is None and ended.passed == f"its CPU-time limit of {limit} seconds", f"seed {seed}"
        elif run.stops_at:
            assert ended.code is None and ended.passed.startswith(f"its wall-clock limit of {12 * limit} seconds"), \
                f"seed {seed}"
        else:
            assert (ended.code, ended.passed) == (run.code, ""), f"seed {seed}"
    assert min(seen.values()) > 100, seen


class Changing(Table):

    def children(self, pid):
        for _ in range(self.chance.choice((0, 0, 1, 4))):
            self.event()
        return super().children(pid)

    def usage(self, pid):
        for _ in range(self.chance.choice((0, 0, 1, 4))):
            self.event()
        return super().usage(pid)


def test_processes_that_end_and_are_reaped_during_a_reading_are_never_counted_twice():
    counted = 0.0
    for seed in range(1500):
        table = Changing(random.Random(seed))
        for _ in range(60):
            table.event()
        total = cpu_limit.tree_cpu_seconds(ROOT_PID, table)
        assert total <= table.used, f"seed {seed}"
        counted += total
    assert counted > 0


SPIN = "import time\nwhile time.process_time() < {}: pass\n"
MIDDLE = f"""
import subprocess, sys, time
never_waited = subprocess.Popen([sys.executable, "-c", {SPIN.format(1.5)!r}])
subprocess.run([sys.executable, "-c", {SPIN.format(0.6)!r}], check=True)
exec({SPIN.format(0.4)!r})
while "Z" not in subprocess.run(["ps", "-o", "stat=", "-p", str(never_waited.pid)], capture_output=True,
                                text=True).stdout:
    time.sleep(0.05)
print("ready", flush=True)
time.sleep(60)
"""
TOP = f"""
import subprocess, sys
middle = subprocess.Popen([sys.executable, "-c", {MIDDLE!r}], stdout=subprocess.PIPE, start_new_session=True)
print(middle.stdout.readline().decode().strip(), middle.pid, flush=True)
sys.stdin.read()
middle.kill()
"""


def test_the_machines_reading_takes_in_reaped_children_and_another_process_group_but_no_ended_process():
    top = subprocess.Popen([sys.executable, "-c", TOP], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                           start_new_session=True)
    try:
        word, _ = top.stdout.readline().split()
        assert word == "ready"
        total = cpu_limit.tree_cpu_seconds(top.pid, cpu_limit.MachineProcesses())
    finally:
        top.communicate(timeout=30)
    assert 0.95 < total < 2.0, total
