#!/usr/bin/env python3
"""Validate failure records: each one a premise, its source, how it broke,
the decision it realised and its provenance, and nothing else.

Usage: python3 scripts/check_failure_records.py [--root <repo> | --dir <directory>]

Agent-harness stores one file per record (docs/specs/local-main-pr-only.md
item 2), recognised by its `records/` directory under docs/failures/:
`records/<id>.json` holds a failure's six original fields and is never
rewritten. `status/` and `events/` beside it stay record directories whose
files are never rewritten or deleted, but nothing reads their contents
(docs/specs/failure-merge.md). A repository with no record directory may keep
one JSON object per line in failures.jsonl (original fields are immutable;
any other key is not read), and one with neither keeps the markdown form and
its append-only gate.

Failures are gathered into an idea row with `scripts/todo_v3.py merge
--failure`, never processed by themselves; `committed_failures` is the reader
`todo_v3.py` uses for that. See harness/global/reference/governance-failures.md
for the field meanings. No cause, fix, severity, owner or lesson belongs in a
failure record. A repository without a failures directory passes; an existing
empty directory fails because it validates no records.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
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
MARKDOWN_NAME_RE = re.compile(r"^f-[a-z][a-z0-9]*-\d{8}-\d{3,}\.md$")
OBSERVED_RE = re.compile(r"(?:^|;)\s*observed=(\d{4}-\d{2}-\d{2})")

UNKNOWN = "UNKNOWN"
NONE = "NONE"
DECISION_TOKENS = (UNKNOWN, NONE)

FAILURE_DIRS = ("docs/failures", "report/failures", "failures")
LOG_NAME = "collected.jsonl"
JSON_NAME = "failures.jsonl"
SKIP_NAMES = frozenset({"README.md"})

# The one-file-per-record store: directories under the failures directory.
# Only records/ is read; status/ and events/ are kept as record directories
# until their files are removed together with these names.
RECORDS_DIR = "records"
STATUS_DIR = "status"
EVENTS_DIR = "events"
STORE_DIRS = (RECORDS_DIR, STATUS_DIR, EVENTS_DIR)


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


@contextmanager


def failure_lock(directory: Path):
    """Both writers lock the same file, including across linked worktrees."""
    common = _git(directory, "rev-parse", "--git-common-dir")
    base = (directory / common.stdout.strip()).resolve() if common and common.returncode == 0 else directory
    try:
        import fcntl
    except ImportError:  # native Windows
        fcntl = None
    with (base / "failures-json.lock").open("a+") as stream:
        if fcntl is not None:
            fcntl.flock(stream, fcntl.LOCK_EX)
        else:
            import msvcrt
            stream.seek(0)
            while True:
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:  # LK_LOCK gives up after ten seconds
                    continue
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(stream, fcntl.LOCK_UN)
            else:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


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


def record_problems(record) -> list[str]:
    """Why one JSON failure record is invalid: its six original fields are
    checked as the markdown form checks them; no other key is read."""
    if not isinstance(record, dict):
        return ["a failure record is a JSON object"]
    if any(not isinstance(record.get(k), str) or not record[k] for k in FIELDS):
        return ["all six original fields must be non-empty strings"]
    fields = {k: record[k] for k in FIELDS}
    fields.update({k: str(record[k]) for k in FORBIDDEN_FIELDS if k in record})
    base = Record(Path(record["id"] + ".md"), fields, {k: 1 for k in fields})
    return [i.message for i in check_record(base)]


def record_store(directory: Path) -> bool:
    """Whether this failures directory keeps one file per record."""
    return (directory / RECORDS_DIR).is_dir()


def _object(text: str, path: Path) -> tuple[dict | None, Issue | None]:
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate key {key}")
            out[key] = value
        return out
    try:
        value = json.loads(text, object_pairs_hook=unique)
    except ValueError as exc:
        return None, Issue(path, f"not a JSON record: {exc}")
    if not isinstance(value, dict):
        return None, Issue(path, "a record is a JSON object")
    return value, None


def worktree_files(directory: Path):
    """A reader of the store's files in the working tree: sub -> [(path, text)]."""
    def files(sub: str) -> list[tuple[Path, str]]:
        target = directory / sub
        if not target.is_dir():
            return []
        return [(path, path.read_text(encoding="utf-8"))
                for path in sorted(target.glob("*.json"), key=lambda p: p.stem)]
    return files


