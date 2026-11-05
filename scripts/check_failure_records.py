#!/usr/bin/env python3
"""Validate failure records and the hub's collection log.

A failure record is one observed contradiction of one premise: a claim that was
being relied on, and how reality disagreed. It is the fourth governance role
beside the ledger, the queue and the always-loaded layer
(`_dev/plan/failures-design.md`; the role table in
`harness/global/CLAUDE.md`; the reference
`harness/global/reference/governance-failures.md`). Each repository keeps its
own records under `docs/failures/`; leak-check's `collect` copies them into
agent-harness's `docs/failures/collected.jsonl` after its scanner has passed
them. Both shapes are validated here.

Usage:
    python3 scripts/check_failure_records.py                 # this repository
    python3 scripts/check_failure_records.py --root <repo>   # any repository
    python3 scripts/check_failure_records.py --dir <failures-dir>

`--root` names a repository; its failures directory is the first of
`docs/failures`, `report/failures`, `failures` that exists. A repository with no
such directory passes with a count of 0, because the directory is not required
of every tree (the reason is in `check_repo_shape.py`'s docstring: three of the
nine repositories measured on 2026-10-01 keep no `docs/` at all). A directory
that exists and holds no record fails, for the reason `check_decision_records.py`
gives: a gate that validates nothing cannot report a pass.

The record form (the one shape the filer writes):

    # f-ah-YYYYMMDD-HHMMSS

    - id: f-ah-YYYYMMDD-HHMMSS
    - premise: the claim that was relied on, in one sentence
    - source: where it was written, or UNKNOWN
    - broke: how the contradiction was observed
    - decision: d-ah-...  |  UNKNOWN  |  NONE
    - provenance: date=...; actor=...; model=...; observed=...; git=...; run=...

What the form refuses is as deliberate as what it requires. `cause`, `fix`,
`severity` and `owner` are not fields: cause and fix are the review's output,
severity is a judgement the owner makes while reading, and a form that asked
for them would be filled by the agent that just did the fix, which is the one
reader least placed to say what the failure was. `premise` and `broke` cannot
be UNKNOWN: a record whose premise cannot be stated is not a failure record,
and that refusal is the filing test. `source` and `decision` may be UNKNOWN,
because the filer does no searching; `decision` may also be NONE, which is the
review's finding that no unit covered the premise, never the filer's guess.

`observed=` and `git=` are required in provenance because they are captured by
`scripts/new_decision.py failure` without being asked, so their absence means
the record was written by hand around the tool. `run=` is optional: several
records from one run share it so the review does not count one incident four
times.

Like the decision ledger, the directory is append-only. A staged change that
modifies or deletes a committed record is refused; a record is corrected by
filing another. The collection log is append-only too, and is checked more
tightly: its staged content must extend the committed content byte for byte.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

FIELDS = ("id", "premise", "source", "broke", "decision", "provenance")
FORBIDDEN_FIELDS = frozenset({"cause", "fix", "severity", "owner", "lesson"})
NEVER_UNKNOWN = ("id", "premise", "broke")
PROVENANCE_KEYS = ("date=", "actor=", "model=", "observed=", "git=")
PROVENANCE_OPTIONAL = ("run=", "kind=", "basis=", "note=")

ID_RE = re.compile(r"^f-[a-z][a-z0-9]*-\d{8}-\d{3,}$")
UNIT_ID_RE = re.compile(r"^d-[a-z][a-z0-9]*-\d{8}-\d{3,}$")
FIELD_LINE_RE = re.compile(r"^- ([^:]+):(.*)$")

UNKNOWN = "UNKNOWN"
NONE = "NONE"
DECISION_TOKENS = (UNKNOWN, NONE)

FAILURE_DIRS = ("docs/failures", "report/failures", "failures")
LOG_NAME = "collected.jsonl"
JSON_NAME = "failures.jsonl"
SKIP_NAMES = frozenset({"README.md", LOG_NAME})

# The collection log. One JSON object per line, appended by leak-check's
# `collect` and `review`, never edited. Every event names the record it is
# about and the policy it passed under; the states carry different payloads.
EVENT_KEYS = ("repo", "id", "state", "at", "sha256", "scanner", "denylist")
STATES = {
    # The record's five fields, serialised. `fields` is what the scanner saw.
    "collected": ("fields",),
    # The detector's label and file:line fingerprint, never the text.
    "withheld": ("fingerprint",),
    # What the review turned the failure into: check=<path>, policy=<unit>,
    # env=<unit>, or open.
    "reviewed": ("became",),
    # Why it is not a failure (a fix in epistemic language, a preference, a
    # single timeout against a statement about the usual case).
    "rejected": ("reason",),
}
BECAME_RE = re.compile(r"^(check=\S+|policy=d-[a-z][a-z0-9]*-\d{8}-\d{3,}|env=d-[a-z][a-z0-9]*-\d{8}-\d{3,}|open)$")
RECORD_FIELDS_IN_EVENT = ("premise", "source", "broke", "decision", "provenance")


@dataclass(frozen=True)
class Issue:
    path: Path
    message: str
    line: int | None = None

    def format(self) -> str:
        if self.line is None:
            return f"{self.path}: {self.message}"
        return f"{self.path}:{self.line}: {self.message}"


@dataclass
class Record:
    path: Path
    fields: dict[str, str]
    field_lines: dict[str, int]


def parse_record(path: Path, text: str | None = None) -> tuple[Record, list[Issue]]:
    """A top-level markdown field list. Indented lines continue the field
    above them; prose at column 0 is not part of the form."""
    issues: list[Issue] = []
    fields: dict[str, str] = {}
    field_lines: dict[str, int] = {}
    current: str | None = None
    parts: list[str] = []

    def commit() -> None:
        nonlocal current, parts
        if current is not None:
            fields[current] = "\n".join(parts).strip()
        current, parts = None, []

    for number, line in enumerate((path.read_text(encoding="utf-8") if text is None else text).splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        match = FIELD_LINE_RE.match(line)
        if match:
            commit()
            name = match.group(1).strip()
            if name in fields:
                issues.append(Issue(path, f"duplicate field '{name}'", number))
            current = name
            field_lines[name] = number
            rest = match.group(2).strip()
            parts = [rest] if rest else []
            continue
        if current is not None and line[:1].isspace():
            parts.append(line.strip())
    commit()
    return Record(path, fields, field_lines), issues


def check_record(record: Record, namespace: re.Pattern[str] = ID_RE) -> list[Issue]:
    issues: list[Issue] = []
    path, fields, lines = record.path, record.fields, record.field_lines

    for name in FIELDS:
        if name not in fields:
            token = "" if name in NEVER_UNKNOWN else f" (or the literal {UNKNOWN})"
            issues.append(Issue(path, f"missing field '{name}'{token}"))
        elif fields[name] == "":
            issues.append(Issue(path, f"field '{name}' is empty", lines[name]))
    for name in sorted(set(fields) & FORBIDDEN_FIELDS):
        issues.append(Issue(
            path,
            f"field '{name}' is not part of a failure record; cause and fix are "
            "the review's output, severity and owner are judgements made while "
            "reading, and a record that carries them was written from the fix, "
            "not from the premise",
            lines[name]))
    for name in NEVER_UNKNOWN:
        value = fields.get(name, "")
        if value.upper().startswith(UNKNOWN):
            issues.append(Issue(
                path,
                f"field '{name}' cannot be {UNKNOWN}; a record whose premise or "
                "contradiction cannot be stated is not a failure record, and that "
                "refusal is the filing test",
                lines.get(name)))

    record_id = fields.get("id", "")
    if record_id:
        if record_id != path.stem:
            issues.append(Issue(path, f"filename stem '{path.stem}' does not match id '{record_id}'", lines["id"]))
        if not namespace.match(record_id):
            issues.append(Issue(path, f"id '{record_id}' is outside the pattern {namespace.pattern}", lines["id"]))

    decision = fields.get("decision", "")
    if decision and decision not in DECISION_TOKENS and not UNIT_ID_RE.match(decision):
        issues.append(Issue(
            path,
            f"decision '{decision}' is neither a unit id, {UNKNOWN} (not checked at "
            f"filing) nor {NONE} (absence established by the review)",
            lines["decision"]))

    provenance = fields.get("provenance", "")
    if provenance:
        for key in PROVENANCE_KEYS:
            if key not in provenance:
                how = ("captured by scripts/new_decision.py failure; write it by hand only "
                       "with the value the tool would have taken" if key in ("observed=", "git=")
                       else f"write {key}{UNKNOWN} when it cannot be recovered")
                issues.append(Issue(path, f"provenance is missing '{key}'; {how}", lines["provenance"]))
        for part in provenance.split(";"):
            part = part.strip()
            if part and "=" not in part:
                issues.append(Issue(path, f"provenance entry '{part}' is not key=value", lines["provenance"]))
    return issues


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
    # A hook in a linked worktree inherits GIT_DIR with no GIT_WORK_TREE, and git
    # then takes the -C directory as the top level: every staged file of the
    # tree resolved into docs/failures. Dropping both lets git find the worktree
    # from the directory itself; GIT_INDEX_FILE stays, since a partial commit
    # stages into a temporary index the hook has to read.
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    try:
        return subprocess.run(("git", "-C", str(root), *args), capture_output=True, text=True,
                              check=False, env=env)
    except OSError:
        return None


def _repo_root(start: Path) -> Path | None:
    result = _git(start, "rev-parse", "--show-toplevel")
    if result is None or result.returncode != 0:
        return None
    return Path(result.stdout.strip())


def parse_json(text: str, path: Path) -> tuple[list[dict], list[Issue]]:
    records, issues, seen = [], [], set()
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    for number, line in enumerate(lines, 1):
        try:
            def unique(pairs):
                out = {}
                for key, value in pairs:
                    if key in out:
                        raise ValueError(f"duplicate key {key}")
                    out[key] = value
                return out
            record = json.loads(line, object_pairs_hook=unique)
            if not isinstance(record, dict):
                raise ValueError("record is not an object")
        except ValueError as exc:
            issues.append(Issue(path, f"not a JSON record: {exc}", number))
            continue
        record_id = record.get("id")
        if isinstance(record_id, str):
            if record_id in seen:
                issues.append(Issue(path, f"id '{record_id}' is reused", number))
            seen.add(record_id)
        records.append(record)
    return records, issues


def immutable_changes(before: list[dict], after: list[dict]) -> list[str]:
    current = {r.get("id"): r for r in after if isinstance(r.get("id"), str)}
    return [f"{r.get('id')}: committed original fields cannot be changed or removed"
            for r in before if r.get("id") not in current or any(
                current[r["id"]].get(k) != r.get(k) for k in FIELDS)]


def staged_rewrites(directory: Path) -> list[Issue]:
    """Staged modifications and deletions of records already committed, and a
    staged collection log that does not extend the committed one."""
    root = _repo_root(directory)
    if root is None:
        return []
    result = _git(root, "diff", "--cached", "--name-status", "--no-renames", "-z")
    if result is None or result.returncode != 0:
        return []
    fields = result.stdout.split("\0")
    issues: list[Issue] = []
    json_index = _git(root, "show", f":{directory.resolve().relative_to(root).as_posix()}/{JSON_NAME}")
    for status, rel in zip(fields[0::2], fields[1::2]):
        if not status or not rel:
            continue
        path = (root / rel).resolve()
        if path.parent != directory.resolve():
            continue
        if path.name == LOG_NAME:
            if status[0] == "D":
                issues.append(Issue(path, "staged deletion of the collection log; it is append-only"))
            elif status[0] == "M":
                env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
                head = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{rel}"],
                                      capture_output=True, env=env)
                staged = subprocess.run(["git", "-C", str(root), "show", f":{rel}"],
                                        capture_output=True, env=env)
                if head and staged and head.returncode == 0 and staged.returncode == 0 \
                        and not staged.stdout.startswith(head.stdout):
                    issues.append(Issue(
                        path,
                        "staged collection log does not extend the committed one byte "
                        "for byte; events are appended, never edited or removed"))
            continue
        if path.suffix == ".md" and path.name not in SKIP_NAMES and status[0] in ("M", "D"):
            if status[0] == "D" and ID_RE.fullmatch(path.stem) and json_index and json_index.returncode == 0:
                continue
            issues.append(Issue(
                path,
                f"staged change {'deletes' if status[0] == 'D' else 'rewrites'} a committed "
                "failure record; the directory is append-only, so file another record "
                "rather than editing this one"))
    return issues


def check_log(path: Path) -> list[Issue]:
    issues: list[Issue] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            issues.append(Issue(path, "blank line in the collection log", number))
            continue
        try:
            event = json.loads(raw)
        except ValueError as error:
            issues.append(Issue(path, f"not JSON: {error}", number))
            continue
        if not isinstance(event, dict):
            issues.append(Issue(path, "event is not an object", number))
            continue
        for key in EVENT_KEYS:
            if not isinstance(event.get(key), str) or not event[key]:
                issues.append(Issue(path, f"event lacks '{key}'", number))
        state = event.get("state")
        if state not in STATES:
            issues.append(Issue(path, f"state '{state}' is not one of {', '.join(STATES)}", number))
            continue
        for key in STATES[state]:
            if key not in event:
                issues.append(Issue(path, f"a '{state}' event carries '{key}'", number))
        if isinstance(event.get("id"), str) and not ID_RE.match(event["id"]):
            issues.append(Issue(path, f"id '{event['id']}' is not a failure id", number))
        if state == "collected":
            fields = event.get("fields")
            if not isinstance(fields, dict) or set(fields) != set(RECORD_FIELDS_IN_EVENT):
                issues.append(Issue(
                    path, f"'fields' must hold exactly {', '.join(RECORD_FIELDS_IN_EVENT)}", number))
            elif any(not isinstance(v, str) or not v for v in fields.values()):
                issues.append(Issue(path, "'fields' holds an empty value", number))
        if state == "reviewed" and isinstance(event.get("became"), str) \
                and not BECAME_RE.match(event["became"]):
            issues.append(Issue(
                path,
                f"became '{event['became']}' is not check=<path>, policy=<unit>, env=<unit> or open",
                number))
        if state == "withheld" and "text" in event:
            issues.append(Issue(path, "a withheld event must not carry the record text", number))
    return issues


def validate_dir(directory: Path, *, staged_only: bool = True) -> tuple[list[Issue], int]:
    """Every record and the log under one failures directory. Returns the
    issues and the number of records seen."""
    if not directory.is_dir():
        return [], 0
    records = sorted(p for p in directory.iterdir()
                     if p.is_file() and p.suffix == ".md" and p.name not in SKIP_NAMES)
    log = directory / LOG_NAME
    if not records and not log.is_file():
        return [Issue(directory, "failures directory exists and holds no record; a gate "
                                 "that validates nothing cannot report a pass")], 0
    issues: list[Issue] = []
    seen: dict[str, Path] = {}
    for path in records:
        record, parse_issues = parse_record(path)
        issues.extend(parse_issues)
        issues.extend(check_record(record))
        record_id = record.fields.get("id")
        if record_id:
            if record_id in seen:
                issues.append(Issue(path, f"id '{record_id}' is reused (also {seen[record_id]})", record.field_lines["id"]))
            seen[record_id] = path
    if log.is_file():
        issues.extend(check_log(log))
    if staged_only:
        issues.extend(staged_rewrites(directory))
    return issues, len(records)


def find_dir(root: Path) -> Path | None:
    for relative in FAILURE_DIRS:
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    return None


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate failure records and the collection log.")
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--root", type=Path, default=None,
                       help="a repository; its failures directory is looked up "
                            f"({', '.join(FAILURE_DIRS)}). Default: this repository")
    where.add_argument("--dir", type=Path, default=None, help="a failures directory itself")
    parser.add_argument("--no-staged-only", action="store_false", dest="staged_only",
                        help="skip the index-reading append-only guard")
    args = parser.parse_args(argv)

    directory: Path
    if args.dir is not None:
        directory = args.dir
    else:
        root = args.root if args.root is not None else Path(__file__).resolve().parents[1]
        if not root.is_dir():
            print(f"failure-records: {root}: not a directory", file=sys.stderr)
            return 2
        found = find_dir(root)
        if found is None:
            print("FAILURES-OK 0 (no failures directory)")
            return 0
        directory = found
    issues, count = validate_dir(directory, staged_only=args.staged_only)
    for issue in issues:
        print(issue.format(), file=sys.stderr)
    if issues:
        return 1
    print(f"FAILURES-OK {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
