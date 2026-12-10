from __future__ import annotations

import os
import shlex
import stat
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C
import _worker_failure as F
import codex_client
import providers

ARGV_PROMPT_KINDS = tuple(entry.name for entry in providers.PROVIDERS.values() if entry.first_prompt == "argv-last")
AGENT_ARGV0 = providers.agent_names()
PROCESS_INFO_TIMEOUT_S = 10
IDLE_ATTEMPTS = 8
IDLE_INTERVAL_S = 0.25
LAUNCH_OBSERVE_S = float(os.environ.get("HERDR_OPS_LAUNCH_OBSERVE_S") or 60)
LAUNCH_POLL_S = 1.0
RECOGNISED = ("working", "idle", "done")
UNREGISTERED_CODES = {"agent_not_found", "agent_name_not_found", "agent_not_running"}
THREAD_DEADLINE_S = float(os.environ.get("HERDR_OPS_CODEX_THREAD_DEADLINE_S") or 180)
THREAD_POLL_S = 1.0
REPORTED = {"state": "confirmed", "confirmed_by": "attempt_files"}


def argv_safe(text: str) -> bool:
    return not any(unicodedata.category(ch) == "Cc" for ch in text)


def brief_file(created_file: str, attempt_id: str, report: str | None) -> str:
    directory = os.path.dirname(os.path.abspath(report or created_file))
    return os.path.join(directory, f"start-brief-{attempt_id}.txt")


def script_file(brief_path: str, attempt_id: str) -> str:
    return os.path.join(os.path.dirname(brief_path), f"start-{attempt_id}.sh")


def bootstrap(path: str) -> str:
    return (f"Read the file `{path}` now, all of it, and follow it as your instructions: "
            "it is your full task brief, written there because a command-line prompt cannot carry its lines.")


def private_dir(directory: str) -> bool:
    info = os.lstat(directory)
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022


def script_text(argv: list[str]) -> str:
    if not argv or any("\0" in arg for arg in argv):
        raise ValueError("a launch argv element holds NUL")
    return "#!/bin/sh\nexec " + " ".join(shlex.quote(arg) for arg in argv) + "\n"


def write_script(path: str, argv: list[str]) -> None:
    text = script_text(argv)
    if not private_dir(os.path.dirname(path)):
        raise ValueError(f"{os.path.dirname(path)} is not a private directory of this user")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def launch_command(path: str) -> str:
    return "/bin/sh " + shlex.quote(path)


def process_info(pane_id: str) -> dict:
    return C.run_herdr(["pane", "process-info", "--pane", pane_id], PROCESS_INFO_TIMEOUT_S)


def agent_process(proc: dict, kind: str | None = None) -> bool:
    name = str(proc.get("name") or "")
    argv0 = str(proc.get("argv0") or "")
    if kind is not None:
        return name.startswith(kind) or argv0 == kind
    return argv0 in AGENT_ARGV0


def pane_occupied(pane_id: str, kind: str) -> bool:
    call = process_info(pane_id)
    F.require_call(call, context="checking occupied pane")
    info = (call["json"].get("result") or {}).get("process_info") or {}
    return any(agent_process(p, kind) or agent_process(p) for p in info.get("foreground_processes") or [])


def shell_idle(pane_id: str, kind: str) -> tuple[bool, dict]:
    info: dict = {}
    for attempt in range(IDLE_ATTEMPTS):
        if attempt:
            C.sleep(IDLE_INTERVAL_S)
        call = process_info(pane_id)
        F.require_call(call, context="checking the pane's shell before the launch")
        info = (call["json"].get("result") or {}).get("process_info") or {}
        shell = info.get("shell_pid")
        if shell is not None and info.get("foreground_process_group_id") == shell and not any(
                agent_process(p, kind) or agent_process(p) for p in info.get("foreground_processes") or []):
            return True, info
    return False, info


def submit(pane_id: str, script: str) -> dict:
    return C.run_herdr(["pane", "run", pane_id, launch_command(script)], 30)


def launched_process(pane_id: str, kind: str, line: str) -> tuple[dict | None, bool]:
    try:
        call = process_info(pane_id)
    except C.HerdrCallError:
        return None, False
    if not (call["exit"] == 0 and "result" in call["json"]):
        return None, False
    return launch_in(call["json"]["result"].get("process_info") or {}, kind, line), True


def launch_in(info: dict, kind: str, line: str) -> dict | None:
    for proc in info.get("foreground_processes") or []:
        argv = proc.get("argv") or []
        if agent_process(proc, kind) and isinstance(argv, list) and line in argv[1:] \
                and proc.get("pid") is not None:
            return proc
    return None


def observe(pane_id: str, kind: str, name: str, line: str, report_written, bound_s: float | None = None) -> dict:
    end = time.monotonic() + (LAUNCH_OBSERVE_S if bound_s is None else bound_s)
    proc = None
    while True:
        proc, answered = launched_process(pane_id, kind, line)
        if proc is not None:
            break
        if report_written():
            return dict(REPORTED)
        if time.monotonic() >= end:
            C.trace("launch_unconfirmed", answered=answered)
            return {"state": "launch_unconfirmed"}
        C.sleep(LAUNCH_POLL_S)
    C.trace("launch_process", pid=proc["pid"])

    def unless_reported(result: dict) -> dict:
        return dict(REPORTED) if report_written() else result

    def unless_held(result: dict) -> dict:
        again, _ = launched_process(pane_id, kind, line)
        return result if (again or {}).get("pid") == proc["pid"] else unless_reported(result)

    try:
        return identify(pane_id, kind, name, line, proc, end, unless_reported, unless_held)
    except C.HerdrCallError as exc:
        return unless_held({"state": "launched_unregistered", "start_pid": proc["pid"],
                            "reason": f"herdr failed: {exc}"})


