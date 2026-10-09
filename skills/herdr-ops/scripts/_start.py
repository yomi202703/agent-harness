"""Start one agent in a prepared pane, and route later prompts to it.

Typed keys are the fallback, not the default (d-ah-20261009-120938). For a
kind in ARGV_PROMPT_KINDS spawn.py prepares the pane and ledger entry and
leaves the agent unstarted (`spawn_state: deferred`); the first deliver.py
starts it with one line naming the brief file as the last command-line
argument (`bootstrap`). herdr 0.9.0 refuses an agent argument holding any
control character (invalid_agent_argument, f-ah-20261009-161132), and every
composed brief holds newlines, so the brief itself never goes on the command
line. Later
prompts use the kind's own non-typed route where one exists (codex:
`codex queue` to the thread found by the brief file's path) and typed keys
through `herdr agent prompt` otherwise (claude today).
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _worker_failure as F  # noqa: E402
import codex_client  # noqa: E402  scripts/codex_client.py -> ../../codex-ops/scripts/client.py

ARGV_PROMPT_KINDS = ("codex", "claude")
AGENT_ARGV0 = {"claude", "codex"}
BUSY_ATTEMPTS = 8
BUSY_INTERVAL_S = 0.25
PROCESS_INFO_TIMEOUT_S = 10
THREAD_DEADLINE_S = float(os.environ.get("HERDR_OPS_CODEX_THREAD_DEADLINE_S") or 180)
THREAD_POLL_S = 1.0


def argv_safe(text: str) -> bool:
    """What herdr 0.9.0 accepts as an agent argument: no Unicode control
    character (Cc: U+0000-U+001F, U+007F-U+009F). Measured 2026-10-09 with
    `agent start` probes: newline, tab, CR, BEL, ESC, VT, FF, U+0001, U+001F,
    DEL, U+0080, U+0085 and U+009B were refused; quotes, `$`, backticks, `!`,
    `;`, Japanese, emoji, U+2028, U+200B and single-line arguments up to
    200000 bytes were not."""
    return not any(unicodedata.category(ch) == "Cc" for ch in text)


def brief_file(created_file: str, attempt_id: str, report: str | None) -> str:
    """Where a deferred start leaves the full brief: beside the attempt's report."""
    directory = os.path.dirname(os.path.abspath(report or created_file))
    return os.path.join(directory, f"start-brief-{attempt_id}.txt")


def bootstrap(path: str) -> str:
    """The single line a deferred start puts on the agent's command line.

    The path is unique to the attempt, so it is also the needle that finds a
    codex thread by its first prompt."""
    return (f"Read the file `{path}` now, all of it, and follow it as your instructions: "
            "it is your full task brief, written there because a command-line prompt cannot carry its lines.")


def pane_occupied(pane_id: str, kind: str) -> bool:
    call = C.run_herdr(["pane", "process-info", "--pane", pane_id], PROCESS_INFO_TIMEOUT_S)
    F.require_call(call, context="checking occupied pane")
    info = (call["json"].get("result") or {}).get("process_info") or {}
    for proc in info.get("foreground_processes") or []:
        name = str(proc.get("name") or "")
        argv0 = str(proc.get("argv0") or "")
        if name.startswith(kind) or argv0 == kind or argv0 in AGENT_ARGV0:
            return True
    return False


def start(name: str, kind: str, pane_id: str, agent_args: list[str], timeout_ms: int) -> tuple[dict, int, str | None]:
    """Run `herdr agent start`, retrying agent_pane_busy.

    Returns (last call, attempts, refusal): refusal is None on a started
    agent, "occupied" when a retry finds an agent already in the pane, and
    "busy" when every attempt was busy. Any other failure is the last call's.
    """
    argv = ["agent", "start", name, "--kind", kind, "--pane", pane_id, "--timeout", str(timeout_ms)]
    if agent_args:
        argv += ["--", *agent_args]
    attempts = 0
    call: dict = {"exit": None, "json": {}}
    for busy_attempt in range(BUSY_ATTEMPTS):
        if busy_attempt > 0:
            if pane_occupied(pane_id, kind):
                return call, attempts, "occupied"
            C.sleep(BUSY_INTERVAL_S)
        attempts += 1
        with C.stage("agent_start", attempt=attempts):
            call = C.run_herdr(argv, timeout_ms / 1000 + 30)
        if call["exit"] == 0 and "result" in call["json"]:
            return call, attempts, None
        if C.error_code(call) == "agent_pane_busy":
            C.trace("retry" if busy_attempt + 1 < BUSY_ATTEMPTS else "start_error",
                    error_code="agent_pane_busy", attempt=attempts)
            continue
        return call, attempts, None
    return call, attempts, "busy"


