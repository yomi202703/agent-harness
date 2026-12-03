"""Launch one agent in a prepared pane, and route later prompts to it.

Typed keys are the fallback, not the default (d-ah-20261009-120938). For a
kind in ARGV_PROMPT_KINDS spawn.py prepares the pane and ledger entry and
leaves the agent unstarted (`spawn_state: deferred`); the first deliver.py
launches it with one line naming the brief file as the last command-line
argument (`bootstrap`): every composed brief holds newlines, which no
command line here carries (f-ah-20261009-161132).

The launch does not go through `herdr agent start` (d-ah-20261009-190153),
which waits for interactive readiness, so a first turn longer than its
timeout always timed out. deliver.py writes a private, never-reused script
(`write_script`) that `exec`s the pinned argv, records the launch as
submitted before any terminal input, and runs `/bin/sh <script>` in the
pane's idle shell (`submit`). `observe` then confirms it by the pane's
foreground process (d-ah-20261009-183731). Later prompts use the kind's own
non-typed route where one exists (codex: `codex queue` to the thread found by
the brief file's path; missing threads make later delivery fail without sending)
and typed keys through `herdr agent prompt` for other kinds (claude today).
"""
from __future__ import annotations

import os
import shlex
import stat
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _worker_failure as F  # noqa: E402
import codex_client  # noqa: E402  scripts/codex_client.py -> ../../codex-ops/scripts/client.py
import providers  # noqa: E402

# Every provider of the provider table takes its first prompt on its command line.
ARGV_PROMPT_KINDS = tuple(entry.name for entry in providers.PROVIDERS.values() if entry.first_prompt == "argv-last")
AGENT_ARGV0 = providers.agent_names()
PROCESS_INFO_TIMEOUT_S = 10
IDLE_ATTEMPTS = 8
IDLE_INTERVAL_S = 0.25
# How long a launch is watched for its process: not a first-turn deadline.
LAUNCH_OBSERVE_S = float(os.environ.get("HERDR_OPS_LAUNCH_OBSERVE_S") or 60)
LAUNCH_POLL_S = 1.0
# herdr can read a starting agent as blocked and then working
# (f-ah-20261026-030544). How long it may stay blocked is a value of the
# provider's table entry: 15 s for Claude, the full observation window for
# Codex (f-ah-20261119-175814).
RECOGNISED = ("working", "idle", "done")
UNREGISTERED_CODES = {"agent_not_found", "agent_name_not_found", "agent_not_running"}
THREAD_DEADLINE_S = float(os.environ.get("HERDR_OPS_CODEX_THREAD_DEADLINE_S") or 180)
THREAD_POLL_S = 1.0
# A launch confirmed by its own fresh report, with no process tied to it.
REPORTED = {"state": "confirmed", "confirmed_by": "attempt_files"}


def argv_safe(text: str) -> bool:
    """What herdr 0.9.0 accepts as an agent argument: no Unicode control
    character (Cc: U+0000-U+001F, U+007F-U+009F). Measured 2026-10-09 with
    `agent start` probes: newline, tab, CR, BEL, ESC, VT, FF, U+0001, U+001F,
    DEL, U+0080, U+0085 and U+009B were refused; quotes, `$`, backticks, `!`,
    `;`, Japanese, emoji, U+2028, U+200B and single-line arguments up to
    200000 bytes were not. The launch line typed into the pane is held to the
    same rule: a control character there is a key, not text."""
    return not any(unicodedata.category(ch) == "Cc" for ch in text)


def brief_file(created_file: str, attempt_id: str, report: str | None) -> str:
    """Where a deferred launch leaves the full brief: beside the attempt's report."""
    directory = os.path.dirname(os.path.abspath(report or created_file))
    return os.path.join(directory, f"start-brief-{attempt_id}.txt")


def script_file(brief_path: str, attempt_id: str) -> str:
    """The launch script, beside the start-brief file."""
    return os.path.join(os.path.dirname(brief_path), f"start-{attempt_id}.sh")


def bootstrap(path: str) -> str:
    """The single line a deferred launch puts on the agent's command line.

    The path is unique to the attempt, so it is also the needle that finds a
    codex thread by its first prompt, and the argv element that ties the
    pane's process to this launch."""
    return (f"Read the file `{path}` now, all of it, and follow it as your instructions: "
            "it is your full task brief, written there because a command-line prompt cannot carry its lines.")


def private_dir(directory: str) -> bool:
    """The attempt's directory is this user's and no one else can write it."""
    info = os.lstat(directory)
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022


def script_text(argv: list[str]) -> str:
    """`#!/bin/sh` and one `exec` of `argv`, each element shlex-quoted.

    A NUL cannot be carried by any argv element: ValueError. The script never
    deletes itself; it stays as the record of what was launched."""
    if not argv or any("\0" in arg for arg in argv):
        raise ValueError("a launch argv element holds NUL")
    return "#!/bin/sh\nexec " + " ".join(shlex.quote(arg) for arg in argv) + "\n"


