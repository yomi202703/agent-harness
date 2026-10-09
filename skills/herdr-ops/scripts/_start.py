"""Start one agent in a prepared pane, and route later prompts to it.

Typed keys are the fallback, not the default (d-ah-20261009-120938). For a
kind in ARGV_PROMPT_KINDS spawn.py prepares the pane and ledger entry and
leaves the agent unstarted (`spawn_state: deferred`); the first deliver.py
starts it with the composed brief as the last command-line argument. Later
prompts use the kind's own non-typed route where one exists (codex:
`codex queue` to the thread found by the brief's report path) and typed keys
through `herdr agent prompt` otherwise (claude today).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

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