def git_files(root: Path, revision: str, rel: str):
    """A reader of the store's files at a revision (`HEAD`, or "" for the
    index), read in one `git cat-file --batch`: sub -> [(path, text)]."""
    cache: dict[str, list[tuple[Path, str]]] = {}

    def files(sub: str) -> list[tuple[Path, str]]:
        if sub in cache:
            return cache[sub]
        prefix = f"{rel}/{sub}/"
        if revision:
            listed = _git(root, "ls-tree", "-z", "--name-only", f"{revision}:{rel}/{sub}")
            names = [prefix + n for n in (listed.stdout.split("\0") if listed and listed.returncode == 0 else [])
                     if n.endswith(".json") and "/" not in n]
        else:
            listed = _git(root, "ls-files", "-z", "--", prefix)
            names = [n for n in (listed.stdout.split("\0") if listed and listed.returncode == 0 else [])
                     if n.endswith(".json") and "/" not in n[len(prefix):]]
        names.sort(key=lambda n: Path(n).stem)
        out = []
        if names:
            env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
            done = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], capture_output=True, env=env,
                                  input="".join(f"{revision}:{n}\n" for n in names).encode())
            data, offset = done.stdout, 0
            for name in names:
                end = data.index(b"\n", offset)
                header = data[offset:end].split()
                if len(header) != 3:
                    raise ValueError(f"cannot read {name} at {revision or 'the index'}")
                size = int(header[2])
                out.append((Path(name), data[end + 1:end + 1 + size].decode("utf-8")))
                offset = end + 1 + size + 1
        cache[sub] = out
        return out
    return files


def read_store(files) -> tuple[list[dict], list[Issue]]:
    """(records, issues) of a store's `records/` directory.

    `files` is a reader from worktree_files or git_files.
    """
    issues: list[Issue] = []
    records: list[dict] = []
    for path, text in files(RECORDS_DIR):
        record, issue = _object(text, path)
        if issue:
            issues.append(issue)
            continue
        if record.get("id") != path.stem:
            issues.append(Issue(path, "a failure record is named by its id"))
            continue
        if set(record) != set(FIELDS):
            issues.append(Issue(path, "a failure record holds exactly its six original fields"))
            continue
        records.append(record)
    return records, issues


def write_store(directory: Path, sub: str, record: dict, name: str | None = None) -> Path:
    """Write one new file of the store under `<repo>/docs/failures/`; a
    failure record is named by its id, every other one by the clock."""
    import records as store
    root = directory.parents[1]
    rel = f"{directory.relative_to(root).as_posix()}/{sub}"
    try:
        if name is not None:
            return store.write_named(root, rel, name, record)
        return store.write(root, rel, record)
    except store.RecordError as exc:
        raise ValueError(str(exc)) from exc


def immutable_changes(before: list[dict], after: list[dict]) -> list[str]:
    # A committed id held twice (a merge where both sides changed it) is kept
    # when every staged line with that id keeps one of its committed variants.
    variants: dict = {}
    for r in before:
        variants.setdefault(r.get("id"), []).append(tuple(r.get(k) for k in FIELDS))
    current: dict = {}
    for r in after:
        if isinstance(r.get("id"), str):
            current.setdefault(r["id"], []).append(tuple(r.get(k) for k in FIELDS))
    return [f"{i}: committed original fields cannot be changed or removed"
            for i, kept in variants.items()
            if i not in current or any(c not in kept for c in current[i])]


def check_json_records(records: list[dict], path: Path, *, store=False) -> list[Issue]:
    return [Issue(path, f"{record.get('id', '?') if isinstance(record, dict) else '?'}: {problem}",
                  None if store else number)
            for number, record in enumerate(records, 1) for problem in record_problems(record)]


