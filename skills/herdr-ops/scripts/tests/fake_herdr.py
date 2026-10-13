"""A scripted stand-in for the herdr CLI, used by every test in this package.

`FakeHerdr(entries)` writes an executable named `herdr` into a temp dir and
points `HERDR_BIN_PATH` and `PATH` at it. Each entry is
`{"match": [argv prefix], "stdout": str, "stderr": str, "exit": int, "count": n, "sleep": s}`;
the first unconsumed entry whose `match` is a prefix of the call's argv is
consumed (`count` -1 means unlimited). Every call's argv is appended to the log.

`pane run <pane> /bin/sh <script>` with a deliver.py launch script is a
launch (d-ah-20261009-190153): the double reads the script and shlex-parses
its `exec` argv, never running it, and records that argv for the pane, as pid
4242 or an entry's `"pid"`; `"launch": false` records none, and an unscripted
launch is accepted (herdr 0.9.0: exit 0, empty stdout). Until a scripted entry answers them, `pane process-info` then shows
the launched process as the foreground group (before a launch: the idle
shell), `agent get` shows the kind `working` in that pane, and `agent rename`
gives it a name that `agent get <name>` resolves. An entry with `"launched":
pid` answers process-info with the launch as that pid, and is not consumed
before the pane has one; an `agent get <pane>` entry with `"as_launched":
true` shows its agent as the kind that pane's launch execs.
The live herdr is never touched: `HERDR_ENV=1` is set by the tests themselves.

Two ways to run a script against it (d-ah-20261011-020316):

- `run(script, args, env)` starts the script as a real process, and the script
  starts the fake as a real process for every herdr call. Use it where the
  assertion depends on the process boundary: startup, argv and environment,
  stdout bytes and encoding, signals, timeouts, exit status, crash and restart,
  atexit, descriptors, or the fake as an external binary.
- `call(script, args, env)` calls the script's `main(args)` in the test
  process: the fake answers through `runner`, installed as the one herdr seam
  `_common._herdr_process`, and round.py's children are called the same way
  through its seam `round.run_child`. It is a test of logic: it shows what
  `main` decides (the envelope it writes, the code it exits with, the files it
  leaves), never how a process carries that. It promises only the inputs it
  is given and a named reset of the state the scripts own per invocation,
  not a fresh interpreter (d-ah-20261011-111225): a test whose assertion
  depends on two invocations being separate processes runs them with `run`.
"""
from __future__ import annotations

import contextlib
import importlib
import inspect
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from tests import fake_core

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent

# The executable: the fake's behaviour (tests/fake_core.py) as a real process.
FAKE_SRC = f"""#!/usr/bin/env python3
import os, sys
sys.path.insert(0, {str(TESTS)!r})
import fake_core
sys.exit(fake_core.main(sys.argv[1:], os.environ, sys.stdout, sys.stderr))
"""

BASE_ENV = {
    "HERDR_ENV": "1",
    "HERDR_PANE_ID": "w8T:p1",
    "HERDR_TAB_ID": "w8T:t1",
    "HERDR_WORKSPACE_ID": "w8T",
}


def ok(result: dict, cmd_id: str = "cli:fake") -> str:
    return json.dumps({"id": cmd_id, "result": result}) + "\n"


def err(code: str, message: str = "", cmd_id: str = "cli:fake") -> str:
    return json.dumps({"error": {"code": code, "message": message}, "id": cmd_id}) + "\n"


# Shapes copied from _dev/plan/herdr-api-skill/research/probes-0.9.0 (herdr 0.9.0 / protocol 22).
STATUS_OK = {
    "client": {"version": "0.9.0", "channel": "stable", "protocol": 22, "endpoint_protocol_generation": 1,
               "endpoint_capabilities": ["surface_interest", "presentation_effects_fence", "health_check"],
               "binary": "/opt/homebrew/bin/herdr", "session": None},
    "server": {"status": "running", "running": True, "version": "0.9.0", "protocol": 22,
               "capabilities": {"live_handoff": True, "detached_server_daemon": True, "endpoint_protocol_generation": 1,
                                "surface_interest": True, "health_check": True},
               "compatible": True, "endpoint_compatible": True, "socket": "/tmp/x.sock", "session": None,
               "restart_needed": False, "server_binary_stale": False},
    "update": {"restart_needed": False, "server_binary_stale": False},
}
PING_OK = {"type": "pong", "version": "0.9.0", "protocol": 22,
           "capabilities": {"live_handoff": True, "detached_server_daemon": True, "endpoint_protocol_generation": 1,
                            "surface_interest": True, "health_check": True}}


