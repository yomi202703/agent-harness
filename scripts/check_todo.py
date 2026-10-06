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

A repository opts into three more rules with a policy file, ``TODO.policy.json``
beside the queue (d-ah-20261006-210203, replaced by d-ah-20261007-021526).
This validator still implements the original policy format; the successor
defines grill-run v2's status-bearing rows and acceptance checks.
Without a policy this validator is exactly
what it was before the policy existed -- the same three keys, the same messages
-- because every other repository on this machine is gated by it and none of
their queues carries an id.  With one:

- every row carries an ``id`` of the form t-ah-YYYYMMDD-HHMMSS, and no id repeats;
- every row whose id the policy does not list as grandfathered carries a
  ``decision`` naming a unit in ``decisions/units/`` beside the queue;
- ``depends_on``, ``owned_paths``, ``kind`` and ``parent`` (d-ah-20261006-162029)
  are admitted and checked for type only;
- inside git, what is staged is held to the staged policy, so an unstaged
  edit can neither switch the rules off nor satisfy them for the commit;
- a staged queue that alters the body, done or decision of an id HEAD already
  holds is refused wherever HEAD or the index carries a policy, since a
  changed task is a new id.  Removing a
  row and changing its p stay allowed.  Once HEAD holds a policy, the staged
  policy may not grandfather an id HEAD's does not, and a grandfathered id may
  not name a row HEAD's queue does not hold, because the exemption is a fixed
  list of the rows present when the policy landed.

The immutability rule rides on this command because this command is what both
commit hooks already run on the queue; a check reached by no hook is not a rule.
``scripts/new_todo.py`` allocates ids and writes the policy file.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path


KEYS = ("body", "p", "done")
KEY_SET = frozenset(KEYS)
# Admitted only where a policy file turns the rules on.
POLICY_NAME = "TODO.policy.json"
POLICY_KEYS = frozenset({"grandfathered"})
POLICY_OPTIONAL_KEYS = ("id", "decision", "depends_on", "owned_paths", "kind",
                        "parent")
POLICY_KEY_SET = frozenset(KEYS + POLICY_OPTIONAL_KEYS)
# The namespace is this repository's; a second repository enabling the policy
# is the unit's retrigger, so it is not generalised ahead of one.
ID_RE = re.compile(r"t-ah-(\d{8}-\d{6})")
ID_FORM = "t-ah-YYYYMMDD-HHMMSS"
UNIT_ID_RE = re.compile(r"[a-z][a-z0-9]*-[a-z0-9]+-\d{8}-\d{3,}")
UNITS_DIR = Path("decisions") / "units"
IMMUTABLE_FIELDS = ("body", "done", "decision")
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


def is_row_id(value: object) -> bool:
    """True for a well-formed t-ah-YYYYMMDD-HHMMSS id naming a real second."""
    if not isinstance(value, str):
        return False
    match = ID_RE.fullmatch(value)
    if match is None:
        return False
    try:
        datetime.strptime(match.group(1), "%Y%m%d-%H%M%S")
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class Policy:
    path: Path
    grandfathered: frozenset[str]


def load_policy(directory: Path) -> tuple[Policy | None, str | None]:
    """The policy beside the queue: (policy, None), (None, None) when there is
    none, or (None, error) when it exists and cannot be read as one."""
    path = directory / POLICY_NAME
    if not path.exists():
        return None, None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        return None, f"{path}: could not read UTF-8 file: {error}"
    policy, problem = parse_policy(path, text)
    return policy, problem


def parse_policy(path: Path, text: str) -> tuple[Policy | None, str | None]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        return None, f"{path}: invalid JSON ({error.msg} at line {error.lineno})"
    if not isinstance(data, dict) or set(data) != POLICY_KEYS:
        return None, (f"{path}: must be a JSON object holding exactly the key "
                      "'grandfathered'")
    listed = data["grandfathered"]
    if not isinstance(listed, list) or not all(is_row_id(item) for item in listed):
        return None, (f"{path}: 'grandfathered' must be a list of {ID_FORM} ids")
    if len(set(listed)) != len(listed):
        return None, f"{path}: 'grandfathered' lists an id twice"
    return Policy(path=path, grandfathered=frozenset(listed)), None


def _is_string_list(value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and item for item in value)


