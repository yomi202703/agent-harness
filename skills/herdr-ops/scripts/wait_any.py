#!/usr/bin/env python3
"""Wait on every run worker, persist a full batch, then replay until acknowledged.

--after-seq excludes currently handled events from this presentation only.
Fresh/recovery calls omit it. --ack-through records post-handling consumption.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime
import os
from pathlib import Path
import re
import time

import _common as C
import _run_state as R
from _run_state import status_lines
import _worker_failure as F
import _reports as P

VERB = "wait_any"
DEFAULT_GRACE_MS = 10000  # design defaults, not measured herdr latency
DEFAULT_POLL_MS = 500
START_DEADLINE_S = 600  # bounds a spawn killed mid-start, including retries
GET_TIMEOUT_S = 10


# A stop the caller is woken for keeps the worker's screen beside the run,
# so its cause survives the tab (f-ah-20261021-194815, f-ah-20261021-201356).
SCREEN_KINDS = ("blocked", "worker_blocked", "stalled_suspect")
# A Claude worker whose request could not reach the API stops at its prompt
# with this line last on screen. Waiting for its report deadline spent the
# round and its retry on an outage (f-ah-20261104-170546).
API_ERROR = re.compile(r"^\W*API Error:", re.M)
API_ERROR_LINES = 15


def scan(ledger, state, grace_ms, get_timeout_s=GET_TIMEOUT_S, observe_panes=True, screens=None, ledger_path=None):
    """Every worker is visited before returning; pane errors don't short-circuit."""
    state = copy.deepcopy(state)
    events = []

    def add(entry, identity, kind, payload):
        state["last_seq"] += 1
        event = {"seq": state["last_seq"], "event_id": f"{R.attempt(entry)}:{identity}",
                 "worker": entry["name"], "attempt_id": R.attempt(entry),
                 "kind": kind, "payload": payload}
        if screens and kind in SCREEN_KINDS and entry.get("pane_id"):
            saved = C.save_screen(entry["pane_id"], os.path.join(screens, f"{state['last_seq']}-{R.attempt(entry)}.txt"))
            payload["screen"] = saved if saved else None
        events.append(event)
        return event

    for entry in ledger.get("created", []):
        aid = R.attempt(entry)
        worker = state["workers"].setdefault(aid, {"episode": 0})
        if worker.get("terminal") or ledger.get("cleaned_at"):
            continue
        report = entry.get("report")
        if not report:
            if not worker.get("missing_report"):
                add(entry, "missing-report", "worker_error", {"message": "legacy entry has no report path", **F.fields(F.normalize(condition="worker_error"))})
                worker["missing_report"] = True
            continue
        status_file = entry.get("status_file") or C.status_path(report)
        lines = status_lines(status_file, worker)

        def ingest():
            for position, line in lines:
                kind = C.status_kind(line)
                # Status activity restarts an episode, but a pause itself suppresses it.
                worker.update(paused=kind == "paused", settled_since=None, stall_sent=False)
                payload = {"line": line, "status_file": status_file}
                if kind in C.WAKE_KINDS:
                    key = R.status_key(position, line)
                    qualified = f"{aid}:{key}"
                    payload.update(key=key, question_key=qualified)
                event = add(entry, f"status:{position}",
                            {"needs-decision": "needs_decision", "blocked": "worker_blocked"}.get(kind, "status"), payload)
                if kind in C.WAKE_KINDS:
                    state["open_questions"][qualified] = {
                        **payload, "worker": entry["name"], "attempt_id": aid,
                        "event_id": event["event_id"], "seq": event["seq"], "kind": event["kind"]}

        def result_ready(observed=None):
            if P.complete(entry, observed):
                add(entry, "result", "result", {"report": report, "bytes": os.path.getsize(report)})
                worker.update(terminal="result", paused=False)
                ingest()  # report takes precedence, but never erases concurrent questions
                return True
            return False

        def reboot_hold(prefix, target):
            if not worker.get("reboot_held"):
                # Recovery clears the hold, so each later reboot is a new episode.
                worker["reboot_episode"] = worker.get("reboot_episode", 0) + 1
                add(entry, f"{prefix}:{worker['reboot_episode']}", "infrastructure_hold", {
                    "code": "reboot_recovery", "target": target, **F.fields(F.INFRASTRUCTURE_HELD)})
                worker["reboot_held"] = True

        if result_ready():
            continue
        if P.predates_reboot(entry):
            reboot_hold("reboot", entry.get("pane_id"))
            ingest()  # the cursor has advanced; a held worker's questions stay durable
            continue
        # Pre-lifecycle ledgers observed panes even when started was false.
        lifecycle = entry.get("spawn_state", "running")
        if lifecycle == "deferred":
            continue  # no agent until the first deliver starts it (d-ah-20261009-120938)
        if lifecycle in ("starting", "failed"):
            created = entry.get("created_at")
            began = (datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                     if created else worker.setdefault("starting_since", time.time()))
            if lifecycle == "starting" and time.time() - began >= START_DEADLINE_S:
                lifecycle = "failed"
        if lifecycle == "failed" and worker.get("start_held"):
            # The local start bound stays fixed, but a held start is judged by
            # its actual pane from then on, even after the hold has cleared.
            lifecycle = "running"
        # The whole start, up to its deadline, is the window: a failed start
        # first scanned after recovery still overlaps the outage or sleep it
        # began in, while a later one is not its own. A sleep is recorded at
        # the monitor's first observation after wake; defer until then.
        if lifecycle == "failed":
            until = min(time.time(), began + START_DEADLINE_S)
            seen = worker.setdefault("start_failed_seen_at", time.time())
            if not F.recorded_through(until) and time.time() - seen < F.SETTLE_S:
                continue
            if F.held(began, until):
                worker["infra_episode"] = worker.get("infra_episode", 0) + 1
                add(entry, f"infra-start:{worker['infra_episode']}", "infrastructure_hold", {
                    "target": entry.get("pane_id") or entry["name"],
                    **F.fields(F.INFRASTRUCTURE_HELD)})
                worker.update(infra_held=True, start_held=True, observed_at=time.time())
                continue
            add(entry, "failed", "failed", {"target": entry.get("pane_id") or entry["name"],
                **F.fields(F.normalize(condition="failed"))})
            worker.update(terminal="failed", paused=False)
            ingest()
            continue
        if lines:
            ingest()
            continue
        if not observe_panes:
            continue
        target = entry.get("pane_id") or entry["name"]
        since = worker.get("observed_at", time.time())
        call = C.run_herdr(["agent", "get", target], get_timeout_s)
        agent = (call.get("json", {}).get("result") or {}).get("agent")
        if ledger_path and call.get("exit") == 0:
            P.remember_session(ledger_path, entry, agent)
        if (entry.get("restored_session") and call.get("exit") == 0 and isinstance(agent, dict)
                and not P.matches_agent(entry, agent)):
            # Only another agent answering in the restored pane is a binding
            # conflict; a transient call or an exit is judged as for any worker.
            reboot_hold("reboot-binding", target)
            continue
        observed_at = time.time()
        worker["observed_at"] = observed_at
        # Reconcile disk again after a slow pane call before interpreting its verdict.
        lines = status_lines(status_file, worker)
        if result_ready(call):
            continue
        if lines:
            ingest()
            continue
        failure = F.observation(call)
        status = None
        if failure is not None:
            if F.starting_pending(call, lifecycle):
                continue
            if failure == F.WORKER_BLOCKED:
                # A blocked worker is alive: a later disappearance is its own.
                worker.pop("infra_held", None)
            if failure in (F.WORKER_GONE, F.TRANSIENT_FAILURE):
                # A sleep is recorded at the monitor's first observation after
                # wake; defer the verdict until then instead of blocking a scan.
                # The settle runs from the first failed observation, not the
                # last good one, which may predate a long sleep.
                since = worker.setdefault("failed_since", since)
                seen = worker.setdefault("failure_seen_at", observed_at)
                if (failure == F.WORKER_GONE and not F.recorded_through(observed_at)
                        and observed_at - seen < F.SETTLE_S):
                    continue
                if F.held(since, observed_at):
                    # Leave the attempt live. The next scan rechecks its report
                    # and pane; overlap is evidence for a hold, never a diagnosis.
                    if not worker.get("infra_held"):
                        worker["infra_episode"] = worker.get("infra_episode", 0) + 1
                        add(entry, f"infra-failure:{worker['infra_episode']}", "infrastructure_hold", {
                            "target": target, "observed_failure": failure,
                            "since": since, "observed_at": observed_at,
                            **F.fields(F.INFRASTRUCTURE_HELD)})
                        worker["infra_held"] = True
                    worker.pop("failed_since", None)
                    worker.pop("failure_seen_at", None)
                    continue
                worker.pop("failed_since", None)
                worker.pop("failure_seen_at", None)
            kind = F.waiter_kind(failure)
            held = P.launch_held(entry) if kind == "died" else None
            if kind == "died" and held is None and entry.get("launch_line") and entry.get("pane_id"):
                # process-info did not answer: whether its launched process still
                # holds its line is unknown, so this scan gives no verdict.
                continue
            if kind == "died" and held:
                # herdr has not registered it, but its launched process still runs.
                # With its report published it has no prompt to read, so it is
                # waited on as settled and a stall still wakes the caller.
                if not P.prepared(entry):
                    continue
                status = "launched"
            elif kind == "died":
                # Still gone after a held failure: the replacement is the
                # infrastructure's, so it does not spend the normal retry.
                add(entry, "died", kind, {"target": target, **F.fields(
                    F.INFRASTRUCTURE_HELD if worker.get("infra_held") else failure)})
                worker["terminal"] = kind
                continue
            else:
                # An unheld error ends the held episode: a later death is judged on its own.
                worker.pop("infra_held", None)
                if worker.get("error") != failure:
                    worker["error"] = failure
                    worker["error_episode"] = worker.get("error_episode", 0) + 1
                    add(entry, f"error:{worker['error_episode']}", kind,
                        {"code": C.error_code(call), "target": target, **F.fields(failure)})
                continue
        worker.pop("error", None)
        worker.pop("infra_held", None)
        worker.pop("failed_since", None)
        worker.pop("failure_seen_at", None)
        if status is None:
            status = ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status")
        if status == "working":
            worker.update(paused=False, settled_since=None, stall_sent=False)
        elif status in ("idle", "done", "launched") and not worker.get("paused"):
            if worker.get("settled_since") is None:
                worker["episode"] += 1
                worker["settled_since"] = time.time()
            if not worker.get("stall_sent") and (time.time() - worker["settled_since"]) * 1000 >= grace_ms:
                screen = C.read_screen(entry["pane_id"], API_ERROR_LINES) if status != "launched" and entry.get("pane_id") else None
                if screen and API_ERROR.search(screen):
                    # The outage's, not the worker's: the replacement spends no retry.
                    payload = {"target": target, "cause": "api_error", **F.fields(F.INFRASTRUCTURE_HELD)}
                    if screens:
                        payload["screen"] = C.save_screen(entry["pane_id"], os.path.join(
                            screens, f"{state['last_seq'] + 1}-{aid}.txt"), text=screen)
                    add(entry, "died", "died", payload)
                    worker["terminal"] = "died"
                    continue
                add(entry, f"stall:{worker['episode']}", "stalled_suspect",
                    {"target": target, "status": status, "grace_ms": grace_ms})
                worker["stall_sent"] = True
        elif status not in ("idle", "done", "launched"):
            worker.update(settled_since=None, stall_sent=False)
        worker["pane_status"] = status
    return state, events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--timeout-ms", type=int)
    parser.add_argument("--poll-ms", type=int, default=DEFAULT_POLL_MS)
    parser.add_argument("--grace-ms", type=int, default=DEFAULT_GRACE_MS)
    parser.add_argument("--after-seq", type=int, default=0)
    parser.add_argument("--ack-through", type=int)
    parser.add_argument("--close-key")
    parser.add_argument("--question-event")
    args = parser.parse_args(argv)
    if args.poll_ms <= 0 or args.grace_ms < 0 or args.after_seq < 0 or (args.timeout_ms is not None and args.timeout_ms < 0):
        parser.error("poll must be positive; grace, timeout and sequence must be nonnegative")
    if args.close_key and args.ack_through is not None:
        parser.error("close-key and ack-through are separate operations")
    if bool(args.close_key) != bool(args.question_event):
        parser.error("--close-key and --question-event must be supplied together")
    directory = R.run_dir(args.created_file)
    C.set_trace_path(args.created_file)
    C.begin()
    try:
        ledger = C.load_ledger(args.created_file)
        if ledger is None:
            C.emit_error(VERB, "ledger_missing", "ledger does not exist; pass the run's --created-file")
        if args.close_key:
            R.close_question(directory, ledger["run_id"], args.close_key, args.question_event)
            C.emit_result(VERB, {"closed_key": args.close_key, "resend": False})
        if args.ack_through is not None:
            with R.lock(directory / "state.lock"):
                state, _ = R.load(directory, ledger["run_id"])
                if not state["ack_seq"] <= args.ack_through <= state["last_seq"]:
                    C.emit_error(VERB, "bad_ack", "ack must be between saved ack_seq and last_seq", exit_code=2)
                state["ack_seq"] = args.ack_through
                R.commit(directory, state, [])
            C.emit_result(VERB, {"ack_seq": args.ack_through})
        C.require_herdr_env()
        with R.lock(directory / "wait.lock", blocking=False,
                    owner={"pid": os.getpid(), "started_at": C.now_iso()}):
            started = time.monotonic()
            while True:
                with R.lock(directory / "state.lock"):
                    ledger = C.load_ledger(args.created_file)
                    state, history = R.load(directory, ledger["run_id"])
                    if args.after_seq > state["last_seq"]:
                        C.emit_error(VERB, "bad_ack", "presentation cutoff exceeds the last durable seq", exit_code=2)
                    state, events = scan(ledger, state, args.grace_ms, screens=str(directory / "screens"),
                                         ledger_path=args.created_file)
                    R.commit(directory, state, events)
                    pending = [e for e in history + events if e["seq"] > max(state["ack_seq"], args.after_seq)]
                    active = [e["name"] for e in ledger.get("created", [])
                              if not ledger.get("cleaned_at") and not state["workers"].get(R.attempt(e), {}).get("terminal")]
                    questions = list(state["open_questions"].values())
                    if pending or not active or (questions and args.after_seq == 0):
                        kind = "events" if pending else ("questions" if questions and active else "run_complete")
                        R.emit_batch(VERB, {"kind": kind,
                            "run_id": ledger["run_id"], "events": pending, "last_seq": state["last_seq"],
                            "active_workers": active, "open_questions": questions}, directory)
                    elapsed = (time.monotonic() - started) * 1000
                    if args.timeout_ms is not None and elapsed >= args.timeout_ms:
                        R.emit_batch(VERB, {"kind": "wait_timeout", "events": [], "last_seq": state["last_seq"],
                            "active_workers": active, "open_questions": questions}, directory)
                delay = args.poll_ms / 1000
                if args.timeout_ms is not None:
                    delay = min(delay, max(0, (args.timeout_ms - elapsed) / 1000))
                C.sleep(delay)
    except R.LockBusy:
        C.emit_error(VERB, "waiter_exists", "another wait_any holds this run's lock")
    except R.RunIdentityMismatch as exc:
        C.emit_error(VERB, "run_identity_mismatch", str(exc), exit_code=2)
    except C.HerdrCallError as exc:
        C.emit_error(VERB, "error", str(exc), extra=F.fields(F.exception_event(exc)))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        C.emit_error(VERB, "local_state_failed", f"run state/scan failed: {exc}; events remain unacked",
                     extra=F.fields(F.exception_event(exc)))


if __name__ == "__main__":
    main()