def tab_create(tab_id: str = "w8T:tR", pane_id: str = "w8T:pV") -> str:
    return ok({"root_pane": {"agent_status": "unknown", "cwd": "/tmp", "focused": False, "pane_id": pane_id,
                             "revision": 0, "tab_id": tab_id, "workspace_id": "w8T"},
               "tab": {"agent_status": "unknown", "focused": False, "label": "x", "number": 2, "pane_count": 1,
                       "tab_id": tab_id, "workspace_id": "w8T"},
               "type": "tab_created"}, "cli:tab:create")


def agent_start(name: str = "w1", tab_id: str = "w8T:tR", pane_id: str = "w8T:pV") -> str:
    return ok({"agent": {"agent": "claude", "agent_status": "idle", "interactive_ready": True, "name": name,
                         "pane_id": pane_id, "tab_id": tab_id, "workspace_id": "w8T"},
               "argv": ["claude"], "type": "agent_started"}, "cli:agent:start")


def agent_info(status: str, name: str = "w1", cmd_id: str = "cli:agent:get", kind: str = "claude") -> str:
    return ok({"agent": {"agent": kind, "agent_status": status, "name": name, "pane_id": "w8T:pV",
                         "tab_id": "w8T:tR", "workspace_id": "w8T"}, "type": "agent_info"}, cmd_id)


def process_info(procs: list[dict], pane_id: str = "w8T:pV") -> str:
    return ok({"process_info": {"foreground_process_group_id": 1, "foreground_processes": procs,
                                "pane_id": pane_id, "shell_pid": 1}, "type": "pane_process_info"},
              "cli:pane:process_info")


PROC_CLAUDE = {"argv": ["claude"], "argv0": "claude", "cmdline": "claude", "cwd": "/tmp", "name": "claude", "pid": 2}
PROC_ZSH = {"argv": ["zsh"], "argv0": "zsh", "cmdline": "zsh", "cwd": "/tmp", "name": "zsh", "pid": 3}


def tab_list(tab_ids: list[str]) -> str:
    return ok({"tabs": [{"agent_status": "idle", "focused": False, "label": t, "number": i + 1, "pane_count": 1,
                         "tab_id": t, "workspace_id": "w8T"} for i, t in enumerate(tab_ids)],
               "type": "tab_list"}, "cli:tab:list")


TAB_CLOSE_OK = ok({"type": "ok"}, "cli:tab:close")


# The outside check's clients (outside_check.py), answered from files in the
# fake's directory: no test reaches a real claude or chatgpt-app. Each call is
# logged with its argv and stdin; answers are popped in order, and with none
# queued the check completes with no findings.
FAKE_CLAUDE_SRC = """#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
stdin = sys.stdin.read()
with open(os.path.join(here, "outside.log"), "a") as fh:
    fh.write(json.dumps({"client": "opus", "argv": sys.argv[1:], "stdin": stdin}) + "\\n")
path = os.path.join(here, "opus-answers.json")
answers = json.load(open(path)) if os.path.exists(path) else []
answer = answers.pop(0) if answers else {"answer": {"complete": True, "findings": []}}
json.dump(answers, open(path, "w"))
if "answer" in answer:
    answer["stdout"] = json.dumps({"type": "result", "is_error": False, "structured_output": answer["answer"]})
sys.stdout.write(answer.get("stdout", ""))
sys.exit(answer.get("exit", 0))
"""
FAKE_ASK_SRC = """#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
pending = os.path.join(here, "chatgpt-pending.json")
if sys.argv[1] == "fetch":
    answer = json.load(open(pending))
    with open(os.path.join(here, "outside.log"), "a") as fh:
        fh.write(json.dumps({"client": "chatgpt-fetch", "argv": sys.argv[1:]}) + "\\n")
    print(json.dumps({"turns": [{"user": "prompt", "assistant": answer.get("reply", "")}]}))
    sys.exit(answer.get("fetch_exit", 0))
if "--prompt-file" in sys.argv:
    with open(sys.argv[sys.argv.index("--prompt-file") + 1], encoding="utf-8") as fh:
        prompt = fh.read()
else:
    prompt = sys.argv[-1]
with open(os.path.join(here, "outside.log"), "a") as fh:
    fh.write(json.dumps({"client": "chatgpt", "argv": sys.argv[1:], "stdin": prompt}) + "\\n")
path = os.path.join(here, "chatgpt-answers.json")
answers = json.load(open(path)) if os.path.exists(path) else []
answer = answers.pop(0) if answers else {"reply": json.dumps({"complete": True, "findings": []})}
json.dump(answers, open(path, "w"))
json.dump(answer, open(pending, "w"))
if answer.get("send_exit"):
    sys.exit(answer["send_exit"])
print("conv-fake")
"""


