"""Guards for docs/specs/kept-wait.md item 1, "The Supervisor runs the code that landed".

Each test starts a Supervisor from a copy of the tree made a repository of its own, with a home and a state
directory of the test and stand-ins for everything it would call on the machine, and has its farm land a
lane into that repository by the landing step."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

import pytest

from git_fixtures import reached_without_mark
from run_guard import real_environment
from test_main_skill import own_repository, running, stand_ins, tree_copy
from test_pr_landing import commit, git, load_integrate, write

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "harness/supervisor")]
from harness.agent_host import environment  # noqa: E402
from harness.supervisor import farm as F  # noqa: E402
from harness.supervisor import store  # noqa: E402
from harness.supervisor.supervisor import Registry, precise_start  # noqa: E402

ROW = "t-ah-20261212-100000"
LANE = "landed-1"
MAIN_SESSION = "kept-wait-main"


def waited(what, seconds=90):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        found = what()
        if found:
            return found
        time.sleep(.2)
    return what()


class Machine:
    def __init__(self, tmp_path, monkeypatch):
        key = environment.key(ROOT / "harness/requirements.txt")
        made = real_environment()
        if made is None:
            pytest.skip("the real environment of this tree is not made on this machine and the test makes none")
        self.home, self.state = tmp_path / "home", tmp_path / "state"
        cache = self.home / ".cache/agent-harness/venv"  # where a Supervisor started by a restart looks
        cache.mkdir(parents=True)
        (cache / key).symlink_to(made)
        (cache / (key + ".lock")).write_text("")
        stand_ins(self.home / ".local/bin")
        reached_without_mark(monkeypatch)
        for name in [n for n in os.environ if n.startswith("HERDR_")]:
            monkeypatch.delenv(name)
        for name, value in (("HOME", self.home), ("XDG_CONFIG_HOME", tmp_path / "config"),
                            ("AGENT_HARNESS_CACHE", self.home / ".cache/agent-harness"),
                            ("AGENT_SUPERVISOR_STATE_DIR", self.state), ("CLAUDE_CONFIG_DIR", tmp_path / "claude")):
            monkeypatch.setenv(name, str(value))
        self.tmp = tmp_path
        self.copy = own_repository(tree_copy(tmp_path / "tree"))
        git(self.copy, "config", "user.name", "Kept Wait Test")
        git(self.copy, "config", "user.email", "kept@example.invalid")
        write(self.copy, "docs/rows/20261212-100000.json", json.dumps(dict(
            id=ROW, status="open", spec=None, body="The landed matter.", p=2, depends_on=[], reason="",
            session=MAIN_SESSION, runtime="claude")))
        commit(self.copy, "Copy of the tree")
        self.pids = []

    def ready_lane(self, edits):
        """A lane whose local PR is open and judged, so that a landing step merges it into main."""
        integrate = load_integrate()
        branch, worktree = f"lane/{LANE}", self.tmp / LANE
        write(self.copy, "docs/lanes/opened/20261212-100001.json", json.dumps(dict(
            lane=LANE, worktree=str(worktree), contract=f"contracts/{LANE}.toml", row_id=ROW,
            contract_sha256="0" * 64, base_commit=git(self.copy, "rev-parse", "main"),
            opened_at="2026-12-12T10:00:00Z")))
        base = commit(self.copy, "Open the lane")
        git(self.copy, "worktree", "add", "-qb", branch, str(worktree))
        for path, edit in edits.items():
            target = worktree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(edit(target.read_text() if target.exists() else ""))
        commit(worktree, "Lane work")
        write(worktree, "docs/lanes/closed/20261212-100002.json", json.dumps(dict(
            lane=LANE, closed_at="2026-12-12T10:00:01Z")))
        judged = commit(worktree, "Close lane in its PR")
        tree, _ = integrate.build_candidate(self.copy, LANE, base, judged)
        published = git(self.copy, "commit-tree", tree, "-p", base, "-m", "Lane PR")
        _, merge = integrate.build_candidate(self.copy, LANE, base, published)
        config = json.loads((self.copy / ".agent-harness.json").read_text())
        pr = integrate.hosting(self.copy, config).record_pr(
            branch, "Example local PR", "", published, base, merge, evidence={"judged": judged})
        integrate.save_pr_journal(integrate.pr_journal(self.copy, LANE), dict(
            lane=LANE, number=pr["number"], pr_head=published, judged=judged))
        return merge

    def starts(self):
        try:
            registry = Registry(self.state, readonly=True)
        except (OSError, ValueError):
            return []
        try:
            return registry.state.get("starts") or []
        finally:
            registry.close()

    def start(self):
        done = subprocess.run([sys.executable, str(self.copy / "harness/supervisor/supervisor.py"), "start"],
                              cwd=self.tmp, capture_output=True, text=True, timeout=120)
        assert done.returncode == 0 and "Supervisor started" in done.stdout, done.stdout + done.stderr
        first = waited(self.starts)[-1]
        self.pids.append(first["pid"])
        # The farm has read the commit it started at once its thread has served the copy.
        assert waited(lambda: (self.state / "farm-serves").exists() or self.farm_is_up())
        return first

    def farm_is_up(self):
        database = store.Store(self.state, readonly=True)
        try:
            return str(self.copy) in (database.read_state() or "")
        finally:
            database.close()

    def land(self):
        """Give the farm the landing step of the lane, as its own passes do."""
        database = store.Store(self.state)
        try:
            key = database.add("steps", dict(
                name="landing", argv=["bash", str(self.copy / "harness/farm/integrate.sh"), LANE,
                                      "--repo", str(self.copy)],
                repository=str(self.copy), lane=LANE, row=ROW, request=None, cwd=str(self.copy),
                status="waiting", turns=[], due=None, ctx={}, exit=None, pid=None, start=None))
        finally:
            database.close()
        store.wake(self.state)
        return key

    def step_ended(self, key):
        database = store.Store(self.state, readonly=True)
        try:
            entry = database.get("steps", key)
        finally:
            database.close()
        return entry is None or entry.get("exit") is not None

    def ours(self):
        """The processes run from the copy: its Supervisors and what they started."""
        listed = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
        return {int(line.split()[0]) for line in listed.splitlines() if f" {self.copy}/" in line} - {os.getpid()}

    def serving(self):
        listed = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
        return [line for line in listed.splitlines()
                if f" {self.copy}/harness/supervisor/supervisor.py " in line and " serve " in line]

    def stop_all(self):
        for _ in range(3):
            left = [pid for pid in {*self.pids, *self.ours()} if running(pid)]
            if not left:
                return
            for pid in left:
                try:
                    os.kill(pid, 15)
                except ProcessLookupError:
                    pass
            waited(lambda: not any(map(running, left)), 20)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    made = Machine(tmp_path, monkeypatch)
    try:
        yield made
    finally:
        made.stop_all()


def edited(old, new):
    def edit(text):
        assert text.count(old) == 1, old
        return text.replace(old, new)
    return edit


def test_a_landing_that_changes_the_code_is_followed_by_a_supervisor_serving_it(machine):
    machine.ready_lane({"harness/supervisor/supervisor.py": edited(
        "    (directory / registry_store.WAKE).touch()\n",
        "    (directory / registry_store.WAKE).touch()\n"
        "    (directory / 'landed-code').write_text(str(os.getpid()))\n")})
    first = machine.start()
    assert not (machine.state / "landed-code").exists()

    machine.land()

    starts = waited(lambda: (found := machine.starts()) and found[-1]["pid"] != first["pid"] and found)
    assert starts, (machine.state / "serve.err").read_text()
    machine.pids.append(starts[-1]["pid"])
    marker = machine.state / "landed-code"
    assert waited(lambda: marker.exists() and marker.read_text() == str(starts[-1]["pid"]))
    assert waited(lambda: not running(first["pid"])) and running(starts[-1]["pid"])
    time.sleep(5)  # one change restarts it once
    assert len(machine.starts()) == len(starts) == 2, (machine.state / "serve.err").read_text()


def test_a_landing_that_changes_no_code_leaves_the_supervisor(machine):
    merge = machine.ready_lane({"harness/notes.md": lambda _: "no code\n",
                                "tests/test_nothing.py": lambda _: "def test_nothing():\n    pass\n"})
    first = machine.start()

    key = machine.land()

    assert waited(lambda: git(machine.copy, "rev-parse", "main") == merge)
    assert waited(lambda: machine.step_ended(key))
    time.sleep(5)
    assert [s["pid"] for s in machine.starts()] == [first["pid"]] and running(first["pid"])


@pytest.mark.parametrize("edit, said", [
    (edited("from __future__ import annotations\n",
            "from __future__ import annotations\nimport module_the_landing_forgot\n"),
     "module_the_landing_forgot"),
    (lambda text: edited("SERVING_SECONDS = 30\n", "SERVING_SECONDS = 5\n")(edited(
        "    try:\n        engine = Supervisor(directory,",
        "    time.sleep(600)\n    try:\n        engine = Supervisor(directory,")(text)),
     "did not serve within 5 seconds"),
], ids=["does not import", "never serves"])
def test_a_restart_that_fails_is_told_to_the_main_session_by_its_stop_waiter(machine, edit, said):
    machine.ready_lane({"harness/supervisor/supervisor.py": edit})
    machine.start()

    machine.land()

    # The waiter runs under a stand-in for an interactive `claude`, as a test has no controlling terminal and the
    # waiter of a print-mode session returns at once (docs/specs/stuck-cmd.md item 1).
    stand_in = dict(os.environ, STAND_IN_TERMINAL="1",
                    STAND_IN_RUN=str(machine.copy / "harness/hooks/supervisor_waiter.py"))
    waiter = subprocess.run([sys.executable, str(ROOT / "tests/stand_in_parent.py")],
                            input=json.dumps(dict(session_id=MAIN_SESSION)), capture_output=True, text=True,
                            timeout=150, start_new_session=True, env=stand_in)
    assert waiter.returncode == 2, (machine.state / "serve.err").read_text()
    assert "no new one serves" in waiter.stderr
    tail = waiter.stderr.split("The last 20 lines of serve.err are:\n")[1]
    assert said in tail, waiter.stderr
    assert waited(lambda: not machine.serving() and not store.lock_held(machine.state))


# What the command of a step does when it is asked to end while something it started still runs: it lets that
# finish, writes how it ended and exits.
COMMAND = """
import pathlib, signal, subprocess, sys, time
flag, asked = pathlib.Path(sys.argv[1]), []
signal.signal(signal.SIGTERM, lambda *_: asked.append(True))
under_way = subprocess.Popen(['/bin/sleep', '2'])
flag.write_text('ready')
while not asked:
    time.sleep(.05)
