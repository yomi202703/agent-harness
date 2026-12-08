#!/usr/bin/env python3
"""Check the one-file-per-record store (docs/specs/local-main-pr-only.md item 2).

Fails when:
- a record file's name is not its kind's id form, or it is not a JSON object;
- a record names no row, item, lane or failure, a discard holds no reason,
  or an answer or withdrawal names no item;
- the rows the state records hold do not validate (`todo_v3.validate_rows`);
- a record file already on main (that this checkout's HEAD shares) is
  rewritten or deleted in the working tree,
  as `check_decision_records.py` refuses for decision units. Removing one of
  the old shared files the records replace is not judged here.

    python3 scripts/check_records.py [--root PATH]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import records  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402

# The field that names what each kind of record belongs to.
OWNER_FIELD = {
    records.ROWS: "id",
    records.INPUT_ITEMS: "id",
    records.INPUT_ANSWERS: "input",
    records.INPUT_WITHDRAWALS: "input",
    records.LANES_OPENED: "lane",
    records.LANES_CLOSED: "lane",
    records.FAILURE_RECORDS: "id",
    records.FAILURE_STATUS: "failure",
    records.FAILURE_EVENTS: "id",
    # A discard names several failures; what it must hold is the owner's words.
    records.FAILURE_DISCARDS: "reason",
}


def shape_issues(root: Path) -> list[str]:
    issues = []
    items = set()
    for directory in records.ALL_DIRS:
        target = root / directory
        if not target.is_dir():
            continue
        pattern = records.FAILURE_ID_RE if directory == records.FAILURE_RECORDS else records.ID_RE
        for path in sorted(target.iterdir()):
            name = f"{directory}/{path.name}"
            if path.suffix != ".json" or not pattern.match(path.stem):
                issues.append(f"{name}: not a record name of this directory")
                continue
            try:
                record = records.read(path)
            except records.RecordError as error:
                issues.append(str(error))
                continue
            field = OWNER_FIELD[directory]
            if not isinstance(record.get(field), str) or not record[field]:
                issues.append(f"{name}: names no {field}")
            if directory == records.FAILURE_RECORDS and record.get("id") != path.stem:
                issues.append(f"{name}: a failure record is named by its id")
            if directory == records.INPUT_ITEMS:
                items.add(record.get("id"))
    for directory in (records.INPUT_ANSWERS, records.INPUT_WITHDRAWALS):
        for identity, record in _safe(root, directory):
            if record.get("input") not in items:
                issues.append(f"{directory}/{identity}.json: names no existing human-input item")
    return issues


def _safe(root: Path, directory: str):
    try:
        return records.listing(root, directory)
    except records.RecordError:
        return []


def row_issues(root: Path) -> list[str]:
    import todo_v3
    if not (root / records.ROWS).is_dir():
        return []
    try:
        todo_v3.load(root)
    except (todo_v3.V3Error, OSError, UnicodeError) as error:
        return [f"{records.ROWS}: {error}"]
    return []


def immutability_issues(root: Path) -> list[str]:
    """A record already on main must be in the working tree, byte for byte."""
    import todo_v3
    try:
        main = todo_v3.main_ref(root)
    except todo_v3.V3Error:
        return []
    # A branch cut from an older main lacks the records main gained since;
    # judge only those main and this checkout's HEAD share.
    joined = todo_v3.git(root, "merge-base", "HEAD", main, check=False)
    if joined.returncode:
        return []
    listed = todo_v3.git(root, "ls-tree", "-r", "-z", joined.stdout.decode().strip(), "--",
                         *records.ALL_DIRS, check=False)
    if listed.returncode:
        return []
    issues, present = [], []
    for entry in listed.stdout.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        path = name.decode()
        if not (root / path).is_file():
            issues.append(f"{path}: a record on main is deleted; records are never deleted")
        else:
            present.append((path, meta.split()[2].decode()))
    if present:
        hashed = todo_v3.git(root, "hash-object", "--no-filters", "--stdin-paths", check=False,
                             input="".join(f"{path}\n" for path, _ in present).encode())
        for (path, blob), current in zip(present, hashed.stdout.decode().split()):
            if current != blob:
                issues.append(f"{path}: a record on main is rewritten; write a new record instead")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    issues = [*shape_issues(root), *row_issues(root), *immutability_issues(root)]
    for issue in issues:
        print(f"RECORDS-FAIL {issue}", file=sys.stderr)
    if issues:
        return 1
    count = sum(len(list((root / d).glob("*.json"))) for d in records.ALL_DIRS if (root / d).is_dir())
    print(f"RECORDS-OK {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