class FakeHerdr:
    def __init__(self, entries: list[dict]):
        self.dir = tempfile.mkdtemp(prefix="ho-fake-")
        self.bin = os.path.join(self.dir, "herdr")
        with open(self.bin, "w", encoding="utf-8") as fh:
            fh.write(FAKE_SRC)
        os.chmod(self.bin, 0o755)
        for name, source in (("claude-outside", FAKE_CLAUDE_SRC), ("ask-fake.py", FAKE_ASK_SRC)):
            path = os.path.join(self.dir, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(source.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1))
            os.chmod(path, 0o755)
        self.script = os.path.join(self.dir, "script.json")
        with open(self.script, "w", encoding="utf-8") as fh:
            json.dump(entries, fh)
        self.log = os.path.join(self.dir, "calls.log")
        open(self.log, "w").close()

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def env(self, **extra: str | None) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_") and not k.startswith("FAKE_")}
        env.update(BASE_ENV)
        env["PATH"] = self.dir + os.pathsep + env.get("PATH", "")
        env["HERDR_BIN_PATH"] = self.bin
        env["FAKE_HERDR_SCRIPT"] = self.script
        env["FAKE_HERDR_LOG"] = self.log
        # A codex deliver polls for its thread; keep it off the real sessions and short.
        env["CODEX_HOME"] = os.path.join(self.dir, "codex-home")
        env["HERDR_OPS_CODEX_THREAD_DEADLINE_S"] = "0"
        # A launch whose process never shows is watched for 3 s, not the live 60.
        env["HERDR_OPS_LAUNCH_OBSERVE_S"] = "3"
        env["HERDR_OPS_CLAUDE_BIN"] = os.path.join(self.dir, "claude-outside")
        env["HERDR_OPS_CHATGPT_ASK"] = os.path.join(self.dir, "ask-fake.py")
        for key, value in extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def outside(self, client: str, answers: list[dict]) -> None:
        """Queue the outside check's answers: opus {answer|stdout, exit}, chatgpt {reply, send_exit, fetch_exit}."""
        with open(os.path.join(self.dir, f"{client}-answers.json"), "w", encoding="utf-8") as fh:
            json.dump(answers, fh)

    def outside_calls(self) -> list[dict]:
        path = os.path.join(self.dir, "outside.log")
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def calls(self) -> list[list[str]]:
        with open(self.log, "r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]


def run(script: str, args: list[str], env: dict, timeout: float = 60) -> tuple[int, dict | None, str, str]:
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True,
                          env=env, timeout=timeout, check=False)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def call_herdr(args: list[str], env: dict) -> tuple[int, dict | None, str, str]:
    """The fake's own answer to `herdr <args>` under `env`, called directly; same return as `run`."""
    out, err = io.StringIO(), io.StringIO()
    code = fake_core.main(list(args), dict(env), out, err)
    try:
        parsed = json.loads(out.getvalue())
    except ValueError:
        parsed = None
    return code, parsed, out.getvalue(), err.getvalue()


def runner(argv: list[str], timeout_s: float) -> subprocess.CompletedProcess:
    """`_common._herdr_process` for a test of logic: the fake's answer, no process.

    The fake is the one named by the environment the script runs under. A
    scripted `sleep` that reaches `timeout_s` raises `TimeoutExpired` without
    waiting; that is the fake answering "timed out", which is what the logic
    under test consumes. Whether a real call is killed at its timeout is a
    process property, tested with `run`.
    """
    spent = 0.0

    def sleep(seconds: float) -> None:
        nonlocal spent
        if spent + seconds >= timeout_s:
            raise subprocess.TimeoutExpired([os.environ.get("HERDR_BIN_PATH", "herdr"), *argv], timeout_s)
        spent += seconds
        time.sleep(seconds)

    out, err = io.StringIO(), io.StringIO()
    code = fake_core.main(list(argv), dict(os.environ), out, err, sleep)
    return subprocess.CompletedProcess([os.environ.get("HERDR_BIN_PATH", "herdr"), *argv], code,
                                       out.getvalue(), err.getvalue())


# The state the scripts themselves own for one invocation, which a CLI process
# starts with and a direct call is therefore given (d-ah-20261011-111225):
# _common's trace, run, sleep and socket counters, and the settings _start reads
# from the environment once, at import (here from the env the call is given).
# Each is set at entry and the caller's value given back afterwards, so a nested
# call (round.py's children) cannot change its parent's. This is the whole
# reset: nothing else in the interpreter is made fresh (see `call`).
RESET_COMMON = {"_trace_path": None, "_run_started": None, "_sleep_count": 0, "_sleep_ms": 0.0,
                "_socket_seq": 0}
