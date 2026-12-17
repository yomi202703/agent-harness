#!/usr/bin/env python3
from __future__ import annotations

import copy
from datetime import datetime
import os
import time

import _common as C
import _run_state as R
from _run_state import status_lines
import _worker_failure as F
import _reports as P
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser

VERB = "wait_any"
DEFAULT_GRACE_MS = 10000
DEFAULT_POLL_MS = 500
START_DEADLINE_S = 600
GET_TIMEOUT_S = 10
UNREADABLE = "unreadable"


SCREEN_KINDS = ("resting", "stalled_suspect")


def background_running(entry, ledger_path) -> bool:
    if not entry.get("fullauto") or not ledger_path:
        return False
    import _turn
    herdr = {"ledger": ledger_path, "attempt_id": entry.get("attempt_id")}
    try:
        return _turn.background_work(herdr, 0, wait=False)[0]
    except Exception:
        return False


def scan(ledger, state, grace_ms, get_timeout_s=GET_TIMEOUT_S, observe_panes=True, screens=None, ledger_path=None):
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

    state["open_questions"] = {k: q for k, q in state["open_questions"].items() if q.get("kind") != "worker_blocked"}

    for entry in ledger.get("created", []):
        aid = R.attempt(entry)
        worker = state["workers"].setdefault(aid, {"episode": 0})
        if worker.get("terminal") or ledger.get("cleaned_at"):
            R.end_rest(worker)
            continue
        report = entry["report"]
        status_file = entry.get("status_file") or C.status_path(report)
        lines = status_lines(status_file, worker)

        def ingest():
            for position, line in lines:
                kind = C.status_kind(line)
                worker.update(settled_since=None, stall_sent=False)
                payload = {"line": line, "status_file": status_file}
                asks = kind == "needs-decision"
                if asks:
                    key = R.status_key(position, line)
                    qualified = f"{aid}:{key}"
                    payload.update(key=key, question_key=qualified)
                    R.end_rest(worker)
                event = add(entry, f"status:{position}", "needs_decision" if asks else "status", payload)
                if asks:
                    state["open_questions"][qualified] = {
                        **payload, "worker": entry["name"], "attempt_id": aid,
                        "event_id": event["event_id"], "seq": event["seq"], "kind": event["kind"]}

        def result_ready(observed=None):
            if P.complete(entry, observed):
                add(entry, "result", "result", {"report": report, "bytes": os.path.getsize(report)})
                worker["terminal"] = "result"
                worker.pop("follow", None)
                R.end_rest(worker)
                ingest()
                return True
            return False

        def reboot_hold(prefix, target):
            if not worker.get("reboot_held"):
                worker["reboot_episode"] = worker.get("reboot_episode", 0) + 1
                add(entry, f"{prefix}:{worker['reboot_episode']}", "infrastructure_hold", {
                    "code": "reboot_recovery", "target": target, **F.fields(F.INFRASTRUCTURE_HELD)})
                worker["reboot_held"] = True

        def judge_rest(entry, worker, status, status_file):
            if status == "working" or any(q["attempt_id"] == aid for q in state["open_questions"].values()):
                R.end_rest(worker)
                return
            if worker.get("rest"):
                return
            if background_running(entry, ledger_path):
                worker.pop("quiet_since", None)
                return
            now = time.monotonic()
            since = worker.get("quiet_since")
            if since is None or since > now:
                worker.update(quiet_since=now, quiet_wall=time.time())
                since = now
            if (now - since) * 1000 < grace_ms:
                return
            if status == UNREADABLE and F.held(worker.get("quiet_wall", time.time()), time.time()):
                worker.pop("quiet_since", None)
                return
            worker["rest_episode"] = worker.get("rest_episode", 0) + 1
            said = C.read_lines(status_file)
            payload = {"target": entry.get("pane_id") or entry["name"], "status": status,
                       "episode": worker["rest_episode"], "line": said[-1] if said else None}
            event = add(entry, f"rest:{worker['rest_episode']}", "resting", payload)
            worker["rest"] = {"episode": worker["rest_episode"], "status": status, "line": payload["line"],
                              "screen": event["payload"].get("screen"), "at": time.time()}

        if result_ready():
            continue
        if P.predates_reboot(entry):
            R.end_rest(worker)
            reboot_hold("reboot", entry.get("pane_id"))
            ingest()
            continue
        lifecycle = entry.get("spawn_state", "running")
        if lifecycle == "deferred":
            continue
        if lifecycle in ("starting", "failed"):
            created = entry.get("created_at")
            began = (datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                     if created else worker.setdefault("starting_since", time.time()))
            if lifecycle == "starting" and time.time() - began >= START_DEADLINE_S:
                lifecycle = "failed"
        if lifecycle == "failed" and worker.get("start_held"):
            lifecycle = "running"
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
            worker["terminal"] = "failed"
            R.end_rest(worker)
            ingest()
            continue
        if lines:
            ingest()
            continue
        if not observe_panes:
            continue
        target = entry.get("pane_id") or entry["name"]
        since = worker.get("observed_at", time.time())
        try:
            call = C.run_herdr(["agent", "get", target], get_timeout_s)
        except C.HerdrCallError as exc:
            call = {"exit": None, "json": {"error": {"code": "oserror", "message": str(exc)}}}
        agent = (call.get("json", {}).get("result") or {}).get("agent")
        if ledger_path and call.get("exit") == 0:
            P.remember_session(ledger_path, entry, agent)
        if (entry.get("restored_session") and call.get("exit") == 0 and isinstance(agent, dict)
                and not P.matches_agent(entry, agent)):
            reboot_hold("reboot-binding", target)
            continue
        observed_at = time.time()
        worker["observed_at"] = observed_at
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
                worker.pop("infra_held", None)
            if failure in (F.WORKER_GONE, F.TRANSIENT_FAILURE):
                since = worker.setdefault("failed_since", since)
                seen = worker.setdefault("failure_seen_at", observed_at)
                if (failure == F.WORKER_GONE and not F.recorded_through(observed_at)
                        and observed_at - seen < F.SETTLE_S):
                    continue
                if F.held(since, observed_at):
                    if not worker.get("infra_held"):
                        worker["infra_episode"] = worker.get("infra_episode", 0) + 1
                        add(entry, f"infra-failure:{worker['infra_episode']}", "infrastructure_hold", {
                            "target": target, "observed_failure": failure,
                            "since": since, "observed_at": observed_at,
                            **F.fields(F.INFRASTRUCTURE_HELD)})
                        worker["infra_held"] = True
                    worker.pop("failed_since", None)
                    worker.pop("failure_seen_at", None)
                    worker.pop("quiet_since", None)
                    continue
                worker.pop("failed_since", None)
                worker.pop("failure_seen_at", None)
            held = P.launch_held(entry) if failure == F.WORKER_GONE else None
            if failure == F.WORKER_GONE and held is None and entry.get("launch_line") and entry.get("pane_id"):
                status = UNREADABLE
            elif failure == F.WORKER_GONE and held:
                worker.pop("quiet_since", None)
                if not P.prepared(entry):
                    continue
                status = "launched"
            elif failure == F.WORKER_GONE:
                add(entry, "died", "died", {"target": target, **F.fields(
                    F.INFRASTRUCTURE_HELD if worker.get("infra_held") else failure)})
                worker["terminal"] = "died"
                R.end_rest(worker)
                continue
            else:
                worker.pop("infra_held", None)
                status = "blocked" if failure == F.WORKER_BLOCKED else UNREADABLE
        else:
            worker.pop("infra_held", None)
            worker.pop("failed_since", None)
            worker.pop("failure_seen_at", None)
            status = ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status") or UNREADABLE
        worker.pop("error", None)
        if status == "launched":
            if worker.get("settled_since") is None:
                worker["episode"] += 1
                worker["settled_since"] = time.time()
            if not worker.get("stall_sent") and (time.time() - worker["settled_since"]) * 1000 >= grace_ms:
                add(entry, f"stall:{worker['episode']}", "stalled_suspect",
                    {"target": target, "status": status, "grace_ms": grace_ms})
                worker["stall_sent"] = True
        else:
            worker.update(settled_since=None, stall_sent=False)
            judge_rest(entry, worker, status, status_file)
        worker["pane_status"] = status
    return state, events


def main(argv=None):
    parser = OneLineParser(add_help=False)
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