def write_script(path: str, argv: list[str]) -> None:
    """Create the launch script exclusively, mode 0600; never overwrite one.

    FileExistsError when it exists, ValueError for an unusable argv or a
    directory others can write."""
    text = script_text(argv)
    if not private_dir(os.path.dirname(path)):
        raise ValueError(f"{os.path.dirname(path)} is not a private directory of this user")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def launch_command(path: str) -> str:
    """What `pane run` types: the script run by /bin/sh, never sourced into the
    pane's shell, where its `exec` would replace that shell."""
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
    """Whether the pane's shell holds its terminal with no agent in it.

    The shell is idle when its own process group is the foreground group
    (herdr 0.9.0 reports both; measured 2026-10-09: a fresh tab's group is the
    shell's while its rc runs, and the launched agent's once it runs) and no
    foreground process is an agent. Polled briefly; a pane herdr cannot find
    raises WorkerFailure."""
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
    """Type the launch into the pane's shell. herdr 0.9.0 answers an accepted
    `pane run` with exit 0 and an empty stdout (measured 2026-10-09)."""
    return C.run_herdr(["pane", "run", pane_id, launch_command(script)], 30)


def launched_process(pane_id: str, kind: str, line: str) -> tuple[dict | None, bool]:
    """The pane's foreground `kind` process holding `line` as one exact argv
    element, and whether process-info answered at all.

    The kind matches by name or argv0, never by a cmdline substring (herdr
    0.9.0 names a claude process by its version, `2.1.295`, with argv0
    `claude`); the argument matches as a whole element, so an older agent
    started with another attempt's line, or with none, is not this one."""
    try:
        call = process_info(pane_id)
    except C.HerdrCallError:
        return None, False
    if not (call["exit"] == 0 and "result" in call["json"]):
        return None, False
    return launch_in(call["json"]["result"].get("process_info") or {}, kind, line), True


def launch_in(info: dict, kind: str, line: str) -> dict | None:
    """The foreground `kind` process in one `process-info` answer that holds `line`."""
    for proc in info.get("foreground_processes") or []:
        argv = proc.get("argv") or []
        if agent_process(proc, kind) and isinstance(argv, list) and line in argv[1:] \
                and proc.get("pid") is not None:
            return proc
    return None


def observe(pane_id: str, kind: str, name: str, line: str, report_written, bound_s: float | None = None) -> dict:
    """What became of a submitted launch, within `bound_s` seconds.

    Returns {"state": ...} with one of
      confirmed (confirmed_by process_argv with start_pid, or attempt_files),
      blocked or gone (with the `agent get` call), launched_unregistered
      (with a reason), launch_unconfirmed.
    A process of `kind` holding `line` as one argv element is the launch;
    herdr's view of the pane then decides: blocked is blocked; the kind seen
    working, idle or done is renamed to `name`, which must resolve to this
    pane and kind with process-info again showing the same pid and line.
    Wherever the observation ends with no such process, whether none
    appeared, it went away, or process-info, `agent get` or the pane itself
    failed, only the attempt's own report, non-empty and changed since the
    launch was submitted (`report_written()`), confirms it.
    """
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
        # The launch's process still holding its line keeps `result`; once it
        # is gone, or cannot be seen, only a fresh report confirms the launch.
        again, _ = launched_process(pane_id, kind, line)
        return result if (again or {}).get("pid") == proc["pid"] else unless_reported(result)

    try:
        return identify(pane_id, kind, name, line, proc, end, unless_reported, unless_held)
    except C.HerdrCallError as exc:
        return unless_held({"state": "launched_unregistered", "start_pid": proc["pid"],
                            "reason": f"herdr failed: {exc}"})


def identify(pane_id: str, kind: str, name: str, line: str, proc: dict, end: float,
             unless_reported, unless_held) -> dict:
    """herdr's view of the launched process `proc`, then the rename (`observe`)."""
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
            # The pane or its process went away; an agent herdr has not named
            # yet is not gone.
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
    """Poll for the codex thread whose first prompt holds `needle`."""
    end = time.monotonic() + (THREAD_DEADLINE_S if deadline_s is None else deadline_s)
    while True:
        try:
            thread = codex_client.find_thread(needle, since=since)
        except codex_client.CodexOpsError as exc:
            # Two rollouts hold the needle: naming either could misroute a prompt.
            C.trace("codex_thread_ambiguous", error=str(exc))
            return None
        if thread or time.monotonic() >= end:
            return thread
        C.sleep(THREAD_POLL_S)


def queue(thread: str, text: str, timeout_ms: int) -> dict:
    """`codex queue` shaped like a herdr call, so deliver.py checks it the same way."""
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
            # codex queue names no cause a caller can tell apart, so a refusal
            # is recoverable; deliver.py asks herdr whether the worker is gone.
            call = {"exit": proc.returncode,
                    "json": {"error": {"code": "error",
                                       "message": (proc.stderr or proc.stdout).strip()[-400:]}},
                    "stdout": proc.stdout, "stderr": proc.stderr}
    C.trace("codex_queue", duration_ms=(time.monotonic() - started_at) * 1000, exit=call["exit"])
    call["failure_event"] = F.normalize(call)
    return call
