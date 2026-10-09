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
import _worker_failure as F

VERB = "wait_any"
DEFAULT_GRACE_MS = 10000  # design defaults, not measured herdr latency
DEFAULT_POLL_MS = 500
START_DEADLINE_S = 600  # bounds a spawn killed mid-start, including retries
GET_TIMEOUT_S = 10
KEY = re.compile(r"\[key=([a-zA-Z0-9][a-zA-Z0-9_.-]*)\]")


def status_lines(path, worker):
    """Read complete new spans only; cursor identity comes from the opened file."""
    cursor = worker.setdefault("cursor", {"epoch": 0, "offset": 0})
    try:
        with Path(path).open("rb") as fh:
            stat = os.fstat(fh.fileno())
            identity = [stat.st_dev, stat.st_ino]
            if cursor.get("identity") != identity or stat.st_size < cursor["offset"]:
                cursor.update(identity=identity, offset=0, epoch=cursor["epoch"] + 1)
            fh.seek(cursor["offset"])
            data = fh.read()
    except FileNotFoundError:
        return []
    lines = []
    for raw in data.splitlines(keepends=True):
        if not raw.endswith(b"\n"):
            break
        offset = cursor["offset"]
        cursor["offset"] += len(raw)
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if line.strip():
            lines.append((f"{cursor['epoch']}:{offset}", line))
    return lines


def scan(ledger, state, grace_ms, get_timeout_s=GET_TIMEOUT_S, observe_panes=True):
    """Every worker is visited before returning; pane errors don't short-circuit."""
    state = copy.deepcopy(state)
    events = []

    def add(entry, identity, kind, payload):
        state["last_seq"] += 1
        event = {"seq": state["last_seq"], "event_id": f"{R.attempt(entry)}:{identity}",
                 "worker": entry["name"], "attempt_id": R.attempt(entry),
                 "kind": kind, "payload": payload}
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
                    explicit = KEY.search(line)
                    key = explicit[1] if explicit else f"line-{position.replace(':', '-')}"
                    qualified = f"{aid}:{key}"
                    payload.update(key=key, question_key=qualified)
                event = add(entry, f"status:{position}",
                            {"needs-decision": "needs_decision", "blocked": "worker_blocked"}.get(kind, "status"), payload)
                if kind in C.WAKE_KINDS:
                    state["open_questions"][qualified] = {
                        **payload, "worker": entry["name"], "attempt_id": aid,
                        "event_id": event["event_id"], "seq": event["seq"], "kind": event["kind"]}

        def result_ready():
            if os.path.isfile(report):
                add(entry, "result", "result", {"report": report, "bytes": os.path.getsize(report)})
                worker.update(terminal="result", paused=False)
                ingest()  # report takes precedence, but never erases concurrent questions
                return True
            return False

        if result_ready():
            continue
        # Pre-lifecycle ledgers observed panes even when started was false.
        lifecycle = entry.get("spawn_state", "running")
        if lifecycle == "deferred":
            continue  # no agent until the first deliver starts it (d-ah-20261009-120938)
        if lifecycle == "starting":
            created = entry.get("created_at")
            began = (datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                     if created else worker.setdefault("starting_since", time.time()))
            if time.time() - began >= START_DEADLINE_S:
                lifecycle = "failed"
        if lifecycle == "failed":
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
        call = C.run_herdr(["agent", "get", target], get_timeout_s)
        # Reconcile disk again after a slow pane call before interpreting its verdict.
        lines = status_lines(status_file, worker)
        if result_ready():
            continue
        if lines:
            ingest()
            continue
        failure = F.observation(call)
        if failure is not None:
            if F.starting_pending(call, lifecycle):
                continue
            kind = F.waiter_kind(failure)
            if kind == "died":
                add(entry, "died", kind, {"target": target, **F.fields(failure)})
                worker["terminal"] = kind
            elif worker.get("error") != failure:
                worker["error"] = failure
                worker["error_episode"] = worker.get("error_episode", 0) + 1
                add(entry, f"error:{worker['error_episode']}", kind,
                    {"code": C.error_code(call), "target": target, **F.fields(failure)})
            continue
        worker.pop("error", None)
        status = ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status")
        if status == "working":
            worker.update(paused=False, settled_since=None, stall_sent=False)
        elif status in ("idle", "done") and not worker.get("paused"):
            if worker.get("settled_since") is None:
                worker["episode"] += 1
                worker["settled_since"] = time.time()
            if not worker.get("stall_sent") and (time.time() - worker["settled_since"]) * 1000 >= grace_ms:
                add(entry, f"stall:{worker['episode']}", "stalled_suspect",
                    {"target": target, "status": status, "grace_ms": grace_ms})
                worker["stall_sent"] = True
        elif status not in ("idle", "done"):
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
                    state, events = scan(ledger, state, args.grace_ms)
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
