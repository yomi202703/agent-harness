#!/usr/bin/env python3
"""Validate legacy, grill-run v2 and spec-driven v3 queues without executing checks.

V3 delegates its structure and staged-write guard to todo_v3.py. It ignores
the old policy, quotation, expiry and phase-admission rules described below,
which remain only for repositories still using legacy/v2 queues.

A file adopts v2 when any row contains status, acceptance, reason or origin.
All rows then require status and use optional acceptance instead of done.
Legacy queues (with or without TODO.policy.json) keep their previous rules.
The staged guard permits only an exact one-time migration, retains v2 rows,
freezes task fields and requires script receipts for mutable fields/new rows.
Adding the policy's inventoried decision admits one inventory of task fields;
row identity, provenance and state stay fixed, a dropped row stays whole,
and the marker cannot change.
Receipts live in the worktree's git directory and bind HEAD plus queue lines,
independent of line order (d-ah-20261007-031909).
The receipt and supersession gates of d-ah-20261006-210203 landing 2,
replaced in queue semantics by d-ah-20261007-021526, are unaffected here.

A v2 row that is not done expires EXPIRY_DAYS days after its `checked` date,
or after its id's date when it has none (d-ah-20261011-124733): a row checked
on day D is expired from D+8 onward. The command always names every expired
row. With --expired (the audit) it fails while any exists. By default, which is
what the commit gate runs, it judges what the commit would record: it fails
only when the index's queue differs from HEAD's by more than renewals
(`checked`, `kept`) and closings (status to done or dropped), with expiry
evaluated on
the index's rows. Working-tree changes neither trigger nor satisfy it, a
commit that leaves the queue alone is not refused, and renewing or closing is
the way out. Outside git or with no HEAD the default does not fail on expiry.
Expiry is the command's verdict alone: check_text and check_file leave it out,
so the queue writer and run_todo_done.py can still renew and close an expired
row. Today is --today or $CHECK_TODO_TODAY (YYYY-MM-DD), else the local date.

A wait on another row or on a lane lives in `depends_on` (d-ah-20261011-135836).
A v2 row that is not done and whose `body` or `reason` names the id of another
row of the queue that is not done, while `depends_on` leaves that id out, is a
hidden wait; ids of done rows, ids the queue does not hold and the row's own id
are ignored, as are the row's own `origin` and a row whose `depends_on` lists
the citing row, since listing that one back would make a cycle
(d-ah-20261011-151827). A `depends_on` cycle among two rows or more is
refused wherever the queue is validated. With --waits (the audit) the command fails while any hidden wait
exists. By default it judges the index against HEAD, as for expiry: it fails on
hidden waits of rows the staged queue adds or modifies and names those of
untouched rows without failing, so a commit that leaves the queue alone is
never refused for one; outside git it names them all and passes. A
`depends_on` entry is a row id or `lane:<name>`; a lane is met once the tip of
branch `lane/<name>` is an ancestor of HEAD, or, with that branch gone, once
the lane's row in contracts/lanes.jsonl carries `closed_at`, and is unmet
otherwise, outside git included. The repository is the one holding the
queue, found from its directory alone: GIT_DIR and GIT_WORK_TREE as a hook
exports them do not move it. Whether a row is waiting is derived from
`depends_on` on every run and printed, one line per waiting row; no status
records it.

`dropped` is the second terminal status (d-ah-20261011-142414): a row decided
as won't-do ends there through new_todo.py drop, whose `reason` names a
decision unit (d-...) that exists under the queue's decisions/units. A dropped
row needs no acceptance, never expires and is never changed again; work that
comes back is a new row with `origin` naming it. A row that is neither done
nor dropped and lists a dropped row in `depends_on` fails, because that wait
can no longer be met. For hidden waits a dropped row is finished like a done
one. The staged guard admits the move only with a script receipt, and the
expiry gate counts it as a closing.

A row quotes the passage it builds (d-ah-20261007-111159). The rule is on for
a v2 queue whose TODO.policy.json holds `quote_from`, a row id: every row whose
id sorts at or after it, and is not done or dropped, carries `quote`:
{"file": "<repo-relative path>", "text": "<verbatim passage>"}. Earlier rows
are exempt, and a terminal row is never checked for it, since the file it
quoted may have moved on; a quotation an exempt row carries is not checked
either, nor is one in a queue without the key. The repository root is the queue's directory, or
its parent when that directory is `docs/`. The file must be the row's own unit
(the units directory beside the queue, <decision>.md) or a path written in that
unit's text, the design it lands with; it must exist and hold the text. The
text matches verbatim once every run of whitespace is one space on both sides,
so a passage wrapped across lines still matches; nothing else is normalised.
A path is written in the unit's text only where it stands alone: preceded by
the start of the text, whitespace, an opening bracket or a quote (one of
( [ { < ' " `), and followed by the end of the text, whitespace, a closing
bracket or a quote (one of ) ] } > ' " `), or one of . , ; : ! ? that is
itself followed by the end, whitespace or such a closer. Any other neighbour
makes it part of a longer name, so plan/d.md.backup, plan/d.md~, plan/d.md#x
and plan/d.md:12 do not name plan/d.md; a line suffix is not counted.
`quote` is a task field, immutable like `body`, and `quote_from` cannot be
removed or changed once committed. Without the key, and in legacy queues, the
rule is off.

A unit is admitted with one or more initial rows, those naming it without
`origin` (d-ah-20261007-111159): each after the first, by id, lists the one
before it in `depends_on`, so they form one order. A further row carries
`origin`. new_todo.py add and the staged guard apply this to new rows only.

Finished rows leave the queue by whole vine (d-ah-20261013-122756), moved by
run_todo_done.py byte for byte to the end of TODO.done.jsonl beside the queue.
That file is append-only: the staged guard admits a removal from the queue
only when the removed lines are appended unchanged to TODO.done.jsonl in the
same commit, with the script's receipt for the queue it leaves, and refuses
any other change to it. The guard judges the commit as the queue stood before
the move (the staged queue plus the appended lines), so marking a row done and
sweeping its vine in one commit is held to the same receipt rules as marking
it done alone; that view is also the expiry gate's, so a sweep counts as a
closing. The rows of both files are read together: a `depends_on` id found in
either resolves, a dropped row in either cannot be waited on, and an id is
unique across both.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


KEYS = ("body", "p", "done")
KEY_SET = frozenset(KEYS)
# Admitted only where a policy file turns the rules on.
POLICY_NAME = "TODO.policy.json"
# Swept rows, beside the queue (d-ah-20261013-122756).
DONE_NAME = "TODO.done.jsonl"
POLICY_KEYS = frozenset({"grandfathered", "inventoried", "quote_from"})
# Match check_decision_records.py: older units use a sequence suffix and
# newer units use a clock suffix; both are decision unit ids.
INVENTORY_ID_RE = re.compile(r"d-[a-z0-9]+-\d{8}-\d{3,}")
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
V2_MARKERS = frozenset({"status", "acceptance", "reason", "origin"})
V2_KEYS = frozenset({"id", "decision", "body", "p", "owned_paths",
                     "status", "acceptance", "depends_on", "origin", "reason",
                     "checked", "kept", "quote"})
STATUSES = ("open", "waiting_owner", "blocked", "done", "dropped")
# Statuses a row never leaves; neither expires nor is waited on.
TERMINAL = ("done", "dropped")
# A decision unit id cited in a dropped row's reason.
CITED_UNIT_RE = re.compile(r"(?<![A-Za-z0-9_-])d-[a-z0-9]+-\d{8}-\d{3,}(?![A-Za-z0-9_-])")
V2_IMMUTABLE = ("id", "decision", "body", "p", "owned_paths", "acceptance", "origin",
                "quote")
INVENTORY_FIELDS = frozenset({"body", "p", "owned_paths", "acceptance"})
# `update` writes these; `renew` alone writes checked and kept.
UPDATE_FIELDS = frozenset({"status", "reason", "depends_on"})
RENEW_FIELDS = frozenset({"checked", "kept"})
MUTABLE = UPDATE_FIELDS | RENEW_FIELDS
# One period for every row (d-ah-20261011-124733): expired once more than this
# many whole days have passed since the row was last checked.
EXPIRY_DAYS = 7
TODAY_ENV = "CHECK_TODO_TODAY"
# A row id as the queue writes it, cited anywhere in prose; only ids the queue
# holds count, so the namespace is left open here. The boundaries are ASCII:
# an id-like neighbour makes a longer token, any other (Japanese prose
# included) leaves the id standing.
CITED_ID_RE = re.compile(r"(?<![A-Za-z0-9_-])t-[a-z0-9]+-\d{8}-\d{6}(?![A-Za-z0-9_-])")
PROSE_FIELDS = ("body", "reason")
LANE_PREFIX = "lane:"
# Lane names as contracts/lanes.jsonl writes them (e.g. todo-expiry-1).
LANE_RE = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
LANES_FILE = Path("contracts") / "lanes.jsonl"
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
    shape: str | None = None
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


def lane_name(entry: str) -> str | None:
    """The lane a `lane:<name>` entry names, else None."""
    if not entry.startswith(LANE_PREFIX):
        return None
    name = entry[len(LANE_PREFIX):]
    return name if LANE_RE.fullmatch(name) else None


def is_dependency(entry: object) -> bool:
    """A `depends_on` entry: a row id or `lane:<name>`."""
    return isinstance(entry, str) and (is_row_id(entry) or lane_name(entry) is not None)


@dataclass(frozen=True)
class Policy:
    path: Path
    grandfathered: frozenset[str]
    inventoried: str | None = None
    quote_from: str | None = None


def load_policy(directory: Path) -> tuple[Policy | None, str | None]:
    """The policy beside the queue: (policy, None), (None, None) when there is
    none, or (None, error) when it exists and cannot be read as one."""
    path = directory / POLICY_NAME
    if not path.exists():
        return None, None
    try:
        text = read_utf8(path)
    except (OSError, UnicodeError, ValueError) as error:
        return None, f"{path}: could not read UTF-8 file: {error}"
    policy, problem = parse_policy(path, text)
    return policy, problem


def parse_policy(path: Path, text: str) -> tuple[Policy | None, str | None]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        return None, f"{path}: invalid JSON ({error.msg} at line {error.lineno})"
    if (not isinstance(data, dict) or "grandfathered" not in data
            or set(data) - POLICY_KEYS):
        return None, (f"{path}: must be a JSON object holding 'grandfathered' "
                      "and optionally 'inventoried' and 'quote_from', with no "
                      "other keys")
    listed = data["grandfathered"]
    if not isinstance(listed, list) or not all(is_row_id(item) for item in listed):
        return None, (f"{path}: 'grandfathered' must be a list of {ID_FORM} ids")
    if len(set(listed)) != len(listed):
        return None, f"{path}: 'grandfathered' lists an id twice"
    if "inventoried" in data:
        value = data["inventoried"]
        if not isinstance(value, str) or not INVENTORY_ID_RE.fullmatch(value):
            return None, f"{path}: 'inventoried' must be a decision unit id"
    if "quote_from" in data and not is_row_id(data["quote_from"]):
        return None, f"{path}: 'quote_from' must be a {ID_FORM} row id"
    return Policy(path=path, grandfathered=frozenset(listed),
                  inventoried=data.get("inventoried"),
                  quote_from=data.get("quote_from")), None


QUOTE_KEYS = frozenset({"file", "text"})


def quote_root(path: Path) -> Path:
    """The repository root a queue's quotations are relative to."""
    return path.parent.parent if path.parent.name == "docs" else path.parent


