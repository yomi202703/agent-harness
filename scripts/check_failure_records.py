#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
import repo_policy
from one_line_parser import OneLineParser

FIELDS = ("id", "premise", "source", "broke", "decision", "provenance")
FORBIDDEN_FIELDS = frozenset({"cause", "fix", "severity", "owner", "lesson"})
NEVER_UNKNOWN = ("id", "premise", "broke")
PROVENANCE_KEYS = ("date=", "actor=", "model=", "observed=", "git=")

ID_RE = re.compile(r"^f-[a-z][a-z0-9]*-\d{8}-\d{3,}$")
UNIT_ID_RE = re.compile(r"^d-[a-z][a-z0-9]*-\d{8}-\d{3,}$")
FIELD_LINE_RE = re.compile(r"^- ([^:]+):(.*)$")
MARKDOWN_NAME_RE = re.compile(r"^f-[a-z][a-z0-9]*-\d{8}-\d{3,}\.md$")

UNKNOWN = "UNKNOWN"
NONE = "NONE"
DECISION_TOKENS = (UNKNOWN, NONE)

FAILURE_DIRS = ("docs/failures", "report/failures", "failures")
JSON_NAME = "failures.jsonl"
SKIP_NAMES = frozenset({"README.md"})

RECORDS_DIR = "records"
CLOSED_DIR = "docs/failures"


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
                "contradiction cannot be stated is not a failure record",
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
                issues.append(Issue(path, f"provenance is missing '{key}'; write {key}{UNKNOWN} when it "
                                          "cannot be recovered", lines["provenance"]))
        for part in provenance.split(";"):
            part = part.strip()
            if part and "=" not in part:
                issues.append(Issue(path, f"provenance entry '{part}' is not key=value", lines["provenance"]))
    return issues


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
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


def record_problems(record) -> list[str]:
    if not isinstance(record, dict):
        return ["a failure record is a JSON object"]
    if any(not isinstance(record.get(k), str) or not record[k] for k in FIELDS):
        return ["all six original fields must be non-empty strings"]
    fields = {k: record[k] for k in FIELDS}
    fields.update({k: str(record[k]) for k in FORBIDDEN_FIELDS if k in record})
    base = Record(Path(record["id"] + ".md"), fields, {k: 1 for k in fields})
    return [i.message for i in check_record(base)]


def record_store(directory: Path) -> bool:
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
    def files(sub: str) -> list[tuple[Path, str]]:
        target = directory / sub
        if not target.is_dir():
            return []
        return [(path, path.read_text(encoding="utf-8"))
                for path in sorted(target.glob("*.json"), key=lambda p: p.stem)]
    return files


def git_files(root: Path, revision: str, rel: str):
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


def check_json_records(records: list[dict], path: Path, *, store=False) -> list[Issue]:
    return [Issue(path, f"{record.get('id', '?') if isinstance(record, dict) else '?'}: {problem}",
                  None if store else number)
            for number, record in enumerate(records, 1) for problem in record_problems(record)]


def changed_paths(root: Path, *diff: str) -> list[str]:
    result = _git(root, "diff", *diff, "--name-only", "--no-renames", "--ignore-submodules=none", "-z",
                  "--", CLOSED_DIR)
    if result is None or result.returncode != 0:
        raise ValueError(f"git diff {' '.join(diff)} failed in {root}")
    return [name for name in result.stdout.split("\0") if name]


def closed_changes(root: Path) -> list[Issue]:
    top = _repo_root(root)
    if top is None:
        return []
    found = dict.fromkeys(changed_paths(root, "--cached"), "staged")
    config = repo_policy.settings(root)
    head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if config is not None and head is not None and head.returncode == 0:
        for name in changed_paths(root, f"{repo_policy.selected_main_ref(config)}...HEAD"):
            found[name] = "committed on this branch"
    return [Issue(top / name, f"a change {how} under {CLOSED_DIR}/ is refused, so take it out of the branch")
            for name, how in found.items()]


def validate_dir(directory: Path) -> tuple[list[Issue], int]:
    if not directory.is_dir():
        return [], 0
    directory = directory.resolve()
    if record_store(directory):
        records, issues = read_store(worktree_files(directory))
        issues.extend(check_json_records(records, directory / RECORDS_DIR, store=True))
        if not records:
            issues.append(Issue(directory / RECORDS_DIR, "the failure store holds no record"))
        return issues, len(records)
    json_path = directory / JSON_NAME
    if json_path.is_file():
        records, issues = parse_json(json_path.read_text(encoding="utf-8"), json_path)
        issues.extend(check_json_records(records, json_path))
        if not records:
            issues.append(Issue(json_path, "failures file holds no record"))
        if any(directory.glob("f-*.md")):
            issues.append(Issue(directory, "JSON storage cannot also hold markdown failure records"))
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
    return issues, len(records)


def find_dir(root: Path) -> Path | None:
    for relative in FAILURE_DIRS:
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    return None


def committed_failures(root: Path, revision: str) -> list[dict]:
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
    parser = OneLineParser()
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--root", type=Path, default=None)
    where.add_argument("--dir", type=Path, default=None)
    parser.add_argument("--no-staged-only", action="store_false", dest="staged_only")
    args = parser.parse_args(argv)

    directory: Path | None = args.dir
    refused: list[Issue] = []
    if directory is None:
        root = args.root if args.root is not None else Path(__file__).resolve().parents[1]
        if not root.is_dir():
            print(f"failure-records: {root}: not a directory", file=sys.stderr)
            return 2
        if args.staged_only:
            try:
                refused = closed_changes(root.resolve())
            except ValueError as error:
                print(f"failure-records: {error}", file=sys.stderr)
                return 2
        if refused:
            for issue in refused:
                print(issue.format(), file=sys.stderr)
            return 1
        directory = find_dir(root)
    issues, count = validate_dir(directory) if directory is not None else ([], 0)
    for issue in issues:
        print(issue.format(), file=sys.stderr)
    if issues:
        return 1
    print("FAILURES-OK 0 (no failures directory)" if directory is None else f"FAILURES-OK {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
