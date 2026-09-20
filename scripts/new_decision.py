#!/usr/bin/env python3
"""Allocate a decision unit or relation id and write the record, atomically.

Ids used to be allocated by reading the directory and adding one to the
highest suffix of today. That is a read-then-write race, and the window is
not milliseconds: a session reads the directory when it starts thinking and
writes the file when it finishes, hours later, by which time other sessions
have taken the numbers it saw free. The write was a plain redirect, so the
collision landed as a silent overwrite of somebody else's record, and an
append-only ledger has no way to notice that it lost an entry.

Both halves are fixed here. The id is taken from the clock at the moment of
writing, so there is no interval between deciding the name and using it, and
the file is created with O_EXCL, so a name that is already taken fails the
create instead of overwriting it. A second-granularity id collides only when
two sessions write inside the same second, and that case steps to the next
free second rather than clobbering.

Usage:

    python3 scripts/new_decision.py unit < body.md
    python3 scripts/new_decision.py relation < body.md

The body on stdin is the field list without the title line and without the
`id` field; both are written from the allocated id. The record is validated
before any file is created, so a defective body costs no id and leaves
nothing behind. The path of the new record is printed on stdout.
"""

from __future__ import annotations

import argparse
import errno
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_decision_records as checker

KINDS = {
    "unit": ("units", "d-ah-"),
    "relation": ("relations", "r-ah-"),
}

# How many seconds forward to step when the id of this second is taken. The
# bound exists so a directory that is somehow full of future-dated ids fails
# loudly rather than spinning; concurrent sessions need one or two steps.
MAX_STEPS = 120


def compose(record_id: str, body: str) -> str:
    """The full record text: title, id, then the body as written."""
    lines = [f"# {record_id}", "", f"- id: {record_id}"]
    text = body.strip("\n")
    if text:
        lines.extend(text.split("\n"))
    return "\n".join(lines) + "\n"


def validate(kind: str, record_id: str, text: str) -> list[str]:
    """Run the real validator over a throwaway tree holding only this record.

    A relation names unit ids that exist in the live tree and not in the
    throwaway one, so endpoint resolution is not checked here; the live
    validator run after the write is what settles that.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        units = root / "units"
        relations = root / "relations"
        units.mkdir()
        relations.mkdir()
        directory = units if kind == "unit" else relations
        (directory / f"{record_id}.md").write_text(text, encoding="utf-8")
        issues = checker.validate_tree(units, relations, staged_only=False)
    keep = []
    for issue in issues:
        message = issue.message
        if kind == "relation" and "does not resolve to an existing" in message:
            continue
        keep.append(f"{record_id}: {message}")
    return keep


def allocate(directory: Path, prefix: str, body: str, kind: str, now: datetime) -> Path:
    """Write the record under the first free second-stamped id from `now`."""
    last_error: list[str] = []
    for step in range(MAX_STEPS):
        stamp = now + timedelta(seconds=step)
        record_id = f"{prefix}{stamp:%Y%m%d-%H%M%S}"
        text = compose(record_id, body)
        problems = validate(kind, record_id, text)
        if problems:
            raise SystemExit(
                "record is not valid; no id was taken and nothing was written:\n"
                + "\n".join(f"  {line}" for line in problems)
            )
        path = directory / f"{record_id}.md"
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except OSError as error:
            if error.errno != errno.EEXIST:
                raise
            last_error = [f"{path} already exists"]
            continue
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        return path
    raise SystemExit(
        f"no free id within {MAX_STEPS}s of {now:%Y-%m-%d %H:%M:%S}: "
        + "; ".join(last_error)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted(KINDS), help="what to write")
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="decisions root holding units/ and relations/ "
        "(default: docs/decisions under the repo containing this script)",
    )
    args = parser.parse_args(argv)

    root = args.root or Path(__file__).resolve().parents[1] / "docs" / "decisions"
    subdir, prefix = KINDS[args.kind]
    directory = root / subdir
    if not directory.is_dir():
        raise SystemExit(f"{directory} does not exist")

    body = sys.stdin.read()
    if not body.strip():
        raise SystemExit("no record body on stdin; see --help")
    if "- id:" in body:
        raise SystemExit(
            "the body carries an 'id' field; the id is allocated here, "
            "so write the body without one"
        )

    path = allocate(directory, prefix, body, args.kind, datetime.now())
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