def staged_json(directory: Path, root: Path) -> list[Issue]:
    path = directory / JSON_NAME
    rel = path.relative_to(root).as_posix()
    head = _git(root, "show", f"HEAD:{rel}")
    index = _git(root, "show", f":{rel}")
    if not index or index.returncode:
        return [Issue(path, "committed failure records cannot be deleted")] if head and head.returncode == 0 else []
    unchanged = bool(head and head.returncode == 0 and head.stdout == index.stdout)
    after, issues = parse_json(index.stdout, path)
    # A committed markdown record leaves the index only when the staged JSON
    # keeps every field, whether or not the JSON itself changed.
    markdown = []
    listing = _git(root, "ls-tree", "--name-only", "HEAD", "--", directory.relative_to(root).as_posix() + "/")
    if listing and listing.returncode == 0:
        for name in listing.stdout.splitlines():
            if not MARKDOWN_NAME_RE.fullmatch(Path(name).name):
                continue
            staged = _git(root, "cat-file", "-e", ":" + name) if unchanged else None
            if staged and staged.returncode == 0:
                continue
            blob = _git(root, "show", "HEAD:" + name)
            if blob and blob.returncode == 0:
                # parse_record's markdown continuation rules remain authoritative.
                markdown.append(parse_record(Path(name), blob.stdout)[0].fields)
    if unchanged:
        return [Issue(path, message) for message in immutable_changes(markdown, after)]
    issues.extend(check_json_records(after, path))
    # The committed copy's own defects (a reused id, a malformed line) are
    # what a staged change repairs, so they do not refuse it.
    before = parse_json(head.stdout, path)[0] if head and head.returncode == 0 else []
    before.extend(markdown)
    issues.extend(Issue(path, message) for message in immutable_changes(before, after))
    return issues


def staged_store(directory: Path) -> list[Issue]:
    """The index's view of a one-file-per-record store: a rewrite or deletion
    of a committed file under any store directory is refused."""
    root = _repo_root(directory)
    if root is None:
        return []
    rel = directory.relative_to(root).as_posix()
    result = _git(root, "diff", "--cached", "--name-status", "--no-renames", "-z", "--",
                  *(f"{rel}/{sub}/" for sub in STORE_DIRS))
    if result is None or result.returncode != 0:
        return []
    fields = result.stdout.split("\0")
    issues: list[Issue] = []
    for status, name in zip(fields[0::2], fields[1::2]):
        if status and name and status[0] in ("M", "D", "T"):
            issues.append(Issue(root / name, f"staged change {'deletes' if status[0] == 'D' else 'rewrites'} "
                                             "a committed failure store file; records are never rewritten "
                                             "or deleted, so write a new record instead"))
    return issues


def staged_rewrites(directory: Path) -> list[Issue]:
    """Staged modifications and deletions of records already committed."""
    start = directory
    while not start.exists() and start != start.parent:
        start = start.parent
    root = _repo_root(start)
    if root is None:
        return []
    result = _git(root, "diff", "--cached", "--name-status", "--no-renames", "-z")
    if result is None or result.returncode != 0:
        return []
    fields = result.stdout.split("\0")
    issues: list[Issue] = staged_json(directory.resolve(), root)
    json_index = _git(root, "show", f":{directory.resolve().relative_to(root).as_posix()}/{JSON_NAME}")
    for status, rel in zip(fields[0::2], fields[1::2]):
        if not status or not rel:
            continue
        path = (root / rel).resolve()
        if path.parent != directory.resolve():
            continue
        if path.suffix == ".md" and path.name not in SKIP_NAMES and status[0] in ("M", "D"):
            if status[0] == "D" and ID_RE.fullmatch(path.stem) and json_index and json_index.returncode == 0:
                # staged_json checks that the replacement keeps every field.
                continue
            issues.append(Issue(
                path,
                f"staged change {'deletes' if status[0] == 'D' else 'rewrites'} a committed "
                "failure record; the directory is append-only, so file another record "
                "rather than editing this one"))
    return issues