def quote_applies(row: dict, policy: Policy | None) -> bool:
    """True when the row must carry a quotation: the policy holds quote_from,
    the row's id sorts at or after it, and the row is not done or dropped."""
    return (policy is not None and policy.quote_from is not None
            and isinstance(row.get("id"), str) and row["id"] >= policy.quote_from
            and row.get("status") not in TERMINAL)


# A path is written in a unit's text only where it stands alone. Both sides
# are allow-lists, so a character no one thought of reads as part of a longer
# name and the mention does not count.
_CLOSERS = r""")\]}>'"`"""
MENTION_BEFORE = r"""(?:^|(?<=[\s(\[{<'"`]))"""
MENTION_AFTER = rf"(?=$|[\s{_CLOSERS}]|[.,;:!?](?:$|[\s{_CLOSERS}]))"


def collapse(text: str) -> str:
    """Every run of whitespace as one space; the only normalisation."""
    return re.sub(r"\s+", " ", text)


def quote_problem(path: Path, row: dict) -> str | None:
    """None when the row's `quote` names a file it may quote that holds its
    text, else why not. `path` is the queue the row is in."""
    quote = row.get("quote")
    if not (isinstance(quote, dict) and set(quote) == QUOTE_KEYS
            and all(isinstance(quote[key], str) for key in QUOTE_KEYS)
            and quote["file"] and quote["text"].strip()):
        return ("key 'quote' must be an object holding exactly 'file' and "
                "'text', both non-empty strings")
    name = quote["file"]
    pure = PurePosixPath(name)
    if (pure.is_absolute() or pure.as_posix() != name or "\\" in name
            or any(part in ("", ".", "..") for part in pure.parts)):
        return f"key 'quote' file {name!r} must be a normalised repo-relative path"
    decision = row.get("decision")
    if not (isinstance(decision, str) and UNIT_ID_RE.fullmatch(decision)):
        return "key 'quote' needs the row's decision unit, which it quotes or which names the file"
    root = quote_root(path)
    unit = path.parent / UNITS_DIR / f"{decision}.md"
    unit_name = unit.relative_to(root).as_posix()
    if name != unit_name:
        try:
            unit_text = unit.read_text(encoding="utf-8")
        except (OSError, UnicodeError, ValueError):
            return f"key 'quote' file {name!r} is not {unit_name}, and that unit cannot be read"
        mention = re.compile(MENTION_BEFORE + re.escape(name) + MENTION_AFTER)
        if mention.search(unit_text) is None:
            return (f"key 'quote' file {name!r} is neither the row's unit {unit_name} "
                    "nor a path written in that unit's text")
    try:
        text = (root / name).read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"key 'quote' file {name!r} does not exist"
    except (OSError, UnicodeError, ValueError) as error:
        return f"key 'quote' file {name!r} cannot be read: {error}"
    if collapse(quote["text"]) not in collapse(text):
        return f"key 'quote' text is not found verbatim in {name}"
    return None


