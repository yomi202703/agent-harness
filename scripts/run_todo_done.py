#!/usr/bin/env python3
"""Report legacy done/v2 acceptance checks; apply a reviewer's v2 completion.

Default and --exit-on-satisfied are read-only audits. --reviewer-ok ROW
is the reviewer's explicit declaration: run that row's optional acceptance,
then retain the row and set status done through the queue writer. It names
one row per run; naming it twice refuses before any acceptance runs. A passing
check alone never completes a row. No red-first check is required.
Audits allow 60 seconds per row and report timed-out v2 acceptance as SLOW;
reviewer completion gives acceptance the full 10-minute deadline.
A command runs in its own session; past its deadline the whole process
group is terminated, then killed, so the deadline holds and no descendant
outlives it.

Finished rows leave the queue by whole vine (d-ah-20261013-122756). A vine is
a connected group of rows: two rows are joined when one names the other in
`depends_on` or `origin`, or when both name the same `decision`. A vine whose
every row is done or dropped is swept: its rows move, byte for byte and in
queue order, to the end of TODO.done.jsonl beside the queue, through
new_todo.move. A reviewer completion sweeps every such vine at its end, so the
move lands in the commit that records the completion, but only on branch
main: a row is done on main only once its lane has landed, so a lane's queue
is never swept. --sweep sweeps without completing a row, on main alone;
--sweep --dry-run only prints the vines and changes nothing, on any branch.
A dependency on a swept row resolves in TODO.done.jsonl.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import shlex
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_todo
import new_todo

ROOT = Path(__file__).resolve().parents[1]
MAIN_BRANCH = "main"  # d-ah-20261013-122756: swept only once done on main
TIMEOUT_S = 60
ACCEPTANCE_TIMEOUT_S = 600  # d-ah-20261007-022108
KILL_GRACE_S = 5  # between SIGTERM to the group and SIGKILL


def rows_of(path: Path) -> list[dict]:
    out = []
    for line in check_todo.read_utf8(path).splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def end_group(process: subprocess.Popen, grace: float) -> None:
    """Terminate the process group led by process, then kill what remains."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        process.poll()  # reap the leader so it no longer counts as a member
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            break
        except PermissionError:  # a member we may not signal; still present
            pass
        time.sleep(0.05)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    process.wait()


