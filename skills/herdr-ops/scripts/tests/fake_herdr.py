"""A scripted stand-in for the herdr CLI, used by every test in this package.

`FakeHerdr(entries)` writes an executable named `herdr` into a temp dir and
points `HERDR_BIN_PATH` and `PATH` at it. Each entry is
`{"match": [argv prefix], "stdout": str, "stderr": str, "exit": int, "count": n, "sleep": s}`
(`"launched": pid` answers `pane process-info` with the last `agent start` as that pid);
the first unconsumed entry whose `match` is a prefix of the call's argv is
consumed (`count` -1 means unlimited). Every call's argv is appended to the log.
The live herdr is never touched: `HERDR_ENV=1` is set by the tests themselves.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent

FAKE_SRC = r'''#!/usr/bin/env python3
import json, os, sys, fcntl, time, subprocess, shlex, re
from pathlib import Path
script = os.environ["FAKE_HERDR_SCRIPT"]
log = os.environ["FAKE_HERDR_LOG"]
argv = sys.argv[1:]
with open(log, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(argv) + "\n")
# herdr 0.9.0 refuses an agent argument holding a control character before it
# looks at the pane (f-ah-20261009-161132; probes in _start.argv_safe).
if argv[:2] == ["agent", "start"] and "--" in argv and any(
        ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for arg in argv[argv.index("--") + 1:] for ch in arg):
    sys.stdout.write(json.dumps({"error": {"code": "invalid_agent_argument",
        "message": "agent arguments cannot be encoded safely for the target shell"}, "id": "cli:agent:start"}) + "\n")
    sys.exit(1)
# The text a call puts in front of the agent: a deferred start names its brief file.
text = argv[-1] if argv else ""
named = re.match(r"Read the file `([^`]+)` now", text) if argv[:2] == ["agent", "start"] else None
if named and os.path.isfile(named[1]):
    text = Path(named[1]).read_text(encoding="utf-8")
# A killed waiter's CLI child can briefly overlap its successor. Serialize
# the scripted responses so the double cannot fabricate torn-state errors.
with open(script + ".lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    with open(script, "r", encoding="utf-8") as fh:
        entries = json.load(fh)
    def take(call):
        for entry in entries:
            prefix = entry["match"]
            count = entry.get("count", 1)
            if call[: len(prefix)] == prefix and count != 0:
                if count > 0:
                    entry["count"] = count - 1
                return entry
        return None
    entry = take(argv)
    # A deferred start carries the brief (by its file) as its last argument: the first
    # delivery to that pane. Scripts describe deliveries as `agent prompt
    # <pane>` entries, so that entry answers for the brief too.
    delivery = None
    if entry is not None and argv[:2] == ["agent", "start"] and "--" in argv and "--pane" in argv \
            and entry.get("exit", 0) == 0:
        delivery = take(["agent", "prompt", argv[argv.index("--pane") + 1]])
    if entry is not None:
        with open(script, "w", encoding="utf-8") as fh:
            json.dump(entries, fh)
        lock.close()
        for item in (entry, delivery):
            if item is None:
                continue
            time.sleep(item.get("sleep", 0))
            if item.get("shell"):
                capture = "import os,json; print(json.dumps({k:os.environ.get(k) for k in " + repr(item["shell"]) + "}))"
                command = argv[3] + "; " + shlex.quote(sys.executable) + " -c " + shlex.quote(capture)
                proc = subprocess.run(["/bin/zsh", "-c", command], capture_output=True, text=True)
                with open(script + ".shell-output", "w") as fh:
                    fh.write(proc.stdout)
            if item.get("pane_output"):
                with open(script + ".shell-output") as fh:
                    output = fh.read()
                sys.stdout.write(json.dumps({"result": {"type": "pane_read", "read": {"text": output}}}) + "\n")
                sys.exit(0)
            if item.get("apply_answer"):
                answer_id = re.search(r"Answer id: (\w+)", text)[1]
                path = Path(script + ".answers.json")
                applied = json.loads(path.read_text()) if path.exists() else {"applied": [], "acknowledged": []}
                applied["acknowledged" if answer_id in applied["applied"] else "applied"].append(answer_id)
                path.write_text(json.dumps(applied))
            if item is delivery and item.get("exit", 0) != 0:
                # The brief was refused: the start fails the way the prompt would have.
                sys.stdout.write(item.get("stdout", ""))
                sys.stderr.write(item.get("stderr", ""))
                sys.exit(item["exit"])
            if "publish_report" in item or "append_status" in item:
                # Simulate the worker's brief protocol, not herdr output.
                report = Path(item["report"] if "report" in item else re.search(r"Write your report to (\S+) by writing", text)[1])
                report.parent.mkdir(parents=True, exist_ok=True)
                if "append_status" in item:
                    with Path(str(report) + ".status").open("a") as fh:
                        fh.write(item["append_status"] + "\n")
                if "publish_report" in item:
                    tmp = Path(str(report) + ".tmp")
                    tmp.write_text(item["publish_report"])
                    tmp.replace(report)
        if "launched" in entry:
            # process-info as herdr 0.9.0 lists a started agent (measured
            # 2026-10-09): its kind as name and argv0, then the start's
            # arguments after `--` as separate argv elements.
            with open(log, encoding="utf-8") as fh:
                begun = [json.loads(l) for l in fh if json.loads(l)[:2] == ["agent", "start"]]
            kind = begun[-1][begun[-1].index("--kind") + 1]
            args = begun[-1][begun[-1].index("--") + 1:] if "--" in begun[-1] else []
            proc = {"argv": [kind, *args], "argv0": kind, "cmdline": " ".join([kind, *args]), "cwd": "/tmp",
                    "name": kind, "pid": entry["launched"]}
            entry["stdout"] = json.dumps({"id": "cli:pane:process_info", "result": {"type": "pane_process_info",
                "process_info": {"foreground_process_group_id": 1, "foreground_processes": [proc],
                                 "pane_id": argv[argv.index("--pane") + 1], "shell_pid": 1}}}) + "\n"
        sys.stdout.write(entry.get("stdout", ""))
        sys.stderr.write(entry.get("stderr", ""))
        sys.exit(entry.get("exit", 0))
    sys.stdout.write(json.dumps({"id": "fake", "error": {"code": "fake_no_match", "message": " ".join(argv)}}) + "\n")
    sys.exit(1)
'''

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


def agent_info(status: str, name: str = "w1", cmd_id: str = "cli:agent:get") -> str:
    return ok({"agent": {"agent": "claude", "agent_status": status, "name": name, "pane_id": "w8T:pV",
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


class FakeHerdr:
    def __init__(self, entries: list[dict]):
        self.dir = tempfile.mkdtemp(prefix="ho-fake-")
        self.bin = os.path.join(self.dir, "herdr")
        with open(self.bin, "w", encoding="utf-8") as fh:
            fh.write(FAKE_SRC)
        os.chmod(self.bin, 0o755)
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
        for key, value in extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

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


def run_herdr_cli(args: list[str], env: dict, timeout: float = 60) -> tuple[int, dict | None, str, str]:
    """Call the fake `herdr` binary itself, as a script would."""
    proc = subprocess.run([env["HERDR_BIN_PATH"], *args], capture_output=True, text=True,
                          env=env, timeout=timeout, check=False)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def deliveries(calls: list[list[str]], pane: str | None = None) -> list[list[str]]:
    """Calls that put text in front of an agent: a typed `agent prompt` or a
    deferred `agent start ... -- <brief>` (d-ah-20261009-120938). A `--start-now`
    start with agent arguments also carries `--`; count those apart."""
    def target(call):
        if call[:2] == ["agent", "prompt"]:
            return call[2]
        if call[:2] == ["agent", "start"] and "--" in call and "--pane" in call:
            return call[call.index("--pane") + 1]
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
        self.thread.join(timeout=2)
        self.sock.close()
        shutil.rmtree(self.dir, ignore_errors=True)