def admission_problem(rows: dict[str, dict], row_id: str) -> str | None:
    """None unless `row_id` is an initial row (no origin) of a unit that holds
    an earlier initial row and does not list the latest of those in depends_on."""
    row = rows[row_id]
    decision = row.get("decision")
    if "origin" in row or not isinstance(decision, str):
        return None
    earlier = [other_id for other_id, other in rows.items()
               if other_id < row_id and "origin" not in other
               and other.get("decision") == decision]
    if not earlier:
        return None
    previous = max(earlier)
    listed = row.get("depends_on")
    if _is_string_list(listed) and previous in listed:
        return None
    return (f"a unit is admitted with one or more initial rows in one order: "
            f"{row_id} must list {previous}, the unit's previous initial row, "
            "in depends_on; a further row requires origin")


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
    if policy.inventoried is not None and not row.get("owned_paths"):
        issues.append(_line_issue(
            path, line_number, "inventoried policy requires non-empty owned_paths on every row"))
    for key in ("kind", "parent"):
        if key in row and not (isinstance(row[key], str) and row[key]):
            issues.append(_line_issue(
                path, line_number, f"key {key!r} must be a non-empty string"))
    return issues


def _check_row(
    path: Path, line_number: int, line: str, policy: Policy | None = None, shape: str = "legacy"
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
    for key in (("id", "body", "p", "status") if shape == "v2" else KEYS):
        if key not in actual_keys:
            issues.append(_line_issue(path, line_number, f"missing key {key!r}"))
    allowed = V2_KEYS if shape == "v2" else (KEY_SET if policy is None else POLICY_KEY_SET)
    for key in sorted(actual_keys - allowed):
        issues.append(_line_issue(path, line_number, f"unexpected key {key!r}"))
    if shape == "v2" and policy is None:
        issues.append(_line_issue(path, line_number, "v2 requires TODO.policy.json"))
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

    if shape == "v2":
        if not isinstance(row.get("status"), str) or row["status"] not in STATUSES:
            issues.append(_line_issue(path, line_number,
                "key 'status' must be open, waiting_owner, blocked, done or dropped"))
        for key in ("reason", "origin"):
            if key in row and not (isinstance(row[key], str) and row[key].strip()):
                issues.append(_line_issue(path, line_number,
                    f"key {key!r} must be a non-empty string"))
        if "checked" in row and parse_day(row["checked"]) is None:
            issues.append(_line_issue(path, line_number,
                "key 'checked' must be a YYYY-MM-DD date"))
        if "kept" in row and not (isinstance(row["kept"], str) and row["kept"].strip()):
            issues.append(_line_issue(path, line_number,
                "key 'kept' must be a non-empty string"))
        if isinstance(row.get("depends_on"), list):
            for entry in row["depends_on"]:
                if isinstance(entry, str) and entry and not is_dependency(entry):
                    issues.append(_line_issue(path, line_number,
                        f"key 'depends_on' entry {entry!r} must be a {ID_FORM} "
                        f"row id or {LANE_PREFIX}<name>"))
        if row.get("status") in ("waiting_owner", "blocked") and "reason" not in row:
            issues.append(_line_issue(path, line_number,
                "waiting_owner and blocked rows require 'reason'"))
        if row.get("status") == "dropped":
            problem = drop_reason_problem(row.get("reason"), path.parent / UNITS_DIR)
            if problem is not None:
                issues.append(_line_issue(path, line_number, problem))
        if "quote" in row and quote_applies(row, policy):
            problem = quote_problem(path, row)
            if problem is not None:
                issues.append(_line_issue(path, line_number, problem))
        elif quote_applies(row, policy):
            issues.append(_line_issue(path, line_number,
                f"missing key 'quote': the row's id is at or after quote_from "
                f"{policy.quote_from} in {policy.path.name}, so it quotes the "
                'passage it builds as {"file": ..., "text": ...}'))
    command_key = "acceptance" if shape == "v2" else "done"
    if command_key in row:
        done = row[command_key]
        if not isinstance(done, str):
            issues.append(
                _line_issue(path, line_number, f"key {command_key!r} must be a string")
            )
        else:
            command = done[2:] if done.startswith("! ") else done
            if not command.startswith(DONE_PREFIXES):
                issues.append(
                    _line_issue(
                        path,
                        line_number,
                        f"key {command_key!r} must start with optional '! ' followed by "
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
                        f"key {command_key!r} contains forbidden token {token!r}: it "
                        f"{reason}",
                    )
                )

    return issues


def drop_reason_problem(reason: object, units: Path) -> str | None:
    """None when `reason` is a non-empty string naming a decision unit whose
    file exists in `units`, else why a dropped row cannot carry it."""
    if not (isinstance(reason, str) and reason.strip()):
        return "a dropped row requires a non-empty 'reason' naming its decision unit"
    cited = CITED_UNIT_RE.findall(reason)
    if not cited:
        return "a dropped row's 'reason' must name the decision unit (d-...) it is dropped under"
    if not any((units / f"{unit}.md").is_file() for unit in cited):
        return (f"a dropped row's 'reason' names {', '.join(cited)}, which is not "
                f"a unit in {units}")
    return None


def dropped_dependencies(text: str, done_text: str = "") -> list[tuple[str, str]]:
    """(row id, dropped row id) for every row that is neither done nor dropped
    and lists a dropped row, of the queue or of `done_text`, in `depends_on`."""
    if queue_shape(text) != "v2":
        return []
    rows = _rows_by_id(text)
    known = {**_rows_by_id(done_text), **rows}
    out: list[tuple[str, str]] = []
    for row_id, row in rows.items():
        if row.get("status") in TERMINAL or not _is_string_list(row.get("depends_on")):
            continue
        for entry in row["depends_on"]:
            if known.get(entry, {}).get("status") == "dropped":
                out.append((row_id, entry))
    return out


def depends_on_cycles(text: str) -> list[list[str]]:
    """Each set of two or more rows whose `depends_on` entries reach one
    another, sorted; lane entries, ids the queue does not hold and a row's
    own id lead nowhere, so a row listing itself is left as it was."""
    if queue_shape(text) != "v2":
        return []
    rows = _rows_by_id(text)
    edges = {row_id: [entry for entry in row["depends_on"]
                      if entry in rows and entry != row_id]
             if _is_string_list(row.get("depends_on")) else []
             for row_id, row in rows.items()}
    reach: dict[str, set[str]] = {}
    for start in edges:
        seen: set[str] = set()
        todo = list(edges[start])
        while todo:
            node = todo.pop()
            if node not in seen:
                seen.add(node)
                todo.extend(edges[node])
        reach[start] = seen
    out: list[list[str]] = []
    placed: set[str] = set()
    for row_id in sorted(edges):
        if row_id in placed or row_id not in reach[row_id]:
            continue
        members = sorted(other for other in reach[row_id]
                         if row_id in reach[other])
        placed.update(members)
        out.append(members)
    return out


def parse_day(value: object) -> date | None:
    """A YYYY-MM-DD string naming a real day, else None."""
    if not (isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


@dataclass(frozen=True)
class Expired:
    row_id: str
    status: str
    since: date
    days: int


def last_checked(row: dict) -> date | None:
    """The row's `checked` date, else the date in its id; None for neither."""
    if "checked" in row:
        return parse_day(row["checked"])
    if not is_row_id(row.get("id")):
        return None
    return datetime.strptime(row["id"][len("t-ah-"):len("t-ah-") + 8], "%Y%m%d").date()


def expired_rows(text: str, today: date) -> list[Expired]:
    """Every v2 row not done or dropped whose last check is more than
    EXPIRY_DAYS ago.

    A row the validator refuses (no id, bad `checked`) is left to it.
    """
    if queue_shape(text) != "v2":
        return []
    out: list[Expired] = []
    for row in _rows_by_id(text).values():
        if row.get("status") in TERMINAL:
            continue
        since = last_checked(row)
        if since is not None and (today - since).days > EXPIRY_DAYS:
            out.append(Expired(row["id"], str(row.get("status")), since,
                               (today - since).days))
    return out


def changes_beyond_renewal(head: str | None, text: str | None) -> bool:
    """True when `text` differs from HEAD's queue other than by rows whose
    `checked`/`kept` changed, whose status became done, or which were dropped
    (status and reason); line order is not a change. False where there is no
    HEAD queue or no text to compare."""
    if head is None or text is None:
        return False
    before, after = _rows_by_id(head), _rows_by_id(text)
    if (set(before) != set(after) or len(after) != len(text.splitlines())
            or len(before) != len(head.splitlines())):
        return True
    for row_id, row in after.items():
        old = before[row_id]
        for field in set(row) | set(old):
            if row.get(field) == old.get(field) or field in RENEW_FIELDS:
                continue
            if field == "status" and row.get("status") in TERMINAL:
                continue
            if (field == "reason" and row.get("status") == "dropped"
                    and old.get("status") != "dropped"):
                continue
            return True
    return False


@dataclass(frozen=True)
class HiddenWait:
    row_id: str
    cited: str
    status: str


def cited_ids(row: dict) -> list[str]:
    """Row ids the row's `body` and `reason` name, in order, once each."""
    found: list[str] = []
    for field in PROSE_FIELDS:
        value = row.get(field)
        if isinstance(value, str):
            for cited in CITED_ID_RE.findall(value):
                if cited not in found:
                    found.append(cited)
    return found


def hidden_waits(text: str) -> list[HiddenWait]:
    """Every unfinished v2 row naming another unfinished row of the queue in
    its prose while leaving it out of `depends_on`; done and dropped rows are
    finished on both sides. The row's own `origin` and a row that already
    depends on the citing row are not waits (d-ah-20261011-151827)."""
    if queue_shape(text) != "v2":
        return []
    rows = _rows_by_id(text)
    out: list[HiddenWait] = []
    for row_id, row in rows.items():
        if row.get("status") in TERMINAL:
            continue
        listed = row.get("depends_on")
        listed = set(listed) if _is_string_list(listed) else set()
        for cited in cited_ids(row):
            other = rows.get(cited)
            if (cited == row_id or other is None or other.get("status") in TERMINAL
                    or cited in listed or cited == row.get("origin")):
                continue
            back = other.get("depends_on")
            if _is_string_list(back) and row_id in back:
                continue
            out.append(HiddenWait(row_id, cited, str(other.get("status"))))
    return out


def touched_rows(head: str | None, staged: str | None) -> set[str]:
    """Ids of rows the staged queue adds or whose content differs from HEAD's."""
    if staged is None:
        return set()
    before = _rows_by_id(head or "")
    return {row_id for row_id, row in _rows_by_id(staged).items()
            if before.get(row_id) != row}


def lane_unmet(directory: Path | str, name: str) -> str | None:
    """None when lane `name` is met for the repository holding directory,
    else why it is not: the lane rule for a script that judges one entry."""
    return Lanes(Path(directory)).unmet(name)


class Lanes:
    """Judges `lane:<name>` entries against the repository holding directory,
    answering each lane once. Outside git every lane is unmet. Git variables
    that name a repository (a hook exports GIT_DIR, GIT_WORK_TREE in some
    callers) are ignored, so they cannot move the root."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.top = _git_line(directory, "rev-parse", "--show-toplevel")
        self.head = (_git_line(directory, "rev-parse", "--verify", "-q", "HEAD^{commit}")
                     if self.top is not None else None)
        self._closed: dict[str, bool] | None = None
        self._answers: dict[str, str | None] = {}

    def unmet(self, name: str) -> str | None:
        """None when the lane is met, else why it is not."""
        if name not in self._answers:
            self._answers[name] = self._judge(name)
        return self._answers[name]

    def _judge(self, name: str) -> str | None:
        if self.top is None:
            return "outside git, so it cannot be judged"
        branch = f"lane/{name}"
        ref = f"refs/heads/{branch}"
        # Only the exact branch counts: rev-parse alone would also resolve a
        # tag such as refs/tags/refs/heads/lane/<name>.
        tip = (_git_line(self.directory, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
               if _git_ok(self.directory, "show-ref", "--verify", "--quiet", ref)
               else None)
        if tip is not None:
            if self.head is not None and _git_ok(
                    self.directory, "merge-base", "--is-ancestor", tip, self.head):
                return None
            return f"branch {branch} is not merged into HEAD"
        if self.closed().get(name):
            return None
        return (f"branch {branch} does not exist and {LANES_FILE} "
                "records no closed_at for it")

    def closed(self) -> dict[str, bool]:
        """Each lane's last row in lanes.jsonl: whether it carries closed_at."""
        if self._closed is None:
            self._closed = {}
            try:
                text = (Path(self.top) / LANES_FILE).read_text(encoding="utf-8")
            except (OSError, UnicodeError, TypeError):
                text = ""
            for line in text.splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("lane"), str):
                    self._closed[row["lane"]] = bool(row.get("closed_at"))
        return self._closed


# Inside a hook these aim git at the hook's repository whatever -C says: with
# GIT_DIR alone, `git -C docs rev-parse --show-toplevel` answers docs/.
_REPOSITORY_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                         "GIT_INDEX_FILE", "GIT_PREFIX")