def validate_dir(directory: Path, *, staged_only: bool = True) -> tuple[list[Issue], int]:
    """Every record under one failures directory. Returns the issues and the
    number of records seen."""
    if not directory.is_dir():
        return staged_rewrites(directory.resolve()) if staged_only else [], 0
    directory = directory.resolve()
    if record_store(directory):
        # The old shared files may still sit beside the store; nothing reads them.
        records, issues = read_store(worktree_files(directory))
        issues.extend(check_json_records(records, directory / RECORDS_DIR, store=True))
        if not records:
            issues.append(Issue(directory / RECORDS_DIR, "the failure store holds no record"))
        if staged_only:
            issues.extend(staged_store(directory))
        return issues, len(records)
    json_path = directory / JSON_NAME
    if json_path.is_file():
        records, issues = parse_json(json_path.read_text(encoding="utf-8"), json_path)
        issues.extend(check_json_records(records, json_path))
        if not records:
            issues.append(Issue(json_path, "failures file holds no record"))
        if any(directory.glob("f-*.md")):
            issues.append(Issue(directory, "JSON storage cannot also hold markdown failure records"))
        if staged_only:
            issues.extend(staged_rewrites(directory))
        return issues, len(records)
    records = sorted(p for p in directory.iterdir()
                     if p.is_file() and p.suffix == ".md" and p.name not in SKIP_NAMES)
    if not records:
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
    if staged_only:
        issues.extend(staged_rewrites(directory))
    return issues, len(records)


def find_dir(root: Path) -> Path | None:
    for relative in FAILURE_DIRS:
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    return None


def observed_day(record: dict) -> str:
    """The date reality contradicted the premise: provenance `observed=`,
    else its `date=`, else the empty string."""
    provenance = record.get("provenance", "")
    match = OBSERVED_RE.search(provenance) if isinstance(provenance, str) else None
    if match:
        return match.group(1)
    match = re.search(r"(?:^|;)\s*date=(\d{4}-\d{2}-\d{2})", provenance) if isinstance(provenance, str) else None
    return match.group(1) if match else ""


def committed_failures(root: Path, revision: str) -> list[dict]:
    """Each failure record of `root` at `revision`, in the place and form this
    checker reads there, as its six original fields; nothing else is read.

    The failures directory is the first of FAILURE_DIRS that is a tree at the
    revision; it holds `records/`, `failures.jsonl` or markdown records. A
    record that is not valid in its form is left out, since it is not a
    failure in that sense."""
    for rel in FAILURE_DIRS:
        kind = _git(root, "cat-file", "-t", f"{revision}:{rel}")
        if kind is not None and kind.returncode == 0 and kind.stdout.strip() == "tree":
            break
    else:
        return []
    found: list[dict] = []
    has_store = _git(root, "cat-file", "-t", f"{revision}:{rel}/{RECORDS_DIR}")
    if has_store is not None and has_store.returncode == 0 and has_store.stdout.strip() == "tree":
        records, _ = read_store(git_files(root, revision, rel))
        found = [r for r in records if not record_problems(r)]
    else:
        text = _git(root, "show", f"{revision}:{rel}/{JSON_NAME}")
        if text is not None and text.returncode == 0:
            records, _ = parse_json(text.stdout, Path(rel) / JSON_NAME)
            found = [{k: r[k] for k in FIELDS} for r in records if not record_problems(r)]
        else:
            listed = _git(root, "ls-tree", "--name-only", f"{revision}:{rel}")
            for name in sorted(listed.stdout.splitlines() if listed and listed.returncode == 0 else []):
                if not MARKDOWN_NAME_RE.fullmatch(name):
                    continue
                blob = _git(root, "show", f"{revision}:{rel}/{name}")
                if blob is None or blob.returncode:
                    continue
                record, problems = parse_record(Path(name), blob.stdout)
                if not problems and not check_record(record):
                    found.append({k: record.fields[k] for k in FIELDS})
    unique: dict[str, dict] = {}
    for record in found:
        unique.setdefault(record["id"], record)
    return list(unique.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate failure records.")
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
            if args.staged_only:
                issues = [issue for relative in FAILURE_DIRS
                          for issue in staged_rewrites((root / relative).resolve())]
                for issue in issues:
                    print(issue.format(), file=sys.stderr)
                if issues:
                    return 1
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
