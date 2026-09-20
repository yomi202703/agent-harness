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

Usage, from anywhere inside a repository that keeps a unit-form ledger:

    python3 scripts/new_decision.py unit < body.md
    python3 scripts/new_decision.py relation < body.md

The body on stdin is the field list without the title line and without the
`id` field; both are written from the allocated id. The record is validated
before any file is created, so a defective body costs no id and leaves
nothing behind. The path of the new record is printed on stdout.

Nothing about the ledger is assumed. The decisions root is found by walking
up from the working directory, because repos put it in different places
(`docs/decisions` here, `report/decisions` in MSprimary), and the namespace
prefix is read off the ids already in the directory rather than hardcoded, so
a repo with its own prefix needs no argument. Both can be given outright with
--root and --prefix.
"""

from __future__ import annotations

import argparse
import collections
import errno
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_decision_records as checker

# Kind: the directory it lives in, the letter its ids start with, and the
# kind that shares its namespace.
KINDS = {
    "unit": ("units", "d", "relation"),
    "relation": ("relations", "r", "unit"),
}

# A record id: namespace prefix, then the date, then the suffix. The prefix is
# whatever the repo chose; only its shape is fixed here.
ID_RE = re.compile(r"^([a-z][a-z0-9]*-[a-z0-9]+-)\d{8}-\d{3,}$")

SKIP_NAMES = frozenset({"README.md"})

# Where a repo keeps its ledger, relative to the repo root. Read in order.
LEDGER_DIRS = ("docs/decisions", "report/decisions", "decisions")

# How many seconds forward to step when the id of this second is taken. The
# bound exists so a directory that is somehow full of future-dated ids fails
# loudly rather than spinning; concurrent sessions need one or two steps.
MAX_STEPS = 120


def find_root(start: Path) -> Path | None:
    """The decisions root at or above `start`, or None.

    A root is a directory holding both `units/` and `relations/`. The walk
    stops at the filesystem root, so a call made outside any repository finds
    nothing and says so rather than writing somewhere surprising.
    """
    for base in (start.resolve(), *start.resolve().parents):
        for relative in LEDGER_DIRS:
            candidate = base / relative
            if (candidate / "units").is_dir() and (candidate / "relations").is_dir():
                return candidate
    return None


def infer_prefix(directory: Path, letter: str) -> str | None:
    """The namespace prefix already in use in this directory, or None.

    Read off the records rather than hardcoded, because the prefix is chosen
    per repo. The most common one wins, so one stray file cannot move the
    namespace, and the leading letter is rewritten to the one this kind uses,
    so a unit and its relations stay in one namespace whichever directory the
    reading came from. An empty ledger has nothing to read: its first record
    states its own namespace with --prefix, and guessing one would name every
    record after it.
    """
    counts: collections.Counter[str] = collections.Counter()
    for path in directory.glob("*.md"):
        if path.name in SKIP_NAMES:
            continue
        match = ID_RE.match(path.stem)
        if match:
            counts[match.group(1)] += 1
    if not counts:
        return None
    common = counts.most_common(1)[0][0]
    return letter + common[1:]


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
    prefix = ID_RE.match(record_id).group(1)
    sibling = ("r-" + prefix[2:]) if kind == "unit" else ("d-" + prefix[2:])
    unit_prefix, relation_prefix = (
        (prefix, sibling) if kind == "unit" else (sibling, prefix)
    )
    saved = (checker.UNIT_ID_RE, checker.RELATION_ID_RE)
    checker.UNIT_ID_RE = re.compile(rf"^{re.escape(unit_prefix)}\d{{8}}-\d{{3,}}$")
    checker.RELATION_ID_RE = re.compile(
        rf"^{re.escape(relation_prefix)}\d{{8}}-\d{{3,}}$"
    )
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            units = root / "units"
            relations = root / "relations"
            units.mkdir()
            relations.mkdir()
            directory = units if kind == "unit" else relations
            (directory / f"{record_id}.md").write_text(text, encoding="utf-8")
            issues = checker.validate_tree(units, relations, staged_only=False)
    finally:
        checker.UNIT_ID_RE, checker.RELATION_ID_RE = saved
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
        "(default: found by walking up from the working directory)",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="namespace prefix such as d-ah- "
        "(default: read off the ids already in the directory)",
    )
    args = parser.parse_args(argv)

    root = args.root or find_root(Path.cwd())
    if root is None:
        raise SystemExit(
            "no decisions root at or above the working directory "
            f"(looked for units/ and relations/ under {', '.join(LEDGER_DIRS)}); "
            "pass --root"
        )
    subdir, letter, sibling = KINDS[args.kind]
    directory = root / subdir
    if not directory.is_dir():
        raise SystemExit(f"{directory} does not exist")
    prefix = args.prefix
    if prefix is None:
        prefix = infer_prefix(directory, letter)
    if prefix is None:
        # Nothing in this directory to read: try the one that shares the
        # namespace before giving up, so a repo with units but no relations
        # yet can write its first relation without being asked.
        prefix = infer_prefix(root / KINDS[sibling][0], letter)
    if prefix is None:
        raise SystemExit(
            f"{directory} holds no record to read a namespace prefix from; "
            "pass --prefix (for example --prefix d-ah-)"
        )
    if not ID_RE.match(f"{prefix}20260101-001"):
        raise SystemExit(
            f"prefix {prefix!r} is not a namespace prefix; "
            "expected something like d-ah- (letters, a dash, letters, a dash)"
        )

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
