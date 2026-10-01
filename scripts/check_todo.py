#!/usr/bin/env python3
"""Validate the repository's three-key JSONL TODO format.

Usage:
    python3 scripts/check_todo.py PATH

Exit 0 means every row passed, exit 1 means a row rule fired, and exit 2
means the requested file could not be evaluated.  The ``done`` value is
validated as data and is never executed here.

A ``done`` is read for its exit status alone, so this validator rejects every
shell form that would report a status other than the check's own -- a chain, a
pipeline, a background job -- and every form that would let the check write or
read outside itself.  A glob is allowed: it is the only shell feature the live
rows depend on.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path


KEYS = ("body", "p", "done")
KEY_SET = frozenset(KEYS)
DONE_PREFIXES = ("test ", "[ ", "grep -q ", "python3 ")
# Each token here either moves the exit status away from the check itself or
# lets the check touch something it was not handed.  A ``done`` is read for one
# thing -- its exit status -- so either defect makes the row unreadable.
# Measured 2026-10-01, n=25 live rows and n=5 probe forms: with ``|`` accepted,
# ``test -f absent-file | cat`` passed this validator and
# ``scripts/run_todo_done.py`` reported the row satisfied, because a pipeline
# returns only its last command's status.  No live row used any of these, and
# seven use a glob, which stays allowed.
DONE_FORBIDDEN_REASONS = (
    ("\n", "holds more than one line"),
    ("&&", "chains a second command, so the status is not this check's"),
    ("||", "chains a second command, so the status is not this check's"),
    (";", "chains a second command, so the status is not this check's"),
    ("$(", "substitutes another command's output"),
    ("`", "substitutes another command's output"),
    ("|", "is a pipeline, which returns only its last command's status"),
    ("&", "backgrounds the command, so the status is not this check's"),
    (">", "redirects output, so the check writes outside itself"),
    ("<", "redirects input, so the check reads what it was not handed"),
)
DONE_FORBIDDEN = tuple(token for token, _reason in DONE_FORBIDDEN_REASONS)


@dataclass(frozen=True)
class Result:
    row_count: int = 0
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def _line_issue(path: Path, line_number: int, message: str) -> str:
    return f"{path}:{line_number}: {message}"


def _check_row(path: Path, line_number: int, line: str) -> list[str]:
    try:
        row = json.loads(line)
    except json.JSONDecodeError as error:
        return [
            _line_issue(
                path,
                line_number,
                f"invalid JSON ({error.msg} at column {error.colno})",
            )
        ]

    if not isinstance(row, dict):
        return [_line_issue(path, line_number, "row must be a JSON object")]

    issues: list[str] = []
    actual_keys = set(row)
    for key in KEYS:
        if key not in actual_keys:
            issues.append(_line_issue(path, line_number, f"missing key {key!r}"))
    for key in sorted(actual_keys - KEY_SET):
        issues.append(_line_issue(path, line_number, f"unexpected key {key!r}"))

    if "body" in row and not (
        isinstance(row["body"], str) and bool(row["body"])
    ):
        issues.append(
            _line_issue(path, line_number, "key 'body' must be a non-empty string")
        )

    if "p" in row and not (type(row["p"]) is int and row["p"] in (1, 2, 3)):
        issues.append(
            _line_issue(path, line_number, "key 'p' must be an integer 1, 2, or 3")
        )

    if "done" in row:
        done = row["done"]
        if not isinstance(done, str):
            issues.append(
                _line_issue(path, line_number, "key 'done' must be a string")
            )
        else:
            command = done[2:] if done.startswith("! ") else done
            if not command.startswith(DONE_PREFIXES):
                issues.append(
                    _line_issue(
                        path,
                        line_number,
                        "key 'done' must start with optional '! ' followed by "
                        "'test ', '[ ', 'grep -q ', or 'python3 '",
                    )
                )
            forbidden = next(
                (pair for pair in DONE_FORBIDDEN_REASONS if pair[0] in done),
                None,
            )
            if forbidden is not None:
                token, reason = forbidden
                issues.append(
                    _line_issue(
                        path,
                        line_number,
                        f"key 'done' contains forbidden token {token!r}: it "
                        f"{reason}",
                    )
                )

    return issues


def check_file(path: Path) -> Result:
    """Read and validate one TODO JSONL file without executing row content."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        return Result(errors=(f"{path}: could not read UTF-8 file: {error}",))

    lines = text.splitlines()
    violations: list[str] = []
    for line_number, line in enumerate(lines, start=1):
        violations.extend(_check_row(path, line_number, line))
    return Result(row_count=len(lines), violations=tuple(violations))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, metavar="PATH")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.path is None:
        print("check_todo.py: no path given", file=sys.stderr)
        return 2

    result = check_file(args.path)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print(f"TODO-OK {result.row_count}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