def _repository_env() -> dict[str, str]:
    """The environment for the lane rule's git: the repository is found
    from the directory alone."""
    return {key: value for key, value in os.environ.items()
            if key not in _REPOSITORY_VARIABLES}


def _git_line(directory: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(("git", "-C", str(directory), *args),
                              capture_output=True, text=True, check=False,
                              env=_repository_env())
    except OSError:
        return None
    out = done.stdout.strip()
    return out if done.returncode == 0 and out else None


def _git_ok(directory: Path, *args: str) -> bool:
    try:
        return subprocess.run(("git", "-C", str(directory), *args),
                              capture_output=True, check=False,
                              env=_repository_env()).returncode == 0
    except OSError:
        return False


def waiting(text: str, lanes: Lanes, done_text: str = "") -> list[tuple[str, str, list[str]]]:
    """(row id, status, unmet entries described) for every unfinished v2 row
    whose `depends_on` is not yet met; derived on each call, never stored.
    A row id resolves in the queue or in `done_text`, the swept rows."""
    if queue_shape(text) != "v2":
        return []
    rows = _rows_by_id(text)
    known = {**_rows_by_id(done_text), **rows}
    out: list[tuple[str, str, list[str]]] = []
    for row_id, row in rows.items():
        if row.get("status") in TERMINAL or not _is_string_list(row.get("depends_on")):
            continue
        unmet: list[str] = []
        for entry in row["depends_on"]:
            name = lane_name(entry)
            if name is not None:
                why = lanes.unmet(name)
                if why is not None:
                    unmet.append(f"{entry} ({why})")
            elif entry in known:
                if known[entry].get("status") != "done":
                    unmet.append(f"{entry} ({known[entry].get('status')})")
            else:
                unmet.append(f"{entry} (not in the queue)")
        if unmet:
            out.append((row_id, str(row.get("status")), unmet))
    return out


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


def done_path(path: Path) -> Path:
    """Where the queue at `path` keeps its swept rows."""
    return path.with_name(DONE_NAME)


def read_utf8(path: Path) -> str:
    """Decode bytes without universal-newline translation."""
    return path.read_bytes().decode("utf-8")


def read_done(path: Path) -> str:
    """The swept rows' text beside the queue at `path`; empty when absent."""
    try:
        return read_utf8(done_path(path))
    except FileNotFoundError:
        return ""


def done_id_issues(path: Path, text: str, done_text: str) -> list[str]:
    """An id is unique across the queue and its swept rows."""
    label = done_path(path)
    issues = _check_ids(label, done_text.splitlines())
    swept = _rows_by_id(done_text)
    for row_id in _rows_by_id(text):
        if row_id in swept:
            issues.append(f"{path}: key 'id' {row_id!r} is also in {label}; "
                          "an id is unique across both files")
    return issues


def vines(text: str, done_text: str = "") -> list[list[str]]:
    """The queue's rows as vines, each a list of ids in queue order, the
    vines ordered by their first row. Swept rows still join descendants,
    but only ids the live queue holds are returned."""
    live = _rows_by_id(text)
    rows = {**_rows_by_id(done_text), **live}
    parent = {row_id: row_id for row_id in rows}

    def find(row_id: str) -> str:
        while parent[row_id] != row_id:
            parent[row_id] = parent[parent[row_id]]
            row_id = parent[row_id]
        return row_id

    def join(one: str, other: str) -> None:
        parent[find(one)] = find(other)

    by_decision: dict[str, str] = {}
    for row_id, row in rows.items():
        named = list(row["depends_on"]) if _is_string_list(
            row.get("depends_on")) else []
        named.append(row.get("origin"))
        for other in named:
            if isinstance(other, str) and other in rows:
                join(row_id, other)
        decision = row.get("decision")
        if isinstance(decision, str):
            join(row_id, by_decision.setdefault(decision, row_id))
    out: dict[str, list[str]] = {}
    for row_id in live:
        out.setdefault(find(row_id), []).append(row_id)
    return list(out.values())


def moved_lines(head_done: str | None, staged_done: str | None) -> tuple[list[str], str | None]:
    """The lines a commit appends to TODO.done.jsonl, and why the change is
    not such an append (None when it is). The file only grows at its end, by
    whole lines."""
    head, staged = head_done or "", staged_done or ""
    if head_done is not None and staged_done is None:
        return [], "is append-only and cannot be removed"
    if not staged.startswith(head):
        return [], "is append-only: the lines HEAD holds must stay unchanged and first"
    appended = staged[len(head):]
    if appended and head and not head.endswith("\n"):
        if not appended.startswith("\n"):
            return [], "is append-only by whole lines"
        appended = appended[1:]  # frame an earlier unterminated last row
    return appended.splitlines(), None


def queue_before_move(view: "GitView") -> str | None:
    """The staged queue as it stood before rows moved to TODO.done.jsonl:
    the staged queue plus the lines the commit appends there."""
    if view.staged_queue is None:
        return None
    _, problem = moved_lines(view.head_done, view.staged_done)
    appended = (view.staged_done or "")[len(view.head_done or ""):] if problem is None else ""
    if appended and view.head_done and not view.head_done.endswith("\n"):
        appended = appended[1:]
    separator = "\n" if view.staged_queue and not view.staged_queue.endswith("\n") and appended else ""
    return view.staged_queue + separator + appended


def queue_shape(text: str) -> str:
    """Recognise adoption file-wide, including malformed/mixed queue rows."""
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and "spec" in row:
            return "v3"
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and V2_MARKERS.intersection(row):
            return "v2"
    return "legacy"


def migrated(row: dict) -> dict:
    """The only allowed one-time edit to existing rows in phase 1."""
    out = dict(row)
    if "done" in out:
        out["acceptance"] = out.pop("done")
    out["status"] = "open"
    return out


def unordered_lines(text: str | None) -> list[str] | None:
    """Bind every line and its multiplicity, without giving file order meaning."""
    return sorted(text.splitlines()) if text is not None else None


def receipt_path(path: Path, head: str | None, text: str) -> Path | None:
    result = subprocess.run(
        ("git", "-C", str(path.parent), "rev-parse", "--absolute-git-dir"),
        capture_output=True, text=True, check=False)
    if result.returncode:
        return None
    digest = hashlib.sha256(json.dumps(
        [str(path.resolve()), unordered_lines(head), unordered_lines(text)],
        ensure_ascii=False).encode()).hexdigest()
    return Path(result.stdout.strip()) / "todo-writes" / digest


def has_write_receipt(path: Path, head: str | None, text: str) -> bool:
    receipt = receipt_path(path, head, text)
    return receipt is not None and receipt.is_file()


def record_write(path: Path, head: str | None, text: str) -> None:
    receipt = receipt_path(path, head, text)
    if receipt is not None:
        receipt.parent.mkdir(exist_ok=True)
        receipt.write_text("script-issued queue write\n", encoding="utf-8")


def move_receipt_path(path: Path, view: "GitView", text: str, done: str) -> Path | None:
    """Bind a move's archive bytes/order as well as the remaining queue."""
    base = receipt_path(path, view.head_queue, text)
    if base is None:
        return None
    digest = hashlib.sha256(json.dumps(
        [base.name, view.head_done, done], ensure_ascii=False).encode()).hexdigest()
    return base.with_name("move-" + digest)


def record_move(path: Path, view: "GitView", text: str, done: str) -> None:
    receipt = move_receipt_path(path, view, text, done)
    if receipt is not None:
        receipt.parent.mkdir(exist_ok=True)
        receipt.write_text("script-issued whole-vine move\n", encoding="utf-8")


def has_move_receipt(path: Path, view: "GitView", text: str, done: str) -> bool:
    receipt = move_receipt_path(path, view, text, done)
    return receipt is not None and receipt.is_file()


def check_text(path: Path, text: str, policy: Policy | None,
               done_text: str = "") -> Result:
    """Validate a queue's text as if it were the file at ``path``;
    `done_text` is its swept rows, read where a dependency resolves."""
    lines = text.splitlines()
    if queue_shape(text) == "v3":
        import todo_v3
        try:
            todo_v3.validate_rows(todo_v3.queue_root(path), todo_v3.rows_from(text))
        except (ValueError, OSError, UnicodeError) as error:
            return Result(row_count=len(lines), shape="v3", violations=(f"{path}: {error}",))
        return Result(row_count=len(lines), shape="v3")
    shape = queue_shape(text + "\n" + done_text)
    violations: list[str] = []
    for line_number, line in enumerate(lines, start=1):
        violations.extend(_check_row(path, line_number, line, policy, shape))
    if policy is not None:
        violations.extend(_check_ids(path, lines))
        violations.extend(done_id_issues(path, text, done_text))
    for members in depends_on_cycles(text):
        violations.append(f"{path}: rows {', '.join(members)} form a depends_on "
                          "cycle, so none of them can start; take one entry out")
    for row_id, dropped in dropped_dependencies(text, done_text):
        violations.append(f"{path}: row {row_id} depends on dropped row {dropped}, "
                          "a wait that can no longer be met; take it out of depends_on")
    return Result(row_count=len(lines), shape=shape, violations=tuple(violations))


class Undecodable(Exception):
    """A blob git names but whose bytes are not UTF-8."""


def _git_show(directory: Path, spec: str) -> str | None:
    """A blob's text, or None when git cannot name it (no repository, no
    HEAD, the file not tracked).

    A blob that exists but does not decode raises Undecodable rather than
    reading as absent: absence skips the staged rules, so one invalid byte
    would otherwise carry a rewrite past them.
    """
    # A hook in a linked worktree inherits GIT_DIR with no GIT_WORK_TREE, and
    # git then takes the -C directory as the top level, so `:./TODO.jsonl`
    # names no blob and a staged queue reads as deleted. Dropping both lets
    # git find the worktree from the directory itself; GIT_INDEX_FILE stays,
    # since a partial commit stages into a temporary index.
    env = {key: value for key, value in os.environ.items()
           if key not in ("GIT_DIR", "GIT_WORK_TREE")}
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "show", spec),
            capture_output=True, check=False, env=env)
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
    head_done: str | None = None
    staged_done: str | None = None