def _check_policy_row(
    path: Path, line_number: int, row: dict, policy: Policy
) -> list[str]:
    issues: list[str] = []
    if "id" not in row:
        issues.append(_line_issue(
            path, line_number,
            f"missing key 'id': {policy.path.name} is present, so every row "
            "carries one"))
    elif not is_row_id(row["id"]):
        issues.append(_line_issue(
            path, line_number, f"key 'id' must be {ID_FORM}"))
    # An id that is a list or an object is unhashable; it is already reported
    # as malformed above and exempts nothing.
    exempt = isinstance(row.get("id"), str) and row["id"] in policy.grandfathered
    if "decision" in row:
        decision = row["decision"]
        units = path.parent / UNITS_DIR
        if not (isinstance(decision, str) and UNIT_ID_RE.fullmatch(decision)):
            issues.append(_line_issue(
                path, line_number, "key 'decision' must be a decision unit id"))
        elif not (units / f"{decision}.md").is_file():
            issues.append(_line_issue(
                path, line_number,
                f"key 'decision' names {decision}, which is not a unit in "
                f"{units}"))
    elif not exempt:
        issues.append(_line_issue(
            path, line_number,
            "missing key 'decision': a row not grandfathered in "
            f"{policy.path.name} names the decision unit that is its plan"))
    for key in ("depends_on", "owned_paths"):
        if key in row and not _is_string_list(row[key]):
            issues.append(_line_issue(
                path, line_number,
                f"key {key!r} must be a list of non-empty strings"))
    for key in ("kind", "parent"):
        if key in row and not (isinstance(row[key], str) and row[key]):
            issues.append(_line_issue(
                path, line_number, f"key {key!r} must be a non-empty string"))
    return issues


def _check_row(
    path: Path, line_number: int, line: str, policy: Policy | None = None
) -> list[str]:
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
    allowed = KEY_SET if policy is None else POLICY_KEY_SET
    for key in sorted(actual_keys - allowed):
        issues.append(_line_issue(path, line_number, f"unexpected key {key!r}"))
    if policy is not None:
        issues.extend(_check_policy_row(path, line_number, row, policy))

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


def _rows_by_id(text: str) -> dict[str, dict]:
    """Every parseable row of a queue text that carries a string id."""
    rows: dict[str, dict] = {}
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            rows.setdefault(row["id"], row)
    return rows


def _check_ids(path: Path, lines: list[str]) -> list[str]:
    issues: list[str] = []
    first_seen: dict[str, int] = {}
    for line_number, line in enumerate(lines, start=1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            continue
        value = row["id"]
        if value in first_seen:
            issues.append(_line_issue(
                path, line_number,
                f"key 'id' {value!r} repeats line {first_seen[value]}"))
        else:
            first_seen[value] = line_number
    return issues


def check_text(path: Path, text: str, policy: Policy | None) -> Result:
    """Validate a queue's text as if it were the file at ``path``."""
    lines = text.splitlines()
    violations: list[str] = []
    for line_number, line in enumerate(lines, start=1):
        violations.extend(_check_row(path, line_number, line, policy))
    if policy is not None:
        violations.extend(_check_ids(path, lines))
    return Result(row_count=len(lines), violations=tuple(violations))


class Undecodable(Exception):
    """A blob git names but whose bytes are not UTF-8."""


def _git_show(directory: Path, spec: str) -> str | None:
    """A blob's text, or None when git cannot name it (no repository, no
    HEAD, the file not tracked).

    A blob that exists but does not decode raises Undecodable rather than
    reading as absent: absence skips the staged rules, so one invalid byte
    would otherwise carry a rewrite past them.
    """
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "show", spec),
            capture_output=True, check=False)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    try:
        return done.stdout.decode("utf-8")
    except UnicodeError as error:
        raise Undecodable(str(error)) from None


@dataclass(frozen=True)
class GitView:
    """The queue and its policy as HEAD holds them and as the index stages
    them; None where git cannot name the blob.  The ``undecodable_`` fields
    name each queue or policy blob that exists but is not UTF-8."""
    head_queue: str | None
    staged_queue: str | None
    head_policy: str | None
    staged_policy: str | None
    undecodable_queue: tuple[str, ...] = ()
    undecodable_policy: tuple[str, ...] = ()


