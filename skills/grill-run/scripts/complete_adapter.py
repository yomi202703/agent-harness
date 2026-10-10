#!/usr/bin/env python3
"""Apply reviewer completion through the existing queue script with v2 deadlines."""
import os
import sys
import traceback
from process_scope import invoke, StepError
from process_scope import adapter_scope
from round_adapter import load_tool

# An error inside this adapter or the queue script, as opposed to an acceptance
# outcome the queue script reports (d-ah-20261010-113044). run.py stops the unit
# on it instead of spending a round.
INTERNAL_EXIT = 70
INTERNAL_MARKER = "grill-complete-internal-error"
# The only acceptance outcomes, emitted only when this adapter's own evaluate
# returned that state and the queue script then reported it. run.py treats
# every other exit, any traceback included, as a machinery error; it never
# reads the output to decide.
ACCEPTANCE_OPEN_EXIT = 71
ACCEPTANCE_UNEVALUATED_EXIT = 72
# What the queue script returns after printing each outcome.
QUEUE_OUTCOME_EXITS = {"open": (1, ACCEPTANCE_OPEN_EXIT), "unevaluated": (2, ACCEPTANCE_UNEVALUATED_EXIT)}


def main():
    tool = load_tool(os.environ["GRILL_DONE_TOOL"], "grill_existing_done")
    outcomes = []
    def evaluate(command, cwd=tool.ROOT, *, timeout):
        # The controller is the sole acceptance watchdog. adapter_scope owns
        # the shell's group and closes it before watchdog termination completes.
        # An unknown keyword is a TypeError here, never silently accepted.
        bound = min(float(timeout), float(os.environ["GRILL_STEP_SECONDS"]))
        try:
            result = invoke(command, cwd=cwd, shell=True, timeout=bound)
        except StepError as error:
            outcomes.append("unevaluated")
            return "unevaluated", str(error)
        detail = f"exit {result.returncode}\n" + result.stdout + result.stderr
        outcomes.append("satisfied" if result.returncode == 0 else "open")
        return outcomes[-1], detail
    # evaluate's original default was bound at definition; retain the queue
    # script's reviewer gate and receipts, but capture the check's full output.
    tool.evaluate = evaluate
    with adapter_scope():
        code = tool.main()
    if code == 0:
        return 0
    expected, signal = QUEUE_OUTCOME_EXITS.get(outcomes[-1] if len(outcomes) == 1 else None, (None, None))
    # A refusal before or after the check, or an exit that disagrees with what
    # evaluate returned, is the queue script's error, not an outcome.
    return signal if code == expected else INTERNAL_EXIT


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        print(INTERNAL_MARKER, file=sys.stderr)
        raise SystemExit(INTERNAL_EXIT)
    raise SystemExit(code)
