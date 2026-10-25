"""Normalize worker observations and own the round's recovery policy.

A ledger-bound worker disappearing is never a bad caller target. Normalized
observations cross process boundaries in failure_event; only persist_stop
turns them into a durable stop state using the round's retry count.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import time

_INFRA = None
# The monitor observes every 60 s and records a sleep only at its first
# observation after wake, so a failure seen right after wake waits this long.
SETTLE_S = 90


def infrastructure():
    """The monitor beside this tree, or None: a missing monitor is no outage."""
    global _INFRA
    if _INFRA is None:
        path = Path(__file__).resolve().parents[3] / "harness/infrastructure/monitor.py"
        try:
            spec = importlib.util.spec_from_file_location("herdr_infrastructure_monitor", path)
            _INFRA = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_INFRA)
        except (OSError, ImportError, SyntaxError, AttributeError):
            _INFRA = False
    return _INFRA or None


def excluded(since, until=None):
    monitor = infrastructure()
    until = time.time() if until is None else until
    try:
        # A backward clock step after wake is an empty window, not an error.
        return monitor.work_excluded(since, max(since, until)) if monitor else 0.0
    except (OSError, ValueError):
        return 0.0


def active(now=None):
    monitor = infrastructure()
    try:
        return bool(monitor) and monitor.active(time.time() if now is None else now)
    except (OSError, ValueError):
        return False


def confirming(now=None):
    """True while failed probes may still confirm an outage that starts earlier."""
    monitor = infrastructure()
    try:
        return bool(monitor) and monitor.confirming(time.time() if now is None else now)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def recorded_through(at):
    """False only while a running monitor has not yet observed after `at`."""
    monitor = infrastructure()
    try:
        return not monitor or monitor.observed_since(at) is not False
    except (OSError, ValueError, TypeError):
        return True


def held(since, until=None, settle=False):
    until = time.time() if until is None else until
    while settle and not recorded_through(until) and time.time() - until < SETTLE_S:
        time.sleep(5)
    return excluded(since, until) > 0 or active(until)


WORKER_GONE = "WORKER_GONE"
TRANSIENT_FAILURE = "TRANSIENT_FAILURE"
WORKER_BLOCKED = "WORKER_BLOCKED"
NEEDS_DECISION = "NEEDS_DECISION"
INFRASTRUCTURE_HELD = "INFRASTRUCTURE_HELD"
TERMINAL_REFUSAL = "TERMINAL_REFUSAL"
EVENTS = {INFRASTRUCTURE_HELD, WORKER_GONE, TRANSIENT_FAILURE, WORKER_BLOCKED, NEEDS_DECISION, TERMINAL_REFUSAL}
GONE_CODES = {"agent_not_found", "agent_name_not_found", "agent_not_running", "pane_not_found", "tab_not_found", "target_not_found"}
DEAD_STATUSES = {"dead", "died", "exited", "failed", "stopped", "terminated"}
TRANSIENT_CODES = {"timeout", "socket_error", "server_down", "herdr_missing", "unparseable", "oserror",
                   "agent_not_ready", "agent_pane_busy", "agent_name_taken", "start_failed", "agent_start_failed", "launched_unregistered", "launch_unconfirmed", "delivery_unconfirmed", "agent_prompt_stalled",
                   "env_unconfirmed", "occupied", "close_failed", "error", "worker_error", "failed",
                   "missing_result", "controller_died", "controller_failed", "deadline"}


def normalize(call=None, *, condition=None, bound=True):
    """One adapter for CLI results, statuses, legacy events and controller loss."""
    if condition is not None:
        if condition in EVENTS:
            return condition
        if condition in ("needs_decision", "needs-decision"):
            return NEEDS_DECISION
        if condition in ("blocked", "worker_blocked", "agent_blocked"):
            return WORKER_BLOCKED
        if condition == "infrastructure_hold":
            return INFRASTRUCTURE_HELD
        if condition in ("died", *GONE_CODES, *DEAD_STATUSES):
            return WORKER_GONE if bound else TERMINAL_REFUSAL
        if condition in TRANSIENT_CODES:
            return TRANSIENT_FAILURE
        return TERMINAL_REFUSAL
    error = call["json"].get("error") or {}
    if not isinstance(error, dict):
        return TRANSIENT_FAILURE
    code = str(error.get("code", ""))
    if code == "agent_not_ready" and "blocked" in str(error.get("message", "")):
        return WORKER_BLOCKED
    if code:
        return normalize(condition=code, bound=bound)
    if call["exit"] != 0:
        return TRANSIENT_FAILURE
    result = call["json"].get("result") or {}
    if not isinstance(result, dict):
        return TRANSIENT_FAILURE
    agent = result.get("agent")
    if agent is not None:
        if not isinstance(agent, dict):
            return TRANSIENT_FAILURE
        status = agent.get("agent_status")
        if status in DEAD_STATUSES:
            return WORKER_GONE if bound else TERMINAL_REFUSAL
        if status == "blocked":
            return WORKER_BLOCKED
        if status is None:
            return TRANSIENT_FAILURE
    return None


def observation(call, *, bound=True):
    event = call.get("failure_event") if "failure_event" in call else normalize(call)
    bad_input = not bound and (call["json"].get("error") or {}).get("code") in GONE_CODES
    return TERMINAL_REFUSAL if event == WORKER_GONE and bad_input else event


def fields(event):
    return {"failure_event": event,
            "recoverable": event in (WORKER_GONE, TRANSIENT_FAILURE, WORKER_BLOCKED, INFRASTRUCTURE_HELD)}


def child_event(error, returncode=1, script=None):
    if error.get("failure_event") in EVENTS:
        return error["failure_event"]
    # Compatibility for pre-normalization subprocesses and saved records.
    if "recoverable" in error:
        return TRANSIENT_FAILURE if error["recoverable"] else TERMINAL_REFUSAL
    code = error.get("code")
    if not code or code == "child_failed":
        return TRANSIENT_FAILURE  # a controller/process disappeared without an envelope
    return normalize(condition=code)


def exception_event(exc):
    return getattr(exc, "failure_event", TERMINAL_REFUSAL)


def policy(event, retry_count=0):
    event = normalize(condition=event)
    if event == NEEDS_DECISION:
        return "needs_decision"
    if event == WORKER_BLOCKED:
        return "blocked"
    if event == INFRASTRUCTURE_HELD:
        return "infrastructure_hold"
    if event in (WORKER_GONE, TRANSIENT_FAILURE):
        return "exhausted" if retry_count else "died"
    return "terminal"


NEXT = {
    "blocked": "Resolve input or approval externally, never automatically; inspect pending.py and "
               "reference/ops/mid-task-restart.md, then use --resume.",
    "infrastructure_hold": "Failure overlaps a recorded outage or sleep; after recovery use --retry to recheck existing work without spending the normal retry.",
    "needs_decision": "Inspect pending.py and reference/ops/mid-task-restart.md; record an answer for the "
                      "question key with deliver.py --resolve-key, then use --resume.",
    "died": "Retry this round once with --retry, preserving its number and commits.",
    "exhausted": "The session handles the exhausted row; no resume or retry is allowed in this round directory.",
    "terminal": "Inspect the named cause; no resume or retry is allowed in this round directory.",
}


def exit_code(state):
    """Input stops (an answer or an approval) exit 12; every other stop exits 2."""
    return 12 if state in ("needs_decision", "blocked") else 2


def persist_stop(record, error, event):
    state = policy(event, record.get("retry_count", 0))
    error = {**error, **fields(event)}
    if state == "exhausted":
        error = {"code": "round_retry_exhausted", "message": "this round's retry failed; the session handles the exhausted row",
                 "cause": error, **fields(event)}
    error.update(stop_state=state, next=NEXT[state])
    record.update(stop_state=state, error=error, exit_code=exit_code(state))
    if state == "needs_decision":
        record["question"] = next(q for q in error["questions"] if q["kind"] == "needs_decision")
        record["verdict"] = "needs_decision"
    return state, error, record["exit_code"]


def diagnostic_code(event, fallback="error"):
    return {WORKER_GONE: "died", WORKER_BLOCKED: "blocked"}.get(event, fallback)


class WorkerFailure(Exception):
    def __init__(self, event, message, code="error"):
        self.failure_event = event
        self.error = {"code": code, "message": message, **fields(event)}
        super().__init__(message)


def require_call(call, *, context, bound=True, allow=(), code=None, details=True):
    event = observation(call, bound=bound)
    if event is not None and event not in allow:
        code = code or (call["json"].get("error") or {}).get("code") or diagnostic_code(event)
        message = f"{context}: {call['json']}" if details else context
        raise WorkerFailure(event, message, code)
    return event


def delivery_code(call, event, fallback="error"):
    code = (call["json"].get("error") or {}).get("code")
    if code == "agent_not_ready":
        return code
    if event == TERMINAL_REFUSAL:
        return "invalid_target" if code in GONE_CODES else fallback
    return diagnostic_code(event, fallback)


def starting_pending(call, lifecycle):
    return lifecycle == "starting" and (call["json"].get("error") or {}).get("code") in GONE_CODES


def waiter_kind(event):
    return {WORKER_GONE: "died", WORKER_BLOCKED: "blocked"}.get(event, "worker_error")


def combine(events):
    return next((e for e in (TERMINAL_REFUSAL, WORKER_GONE, WORKER_BLOCKED) if e in events), TRANSIENT_FAILURE)


def refusal(error, event):
    """Restore an already persisted state without treating it as a new event."""
    recorded = error.get("stop_state")
    if recorded in NEXT and recorded == event:
        return child_event(error), recorded, exit_code(recorded)
    event = normalize(condition=event)
    state = policy(event)
    return event, state, exit_code(state)


def startup_blocked(error):
    if error.get("failure_event") in EVENTS:
        return error["failure_event"] == WORKER_BLOCKED
    code, message = error.get("code"), str(error.get("message", ""))
    return code == "blocked" or (code in {"error", "agent_not_ready"} and "blocked" in message
        and (code == "agent_not_ready" or "agent_not_ready" in message or "code=blocked" in message))