def git_view(path: Path) -> GitView:
    directory = path.parent
    texts: dict[str, str | None] = {}
    undecodable: dict[str, list[str]] = {"queue": [], "policy": []}
    done = done_path(path)
    for field, spec, label in (
        ("head_queue", f"HEAD:./{path.name}", f"{path} (HEAD)"),
        ("staged_queue", f":./{path.name}", f"{path} (staged)"),
        # The swept rows are the queue's own, so an undecodable blob is
        # refused as the queue's is.
        ("head_done", f"HEAD:./{DONE_NAME}", f"{done} (HEAD)"),
        ("staged_done", f":./{DONE_NAME}", f"{done} (staged)"),
        ("head_policy", f"HEAD:./{POLICY_NAME}",
         f"{directory / POLICY_NAME} (HEAD)"),
        ("staged_policy", f":./{POLICY_NAME}",
         f"{directory / POLICY_NAME} (staged)"),
    ):
        try:
            texts[field] = _git_show(directory, spec)
        except Undecodable as error:
            texts[field] = None
            undecodable["policy" if field.endswith("policy") else "queue"].append(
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
    # V3 no longer uses policy, quotation, expiry, or v2 admission gates. The
    # index and archive still protect structural validity and scripted writes.
    import todo_v3
    # The archive sits where todo_v3 writes it, relative to the queue's root.
    root = todo_v3.queue_root(path)
    try:
        archive = _git_show(root, f"HEAD:./{todo_v3.ARCHIVE}")
        staged_archive = _git_show(root, f":./{todo_v3.ARCHIVE}")
    except Undecodable as error:
        return Result(errors=(f"{path}: v2 archive is not UTF-8: {error}",))
    if (queue_shape(view.head_queue or "") == "v3"
            or queue_shape(view.staged_queue or "") == "v3"
            or (archive is not None and not (view.head_queue or "").strip())
            or (staged_archive is not None and not (view.staged_queue or "").strip())):
        if view.undecodable_queue:
            return Result(errors=view.undecodable_queue)
        problems = [f"{path}: {p}" for p in todo_v3.staged_issues(path, view)]
        # V3 never sweeps rows, so the swept v2 history HEAD holds stays as it
        # is: d-ah-20261013-122756 made it append-only, and nothing appends now.
        if view.head_done is not None and view.staged_done != view.head_done:
            problems.append(f"{done_path(path)}: swept v2 rows are retained unchanged under v3")
        return Result(shape="v3", violations=tuple(problems))
    # A policy blob that will not decode is a policy that exists, so it is
    # refused outright.  A queue blob is refused wherever any policy is in play;
    # Legacy queues with no policy keep their previous index behavior. An
    # adopted HEAD keeps the guard active even if its policy is absent.
    if view.undecodable_policy:
        return Result(errors=view.undecodable_policy + view.undecodable_queue)
    head_shape = queue_shape((view.head_queue or "") + "\n" + (view.head_done or ""))
    # Judged before any move, so a sweep that empties the queue keeps it v2.
    staged_shape = queue_shape((queue_before_move(view) or "") + "\n" + (view.staged_done or ""))
    if view.undecodable_queue and (working_policy
                                   or head_shape == "v2"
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
    if (head_policy is not None and head_policy.inventoried is not None
            and (staged_policy is None
                 or staged_policy.inventoried != head_policy.inventoried)):
        return Result(violations=(
            f"{policy_path}: inventoried cannot be removed or changed once committed",))
    if (head_policy is not None and head_policy.quote_from is not None
            and (staged_policy is None
                 or staged_policy.quote_from != head_policy.quote_from)):
        return Result(violations=(
            f"{policy_path}: quote_from cannot be removed or changed once committed",))
    inventory = (staged_policy is not None
                 and staged_policy.inventoried is not None
                 and (head_policy is None or head_policy.inventoried is None))
    if view.staged_queue is None:
        if inventory and view.head_queue is not None:
            return Result(violations=(f"{path}: inventory queue must be retained",))
        if view.head_queue is not None and head_shape == "v2":
            return Result(violations=(f"{path}: adopted v2 queue must be retained",))
        return Result()
    if (staged_policy is None and head_policy is None
            and head_shape != "v2" and staged_shape != "v2"):
        return Result()

    issues: list[str] = []
    if staged_policy is not None or staged_shape == "v2":
        staged_label = path.with_name(f"{path.name} (staged)")
        issues.extend(check_text(staged_label, view.staged_queue, staged_policy,
                                 view.staged_done or "").violations)
        if queue_before_move(view) != view.staged_queue:
            issues.extend(check_text(staged_label, queue_before_move(view) or "",
                                     staged_policy, view.head_done or "").violations)
    head_rows = _rows_by_id(view.head_queue or "")
    queue_rows = _rows_by_id(view.staged_queue)
    # A row moved to TODO.done.jsonl is judged as the queue held it before
    # the move: every v2 rule below reads the staged queue plus the moved
    # lines. A legacy queue has no done file and keeps its previous rules.
    moved: list[str] = []
    removed: set[str] = set()
    staged_rows = queue_rows
    if head_shape == "v2" or staged_shape == "v2":
        moved, problem = moved_lines(view.head_done, view.staged_done)
        done_label = done_path(path)
        if problem is not None:
            issues.append(f"{done_label}: {problem}")
        moved_rows = _rows_by_id("\n".join(moved))
        staged_rows = {**moved_rows, **queue_rows}
        removed = set(head_rows) - set(queue_rows)
    if moved or removed:
        for vine in vines(queue_before_move(view) or "", view.head_done or ""):
            if removed.intersection(vine) and (
                    not removed.issuperset(vine)
                    or any(staged_rows[row_id].get("status") not in TERMINAL
                           for row_id in vine)):
                issues.append(f"{path}: rows move only as finished whole vines")
        if len(moved_rows) != len(moved) or set(moved_rows) != removed:
            issues.append(
                f"{path}: a row leaves the queue only by moving its line unchanged "
                f"to the end of {done_label} in the same commit; removed "
                f"{sorted(removed) or 'none'}, appended {sorted(moved_rows) or 'none'}")
        elif not has_write_receipt(path, view.head_queue, view.staged_queue):
            issues.append(f"{path}: rows move to {done_label} only through "
                          "run_todo_done.py")
        elif (unordered_lines(queue_before_move(view)) != unordered_lines(view.head_queue)
              and not has_write_receipt(path, view.head_queue, queue_before_move(view))):
            issues.append(f"{path}: a line moved to {done_label} must be the queue's "
                          "line byte for byte, as HEAD holds it or a queue script wrote it")
        elif not has_move_receipt(path, view, view.staged_queue, view.staged_done or ""):
            issues.append(f"{path}: moved lines must stay byte for byte in queue order, "
                          "with the whole-vine move receipt")
    if inventory:
        # Marker addition is the exception's trigger, regardless of queue
        # shape. Receipts never authorise changing its row set or state.
        if len(head_rows) != len((view.head_queue or "").splitlines()):
            issues.append(f"{path}: inventory requires every HEAD row to have a unique id")
        for row_id in sorted(set(head_rows) - set(queue_rows)):
            issues.append(f"{path}: inventory row {row_id} must be retained")
        for row_id in sorted(set(queue_rows) - set(head_rows)):
            issues.append(f"{path}: inventory cannot add row {row_id}")
        for row_id in sorted(set(head_rows) & set(queue_rows)):
            before, after = head_rows[row_id], queue_rows[row_id]
            for field in sorted((set(before) | set(after)) - INVENTORY_FIELDS):
                if ((field in before) != (field in after)
                        or before.get(field) != after.get(field)):
                    issues.append(f"{path}: inventory cannot alter {field!r} of {row_id}")
    # A row HEAD holds as dropped is final on every path, the inventory's
    # included, receipt or not (d-ah-20261011-142414).
    for row_id, before in head_rows.items():
        after = staged_rows.get(row_id)
        if before.get("status") == "dropped" and after is not None and after != before:
            issues.append(f"{path}: dropped row {row_id} is final; work that "
                          "comes back is a new row with origin naming it")
    if head_shape == "v2" or staged_shape == "v2":
        if head_shape == "v2" and staged_shape != "v2":
            issues.append(f"{path}: adopted v2 queue cannot revert to legacy")
        if staged_policy is None:
            issues.append(f"{policy_path}: adopted v2 queue must retain its policy")
        for row_id, before in head_rows.items():
            after = staged_rows.get(row_id)
            if inventory:
                # The shape-independent inventory comparison above applies
                # instead of ordinary immutability or adoption exceptions.
                continue
            elif after is None:
                issues.append(f"{path}: v2 row {row_id} must be retained")
            elif head_shape == "legacy":
                if after != migrated(before):
                    issues.append(f"{path}: migration of {row_id} must only rename "
                                  "done to acceptance and set status open")
            else:
                if before.get("status") == "done" and after.get("status") != "done":
                    issues.append(f"{path}: done row {row_id} is final; a returning defect is a new row")
                for field in V2_IMMUTABLE:
                    if after.get(field) != before.get(field):
                        issues.append(f"{path}: staged change alters {field!r} of "
                                      f"{row_id}; a changed task is a new id")
        controlled_change = any(
            row_id not in head_rows or any(
                row.get(key) != head_rows[row_id].get(key) for key in MUTABLE)
            for row_id, row in staged_rows.items())
        # The initial, exact migration is the one exception, not a worker edit.
        if head_shape == "legacy":
            controlled_change = set(staged_rows) != set(head_rows)
        for row_id in set(staged_rows) - set(head_rows):
            row = staged_rows[row_id]
            if "owned_paths" not in row:
                issues.append(f"{path}: new v2 row {row_id} requires owned_paths")
            if row.get("status") in TERMINAL:
                issues.append(f"{path}: new v2 row {row_id} cannot be admitted "
                              f"{row.get('status')}")
            problem = admission_problem({**_rows_by_id(view.staged_done or ""),
                                         **staged_rows}, row_id)
            if problem is not None:
                issues.append(f"{path}: {problem}")
        if controlled_change and not has_write_receipt(path, view.head_queue,
                                                       queue_before_move(view)):
            issues.append(f"{path}: status (dropped included), reason, depends_on, "
                          "checked, kept and new v2 rows must be written through "
                          "the queue scripts")
    for row_id, row in staged_rows.items():
        before = head_rows.get(row_id)
        if before is None:
            continue
        for field in (() if inventory or head_shape == "v2" or staged_shape == "v2" else IMMUTABLE_FIELDS):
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
        text = read_utf8(path)
    except (OSError, UnicodeError, ValueError) as error:
        return Result(errors=(f"{path}: could not read UTF-8 file: {error}",))

    import todo_v3
    v3 = queue_shape(text) == "v3" or (not text.strip() and (todo_v3.queue_root(path) / todo_v3.ARCHIVE).exists())
    if v3:
        try:
            todo_v3.validate_rows(todo_v3.queue_root(path), todo_v3.rows_from(text))
            issues = ()
        except (ValueError, OSError, UnicodeError) as error:
            issues = (f"{path}: {error}",)
        result = Result(row_count=len(text.splitlines()), shape="v3", violations=issues)
        if not staged:
            return result
        view = check_staged(path, git_view(path))
        return Result(row_count=result.row_count, shape="v3",
                      violations=result.violations + view.violations, errors=view.errors)
    policy, problem = load_policy(path.parent)
    if problem is not None:
        return Result(shape=queue_shape(text), errors=(problem,))
    try:
        done_text = read_done(path)
    except (OSError, UnicodeError, ValueError) as error:
        return Result(errors=(f"{done_path(path)}: could not read UTF-8 file: {error}",))
    result = check_text(path, text, policy, done_text)
    if not staged:
        return result
    view = check_staged(path, git_view(path), working_policy=policy is not None)
    return Result(row_count=result.row_count, shape=result.shape,
                  violations=result.violations + view.violations,
                  errors=view.errors)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, metavar="PATH")
    parser.add_argument("--today", metavar="YYYY-MM-DD",
                        help=f"the day expiry is judged on (default: ${TODAY_ENV}, "
                             "else the local date)")
    parser.add_argument("--expired", action="store_true",
                        help="the audit of d-ah-20261011-124733: fail while any "
                             "row of the given file is expired, whatever changed "
                             "(by default expiry fails only when the staged queue "
                             "changes HEAD's by more than renewals and closings)")
    parser.add_argument("--waits", action="store_true",
                        help="the audit of d-ah-20261011-135836: fail while any "
                             "unfinished row cites an unfinished row id outside "
                             "its depends_on (by default only rows the staged "
                             "queue adds or modifies fail)")
    return parser


def expiry(path: Path, today: date, audit: bool) -> Result:
    """Name every expired row.

    The audit judges the working file and fails while any row is expired.
    By default expiry judges what the commit would record: the index's rows,
    failing only when the index's queue differs from HEAD's other than by
    renewals and closings.  Working-tree changes neither trigger nor satisfy
    it, an index queue equal to HEAD's passes, so a commit that does not
    change the queue is not refused, and renewing or closing stays the way
    out.  Outside git, with no HEAD queue or no staged queue, the default
    names the working file's expired rows and passes.
    """
    view = None if audit else git_view(path)
    if view is not None and view.head_queue is not None and view.staged_queue is not None:
        text = view.staged_queue
    else:
        try:
            text = read_utf8(path)
        except (OSError, UnicodeError, ValueError):
            return Result()
    found = expired_rows(text, today)
    if not found:
        return Result()
    lines = tuple(
        f"{path}: expired row {item.row_id} ({item.status}): {item.days} days "
        f"since checked {item.since.isoformat()}, more than {EXPIRY_DAYS}; "
        "renew it with a reason (new_todo.py renew) or close it"
        for item in found)
    if audit:
        return Result(violations=lines)
    # A sweep follows from a closing, so the queue is compared as it stood
    # before rows moved to TODO.done.jsonl.
    if view is not None and changes_beyond_renewal(view.head_queue,
                                                   queue_before_move(view)):
        return Result(violations=lines + (
            f"{path}: the staged queue changes more than renewals and closings "
            "while rows are expired; renew or close them first",))
    print("\n".join(lines), file=sys.stderr)
    return Result()


def waits(path: Path, audit: bool) -> Result:
    """Name hidden waits and print which unfinished rows are waiting.

    The audit judges the working file and fails on any hidden wait. By
    default the index is judged against HEAD: a hidden wait fails only on a
    row the staged queue adds or modifies, and is named otherwise. Outside
    git, or with no staged queue, the working file's are named and pass.
    """
    view = None if audit else git_view(path)
    staged = view.staged_queue if view is not None else None
    if staged is not None:
        text, done_text = staged, view.staged_done or ""
    else:
        try:
            text = read_utf8(path)
            done_text = read_done(path)
        except (OSError, UnicodeError, ValueError):
            return Result()
    for row_id, status, unmet in waiting(text, Lanes(path.parent), done_text):
        print(f"{path}: row {row_id} ({status}) waits on {', '.join(unmet)}")
    touched = (touched_rows(view.head_queue, staged) if staged is not None
               else set())
    failing: list[str] = []
    for item in hidden_waits(text):
        line = (f"{path}: row {item.row_id} cites unfinished row {item.cited} "
                f"({item.status}) in its body or reason but not in depends_on; "
                "add it with new_todo.py update or close the wait")
        if audit or item.row_id in touched:
            failing.append(line)
        else:
            print(line, file=sys.stderr)
    return Result(violations=tuple(failing))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.path is None:
        print("check_todo.py: no path given", file=sys.stderr)
        return 2
    given = args.today if args.today is not None else os.environ.get(TODAY_ENV)
    today = parse_day(given) if given is not None else date.today()
    if today is None:
        print(f"check_todo.py: today {given!r} is not a YYYY-MM-DD date",
              file=sys.stderr)
        return 2

    result = check_file(args.path)
    if not result.errors and result.shape != "v3":
        late = expiry(args.path, today, args.expired)
        hidden = waits(args.path, args.waits)
        result = Result(row_count=result.row_count, shape=result.shape,
                        violations=result.violations + late.violations
                        + hidden.violations)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    if result.shape is not None:
        print(f"{args.path}: TODO-SHAPE {result.shape}")
    if result.returncode == 0:
        print(f"TODO-OK {result.row_count}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