def git_view(path: Path) -> GitView:
    directory = path.parent
    texts: dict[str, str | None] = {}
    undecodable: dict[str, list[str]] = {"queue": [], "policy": []}
    for field, spec, label in (
        ("head_queue", f"HEAD:./{path.name}", f"{path} (HEAD)"),
        ("staged_queue", f":./{path.name}", f"{path} (staged)"),
        ("head_policy", f"HEAD:./{POLICY_NAME}",
         f"{directory / POLICY_NAME} (HEAD)"),
        ("staged_policy", f":./{POLICY_NAME}",
         f"{directory / POLICY_NAME} (staged)"),
    ):
        try:
            texts[field] = _git_show(directory, spec)
        except Undecodable as error:
            texts[field] = None
            undecodable[field.split("_")[1]].append(
                f"{label}: blob is not UTF-8 ({error}); it cannot be evaluated")
    return GitView(**texts,
                   undecodable_queue=tuple(undecodable["queue"]),
                   undecodable_policy=tuple(undecodable["policy"]))


def check_staged(path: Path, view: GitView, working_policy: bool = False) -> Result:
    """Hold what the commit will record to the rules, and refuse a rewrite of
    a row HEAD holds.

    The index is what the commit records, so the staged policy, not the
    working one, decides whether the staged queue is under the rules, and the
    staged queue is validated against it.  Immutability holds wherever HEAD or
    the index carries a policy, so a commit that also removes the policy still
    cannot rewrite a row HEAD holds.  Outside git, before the first commit, or
    with the queue untracked there is nothing to compare.
    """
    # A policy blob that will not decode is a policy that exists, so it is
    # refused outright.  A queue blob is refused wherever any policy is in play;
    # with none in the working tree, the index or HEAD the index is not this
    # validator's business, exactly as before the policy existed.
    if view.undecodable_policy:
        return Result(errors=view.undecodable_policy + view.undecodable_queue)
    if view.undecodable_queue and (working_policy
                                   or view.staged_policy is not None
                                   or view.head_policy is not None):
        return Result(errors=view.undecodable_queue)
    policy_path = path.parent / POLICY_NAME
    staged_policy = head_policy = None
    if view.staged_policy is not None:
        staged_policy, problem = parse_policy(
            policy_path.with_name(f"{POLICY_NAME} (staged)"), view.staged_policy)
        if problem is not None:
            return Result(errors=(problem,))
    if view.head_policy is not None:
        head_policy, _ = parse_policy(policy_path, view.head_policy)
    if view.staged_queue is None or (staged_policy is None and head_policy is None):
        return Result()

    issues: list[str] = []
    if staged_policy is not None:
        staged_label = path.with_name(f"{path.name} (staged)")
        issues.extend(
            check_text(staged_label, view.staged_queue, staged_policy).violations)
    if view.head_queue is None:
        return Result(violations=tuple(issues))
    head_rows = _rows_by_id(view.head_queue)
    staged_rows = _rows_by_id(view.staged_queue)
    for row_id, row in staged_rows.items():
        before = head_rows.get(row_id)
        if before is None:
            continue
        for field in IMMUTABLE_FIELDS:
            if row.get(field) != before.get(field):
                issues.append(
                    f"{path}: staged change alters {field!r} of {row_id}, which "
                    "HEAD already holds; a changed task is a new id")
    if head_policy is not None and staged_policy is not None:
        for row_id in sorted(staged_policy.grandfathered - head_policy.grandfathered):
            issues.append(
                f"{policy_path}: staged change grandfathers {row_id}, which "
                "HEAD's policy does not; the grandfathered list is fixed")
        for row_id in sorted(staged_policy.grandfathered & set(staged_rows)):
            if row_id not in head_rows:
                issues.append(
                    f"{path}: staged row {row_id} is grandfathered but HEAD's "
                    "queue holds no such row; a new row takes a new id and a "
                    "decision")
    return Result(violations=tuple(issues))


def check_file(path: Path, *, staged: bool = True) -> Result:
    """Read and validate one TODO JSONL file without executing row content.

    ``staged=False`` checks the working file alone, for a caller that acts on
    the working file and not on a commit.

    The working file is checked against the working policy, as a reader sees
    it; inside git, what is staged is checked against the staged policy, as
    the commit will record it.  Where neither the working tree, the index nor
    HEAD carries a policy, the result is the base validator's.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        return Result(errors=(f"{path}: could not read UTF-8 file: {error}",))

    policy, problem = load_policy(path.parent)
    if problem is not None:
        return Result(errors=(problem,))
    result = check_text(path, text, policy)
    if not staged:
        return result
    view = check_staged(path, git_view(path), working_policy=policy is not None)
    return Result(row_count=result.row_count,
                  violations=result.violations + view.violations,
                  errors=view.errors)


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
