"""`supervisor.py start` gives `serve` herdr's socket path (docs/specs/herdr-socket.md).
No test here starts a Supervisor against the owner's herdr."""
import json
import os
from pathlib import Path
import pwd
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
from unittest import mock

import pytest

from git_fixtures import reached_without_mark
from run_guard import marked_environment, real_environment
from test_main_skill import own_repository, running, stand_ins, tree_copy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.agent_host import environment  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402


def herdr_stand_in(path: Path, answer: str | None):
    """A herdr that logs each call, answers `status server --json` with ANSWER, or exits 3 when there
    is none, and refuses every other call. Returns its path and a reader of the calls it got."""
    log = path.with_name(path.name + ".calls")
    reply = "echo refused >&2; exit 3" if answer is None else f"printf '%s\\n' {shlex.quote(answer)}; exit 0"
    path.write_text("#!/bin/sh\n"
                    f"printf '%s\\n' \"$*\" >> {shlex.quote(str(log))}\n"
                    f'if [ "$*" = "status server --json" ]; then {reply}; fi\n'
                    "exit 1\n")
    path.chmod(0o755)
    return str(path), lambda: log.read_text().splitlines() if log.exists() else []


@pytest.fixture
def started(tmp_path, monkeypatch):
    """Runs `supervisor.py start` for real with the given variables added to a calling environment that
    holds no HERDR_ name, and returns its output and the environment `ps eww` shows the started `serve`
    to hold. The Supervisor runs from a copy of the tree made a repository of its own, since one run
    from this tree would serve the farm of its main checkout."""
    if real_environment() is None:
        pytest.skip("the real environment of this tree is not made on this machine and the test makes none")
    marked_environment(tmp_path / "cache")
    home, state = tmp_path / "home", tmp_path / "state"
    stand_ins(home / ".local/bin")
    reached_without_mark(monkeypatch)
    copy = own_repository(tree_copy(tmp_path / "tree"))
    caller = {name: value for name, value in os.environ.items() if not name.startswith("HERDR_")}
    caller.update(HOME=str(home), XDG_CONFIG_HOME=str(tmp_path / "config"),
                  AGENT_HARNESS_CACHE=str(tmp_path / "cache"), AGENT_SUPERVISOR_STATE_DIR=str(state))
    pids = []

    def start(**variables):
        done = subprocess.run([environment.HOMEBREW_PYTHON, str(copy / "harness/supervisor/supervisor.py"),
                               "--state-dir", str(state), "start"],
                              cwd=tmp_path, env=dict(caller, **variables), capture_output=True, text=True,
                              timeout=120)
        found = re.search(r"Supervisor started: process (\d+)", done.stdout)
        if found:
            pids.append(int(found[1]))
        assert done.returncode == 0 and found, done.stdout + done.stderr
        shown = subprocess.run(["ps", "eww", "-p", found[1]], capture_output=True, text=True, check=True).stdout
        held = dict(word.split("=", 1) for word in shown.split() if "=" in word)
        assert held.get("HOME") == str(home), shown
        return done.stdout.splitlines(), held

    try:
        yield start
    finally:
        # The Python processes run from the copy: its Supervisor and what that started.
        ours = {int(line.split()[0]) for line in subprocess.run(
            ["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
            if f" {copy}/" in line}
        for pid in ({*pids, *ours} - {os.getpid()}):
            if running(pid):
                os.kill(pid, 15)
        until = time.monotonic() + 30
        while any(map(running, pids)) and time.monotonic() < until:
            time.sleep(0.2)


def test_start_gives_serve_the_socket_herdr_names_when_the_caller_holds_none(tmp_path, started):
    socket_path = str(tmp_path / "herdr.sock")
    herdr, calls = herdr_stand_in(tmp_path / "herdr", json.dumps(dict(running=False, socket=socket_path)))

    output, held = started(HERDR_BIN_PATH=herdr)

    assert held.get("HERDR_SOCKET_PATH") == socket_path
    assert held.get("HERDR_BIN_PATH") == herdr
    assert f"HERDR_SOCKET_PATH: {socket_path} (from herdr status server --json)" in output
    assert "status server --json" in calls()


def test_start_passes_the_callers_socket_on_without_asking_herdr(tmp_path, started):
    given = str(tmp_path / "callers.sock")
    herdr, calls = herdr_stand_in(tmp_path / "herdr", json.dumps(dict(socket=str(tmp_path / "herdrs.sock"))))

    output, held = started(HERDR_BIN_PATH=herdr, HERDR_SOCKET_PATH=given)

    assert held.get("HERDR_SOCKET_PATH") == given
    assert held.get("HERDR_BIN_PATH") == herdr
    assert "status server --json" not in calls()
    assert f"HERDR_SOCKET_PATH: {given} (from the calling environment)" in output


def test_start_still_starts_and_says_why_when_herdr_exits_non_zero(tmp_path, started):
    herdr, calls = herdr_stand_in(tmp_path / "herdr", None)

    output, held = started(HERDR_BIN_PATH=herdr)

    assert "HERDR_SOCKET_PATH" not in held and held.get("HERDR_BIN_PATH") == herdr
    assert ("HERDR_SOCKET_PATH: missing (not set in the calling environment, "
            "and herdr status server --json exited 3: refused)") in output
    assert "status server --json" in calls()


def test_the_installed_herdr_names_its_socket_in_its_json_status(tmp_path):
    """Reads herdr only. Red when an update of herdr changes the answer `start` relies on, which
    herdr's documentation does not describe."""
    command = shutil.which("herdr", path=S.START_PATH.format(home=os.environ["HOME"]))
    if command is None:
        pytest.skip("herdr is not installed on this machine")
    asking = {name: value for name, value in os.environ.items() if name != "HERDR_SOCKET_PATH"}
    # herdr derives a socket from HOME and refuses a path too long for one, so HOME is named relatively.
    asking.update(HOME=".", XDG_CONFIG_HOME=".")

    done = subprocess.run([command, "status", "server", "--json"], cwd=tmp_path, env=asking, capture_output=True,
                          text=True, timeout=30)

    assert done.returncode == 0, done.stderr
    assert isinstance(json.loads(done.stdout).get("socket"), str), done.stdout


# What `start` kept of its caller's environment, and the PATH it set, before it asked herdr.
KEPT = ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "SSH_AUTH_SOCK", "__CF_USER_TEXT_ENCODING",
        "AGENT_SUPERVISOR_STATE_DIR")
PATH_SET = ("/opt/homebrew/opt/python@3.14/libexec/bin:/opt/homebrew/opt/python@3.14/bin:{home}/.local/bin:"
            "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin")
NOT_KEPT = ("PATH", "HERDR_SESSION", "HERDR_ENV", "HERDR_PANE_ID", "XDG_CONFIG_HOME", "AGENT_HARNESS_CACHE", "LANG")
# Each kind of herdr answer, with what the output says of one that names no socket.
ANSWERS = {"running": None, "not running": None, "non-zero exit": "exited", "not JSON": "not JSON",
           "no socket string": "no socket string", "no command": "could not be run",
           "no answer": "no answer within 10 seconds"}


def test_the_environment_start_builds_for_serve_holds_the_callers_socket_else_herdrs_else_none():
    covered = set()
    for seed in range(600):
        chance = random.Random(seed)

        def word(shortest=0):
            return "".join(chance.choice("abcxyz019 /._-") for _ in range(chance.randint(shortest, 12)))

        caller = {name: word() for name in (*KEPT, *NOT_KEPT, "HERDR_SOCKET_PATH", "HERDR_BIN_PATH")
                  if chance.random() < 0.5}
        kind = chance.choice(list(ANSWERS))
        socket_path = word(shortest=1)
        asked = []

        def herdr(argv, **options):
            asked.append((argv, options))
            if kind == "no command":
                raise FileNotFoundError(2, "No such file or directory", argv[0])
            if kind == "no answer":
                raise subprocess.TimeoutExpired(argv, options["timeout"])
            named = json.dumps(dict(status=kind, running=kind == "running", socket=socket_path))
            if kind == "non-zero exit":
                return subprocess.CompletedProcess(argv, chance.choice((1, 2, 127)), named, "refused\n")
            if kind == "not JSON":
                named = chance.choice(("", "status: running", named[:-1], "socket: " + socket_path, None))
                if named is None:  # bytes that are no text
                    raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
            if kind == "no socket string":
                named = json.dumps(chance.choice(({}, dict(running=True), dict(socket=None), dict(socket=7),
                                                  dict(socket=[socket_path]), [socket_path], socket_path, None)))
            return subprocess.CompletedProcess(argv, 0, named, "")

        with mock.patch.dict(os.environ, caller, clear=True), mock.patch.object(S.subprocess, "run", herdr):
            built, said = S.serve_environment()

        search = PATH_SET.format(home=caller.get("HOME", pwd.getpwuid(os.getuid()).pw_dir))
        expected = {name: caller[name] for name in (*KEPT, "HERDR_BIN_PATH") if name in caller}
        expected["PATH"] = search
        if "HERDR_SOCKET_PATH" in caller:
            expected["HERDR_SOCKET_PATH"] = caller["HERDR_SOCKET_PATH"]
            assert asked == [], seed
            assert said == f"{caller['HERDR_SOCKET_PATH']} (from the calling environment)", seed
        else:
            [(argv, options)] = asked
            assert argv == [caller.get("HERDR_BIN_PATH", "herdr"), "status", "server", "--json"], seed
            # The caller's own variables reach herdr, as its resolution reads them; herdr itself is
            # looked for where `serve` will look, from the directory `serve` runs in.
            assert options["env"] == {**caller, "PATH": search}, seed
            assert options["cwd"] == "/" and options["timeout"] == 10, seed
            if ANSWERS[kind] is None:
                expected["HERDR_SOCKET_PATH"] = socket_path
                assert said == f"{socket_path} (from herdr status server --json)", seed
            else:
                assert said.startswith("missing (not set in the calling environment, and "), (seed, said)
                assert ANSWERS[kind] in said and "\n" not in said, (seed, said)
        assert built == expected, seed
        covered.add(("HERDR_SOCKET_PATH" in caller, "HERDR_BIN_PATH" in caller, kind))
    assert len(covered) == 2 * 2 * len(ANSWERS)