RESET_START = {"LAUNCH_OBSERVE_S": ("HERDR_OPS_LAUNCH_OBSERVE_S", 60), "THREAD_DEADLINE_S":
               ("HERDR_OPS_CODEX_THREAD_DEADLINE_S", 180)}

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def call(script: str, args: list[str], env: dict) -> tuple[int, dict | None, str, str]:
    """`main(args)` of `script` in this process, under `env`; same return as `run`.

    It promises only its inputs: argv, `env` as `os.environ`, the fake's files,
    the injected runner (and a test's injected clock), plus the named reset of
    RESET_COMMON and RESET_START. It does not make the interpreter as fresh as
    a new process: any other module, class, stdlib or library state an earlier
    call left (codex_client._VERSIONS, tempfile's default directory, a test's
    patches) is still there. An assertion that depends on two invocations being
    independent processes uses `run` for them (d-ah-20261011-111225).

    The exit code is the one `main` raises (`SystemExit`); an exception `main`
    does not catch propagates to the test rather than becoming an exit status.
    """
    import _common as C
    import _start as S
    import round as Q
    module = importlib.import_module(script.removesuffix(".py"))
    saved = {name: getattr(C, name) for name in RESET_COMMON}
    settings = {name: getattr(S, name) for name in RESET_START}
    argv0 = sys.argv
    stdout, stderr = io.StringIO(), io.StringIO()
    code = 0
    try:
        for name, value in RESET_COMMON.items():
            setattr(C, name, value)
        for name, (key, default) in RESET_START.items():
            setattr(S, name, float(env.get(key) or default))
        sys.argv = [str(SCRIPTS / script), *args]
        with _environ(env), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                _patched(C, "_herdr_process", runner), _patched(Q, "run_child", _child):
            try:
                # A main without parameters reads sys.argv, as measure.py's does.
                module.main(list(args)) if inspect.signature(module.main).parameters else module.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        sys.argv = argv0
        for name, value in saved.items():
            setattr(C, name, value)
        for name, value in settings.items():
            setattr(S, name, value)
    try:
        parsed = json.loads(stdout.getvalue())
    except ValueError:
        parsed = None
    return code, parsed, stdout.getvalue(), stderr.getvalue()


def _child(script: str, args) -> tuple[int, str]:
    """round.run_child for a test of logic: the child's main under the same environment."""
    code, _, stdout, _ = call(script, [str(a) for a in args], dict(os.environ))
    return code, stdout


@contextlib.contextmanager
def _environ(env: dict):
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


@contextlib.contextmanager
def _patched(owner, name: str, value):
    saved = getattr(owner, name)
    setattr(owner, name, value)
    try:
        yield
    finally:
        setattr(owner, name, saved)


@contextlib.contextmanager
def virtual_clock():
    """An injected clock for launch observation: `_common.sleep` advances `_start`'s
    monotonic clock instead of waiting. Only for tests whose scripts wait on
    nothing but the fake they call themselves; the wall clock stays real."""
    import _common as C
    import _start as S
    offset = [0.0]
    clock = type("VirtualTime", (), {"monotonic": staticmethod(lambda: time.monotonic() + offset[0]),
                                     "time": staticmethod(time.time)})

    def sleep(seconds: float) -> None:
        offset[0] += seconds

    with _patched(S, "time", clock), _patched(C, "sleep", sleep):
        yield


def deliveries(calls: list[list[str]], pane: str | None = None) -> list[list[str]]:
    """Calls that put text in front of an agent: a typed `agent prompt` or a
    launch, `pane run <pane> /bin/sh <script>` (d-ah-20261009-190153)."""
    def target(call):
        if call[:2] == ["agent", "prompt"]:
            return call[2]
        if call[:2] == ["pane", "run"] and len(call) == 4 and call[3].startswith("/bin/sh "):
            return call[2]
        return None
    return [c for c in calls if target(c) is not None and pane in (None, target(c))]


class PingServer:
    """A one-method AF_UNIX server answering `ping` with a scripted response."""

    def __init__(self, response: dict):
        self.dir = tempfile.mkdtemp(prefix="ho-", dir="/tmp")
        self.path = os.path.join(self.dir, "s")
        self.response = response
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(self.path)
        self.sock.listen(4)
        self.sock.settimeout(0.2)
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            with conn:
                if self._stop:
                    break
                data = b""
                while not data.endswith(b"\n"):
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                req = json.loads(data.decode("utf-8") or "{}")
                conn.sendall((json.dumps({"id": req.get("id"), "result": self.response}) + "\n").encode("utf-8"))

    def close(self) -> None:
        self._stop = True
        try:  # wake the accept now rather than at its next timeout
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as wake:
                wake.connect(self.path)
        except OSError:
            pass
        self.thread.join(timeout=2)
        self.sock.close()
        shutil.rmtree(self.dir, ignore_errors=True)
