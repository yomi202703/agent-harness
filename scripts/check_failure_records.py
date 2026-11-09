#!/usr/bin/env python3
"""Validate failure records, protection trials, and the collection log.

Usage: python3 scripts/check_failure_records.py [--root <repo> | --dir <directory>]

Agent-harness stores one file per record (docs/specs/local-main-pr-only.md
item 2), recognised by its directories under docs/failures/: `records/<id>.json`
holds a failure's six original fields and is never rewritten; each change of
its status is a new file under `status/` naming the failure, and its current
status is the newest one (`recorded` when it has none); each same-failure link
is a file under `links/` and each collection event a file under `events/`.
Enforced records are checked, at their current status, against their
historical trial shape and current mechanism. A staged status record that
adds a proof is replayed in clean clones, and a staged rewrite or deletion of
any of these files is refused.
A repository with no record directories may keep one JSON object per line in
failures.jsonl (status may change there; original fields are immutable;
added or changed staged proofs are replayed), and one with neither keeps the
markdown form and append-only gate. Collection events in collected.jsonl
remain append-only byte for byte.

See harness/global/reference/governance-failures.md for the field meanings,
trial protocol and demotion workflow. No cause, fix, severity, owner or lesson
belongs in a failure record. A repository without a failures directory passes;
an existing empty directory fails because it validates no records.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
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

UNKNOWN = "UNKNOWN"
NONE = "NONE"
DECISION_TOKENS = (UNKNOWN, NONE)

FAILURE_DIRS = ("docs/failures", "report/failures", "failures")
LOG_NAME = "collected.jsonl"
JSON_NAME = "failures.jsonl"
SKIP_NAMES = frozenset({"README.md", LOG_NAME})

# The one-file-per-record store: directories under the failures directory.
RECORDS_DIR = "records"
STATUS_DIR = "status"
LINKS_DIR = "links"
EVENTS_DIR = "events"
STORE_DIRS = (RECORDS_DIR, STATUS_DIR, LINKS_DIR, EVENTS_DIR)
STATUS_FIELDS = ("status", "check", "tried", "prevented")
CLOCK_NAME_RE = re.compile(r"^\d{8}-\d{6}(?:-\d{5})?$")

# Links between failure records, kept apart from the records like decision
# relations: one link per line, append-only. "Same failure as" is the only
# meaning; records joined by links form one group proved by one trial.
RELATIONS_NAME = "relations.jsonl"
LINK_TYPE = "same-failure"
LINK_KEYS = ("subject", "type", "object", "provenance")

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


def marker(record_id: str) -> str:
    return f"protected {record_id}: read docs/failures/failures.jsonl id {record_id} for the reason"


def has_marker(output: str, record_id: str) -> bool:
    # Lines end only at "\n" (an optional "\r" before it): str.splitlines()
    # would also cut at "\r", form feeds and other separators, so a marker
    # after them inside one longer line would count.
    return any(line.removesuffix("\r") == marker(record_id) for line in output.split("\n"))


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


def replace_json(path: Path, records: list[dict]) -> None:
    """Caller holds failure_lock; readers see either complete version."""
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".failures-", delete=False) as stream:
            name = stream.name
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        # NamedTemporaryFile creates 0600; keep the tracked file's own mode.
        os.chmod(name, stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644)
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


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


def link_problem(link, ids) -> str | None:
    """Why one same-failure link is invalid, or None."""
    if not isinstance(link, dict) or set(link) != set(LINK_KEYS) or any(
            not isinstance(link[k], str) or not link[k] for k in LINK_KEYS):
        return "a link holds exactly subject, type, object and provenance as non-empty strings"
    if link["type"] != LINK_TYPE:
        return f"link type '{link['type']}' is not {LINK_TYPE}; no other relation between failures is recorded"
    if link["subject"] == link["object"]:
        return "a link joins two different failures"
    absent = [x for x in (link["subject"], link["object"]) if x not in ids]
    if absent:
        return f"link names {', '.join(absent)}, absent from the failure records"
    return None


def parse_links(text: str, path: Path, ids) -> tuple[list[dict], list[Issue]]:
    """The valid same-failure links, and an issue for every other line."""
    links, issues = [], []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    ids = set(ids)
    for number, line in enumerate(lines, 1):
        try:
            link = json.loads(line)
        except ValueError as exc:
            issues.append(Issue(path, f"not a JSON link: {exc}", number))
            continue
        problem = link_problem(link, ids)
        if problem:
            issues.append(Issue(path, problem, number))
            continue
        links.append(link)
    return links, issues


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


def read_store(files) -> tuple[list[dict], list[dict], list[dict], list[Issue]]:
    """(records at their current status, links, events, issues) of a store.

    `files` is a reader from worktree_files or git_files. A record's current
    status is its newest status record, and `recorded` when it has none.
    """
    issues: list[Issue] = []
    records: dict[str, dict] = {}
    for path, text in files(RECORDS_DIR):
        record, issue = _object(text, path)
        if issue:
            issues.append(issue)
            continue
        if record.get("id") != path.stem:
            issues.append(Issue(path, "a failure record is named by its id"))
            continue
        if set(record) != set(FIELDS):
            issues.append(Issue(path, "a failure record holds exactly its six original fields; "
                                      "its status is a status record"))
            continue
        records[path.stem] = record
    current: dict[str, dict] = {}
    for path, text in files(STATUS_DIR):
        status, issue = _object(text, path)
        if issue:
            issues.append(issue)
            continue
        if not CLOCK_NAME_RE.match(path.stem):
            issues.append(Issue(path, "a status record is named by a clock id"))
        failure = status.get("failure")
        if failure not in records:
            issues.append(Issue(path, f"status record names no failure record: {failure!r}"))
            continue
        if set(status) - {"failure", *STATUS_FIELDS}:
            issues.append(Issue(path, "a status record holds failure, status, check, tried and prevented only"))
            continue
        current[failure] = {k: v for k, v in status.items() if k != "failure"}
    merged = [dict(record, **current.get(identity, {"status": "recorded"}))
              for identity, record in records.items()]
    links = []
    for path, text in files(LINKS_DIR):
        link, issue = _object(text, path)
        problem = issue.message if issue else link_problem(link, records)
        if problem:
            issues.append(Issue(path, problem))
        else:
            links.append(link)
    events = []
    for path, text in files(EVENTS_DIR):
        event, issue = _object(text, path)
        if issue:
            issues.append(issue)
            continue
        issues.extend(Issue(path, message) for message in event_problems(event))
        events.append(event)
    return merged, links, events, issues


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


def append_link(directory: Path, subject: str, object_: str, provenance: str) -> dict:
    """Write one same-failure link (a new links file, or a line appended under
    the failure lock to relations.jsonl); refuse an invalid one."""
    path = directory / RELATIONS_NAME
    link = dict(subject=subject, type=LINK_TYPE, object=object_, provenance=provenance)
    if record_store(directory):
        records, _, _, _ = read_store(worktree_files(directory))
        problem = link_problem(link, {r["id"] for r in records})
        if problem:
            raise ValueError(problem)
        write_store(directory, LINKS_DIR, link)
        return link
    line = json.dumps(link, ensure_ascii=False) + "\n"
    with failure_lock(directory):
        records, _ = parse_json((directory / JSON_NAME).read_text(encoding="utf-8"), directory / JSON_NAME)
        _, issues = parse_links(line, path, [r.get("id") for r in records])
        if issues:
            raise ValueError("; ".join(i.message for i in issues))
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        if existing and not existing.endswith("\n"):
            raise ValueError(f"{path} does not end with a newline")
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line)
    return link


def groups(ids, links) -> dict[str, frozenset[str]]:
    """Each id's same-failure group: the ids its links join, transitively."""
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for link in links:
        a, b = link.get("subject"), link.get("object")
        if a in parent and b in parent:
            parent[find(a)] = find(b)
    members: dict[str, set[str]] = {}
    for i in parent:
        members.setdefault(find(i), set()).add(i)
    return {i: frozenset(members[find(i)]) for i in parent}


