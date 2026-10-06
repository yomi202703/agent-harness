#!/usr/bin/env python3
"""Run every queue row's ``done`` command and report which rows are satisfied.

Usage:
    python3 scripts/run_todo_done.py PATH [--exit-on-satisfied]

``check_todo.py`` validates ``done`` as data and never executes it.  That
promise is kept: this is a separate command, and it refuses to run anything
until ``check_todo`` passes over the same file, so what runs here is only what
the validator already approved -- one of four openers (``test ``, ``[ ``,
``grep -q ``, ``python3 ``) and no ``;``, ``&&``, ``||``, ``$(``, backtick or
newline.  It executes commands written in this repository, which is the same
trust ``scripts/check.py`` already extends to the route it runs.

Why it exists.  A ``done`` needle is the one executable claim in the governance
layer -- a decision record's ``confirmation`` is prose for a reader and cannot
be run (d-ah-20261001-210308) -- and nothing ran these either.  Measured
2026-10-01 over n=26 open rows, the first time they had all been run: 2 were
already satisfied.  One was real, TDF having adopted the docops gate in another
session, and one was a needle that went true on an unrelated mention of a
version string while its work sat undone.  Neither was going to be noticed by
reading the queue, because a row reads the same whether or not its needle still
means what it meant.

Exit codes.  0 when every row was evaluated, whatever the answers; 1 with
``--exit-on-satisfied`` when at least one row is satisfied; 2 when the file
could not be read or validated, or when a row's command could not be evaluated
at all.  A ``done`` that exits nonzero is the ORDINARY case -- the work is not
finished -- and is never an error.  A timeout or an OSError is a different
thing from an answer and is reported as ``UNEVALUATED``, never as open: a check
that could not run has not said no.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_todo

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_S = 60


def rows_of(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def evaluate(done: str, cwd: Path = ROOT, timeout: int = TIMEOUT_S):
    """Return (state, detail) where state is 'satisfied', 'open' or 'unevaluated'."""
    try:
        completed = subprocess.run(
            done, shell=True, cwd=cwd, capture_output=True, text=True,
            timeout=timeout)
    except subprocess.TimeoutExpired:
        return "unevaluated", f"no answer in {timeout}s"
    except OSError as error:
        return "unevaluated", str(error)
    return ("satisfied" if completed.returncode == 0 else "open",
            f"exit {completed.returncode}")


def report(path: Path, file=None) -> tuple[int, int]:
    """Print one line per row. Returns (satisfied, unevaluated) counts."""
    file = file or sys.stdout
    satisfied = unevaluated = 0
    for index, row in enumerate(rows_of(path), start=1):
        state, detail = evaluate(row["done"])
        # The line number moves when a row above is removed; an id, where the
        # queue's policy gives rows one, does not.
        label = f"row {index} {row['id']}" if "id" in row else f"row {index}"
        if state == "satisfied":
            satisfied += 1
            print(f"SATISFIED {label} p{row['p']}: {row['done']}", file=file)
        elif state == "unevaluated":
            unevaluated += 1
            print(f"UNEVALUATED {label} p{row['p']} ({detail}): {row['done']}",
                  file=file)
    print(f"TODO-DONE {satisfied} satisfied, {unevaluated} unevaluated, "
          f"of {len(rows_of(path))} rows", file=file)
    return satisfied, unevaluated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="the TODO.jsonl to run")
    parser.add_argument(
        "--exit-on-satisfied", action="store_true",
        help="exit 1 when a row's done is already true, for a caller that "
             "wants the queue's staleness to fail something")
    args = parser.parse_args(argv)
    path = Path(args.path)
    # The working file is what runs here, so it is what is validated; the
    # staged view is the commit's business, not this command's.
    validation = check_todo.check_file(path, staged=False)
    if validation.returncode:
        for message in (*validation.errors, *validation.violations):
            print(message, file=sys.stderr)
        print(f"refusing to run: {path} does not pass check_todo.py, and this "
              f"command only runs what that validator approved", file=sys.stderr)
        return 2
    satisfied, unevaluated = report(path)
    if unevaluated:
        return 2
    if satisfied and args.exit_on_satisfied:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