flag.write_text(f'ended after what was under way exited {under_way.wait()}')
"""


@pytest.mark.parametrize("finishes", [True, False], ids=["a step of this code", "a step from before this code"])
def test_a_starting_supervisor_ends_a_kept_item_step_and_starts_it_again(finishes, tmp_path):
    def unused(*args, **kwargs):
        raise AssertionError("not called here")

    repository, state, flag = tmp_path / "repo", tmp_path / "registry", tmp_path / "flag"
    repository.mkdir()
    work = F.Farm(state, None, notify=unused, enroll=unused, submit=unused, fault=unused,
                  precise_start=precise_start, row_origin=unused)
    work.store = store.Store(state, serve=True)
    work.kq, work.watches = select.kqueue(), {}
    key = work.store.add("steps", work.kept_step(repository, "row", "lane-1", "item-1"))
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "harness/supervisor/step_launch.py"), "--state-dir", str(state), "--key", str(key),
         *(["--finish-on-term"] if finishes else []), "--", sys.executable, "-c", COMMAND, str(flag)],
        start_new_session=True)
    try:
        assert waited(lambda: flag.exists() and flag.read_text() == "ready")
        work.store.update("steps", key, lambda e: e.update(status="started", pid=process.pid,
                                                           start=precise_start(process.pid)))

        work.replace_step(key, work.store.get("steps", key))

        process.wait(timeout=30)
        work.process_ended(key)
        [(again, entry)] = work.store.all("steps")
        assert again != key and entry["status"] == "waiting" and entry["name"] == "kept-item"
        assert (entry["lane"], entry["ctx"]) == ("lane-1", dict(item="item-1")) and "replaced" not in entry
        if finishes:
            assert process.returncode == 0
            assert flag.read_text() == "ended after what was under way exited 0"
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
        work.store.close()