def identify(pane_id: str, kind: str, name: str, line: str, proc: dict, end: float,
             unless_reported, unless_held) -> dict:
    agent: dict = {}
    blocked_since = None
    blocked_hold = providers.get(kind).blocked_hold_s
    while True:
        observed = C.run_herdr(["agent", "get", pane_id], 30)
        agent = ((observed["json"].get("result") or {}).get("agent") or {}) if observed["exit"] == 0 else {}
        status = agent.get("agent_status")
        event = F.observation(observed)
        if event == F.WORKER_BLOCKED:
            blocked_since = time.monotonic() if blocked_since is None else blocked_since
            now = time.monotonic()
            if now >= end or (blocked_hold is not None and now - blocked_since >= blocked_hold):
                return {"state": "blocked", "call": observed, "start_pid": proc["pid"]}
            C.sleep(LAUNCH_POLL_S)
            continue
        blocked_since = None
        if event == F.WORKER_GONE and C.error_code(observed) not in UNREGISTERED_CODES:
            return unless_reported({"state": "gone", "call": observed, "start_pid": proc["pid"]})
        if agent.get("agent") == kind and status in RECOGNISED:
            break
        if time.monotonic() >= end:
            C.trace("launch_unregistered", agent=agent.get("agent"), status=status)
            return unless_held({"state": "launched_unregistered", "start_pid": proc["pid"],
                                "reason": f"herdr shows {agent.get('agent')!r} {status!r} in the pane"})
        C.sleep(LAUNCH_POLL_S)
    renamed = C.run_herdr(["agent", "rename", pane_id, name], 30)
    if not (renamed["exit"] == 0 and "result" in renamed["json"]):
        return unless_held({"state": "launched_unregistered", "start_pid": proc["pid"],
                            "reason": f"agent rename failed: {C.error_code(renamed)}"})
    named = C.run_herdr(["agent", "get", name], 30)
    agent = ((named["json"].get("result") or {}).get("agent") or {}) if named["exit"] == 0 else {}
    if agent.get("pane_id") != pane_id or agent.get("agent") != kind:
        return unless_held({"state": "launched_unregistered", "start_pid": proc["pid"],
                            "reason": f"{name} resolves to {agent.get('agent')!r} in {agent.get('pane_id')!r}"})
    again, _ = launched_process(pane_id, kind, line)
    if (again or {}).get("pid") != proc["pid"]:
        return unless_reported({"state": "launched_unregistered", "start_pid": proc["pid"],
                                "reason": f"pid {proc['pid']} became {(again or {}).get('pid')} across the rename"})
    return {"state": "confirmed", "confirmed_by": "process_argv", "start_pid": proc["pid"]}


def find_codex_thread(needle: str, since: float, deadline_s: float | None = None) -> str | None:
    end = time.monotonic() + (THREAD_DEADLINE_S if deadline_s is None else deadline_s)
    while True:
        try:
            thread = codex_client.find_thread(needle, since=since)
        except codex_client.CodexOpsError as exc:
            C.trace("codex_thread_ambiguous", error=str(exc))
            return None
        if thread or time.monotonic() >= end:
            return thread
        C.sleep(THREAD_POLL_S)


def queue(thread: str, text: str, timeout_ms: int) -> dict:
    try:
        argv = codex_client.queue_argv(thread, text)
    except codex_client.CodexOpsError as exc:
        return {"exit": None, "json": {"error": {"code": "codex_refused", "message": str(exc)}},
                "stdout": "", "stderr": "", "failure_event": F.TERMINAL_REFUSAL}
    started_at = time.monotonic()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env=codex_client.auth_env(os.environ),
                              timeout=min(timeout_ms / 1000, codex_client.QUEUE_TIMEOUT), check=False)
    except subprocess.TimeoutExpired:
        call = {"exit": None, "json": {"error": {"code": "timeout", "message": "codex queue timed out"}},
                "stdout": "", "stderr": ""}
    except OSError as exc:
        call = {"exit": None, "json": {"error": {"code": "oserror", "message": f"codex queue: {exc}"}},
                "stdout": "", "stderr": ""}
    else:
        if proc.returncode == 0:
            call = {"exit": 0, "json": {"result": {"queued": thread}}, "stdout": proc.stdout, "stderr": proc.stderr}
        else:
            call = {"exit": proc.returncode,
                    "json": {"error": {"code": "error",
                                       "message": (proc.stderr or proc.stdout).strip()[-400:]}},
                    "stdout": proc.stdout, "stderr": proc.stderr}
    C.trace("codex_queue", duration_ms=(time.monotonic() - started_at) * 1000, exit=call["exit"])
    call["failure_event"] = F.normalize(call)
    return call