def run_in_group(command: str, *, cwd: Path, timeout: float):
    """Run command through the shell in a new session, bounded by timeout.

    Output is captured as subprocess.run(capture_output=True) captures it,
    so the command has answered only when every holder of its output has
    closed it and the shell has exited. Past the deadline the group is
    ended and the pipes are closed unread rather than drained, since a
    holder outside the group could keep them open forever. Raises
    subprocess.TimeoutExpired once the group has been ended.
    """
    # Under a non-live `todo_v3.py acceptance` run by harness/verify/run.sh in
    # this checkout, the Spec's command goes through the fingerprinting runner
    # so an unchanged result may be reused. Every other caller (done-runs,
    # audits) cannot prove outside state unchanged and runs the command itself.
    nested = os.environ.get("HARNESS_VERIFY_NESTED")
    receipt = None
    argv = command
    if nested and Path(nested).resolve() == cwd.resolve():
        handle, receipt = tempfile.mkstemp(prefix="done-receipt-", suffix=".json")
        os.close(handle)
        argv = ["bash", str(ROOT / "harness" / "verify" / "run.sh"), "--out",
                receipt, "--", "/bin/sh", "-c", command]
    try:
        process = subprocess.Popen(
            argv, shell=receipt is None, cwd=cwd, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except BaseException:
            end_group(process, KILL_GRACE_S)
            process.stdout.close()
            process.stderr.close()
            raise
    finally:
        if receipt is not None:
            Path(receipt).unlink(missing_ok=True)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def evaluate(done: str, cwd: Path = ROOT, timeout: float = TIMEOUT_S):
    """Return (state, detail): satisfied, open, timed_out or unevaluated."""
    try:
        completed = run_in_group(done, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timed_out", f"no answer in {timeout}s"
    except OSError as error:
        return "unevaluated", str(error)
    return ("satisfied" if completed.returncode == 0 else "open",
            f"exit {completed.returncode}")


def queue_root(path: Path) -> Path:
    return path.resolve().parent.parent if path.resolve().parent.name == "docs" else ROOT


def report(path: Path, file=None) -> tuple[int, int]:
    """Print one line per row. Returns (satisfied, unevaluated) counts."""
    file = file or sys.stdout
    import todo_v3
    if todo_v3.v3_queue(path):
        rows, _ = todo_v3.load(todo_v3.queue_root(path), path)
        satisfied = unevaluated = 0
        for row in rows:
            if row["status"] != "open":
                continue
            try:
                command = todo_v3.acceptance_command(todo_v3.queue_root(path), row)
            except (ValueError, OSError) as error:
                state, detail = "unevaluated", str(error)
            else:
                # Through evaluate, so only the runner's own deadline reads as
                # SLOW; a command that itself exits 124 is an open check.
                state, detail = evaluate(command, cwd=todo_v3.queue_root(path), timeout=TIMEOUT_S)
            if state == "unevaluated":
                unevaluated += 1
                print(f"UNEVALUATED {row['id']}: {detail}", file=file)
            elif state == "satisfied":
                satisfied += 1
                print(f"CANDIDATE {row['id']} {row['spec']}: acceptance passed; owner landing and reconciliation pending", file=file)
            elif state == "timed_out":
                print(f"SLOW {row['id']}: {detail}", file=file)
        print(f"TODO-CANDIDATES {satisfied}; acceptance alone never completes a v3 row", file=file)
        return satisfied, unevaluated
    satisfied = unevaluated = 0
    for index, row in enumerate(rows_of(path), start=1):
        command = row.get("acceptance") if "status" in row else row["done"]
        if "status" in row and row["status"] != "open":
            continue
        if command is None:
            continue
        cwd = queue_root(path) if "status" in row else ROOT
        state, detail = evaluate(command, cwd=cwd, timeout=TIMEOUT_S)
        # The line number moves when a row above is removed; an id, where the
        # queue's policy gives rows one, does not.
        label = f"row {index} {row['id']}" if "id" in row else f"row {index}"
        if state == "timed_out":
            if "status" in row:
                print(f"SLOW {label} p{row['p']} ({detail}; "
                      f"reviewer completion checks acceptance): {command}", file=file)
                continue
            state = "unevaluated"
        if state == "satisfied":
            satisfied += 1
            print(f"SATISFIED {label} p{row['p']}: {command}", file=file)
        elif state == "unevaluated":
            unevaluated += 1
            print(f"UNEVALUATED {label} p{row['p']} ({detail}): {command}",
                  file=file)
    print(f"TODO-DONE {satisfied} satisfied, {unevaluated} unevaluated, "
          f"of {len(rows_of(path))} rows", file=file)
    return satisfied, unevaluated


def unmet_dependencies(path: Path, rows: list[dict], entries: list[str]) -> list[str]:
    """Each `depends_on` entry not yet met, with why. A row id is met once
    that row is done; a `lane:<name>` entry by check_todo.py's own lane rule,
    judged in the repository holding the queue (d-ah-20261011-135836)."""
    lanes = check_todo.Lanes(path.resolve().parent)
    rows = [*rows, *check_todo._rows_by_id(check_todo.read_done(path)).values()]
    unmet = []
    for entry in entries:
        name = check_todo.lane_name(entry)
        if name is not None:
            why = lanes.unmet(name)
            if why is not None:
                unmet.append(f"{entry} (lane not merged and not closed: {why})")
            continue
        status = next((other.get("status") for other in rows
                       if other.get("id") == entry), None)
        if status != "done":
            state = "not in either file" if status is None else status
            unmet.append(f"{entry} (unfinished row: {state})")
    return unmet


def vines(text: str, done_text: str = "") -> list[list[str]]:
    return check_todo.vines(text, done_text)


def on_main(path: Path) -> bool:
    """True when the repository holding the queue has branch main checked
    out; outside git, or detached, it is not."""
    return check_todo._git_line(path.resolve().parent, "symbolic-ref", "-q", "--short",
                                "HEAD") == MAIN_BRANCH


def sweep(path: Path, *, dry_run: bool = False, file=None) -> int:
    """Move every finished vine to TODO.done.jsonl, or with dry_run print
    every vine. Returns the number of rows moved, or that would be."""
    file = file or sys.stdout
    before = check_todo.read_utf8(path)
    if check_todo.queue_shape(before) != "v2":
        return 0
    rows = check_todo._rows_by_id(before)
    groups = vines(before, check_todo.read_done(path))
    moving: set[str] = set()
    for vine in groups:
        held = [row_id for row_id in vine
                if rows[row_id].get("status") not in check_todo.TERMINAL]
        if not held:
            moving.update(vine)
        if dry_run:
            state = "SWEEP" if not held else f"HELD by {len(held)} unfinished"
            print(f"VINE {len(vine)} rows {state}: {' '.join(vine)}", file=file)
    lines = [line for line in before.splitlines()
             if check_todo._rows_by_id(line).keys() & moving]
    finished = sum(1 for vine in groups if moving.issuperset(vine))
    print(f"VINES {len(groups)}, {finished} finished, {len(lines)} rows "
          f"{'to move' if dry_run else 'moved'} to {check_todo.DONE_NAME}", file=file)
    if lines and not dry_run:
        new_todo.move(path, before, lines)
    return len(lines)


def complete(path: Path, row_id: str) -> int:
    """Apply reviewer ok only when the optional command passes."""
    import todo_v3
    if todo_v3.v3_queue(path):
        try:
            root = todo_v3.queue_root(path)
            rows, _ = todo_v3.load(root, path)
            row = next((r for r in rows if r["id"] == row_id), None)
            if row is None or row["status"] != "open":
                raise todo_v3.V3Error(f"{row_id} is not open")
            # Every dependency is a row of the state records (validate_rows),
            # so it is judged there; the old shared files are read by no tool.
            status = {r["id"]: r["status"] for r in rows}
            if any(status.get(dep) != "done" for dep in row["depends_on"]):
                raise todo_v3.V3Error(f"{row_id} has unfinished dependencies")
            # Through evaluate, so callers classify a failed or unrun
            # acceptance as v2 does.
            # Use the same adapter as dispatch/farm so Spec notes checks and
            # bounded acceptance cannot be bypassed by reviewer completion.
            command = shlex.join([sys.executable, str(Path(todo_v3.__file__)),
                                  "acceptance", "--root", str(root), "--row", row_id])
            state, detail = evaluate(command, cwd=root,
                                     timeout=ACCEPTANCE_TIMEOUT_S)
            if state != "satisfied":
                print(f"{path}: {row_id} acceptance {state}: {detail}", file=sys.stderr)
                return 2 if state in {"unevaluated", "timed_out"} else 1
            print(f"READY_TO_LAND {row_id}: acceptance passed; only the owner may land; "
                  "todo_v3.py reconcile records the post-landing outcome")
            return 0
        except (ValueError, OSError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            return 1
    before = check_todo.read_utf8(path)
    rows = rows_of(path)
    matches = [row for row in rows if row.get("id") == row_id]
    if len(matches) != 1 or "status" not in matches[0]:
        print(f"{path}: reviewer completion requires one v2 row {row_id}", file=sys.stderr)
        return 2
    row = matches[0]
    if row["status"] != "open":
        print(f"{path}: {row_id} is {row['status']}, not open", file=sys.stderr)
        return 2
    unmet = unmet_dependencies(path, rows, row.get("depends_on", []))
    if unmet:
        print(f"{path}: {row_id} has unfinished dependencies: {'; '.join(unmet)}",
              file=sys.stderr)
        return 2
    if "acceptance" in row:
        state, detail = evaluate(row["acceptance"], cwd=queue_root(path),
                                 timeout=ACCEPTANCE_TIMEOUT_S)
        if state != "satisfied":
            print(f"{path}: {row_id} acceptance {state}: {detail}", file=sys.stderr)
            return 2 if state in {"unevaluated", "timed_out"} else 1
    if check_todo.read_utf8(path) != before:
        print(f"{path}: queue changed during acceptance; reviewer ok was not applied", file=sys.stderr)
        return 2
    try:
        new_todo.update(path, row_id, {"status": "done"}, reviewer_ok=True)
    except (SystemExit, OSError, ValueError) as error:
        print(f"{path}: {error}", file=sys.stderr)
        return 2
    print(f"DONE {row_id}: reviewer ok and acceptance passed or absent")
    if not on_main(path):
        return 0
    try:
        sweep(path)
    except (SystemExit, OSError, ValueError) as error:
        print(f"{path}: {row_id} is done but its vine was not swept: {error}; "
              "run --sweep once the cause is fixed", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="the TODO.jsonl to run")
    parser.add_argument(
        "--exit-on-satisfied", action="store_true",
        help="exit 1 when a row's done is already true, for a caller that "
             "wants the queue's staleness to fail something")
    parser.add_argument("--reviewer-ok", metavar="ROW", action="append",
                        help="apply the reviewer's ok after optional acceptance "
                             "passes; one row per run")
    parser.add_argument("--sweep", action="store_true",
                        help="move every finished vine to TODO.done.jsonl without "
                             "completing a row; on branch main only")
    parser.add_argument("--dry-run", action="store_true",
                        help="with --sweep: print every vine and what would move; "
                             "write nothing")
    args = parser.parse_args(argv)
    if args.dry_run and not args.sweep:
        parser.error("--dry-run belongs to --sweep")
    if args.sweep and (args.reviewer_ok or args.exit_on_satisfied):
        parser.error("--sweep runs alone")
    path = Path(args.path)
    import todo_v3
    if todo_v3.v3_queue(path):
        # A v3 repository's rows are its state records; the path only
        # locates the repository, and its old queue file is read by no tool.
        try:
            todo_v3.load(todo_v3.queue_root(path))
        except (ValueError, OSError) as error:
            print(f"refusing to run: {error}", file=sys.stderr)
            return 2
        if args.sweep:
            return 0  # v3 never sweeps rows
        validation = None
    else:
        # The working file is what runs here, so it is what is validated; the
        # staged view is the commit's business, not this command's.
        validation = check_todo.check_file(path, staged=False)
    if validation is not None and validation.returncode:
        for message in (*validation.errors, *validation.violations):
            print(message, file=sys.stderr)
        print(f"refusing to run: {path} does not pass check_todo.py, and this "
              f"command only runs what that validator approved", file=sys.stderr)
        return 2
    if args.reviewer_ok and len(args.reviewer_ok) > 1:
        # One row per run: each completion is its own acceptance and its own
        # sweep, and a later row's failure must not leave an earlier one half
        # applied (t-ah-20261013-211010).
        print(f"refusing to run: --reviewer-ok names {len(args.reviewer_ok)} rows "
              f"({' '.join(args.reviewer_ok)}); nothing was run or written", file=sys.stderr)
        print(f"NEXT: run one row at a time: {' ; '.join(f'run_todo_done.py {path} --reviewer-ok {row}' for row in args.reviewer_ok)}",
              file=sys.stderr)
        return 2
    if args.reviewer_ok:
        return complete(path, args.reviewer_ok[0])
    if args.sweep:
        if not args.dry_run and not on_main(path):
            print(f"refusing to sweep: {path} is not on branch {MAIN_BRANCH}, and a "
                  "vine is swept only once its rows are done on main", file=sys.stderr)
            return 2
        try:
            sweep(path, dry_run=args.dry_run)
        except (SystemExit, OSError, ValueError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            return 2
        return 0
    satisfied, unevaluated = report(path)
    if unevaluated:
        return 2
    if satisfied and args.exit_on_satisfied:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