def proof_id(record: dict, ids) -> str | None:
    """The group member whose marker the record's proof carries."""
    output = record.get("prevented", {}).get("output") if isinstance(record.get("prevented"), dict) else None
    if not isinstance(output, str):
        return None
    return next((i for i in sorted(ids) if has_marker(output, i)), None)


def denies(output: str) -> bool:
    """A Claude Code hook's JSON answer that stops the operation."""
    for text in (output.strip(), *output.splitlines()):
        try:
            answer = json.loads(text)
        except ValueError:
            continue
        if not isinstance(answer, dict):
            continue
        specific = answer.get("hookSpecificOutput")
        if (answer.get("decision") == "block" or answer.get("continue") is False or
                isinstance(specific, dict) and specific.get("permissionDecision") == "deny"):
            return True
    return False


def lets_through(result: dict, record_id: str) -> bool:
    """A hook result at tried.before: neither a block (exit 2 or a deny
    answer) nor the marker."""
    return (result["exit_code"] != 2 and not denies(result["output"])
            and not has_marker(result["output"], record_id))


def record_shape(record: dict, ids=None, *, earlier_stop=False) -> list[str]:
    """Validate data without running anything, also for pending recorded trials.

    ids is the record's same-failure group; its proof may carry the marker of
    any member, since one trial proves the whole group. earlier_stop also
    accepts a stop record in the failures-json shape, with no tried.before:
    collection reads other repositories, which this lane does not handle
    (failure-auto-resolve Finished 1)."""
    ids = set(ids or ()) | {record.get("id", "")}
    problems = []
    if set(record) - set(FIELDS) - {"status", "check", "tried", "prevented"}:
        problems.append("unknown fields in failure record")
    if any(not isinstance(record.get(k), str) or not record[k] for k in FIELDS):
        problems.append("all six original fields must be non-empty strings")
    else:
        base = Record(Path(record["id"] + ".md"), {k: record[k] for k in FIELDS}, {k: 1 for k in FIELDS})
        problems.extend(i.message for i in check_record(base))
    status = record.get("status")
    if status not in ("recorded", "enforced"):
        problems.append("status must be recorded or enforced")
    if status == "recorded" and "prevented" in record:
        problems.append("recorded record cannot carry prevented; remove prevented when demoting")
    if status == "enforced" and not {"check", "tried", "prevented"} <= record.keys():
        problems.append("enforced requires check, tried and prevented")
    check = record.get("check")
    if "check" in record and (not isinstance(check, str) or not check or check.startswith("-") or "\0" in check or
                             Path(check).is_absolute() or ".." in Path(check).parts or
                             Path(check).as_posix() != check or check == "."):
        problems.append("check must be a repository-relative file path")
    tried = record.get("tried")
    earlier = earlier_stop and isinstance(tried, dict) and tried.get("kind") == "stop" and "before" not in tried
    if "tried" in record:
        if not isinstance(tried, dict) or tried.get("kind") not in ("stop", "fix"):
            problems.append("tried.kind must be stop or fix")
        else:
            kind = tried["kind"]
            keys = {"kind", "command", "commit", "before"} | ({"input"} if kind == "stop" else set())
            if earlier:
                keys.discard("before")
            if set(tried) != keys:
                problems.append(f"tried {kind} requires exactly {sorted(keys)}")
            for key in sorted(keys & {"commit", "before"}):
                if not isinstance(tried.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", tried[key]):
                    problems.append(f"tried.{key} must be a full git commit")
            command = tried.get("command")
            if not isinstance(command, list) or not command or any(not isinstance(a, str) or "\0" in a for a in command):
                problems.append("tried.command must be argv strings")
            elif kind == "stop":
                if not isinstance(check, str) or command[:2] != ["python3", check]:
                    problems.append("stop command must start with python3 and check")
            elif (not isinstance(check, str) or len(command) != 6 or
                  command[:5] != ["python3", "-m", "pytest", "-q", "-s"] or
                  not command[5].startswith(check + "::") or not command[5][len(check) + 2:]):
                problems.append("fix command must be python3 -m pytest -q -s <check>::<test name>")
            if kind == "stop" and not isinstance(tried.get("input"), str):
                problems.append("tried.input must be a string")
    if "prevented" in record:
        proof = record["prevented"]
        kind = tried.get("kind") if isinstance(tried, dict) else None
        keys = {"exit_code", "output"} | (set() if earlier else {"before"})
        def result_ok(value):
            return (isinstance(value, dict) and type(value.get("exit_code")) is int
                    and isinstance(value.get("output"), str))
        if not result_ok(proof) or set(proof) != keys:
            problems.append("prevented must hold exactly the structured run results")
        else:
            record_id = proof_id(record, ids)
            if record_id is None:
                problems.append("prevented.output lacks the whole marker line of this failure or its group")
            elif kind == "fix":
                before = proof["before"]
                if not result_ok(before) or set(before) != {"exit_code", "output"}:
                    problems.append("prevented.before must hold exit_code and output")
                elif (proof["exit_code"] != 0 or before["exit_code"] == 0 or has_marker(before["output"], record_id)):
                    problems.append("fix proof must be red without marker before and green with marker after")
            elif kind == "stop" and not earlier:
                hooks = proof["before"]
                if not isinstance(hooks, list) or any(
                        not result_ok(h) or set(h) != {"hook", "exit_code", "output"} or
                        not isinstance(h["hook"], str) for h in hooks):
                    problems.append("prevented.before must list each declared hook's hook, exit_code and output")
                elif not all(lets_through(h, record_id) for h in hooks):
                    problems.append("stop proof needs every hook declared at tried.before to let the operation through")
    return problems


def trial_key(record: dict, proof: str | None) -> str:
    return json.dumps([record.get("check"), record.get("tried"), proof], sort_keys=True)


DEMOTE_LINE = "set status to recorded and remove prevented"
DEMOTE_STORE = "write a new status record with status recorded and no prevented"


def check_json_records(records: list[dict], path: Path, root: Path, *, live=True, links=(),
                       store=False) -> list[Issue]:
    issues = []
    group_of = groups([r["id"] for r in records if isinstance(r.get("id"), str)], links)
    # One check and one trial serve a whole group: each is judged once.
    history: dict[str, str | None] = {}
    current: dict[str, str | None] = {}
    for number, record in enumerate(records, 1):
        record_id = record.get("id", "?")
        ids = group_of.get(record_id, frozenset({record_id}))
        problems = record_shape(record, ids)
        if not problems and record["status"] == "enforced":
            # Imported lazily because the runner shares this module's schema.
            import try_failure
            proof = proof_id(record, ids)
            key = trial_key(record, proof)
            if key not in history:
                try:
                    # Finished 3: a bad trial history makes the record invalid; it
                    # is not a lost mechanism (Finished 5), so no reproduce warning.
                    try_failure.validate_history(root, record, proof)
                    history[key] = None
                except (OSError, ValueError) as exc:
                    history[key] = f"invalid enforced trial history: {exc}"
            if history[key]:
                problems.append(history[key])
            try:
                if live and not problems:
                    if key not in current:
                        current[key] = None
                        check = root / record["check"]
                        tracked = _git(root, "ls-files", "--error-unmatch", "--", record["check"])
                        if (not check.is_file() or not tracked or tracked.returncode or
                                proof not in check.read_text(encoding="utf-8")):
                            current[key] = "check is missing, untracked or no longer contains its id"
                        else:
                            result = try_failure.run_command(root, record)
                            if not has_marker(result["output"], proof) or (
                                    record["tried"]["kind"] == "fix" and result["exit_code"] != 0):
                                current[key] = "check no longer confirms protection"
                    if current[key]:
                        raise ValueError(current[key])
            except (OSError, ValueError) as exc:
                problems.append(f"{record['check']}: {exc}; failure may reproduce and must be checked again; "
                                + (DEMOTE_STORE if store else DEMOTE_LINE))
        issues.extend(Issue(path, f"{record_id}: {p}", None if store else number) for p in problems)
    return issues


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
            if not re.fullmatch(r"f-[a-z][a-z0-9]*-\d{8}-\d{3,}\.md", Path(name).name):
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
    staged_links = _git(root, "show", f":{(directory / RELATIONS_NAME).relative_to(root).as_posix()}")
    links = parse_links(staged_links.stdout, directory / RELATIONS_NAME,
                        [r.get("id") for r in after])[0] if staged_links and staged_links.returncode == 0 else []
    group_of = groups([r["id"] for r in after if isinstance(r.get("id"), str)], links)
    issues.extend(check_json_records(after, path, root, live=False, links=links))
    # The committed copy's own defects (a reused id, a malformed line) are
    # what a staged change repairs, so they do not refuse it.
    before = parse_json(head.stdout, path)[0] if head and head.returncode == 0 else []
    before.extend(markdown)
    issues.extend(Issue(path, message) for message in immutable_changes(before, after))
    previous = {r.get("id"): r for r in before}
    replayed: dict[str, str | None] = {}
    for record in after:
        ids = group_of.get(record.get("id"), frozenset({record.get("id")}))
        if record_shape(record, ids):
            continue
        # prevented proves the trial named beside it, so a kept proof under a
        # changed check or tried is a new claim and is replayed as well.
        prior = previous.get(record.get("id"), {})
        if "prevented" not in record or all(record.get(k) == prior.get(k) for k in ("check", "tried", "prevented")):
            continue
        proof = proof_id(record, ids)
        # A group's records share one trial, replayed once.
        key = json.dumps([record["check"], record["tried"], record["prevented"], proof], sort_keys=True)
        if key not in replayed:
            replayed[key] = replay_problem(root, record, proof)
        if replayed[key]:
            issues.append(Issue(path, f"{record['id']}: staged prevented trial refused: {replayed[key]}"))
    return issues


def replay_problem(root: Path, record: dict, proof: str | None) -> str | None:
    """Replay a record's trial in clean clones; why it differs from its
    prevented, or None when it agrees."""
    import try_failure
    try:
        actual = try_failure.run_trial(root, record, proof)
        expected = record["prevented"]
        def equal(a, b):
            return a["exit_code"] == b["exit_code"] and has_marker(a["output"], proof) == has_marker(b["output"], proof)
        if not equal(actual, expected):
            raise ValueError("trial exit code or marker presence differs from prevented")
        if record["tried"]["kind"] == "fix" and not equal(actual["before"], expected["before"]):
            raise ValueError("trial exit code or marker presence differs from prevented")
        if record["tried"]["kind"] == "stop" and [(h["hook"], h["exit_code"], lets_through(h, proof))
                for h in actual["before"]] != [(h["hook"], h["exit_code"], lets_through(h, proof))
                                             for h in expected["before"]]:
            raise ValueError("earlier hook results differ from prevented.before")
    except (OSError, ValueError) as exc:
        return str(exc)
    return None


def staged_store(directory: Path) -> list[Issue]:
    """The index's view of a one-file-per-record store: a rewrite or deletion
    of a committed file is refused, and a staged status record that adds a
    proof has its trial replayed."""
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
    added = set()
    for status, name in zip(fields[0::2], fields[1::2]):
        if not status or not name:
            continue
        if status[0] in ("M", "D", "T"):
            issues.append(Issue(root / name, f"staged change {'deletes' if status[0] == 'D' else 'rewrites'} "
                                             "a committed failure store file; records are never rewritten "
                                             "or deleted, so write a new record instead"))
        elif status[0] == "A" and name.startswith(f"{rel}/{STATUS_DIR}/"):
            added.add(Path(name).stem)
    if not added:
        return issues
    staged = git_files(root, "", rel)
    records, links, _, store_issues = read_store(staged)
    issues.extend(store_issues)
    by_id = {r["id"]: r for r in records}
    group_of = groups(list(by_id), links)
    replayed: dict[str, str | None] = {}
    for path, text in staged(STATUS_DIR):
        if path.stem not in added:
            continue
        status, issue = _object(text, path)
        if issue or status.get("failure") not in by_id or "prevented" not in status:
            continue
        identity = status["failure"]
        record = {k: by_id[identity][k] for k in FIELDS}
        record.update({k: v for k, v in status.items() if k != "failure"})
        ids = group_of.get(identity, frozenset({identity}))
        problems = record_shape(record, ids)
        if problems:
            issues.extend(Issue(root / path, f"{identity}: {p}") for p in problems)
            continue
        proof = proof_id(record, ids)
        key = json.dumps([record["check"], record["tried"], record["prevented"], proof], sort_keys=True)
        if key not in replayed:
            replayed[key] = replay_problem(root, record, proof)
        if replayed[key]:
            issues.append(Issue(root / path, f"{identity}: staged prevented trial refused: {replayed[key]}"))
    return issues


def staged_rewrites(directory: Path) -> list[Issue]:
    """Staged modifications and deletions of records already committed, and a
    staged collection log that does not extend the committed one."""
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
        if path.name == JSON_NAME:
            continue
        if path.name == RELATIONS_NAME:
            if status[0] == "D":
                issues.append(Issue(path, "staged deletion of the failure links; they are append-only"))
                continue
            staged = _git(root, "show", f":{rel}")
            if staged and staged.returncode == 0:
                # The index is what is committed, so its links are judged
                # against the staged records, whatever the working tree holds.
                ids = ([r.get("id") for r in parse_json(json_index.stdout, directory / JSON_NAME)[0]]
                       if json_index and json_index.returncode == 0 else [])
                issues.extend(parse_links(staged.stdout, path, ids)[1])
            if status[0] == "M":
                head = _git(root, "show", f"HEAD:{rel}")
                if head and staged and head.returncode == 0 and staged.returncode == 0:
                    import collections
                    kept = collections.Counter(staged.stdout.splitlines())
                    kept.subtract(collections.Counter(head.stdout.splitlines()))
                    if any(n < 0 for n in kept.values()):
                        issues.append(Issue(path, "staged change rewrites or removes a committed failure link; "
                                                  "links are appended, never edited or removed"))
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
                # staged_json checks that the replacement keeps every field.
                continue
            issues.append(Issue(
                path,
                f"staged change {'deletes' if status[0] == 'D' else 'rewrites'} a committed "
                "failure record; the directory is append-only, so file another record "
                "rather than editing this one"))
    return issues


def event_problems(event) -> list[str]:
    """Why one collection event is invalid; empty when it is valid."""
    if not isinstance(event, dict):
        return ["event is not an object"]
    problems = []
    for key in EVENT_KEYS:
        if not isinstance(event.get(key), str) or not event[key]:
            problems.append(f"event lacks '{key}'")
    state = event.get("state")
    if state not in STATES:
        return problems + [f"state '{state}' is not one of {', '.join(STATES)}"]
    for key in STATES[state]:
        if key not in event:
            problems.append(f"a '{state}' event carries '{key}'")
    if isinstance(event.get("id"), str) and not ID_RE.match(event["id"]):
        problems.append(f"id '{event['id']}' is not a failure id")
    if state == "collected":
        fields = event.get("fields")
        if not isinstance(fields, dict) or set(fields) != set(RECORD_FIELDS_IN_EVENT):
            problems.append(f"'fields' must hold exactly {', '.join(RECORD_FIELDS_IN_EVENT)}")
        elif any(not isinstance(v, str) or not v for v in fields.values()):
            problems.append("'fields' holds an empty value")
    if state == "reviewed" and isinstance(event.get("became"), str) \
            and not BECAME_RE.match(event["became"]):
        problems.append(f"became '{event['became']}' is not check=<path>, policy=<unit>, env=<unit> or open")
    if state == "withheld" and "text" in event:
        problems.append("a withheld event must not carry the record text")
    return problems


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
        issues.extend(Issue(path, message, number) for message in event_problems(event))
    return issues


def validate_dir(directory: Path, *, staged_only: bool = True) -> tuple[list[Issue], int]:
    """Every record and the log under one failures directory. Returns the
    issues and the number of records seen."""
    if not directory.is_dir():
        return staged_rewrites(directory.resolve()) if staged_only else [], 0
    directory = directory.resolve()
    if record_store(directory):
        # The old shared files may still sit beside the store; nothing reads them.
        records, links, _, issues = read_store(worktree_files(directory))
        root = _repo_root(directory) or directory.parent.parent
        issues.extend(check_json_records(records, directory / STATUS_DIR, root, links=links, store=True))
        if not records:
            issues.append(Issue(directory / RECORDS_DIR, "the failure store holds no record"))
        if staged_only:
            issues.extend(staged_store(directory))
        return issues, len(records)
    json_path = directory / JSON_NAME
    if json_path.is_file():
        records, issues = parse_json(json_path.read_text(encoding="utf-8"), json_path)
        root = _repo_root(directory) or directory.parent.parent
        links = []
        if (directory / RELATIONS_NAME).is_file():
            links, link_issues = parse_links((directory / RELATIONS_NAME).read_text(encoding="utf-8"),
                                             directory / RELATIONS_NAME, [r.get("id") for r in records])
            issues.extend(link_issues)
        issues.extend(check_json_records(records, json_path, root, links=links))
        if not records:
            issues.append(Issue(json_path, "failures file holds no record"))
        if any(directory.glob("f-*.md")):
            issues.append(Issue(directory, "JSON storage cannot also hold markdown failure records"))
        if (directory / LOG_NAME).is_file():
            issues.extend(check_log(directory / LOG_NAME))
        if staged_only:
            issues.extend(staged_rewrites(directory))
        return issues, len(records)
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
