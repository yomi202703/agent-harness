#!/usr/bin/env python3
"""Submit a prompt and confirm delivery, including fresh report/status evidence."""
from __future__ import annotations

import argparse
import os
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _run_state as R  # noqa: E402
import wait_any as A  # noqa: E402
import review_summary as V  # noqa: E402

VERB = "deliver"
DEFAULT_TIMEOUT_MS = 15000
DEFAULT_PROMPT_TIMEOUT_MS = 30000


def send_prompt(target: str, text: str, timeout_ms: int) -> dict:
    return C.run_herdr(["agent", "prompt", target, text], timeout_ms / 1000)


def wait_working(target: str, timeout_ms: int) -> dict:
    return C.run_herdr(["agent", "wait", target, "--until", "working", "--until", "done", "--timeout", str(timeout_ms)], timeout_ms / 1000 + 30)


class Delivery:
    """Acceptance survives every later confirmation or output failure."""
    def __init__(self):
        self.sent = False
        self.resolution = {}
        self.receipt = None
        self.value = None

    def error(self, code, message, *, recoverable=False, exit_code=1, extra=None):
        sent = {"prompt_sent": True, "resend": False, **self.resolution} if self.sent else {}
        C.emit_error(VERB, code, message, exit_code=exit_code,
                     extra={**(extra or {}), **sent, "recoverable": recoverable})

    def accept(self, question, ledger, args, text):
        self.sent = True
        if not question or self.receipt is not None:
            return
        directory = R.run_dir(args.created_file)
        self.receipt = directory / f"delivery-{uuid.uuid4().hex}.json"
        self.resolution = {"question_key": question["question_key"], "question_event": question["event_id"],
                           "delivery_ok": False, "delivery_confirmed": False,
                           "prompt_sent": True, "resend": False,
                           "resolved_key": question["question_key"], "receipt": str(self.receipt)}
        self.value = {**self.resolution, "recorded_at": C.now_iso(), "target": args.target,
                      "question_kind": question["kind"], "question": question["line"], "answer": text}
        try:
            R.record_answer(directory, ledger["run_id"], self.receipt, self.value)
        except (OSError, ValueError, KeyError) as exc:
            self.error("delivery_close_failed", f"prompt sent, close failed: {exc}; do not resend",
                       extra={"close_failed": True})

    def confirm(self):
        if self.receipt is not None:
            value = {**self.value, "delivery_ok": True, "delivery_confirmed": True}
            R.atomic_json(self.receipt, value)
            self.value = value
            self.resolution.update(delivery_ok=True, delivery_confirmed=True)
        return self.resolution


def main(argv: list[str] | None = None) -> None:
    delivery = Delivery()
    try:
        deliver(argv, delivery)
    except R.RunIdentityMismatch as exc:
        delivery.error("run_identity_mismatch", str(exc), exit_code=2)
    except C.HerdrCallError as exc:
        delivery.error("error", str(exc), recoverable=True)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        delivery.error("local_state_failed", str(exc), exit_code=2)


