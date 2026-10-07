#!/usr/bin/env python3
"""Apply reviewer completion through the existing queue script with v2 deadlines."""
import os
from round_adapter import load_tool
from run import invoke, StepError

if __name__ == "__main__":
    tool = load_tool(os.environ["GRILL_DONE_TOOL"], "grill_existing_done")
    def evaluate(command, cwd=tool.ROOT):
        timeout = float(os.environ["GRILL_ACCEPTANCE_SECONDS"])
        try:
            result = invoke(command, cwd=cwd, timeout=timeout, shell=True)
        except (StepError, OSError) as error:
            return "unevaluated", str(error)
        detail = f"exit {result.returncode}\n" + result.stdout + result.stderr
        return ("satisfied" if result.returncode == 0 else "open"), detail
    # evaluate's original default was bound at definition; retain the queue
    # script's reviewer gate and receipts, but capture the check's full output.
    tool.evaluate = evaluate
    raise SystemExit(tool.main())
