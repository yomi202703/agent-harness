#!/usr/bin/env python3
"""Submit a prompt and confirm working or done. Delivery, not completion."""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

VERB = "deliver"
DEFAULT_TIMEOUT_MS = 15000
PROMPT_TIMEOUT_S = 30


def send_prompt(target: str, text: str) -> dict:
    return C.run_herdr(["agent", "prompt", target, text], PROMPT_TIMEOUT_S)


def wait_working(target: str, timeout_ms: int) -> dict:
    return C.run_herdr(["agent", "wait", target, "--until", "working", "--until", "done", "--timeout", str(timeout_ms)], timeout_ms / 1000 + 30)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="deliver.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--target", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text")
    group.add_argument("--text-file")
    group.add_argument("--task-file")
    parser.add_argument("--report")
    role = parser.add_mutually_exclusive_group()
    role.add_argument("--writer", action="store_true")
    role.add_argument("--reviewer", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--branch")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(argv)
    if args.reviewer and not all((args.base, args.branch, args.task_file, args.report)):
        parser.error("--reviewer requires --base, --branch, --task-file and --report")
    if not args.reviewer and (args.base is not None or args.branch is not None):
        parser.error("--base and --branch require --reviewer")
    C.set_trace_path(args.report if args.report and os.path.isabs(args.report) else None)
    C.begin()
    C.require_herdr_env()

    if args.task_file is not None and (not args.report or not os.path.isabs(args.report)):
        C.emit_error(VERB, "report_not_absolute", "--task-file requires --report ABS_PATH", exit_code=2)
    if args.task_file is None and (args.report is not None or args.writer or args.reviewer):
        parser.error("--report, --writer and --reviewer require --task-file")
    if args.task_file is not None:
        with open(args.task_file, "r", encoding="utf-8") as fh:
            task = fh.read()
            text = (C.compose_reviewer_brief(args.report, task, args.base, args.branch)
                    if args.reviewer else C.compose_brief(args.report, task, args.writer))
        directory = os.path.dirname(args.report)
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "brief.txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
    elif args.text_file is not None:
        with open(args.text_file, "r", encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = args.text

    prior = C.run_herdr(["agent", "get", args.target], 30)
    prior_status = (((prior["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
    if prior["exit"] != 0 or prior_status is None:
        C.emit_error(VERB, "delivery_unconfirmed", "cannot establish prior agent status; no prompt sent")
    if prior_status == "blocked":
        C.emit_error(VERB, "blocked", "agent was blocked before delivery; no prompt sent")

    prompts = 0
    t0 = time.monotonic()
    def delivered(confirmed_by=None):
        result = {"prompt_exit": 0, "wait_s": round(time.monotonic() - t0, 3), "prompts": prompts, "prior_status": prior_status}
        if confirmed_by:
            result["confirmed_by"] = confirmed_by
        C.emit_result(VERB, result)

    for round_no in (1, 2):
        with C.stage("reprompt" if round_no > 1 else "prompt_send", round=round_no):
            prompt = send_prompt(args.target, text)
        prompts += 1
        if prompt["exit"] != 0:
            code = C.error_code(prompt)
            if code == "agent_blocked":
                C.emit_error(VERB, "blocked", f"prompt rejected before any input was sent: {prompt['json']}")
            if code == "agent_not_ready":
                C.emit_error(VERB, "agent_not_ready", f"agent has not reached interactive_ready: {prompt['json']}")
            C.emit_error(VERB, "error", f"agent prompt failed: code={code} {prompt['json']}")
        with C.stage("wait_working", round=round_no):
            waited = wait_working(args.target, args.timeout_ms)
        if waited["exit"] == 0 and "result" in waited["json"]:
            status = ((waited["json"]["result"].get("agent") or {}).get("agent_status"))
            if status == "working" or (status == "done" and prior_status != "done"):
                delivered()
        # A timeout may miss a fast working -> done transition. Never repeat a
        # task unless a fresh observation says the worker can accept input.
        observed = C.run_herdr(["agent", "get", args.target], 30)
        status = (((observed["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
        if observed["exit"] == 0:
            if status == "blocked":
                C.emit_error(VERB, "blocked", "agent get observed blocked; no re-prompt sent")
            if status == "working" or (status == "done" and prior_status != "done"):
                delivered("agent_get")
            if prior_status == "done":
                if status is not None and status != "done":
                    delivered("agent_get")
                C.emit_error(VERB, "delivery_unconfirmed", "agent remains done from its prior turn; no re-prompt sent")
            if status in ("idle", "ready"):
                if round_no == 1:
                    continue
            else:
                C.emit_error(VERB, "delivery_unconfirmed", f"agent get observed {status!r}; no re-prompt sent")
        else:
            C.emit_error(VERB, "delivery_unconfirmed", f"agent get failed: code={C.error_code(observed)}; no re-prompt sent")
        if round_no == 2:
            C.emit_error(
                VERB,
                "agent_prompt_stalled",
                f"no working state within {args.timeout_ms} ms after {prompts} prompts: code={C.error_code(waited)}",
            )


if __name__ == "__main__":
    main()
