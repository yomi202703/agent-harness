#!/usr/bin/env python3
"""Apply reviewer completion through the existing queue script with v2 deadlines."""
import os
import signal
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
# The only acceptance outcomes. classify() alone produces them, only from the
# single outcome this adapter's own evaluate recorded, and only when the queue
# script then returned normally with the matching status. run.py treats every
# other exit, any traceback included, as a machinery error; it never reads the
# output to decide.
ACCEPTANCE_OPEN_EXIT = 71
ACCEPTANCE_UNEVALUATED_EXIT = 72
# adapter_scope's SIGTERM unwind, reported as a signal death would be.
TERMINATED_EXIT = 128 + signal.SIGTERM
# What the queue script returns after each recorded outcome, and what this
# adapter then exits with.
OUTCOMES = {"satisfied": (0, 0), "open": (1, ACCEPTANCE_OPEN_EXIT),
            "unevaluated": (2, ACCEPTANCE_UNEVALUATED_EXIT)}
EXITS = {0, INTERNAL_EXIT, ACCEPTANCE_OPEN_EXIT, ACCEPTANCE_UNEVALUATED_EXIT, TERMINATED_EXIT}


def classify(outcomes, code):
    """Map the recorded evaluations and the queue script's return to an exit.

    The queue script's status is never passed through: it only confirms or
    contradicts what evaluate recorded. No evaluation permits only success
    (a row without acceptance); more than one, or a failed one, is an error.
    """
    if type(code) is not int:
        return INTERNAL_EXIT
    if not outcomes:
        return 0 if code == 0 else INTERNAL_EXIT
    if len(outcomes) != 1 or outcomes[0] not in OUTCOMES:
        return INTERNAL_EXIT
    expected, status = OUTCOMES[outcomes[0]]
    return status if code == expected else INTERNAL_EXIT


def internal_error(message):
    traceback.print_exc()
    print(message, file=sys.stderr)
    print(INTERNAL_MARKER, file=sys.stderr)
    return INTERNAL_EXIT


def main():
    tool = load_tool(os.environ["GRILL_DONE_TOOL"], "grill_existing_done")
    outcomes = []
    def check(command, cwd, timeout):
        # The controller is the sole acceptance watchdog. adapter_scope owns
        # the shell's group and closes it before watchdog termination completes.
        bound = min(float(timeout), float(os.environ["GRILL_STEP_SECONDS"]))
        try:
            result = invoke(command, cwd=cwd, shell=True, timeout=bound)
        except StepError as error:
            return "unevaluated", str(error)
        detail = f"exit {result.returncode}\n" + result.stdout + result.stderr
        return "satisfied" if result.returncode == 0 else "open", detail
    def evaluate(command, cwd=tool.ROOT, *, timeout):
        # The explicit signature is the interface (d-ah-20261010-113044): an
        # unknown or missing keyword is a TypeError raised before this body
        # runs, so that call is never recorded; unswallowed, it reaches
        # internal_error. The body latches "error" first and replaces it with
        # the state only when the check returns; any BaseException escaping
        # the body after that, even a KeyboardInterrupt on the return line,
        # restores "error". Only a normal return leaves the recorded state.
        outcomes.append("error")
        slot = len(outcomes) - 1
        try:
            state, detail = check(command, cwd, timeout)
            outcomes[slot] = state
            return state, detail
        except BaseException:
            outcomes[slot] = "error"
            raise
    # evaluate's original default was bound at definition; retain the queue
    # script's reviewer gate and receipts, but capture the check's full output.
    tool.evaluate = evaluate
    with adapter_scope() as scope:
        try:
            code = tool.main()
        except BaseException as error:
            # SystemExit of any code is the queue script's own exit, never an
            # outcome; only adapter_scope's SIGTERM unwind is reported as such.
            if scope.terminated is not None:
                return TERMINATED_EXIT
            return internal_error(f"queue script raised {type(error).__name__}: {error!r}")
    if scope.terminated is not None:
        return TERMINATED_EXIT
    return classify(outcomes, code)


if __name__ == "__main__":
    # The adapter's one exit point; see EXITS. It classifies only what the
    # queue script lets it see. Out of reach: a queue script that ends the
    # process itself (os._exit), and one that swallows an exception and then
    # returns a status consistent with the recorded evaluations, whatever
    # raised it: a binding TypeError, an interpreter hook it installed
    # (settrace, setprofile, sys.monitoring), or a signal after evaluate
    # returned. What the adapter observes then is identical to a genuine
    # outcome. The shipped scripts/run_todo_done.py catches no BaseException
    # around or after evaluate; its one catch there, (SystemExit, OSError,
    # ValueError) around the status write, returns 2 on either path that
    # reaches it: after a "satisfied" record, which 2 contradicts, and for a
    # row without acceptance, with no evaluation recorded, where only 0 is
    # permitted. Each exits 70 (d-ah-20261010-113044).
    try:
        code = main()
    except BaseException as error:
        code = internal_error(f"completion adapter raised {type(error).__name__}: {error!r}")
    raise SystemExit(code if type(code) is int and code in EXITS else INTERNAL_EXIT)
