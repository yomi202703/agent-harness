#!/usr/bin/env python3
"""Submit a prompt and confirm the agent went `working`. Delivery, not completion.

`agent prompt` without `--wait`, then `agent wait --until working`. Prompt exit
0 alone is not delivery (18/18 delivered grok prompts on 0.7.5 still reported
idle). A `working` observation is not completion either; wait_report.py is.
"""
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
    return C.run_herdr(["agent", "wait", target, "--until", "working", "--timeout", str(timeout_ms)], timeout_ms / 1000 + 30)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="deliver.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--target", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text")
    group.add_argument("--text-file")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(argv)
    C.set_trace_path(None)
    C.begin()
    C.require_herdr_env()

    if args.text_file is not None:
        with open(args.text_file, "r", encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = args.text

    prompts = 0
    t0 = time.monotonic()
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
            C.emit_result(VERB, {"prompt_exit": 0, "wait_s": round(time.monotonic() - t0, 3), "prompts": prompts})
        if round_no == 2:
            C.emit_error(
                VERB,
                "agent_prompt_stalled",
                f"no working state within {args.timeout_ms} ms after {prompts} prompts: code={C.error_code(waited)}",
            )


if __name__ == "__main__":
    main()