def started(call: dict) -> bool:
    return call["exit"] == 0 and "result" in call["json"]


def holds(path: str, needle: str, lines: int = 400) -> bool:
    """Whether the opening `lines` lines of a transcript hold `needle`, raw or JSON-escaped."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = "".join(line for _, line in zip(range(lines), handle))
    except OSError:
        return False
    return needle in head or json.dumps(needle)[1:-1] in head


def claude_transcripts(session: dict) -> list[str]:
    """The transcript files a claude `agent_session` names (0.7.5 layout, model.md §1.4)."""
    value = str(session.get("value") or "")
    if not value:
        return []
    if session.get("kind") == "path":
        return [value]
    if not all(ch.isalnum() or ch == "-" for ch in value):
        return []
    root = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return glob.glob(os.path.join(root, "projects", "*", f"{value}.jsonl"))


def launched_here(agent: dict, kind: str, brief_path: str, since: float) -> str | None:
    """What ties the pane's agent to this launch: a transcript written since
    the launch whose opening names this attempt's brief file. Only this start
    put that path on a command line."""
    if kind == "codex":
        try:
            return "codex_thread" if codex_client.find_thread(brief_path, since=since) else None
        except codex_client.CodexOpsError as exc:
            C.trace("codex_thread_ambiguous", error=str(exc))
            return None
    if kind == "claude":
        for path in claude_transcripts(agent.get("agent_session") or {}):
            try:
                fresh = os.stat(path).st_mtime >= since
            except OSError:
                continue
            if fresh and holds(path, brief_path):
                return "claude_transcript"
    return None


def started_past_timeout(call: dict, pane_id: str, kind: str, brief_path: str, since: float,
                         attempt_files) -> str | None:
    """What shows that a start carrying a prompt timed out yet ran, or None.

    herdr 0.9.0 waits for the agent to be idle and ready; a command-line
    prompt starts a turn at once, so a turn longer than --timeout ends the
    start in `timeout` with the agent working, and herdr never registers its
    name (measured 2026-10-09: `agent get <name>` stayed agent_not_found after
    the turn ended, `agent get <pane>` answered). herdr-ops targets such a
    worker by its pane id. herdr's view of the pane must show the kind
    expected, working or finished; anything else (blocked at a dialog, no
    agent detected) leaves the timeout to its usual classification. That view
    alone does not say the agent is this launch's: an unrelated agent of the
    same kind may sit in the pane. So the start counts only with evidence only
    this launch produces: the attempt's report or status file changed
    (`attempt_files()`), or a transcript holding the brief path.
    """
    if C.error_code(call) != "timeout":
        return None
    observed = C.run_herdr(["agent", "get", pane_id], 30)
    agent = ((observed["json"].get("result") or {}).get("agent") or {}) if observed["exit"] == 0 else {}
    status = agent.get("agent_status")
    C.trace("agent_start_timeout_observed", agent=agent.get("agent"), status=status)
    if agent.get("agent") != kind or status not in ("working", "idle", "done"):
        return None
    tied = "attempt_files" if attempt_files() else launched_here(agent, kind, brief_path, since)
    C.trace("agent_start_timeout_tied", evidence=tied)
    return tied


def find_codex_thread(needle: str, since: float, deadline_s: float = THREAD_DEADLINE_S) -> str | None:
    """Poll for the codex thread whose first prompt holds `needle`."""
    end = time.monotonic() + deadline_s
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
