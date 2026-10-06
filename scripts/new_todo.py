#!/usr/bin/env python3
"""Allocate a TODO row id and append the row, or backfill ids onto a queue.

A row id is t-ah-YYYYMMDD-HHMMSS (d-ah-20261006-210203, replaced by
d-ah-20261007-021526), taken from the clock
at the moment of writing, for the reason `new_decision.py` gives for decision
ids: an id read now and used later is a race. Two worktrees of one repository
each have their own queue file and meet only at merge, so inside git the id is
first claimed in `<git common dir>/todo-ids` with O_EXCL, which every worktree
shares, and a taken second steps to the next one. Outside git there is no
second worktree and the claim is skipped. An id already in the queue is taken
as well, whatever the claim directory says.

Usage, from anywhere:

    python3 scripts/new_todo.py add [--queue docs/TODO.jsonl] < row.json
    python3 scripts/new_todo.py backfill [--queue docs/TODO.jsonl]

`add` reads one JSON object without an `id` on stdin, refuses a queue with no
policy file beside it (there an id is an unexpected key), puts the allocated id
first, validates the queue as it would stand with the row appended (policy
included, so a row with no `decision` is refused where the policy requires
one), and appends it. A refused row costs nothing but the claimed second. The
id is printed on stdout.

`backfill` is the one-time step that turns the policy on: it gives every
id-less row an id whose timestamp is the commit that first added that row (the
earliest commit whose queue holds the row's body), stepping forward past a
second another row already took, and writes `TODO.policy.json` beside the
queue listing exactly those ids as grandfathered. A row no commit holds yet
takes the current time. It refuses to run where a policy file already exists,
because the grandfathered list is fixed once written.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_todo

PREFIX = "t-ah-"
CLAIMS = "todo-ids"
# A queue somehow full of future-dated ids fails loudly rather than spinning;
# concurrent sessions need one or two steps.
MAX_STEPS = 120


def claim_dir(directory: Path) -> Path | None:
    """Where row ids are claimed across worktrees: `<git common dir>/todo-ids`.

    Mirrors `new_decision.claim_dir`, which names its own directory. None
    outside git.
    """
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "rev-parse", "--git-common-dir"),
            capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    claims = Path(directory, done.stdout.strip()).resolve() / CLAIMS
    claims.mkdir(exist_ok=True)
    return claims


def row_id(stamp: datetime) -> str:
    return f"{PREFIX}{stamp:%Y%m%d-%H%M%S}"


def claim(claims: Path | None, taken: set[str], start: datetime) -> str:
    """The first id from `start` that is neither in `taken` nor claimed."""
    for step in range(MAX_STEPS):
        candidate = row_id(start + timedelta(seconds=step))
        if candidate in taken:
            continue
        if claims is not None:
            try:
                os.close(os.open(claims / candidate,
                                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                continue
        return candidate
    raise SystemExit(
        f"no free id within {MAX_STEPS}s of {start:%Y-%m-%d %H:%M:%S}")


def queue_ids(text: str) -> set[str]:
    return set(check_todo._rows_by_id(text))


def compose(row_id_value: str, row: dict) -> str:
    """The row as one line, the id first."""
    return json.dumps({"id": row_id_value, **row}, ensure_ascii=False)


def add(queue: Path, row: object, now: datetime) -> str:
    """Append `row` under a freshly claimed id; return the id."""
    if not isinstance(row, dict):
        raise SystemExit("the row on stdin must be a JSON object")
    if "id" in row:
        raise SystemExit(
            "the row carries an 'id'; the id is allocated here, so write the "
            "row without one")
    text = queue.read_text(encoding="utf-8") if queue.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    policy, problem = check_todo.load_policy(queue.parent)
    if problem is not None:
        raise SystemExit(problem)
    if policy is None:
        # Without a policy check_todo.py refuses an id as an unexpected key, so
        # a row written here would break the queue it was added to.
        raise SystemExit(
            f"no {check_todo.POLICY_NAME} beside {queue}; rows carry ids only "
            "where a policy enables them, and `backfill` writes the first one")
    new_id = claim(claim_dir(queue.parent), queue_ids(text), now)
    line = compose(new_id, row)
    result = check_todo.check_text(queue, text + line + "\n", policy)
    if result.violations:
        raise SystemExit(
            "the row is not valid; nothing was written:\n"
            + "\n".join(f"  {message}" for message in result.violations))
    needs_newline = queue.exists() and not queue.read_bytes().endswith(b"\n") \
        and queue.stat().st_size > 0
    with queue.open("a", encoding="utf-8") as stream:
        stream.write(("\n" if needs_newline else "") + line + "\n")
    return new_id


def first_added(queue: Path, line: str, row: dict) -> datetime | None:
    """The commit time of the earliest commit whose queue holds this row.

    The row is found by its body as written in the line, so a later change of
    its p does not move its birth; the whole line is the fallback for a body
    that cannot be located in the raw text.
    """
    needles = []
    body = row.get("body")
    if isinstance(body, str):
        for ascii_only in (True, False):
            encoded = json.dumps(body, ensure_ascii=ascii_only)
            if encoded in line and encoded not in needles:
                needles.append(encoded)
    needles.append(line)
    for needle in needles:
        try:
            done = subprocess.run(
                ("git", "-C", str(queue.parent), "log", "--reverse",
                 "--format=%ct", "-S", needle, "--", queue.name),
                capture_output=True, text=True, check=False)
        except OSError:
            return None
        if done.returncode != 0:
            return None
        stamps = done.stdout.split()
        if stamps:
            return datetime.fromtimestamp(int(stamps[0]))
    return None


def backfill(queue: Path, now: datetime) -> list[str]:
    """Give every id-less row an id and write the policy; return the new ids."""
    policy_path = queue.parent / check_todo.POLICY_NAME
    if policy_path.exists():
        raise SystemExit(
            f"{policy_path} already exists; the grandfathered list is fixed "
            "once written, so backfill runs only where there is none")
    text = queue.read_text(encoding="utf-8")
    lines = text.splitlines()
    rows = []
    for number, line in enumerate(lines, start=1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit(f"{queue}:{number}: invalid JSON ({error.msg})")
        if not isinstance(row, dict):
            raise SystemExit(f"{queue}:{number}: row must be a JSON object")
        rows.append(row)
    taken = queue_ids(text)
    claims = claim_dir(queue.parent)
    out: list[str] = []
    new_ids: list[str] = []
    for line, row in zip(lines, rows):
        if "id" in row:
            out.append(line)
            continue
        born = first_added(queue, line, row) or now
        new_id = claim(claims, taken, born)
        taken.add(new_id)
        new_ids.append(new_id)
        # Spliced, not re-serialised, so the rest of the line stays byte for byte.
        out.append(f'{{"id": {json.dumps(new_id)}, {line.lstrip()[1:].lstrip()}'
                   if line.lstrip() != "{}" else compose(new_id, {}))
    new_text = "".join(f"{line}\n" for line in out)
    policy_text = json.dumps({"grandfathered": sorted(new_ids)}, indent=2) + "\n"
    policy, problem = check_todo.parse_policy(policy_path, policy_text)
    if problem is not None:
        raise SystemExit(problem)
    result = check_todo.check_text(queue, new_text, policy)
    if result.violations:
        raise SystemExit(
            "the backfilled queue would not validate; nothing was written:\n"
            + "\n".join(f"  {message}" for message in result.violations))
    _replace(queue, new_text)
    _replace(policy_path, policy_text)
    return new_ids


def _replace(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("add", "backfill"))
    parser.add_argument("--queue", type=Path, default=Path("docs/TODO.jsonl"),
                        help="the queue file (default: docs/TODO.jsonl)")
    args = parser.parse_args(argv)
    queue = args.queue.resolve()
    if args.mode == "add":
        try:
            row = json.loads(sys.stdin.read())
        except json.JSONDecodeError as error:
            raise SystemExit(f"stdin is not one JSON object ({error.msg})")
        print(add(queue, row, datetime.now()))
        return 0
    if not queue.is_file():
        raise SystemExit(f"{queue} does not exist")
    for new_id in backfill(queue, datetime.now()):
        print(new_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
