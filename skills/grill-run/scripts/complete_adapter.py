#!/usr/bin/env python3
"""Apply reviewer completion through the existing queue script with v2 deadlines."""
import os
from process_scope import invoke, StepError
from process_scope import adapter_scope
from round_adapter import load_tool

if __name__ == "__main__":
    tool = load_tool(os.environ["GRILL_DONE_TOOL"], "grill_existing_done")
    def evaluate(command, cwd=tool.ROOT):
        # The controller is the sole acceptance watchdog. adapter_scope owns
        # the shell's group and closes it before watchdog termination completes.
        try:
            result = invoke(command, cwd=cwd, shell=True, timeout=float(os.environ["GRILL_STEP_SECONDS"]))
        except StepError as error:
            return "unevaluated", str(error)
        detail = f"exit {result.returncode}\n" + result.stdout + result.stderr
        return ("satisfied" if result.returncode == 0 else "open"), detail
    # evaluate's original default was bound at definition; retain the queue
    # script's reviewer gate and receipts, but capture the check's full output.
    tool.evaluate = evaluate
    with adapter_scope():
        raise SystemExit(tool.main())