def deliver(argv: list[str] | None = None, delivery=None) -> None:
    delivery = delivery or Delivery()
    error = delivery.error
    parser = argparse.ArgumentParser(prog="deliver.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--target", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text")
    group.add_argument("--text-file")
    group.add_argument("--task-file")
    parser.add_argument("--report")
    parser.add_argument("--created-file")
    parser.add_argument("--attempt-id")
    parser.add_argument("--resolve-key")
    role = parser.add_mutually_exclusive_group()
    role.add_argument("--writer", action="store_true")
    role.add_argument("--reviewer", action="store_true")
    parser.add_argument("--prior-findings")
    parser.add_argument("--base")
    parser.add_argument("--branch")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS,
                        help="bound on `agent wait --until working` after each prompt")
    parser.add_argument("--prompt-timeout-ms", type=int, default=DEFAULT_PROMPT_TIMEOUT_MS,
                        help="bound on the `agent prompt` call that carries the brief (default 30000)")
    args = parser.parse_args(argv)
    if args.prompt_timeout_ms <= 0:
        parser.error("--prompt-timeout-ms must be positive")
    if args.resolve_key and not args.created_file:
        parser.error("--resolve-key requires --created-file")
    # Older callers pass only --report. Recover spawn identity from either
    # the run directory or its per-attempt child, without requiring a new flag.
    if args.task_file and args.report and not args.created_file:
        directory = os.path.dirname(os.path.abspath(args.report))
        for candidate in (os.path.join(directory, "ledger.json"),
                          os.path.join(os.path.dirname(directory), "ledger.json")):
            nearby = C.load_ledger(candidate)
            if nearby and any(os.path.realpath(e.get("report", "")) == os.path.realpath(args.report)
                              for e in nearby.get("created", [])):
                args.created_file = candidate
                break
    ledger = C.load_ledger(args.created_file) if args.created_file else None
    selected = None
    if ledger is not None and (not R.is_ledger(ledger)
            or not isinstance(ledger["run_id"], str) or not ledger["run_id"]
            or any(not isinstance(e, dict) for e in ledger["created"])):
        error("ledger_invalid", "expected ledger with run_id and created list", exit_code=2)
    if ledger:
        with R.lock(R.run_dir(args.created_file) / "ledger.lock"):
            R.admit_ledger(args.created_file, ledger)
        entries = [e for e in ledger.get("created", [])
                   if args.target in (e.get("name"), e.get("pane_id"))
                   and (not args.report or os.path.realpath(e.get("report", "")) == os.path.realpath(args.report))
                   and (not args.attempt_id or R.attempt(e) == args.attempt_id)]
        if len(entries) != 1:
            error("question_not_found", "target/report must identify one ledger attempt", exit_code=2)
        selected = entries[0]
        args.attempt_id = R.attempt(selected)
        if args.task_file and not args.report:
            args.report = selected.get("report")
    elif args.created_file:
        error("question_not_found", "ledger not found", exit_code=2)
    if args.reviewer and not all((args.base, args.branch, args.task_file, args.report)):
        parser.error("--reviewer requires --base, --branch, --task-file and --report")
    if not args.reviewer and (args.base is not None or args.branch is not None):
        parser.error("--base and --branch require --reviewer")
    if args.prior_findings and not args.reviewer:
        parser.error("--prior-findings requires --reviewer")
    try:
        prior_findings = V.load_prior(args.prior_findings) if args.prior_findings else None
    except (OSError, ValueError, TypeError):
        error("review_malformed", "invalid prior findings registry", exit_code=2)
    C.set_trace_path(args.report if args.report and os.path.isabs(args.report) else None)
    C.begin()
    if os.environ.get("HERDR_ENV") != "1":
        error("not_in_herdr", "HERDR_ENV is not 1")

    if args.task_file is not None and (not args.report or not os.path.isabs(args.report)):
        error("report_not_absolute", "--task-file requires --report ABS_PATH", exit_code=2)
    if args.task_file is None and (args.report is not None or args.writer or args.reviewer):
        parser.error("--report, --writer and --reviewer require --task-file")
    if args.task_file is not None:
        with open(args.task_file, "r", encoding="utf-8") as fh:
            task = fh.read()
            text = (C.compose_reviewer_brief(args.report, task, args.base, args.branch, args.attempt_id, prior_findings)
                    if args.reviewer else C.compose_brief(args.report, task, args.writer, args.attempt_id))
        directory = os.path.dirname(args.report)
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "brief.txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
    elif args.text_file is not None:
        with open(args.text_file, "r", encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = args.text

    question = None
    if args.resolve_key:
        try:
            with R.lock(R.run_dir(args.created_file) / "state.lock"):
                state, _ = R.load(R.run_dir(args.created_file), ledger["run_id"])
                state, events = A.scan(ledger, state, 0, observe_panes=False)
                R.commit(R.run_dir(args.created_file), state, events)
                try:
                    question = R.question(state, ledger.get("created", []), args.target, args.resolve_key)
                except ValueError as exc:
                    error("question_not_found", str(exc), exit_code=2)
        except R.RunIdentityMismatch as exc:
            error("run_identity_mismatch", str(exc), exit_code=2)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            error("local_state_failed", str(exc))

    # A ledger binds the attempt to its pane even if a later worker reuses a name.
    if selected:
        args.target = selected.get("pane_id") or args.target
    prior = C.run_herdr(["agent", "get", args.target], 30)
    prior_status = (((prior["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
    if prior["exit"] != 0 or prior_status is None:
        if C.error_code(prior) == "agent_not_found":
            error("invalid_target", "target agent does not exist; no prompt sent", exit_code=2)
        error("delivery_unconfirmed", "cannot establish prior agent status; no prompt sent", recoverable=True)
    if prior_status == "blocked":
        error("blocked", "agent was blocked before delivery; no prompt sent", recoverable=True)

    # A completed pane can stay done throughout a fast new attempt. Snapshot
    # disk evidence before sending, so old report/status files cannot confirm it.
    def evidence():
        if not args.report:
            return None
        return (C.read_status(args.report),
                os.stat(args.report).st_mtime_ns if os.path.isfile(args.report) else None)

    before = evidence()
    def fresh_evidence():
        after = evidence()
        return after is not None and after != before and (after[0] or after[1] is not None)

    prompts = 0
    # How close the brief came to its bound: bytes sent and the slowest prompt call.
    measure = {"brief_bytes": len(text.encode("utf-8")), "prompt_s": 0.0,
               "prompt_timeout_ms": args.prompt_timeout_ms}
    t0 = time.monotonic()
    def unconfirmed(message):
        # agent prompt succeeded. A missed working transition must not leave
        # the answered question open or invite the caller to send it twice.
        error("delivery_unconfirmed", message,
              recoverable=True)

    def delivered(confirmed_by=None):
        result = {"prompt_exit": 0, "wait_s": round(time.monotonic() - t0, 3), "prompts": prompts,
                  "prior_status": prior_status, **measure, **delivery.confirm()}
        if confirmed_by:
            result["confirmed_by"] = confirmed_by
        C.emit_result(VERB, result)

    for round_no in (1, 2):
        with C.stage("reprompt" if round_no > 1 else "prompt_send", round=round_no):
            sent = time.monotonic()
            prompt = send_prompt(args.target, text, args.prompt_timeout_ms)
            if prompt["exit"] == 0:
                # Persist before confirmation, another prompt, or stage tracing.
                delivery.accept(question, ledger, args, text)
            measure["prompt_s"] = max(measure["prompt_s"], round(time.monotonic() - sent, 3))
        prompts += 1
        if prompt["exit"] != 0:
            code = C.error_code(prompt)
            if code == "agent_blocked":
                error("blocked", f"prompt {round_no} rejected: {prompt['json']}", recoverable=True)
            if code == "agent_not_ready":
                error("agent_not_ready", f"agent has not reached interactive_ready: {prompt['json']}", recoverable=True)
            error("error", f"agent prompt failed: code={code} {prompt['json']}",
                  recoverable=code in ("timeout", "socket_error"), extra=measure)
        with C.stage("wait_working", round=round_no):
            waited = wait_working(args.target, args.timeout_ms)
        if waited["exit"] == 0 and "result" in waited["json"]:
            status = ((waited["json"]["result"].get("agent") or {}).get("agent_status"))
            if status == "working" or (status == "done" and prior_status != "done"):
                delivered()
        if fresh_evidence():
            delivered("attempt_files")
        # A timeout may miss a fast working -> done transition. Never repeat a
        # task unless a fresh observation says the worker can accept input.
        observed = C.run_herdr(["agent", "get", args.target], 30)
        status = (((observed["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
        if observed["exit"] == 0:
            if status == "blocked":
                error("blocked", "agent get observed blocked; no re-prompt sent", recoverable=True)
            if status == "working" or (status == "done" and prior_status != "done"):
                delivered("agent_get")
            if prior_status == "done":
                if status is not None and status != "done":
                    delivered("agent_get")
                unconfirmed("agent remains done from its prior turn; no re-prompt sent")
            if status in ("idle", "ready"):
                if round_no == 1:
                    continue
            else:
                unconfirmed(f"agent get observed {status!r}; no re-prompt sent")
        else:
            unconfirmed(f"agent get failed: code={C.error_code(observed)}; no re-prompt sent")
        if round_no == 2:
            error(
                "agent_prompt_stalled",
                f"no working state within {args.timeout_ms} ms after {prompts} prompts: code={C.error_code(waited)}",
                recoverable=True,
            )


if __name__ == "__main__":
    main()
