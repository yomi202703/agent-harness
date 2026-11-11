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

O_EXCL is only as wide as the directory it runs in, and every linked worktree
has its own `units/`. Two sessions on two branches could each take the same
second and meet only at merge, as an add/add conflict on a record neither can
rewrite. So inside git the id is first claimed in the repository's common
directory, which every worktree of the repository shares, and only then is
the record created. Outside git there is no second worktree and the claim is
skipped.

Usage, from anywhere inside a repository that keeps a unit-form ledger:

    python3 scripts/new_decision.py unit < body.md
    python3 scripts/new_decision.py relation < body.md
    python3 scripts/new_decision.py failure [--observed WHEN] [--run LOCATOR] < body.md
    python3 scripts/new_decision.py failure-link --subject F1 --object F2 [--actor WHO]

The body on stdin is the field list without the title line and without the
`id` field; both are written from the allocated id. A failure record lives in
`failures/` beside the decisions root, takes the ledger's namespace with an
`f-` letter, and has `observed=` and `git=` added to its provenance here, so
the filer never looks them up: `observed=` defaults to the filing date and
`git=` is the HEAD revision plus the worktree when there is one. The record is validated
before any file is created, so a defective body costs no id and leaves
nothing behind. The path of the new record is printed on stdout; for a
record appended to `failures.jsonl` it is followed by ` id <record id>`.

When the failures directory keeps one file per record (its `records/`
directory exists; docs/specs/local-main-pr-only.md item 2), failure filing
creates `records/<id>.json` holding the six original fields, with O_EXCL
after the id is claimed; the failure's status is `recorded` until a status
record says otherwise. When failures.jsonl exists instead, it appends one
recorded object under the shared failure lock. Other repositories keep the
markdown writer. Nothing is committed.

`failure-link` writes one "same failure as" link between two failure records
as a new file under `docs/failures/links/` (or, beside failures.jsonl,
appends it to `relations.jsonl` under the same lock); it reads no body, and
its provenance carries the date, actor and git locator.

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
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_decision_records as checker
import check_failure_records as failure_checker

# Kind: the directory it lives in, the letter its ids start with, and the
# kind that shares its namespace.
KINDS = {
    "unit": ("units", "d", "relation"),
    "relation": ("relations", "r", "unit"),
    # Beside the decisions root, not inside it: `docs/failures/` is the fourth
    # governance role, and the namespace is read off the units directory.
    "failure": ("../failures", "f", "unit"),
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
    if failure_checker.record_store(directory):
        for path in (directory / failure_checker.RECORDS_DIR).glob("*.json"):
            match = ID_RE.match(path.stem)
            if match:
                counts[match.group(1)] += 1
    elif (directory / failure_checker.JSON_NAME).is_file():
        records, problems = failure_checker.parse_json(
            (directory / failure_checker.JSON_NAME).read_text(encoding="utf-8"), directory / failure_checker.JSON_NAME)
        if not problems:
            for record in records:
                identity = record.get("id")
                match = ID_RE.match(identity) if isinstance(identity, str) else None
                if match:
                    counts[match.group(1)] += 1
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
    if kind == "failure":
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{record_id}.md"
            path.write_text(text, encoding="utf-8")
            issues, _ = failure_checker.validate_dir(Path(tmp), staged_only=False)
        return [f"{record_id}: {issue.message}" for issue in issues]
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
    # A new unit or relation may not cite a tool-prepared or drafts place
    # (docs/specs/work-placement.md item 1); refused before any file exists.
    for kind_name, place in checker.cited_places(text):
        keep.append(f"{record_id}: {checker.place_message(kind_name, place)}")
    return keep


def claim_dir(directory: Path) -> Path | None:
    """Where ids are claimed across worktrees: `<git common dir>/decision-ids`.

    None outside git. A claim left behind by a write that then failed only
    retires that second; nothing reads the directory except to claim.
    """
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "rev-parse", "--git-common-dir"),
            capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    claims = Path(directory, done.stdout.strip()).resolve() / "decision-ids"
    claims.mkdir(exist_ok=True)
    return claims


def allocate(directory: Path, prefix: str, body: str, kind: str, now: datetime) -> Path:
    """Write the record under the first free second-stamped id from `now`."""
    last_error: list[str] = []
    claims = claim_dir(directory)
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
        if claims is not None:
            try:
                os.close(os.open(claims / record_id,
                                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                last_error = [f"{record_id} is claimed by another worktree"]
                continue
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


def allocate_store(directory: Path, prefix: str, body: str, now: datetime) -> tuple[Path, str]:
    """Create `records/<id>.json` under the first free id; return the file and that id."""
    for step in range(MAX_STEPS):
        stamp = now + timedelta(seconds=step)
        record_id = f"{prefix}{stamp:%Y%m%d-%H%M%S}"
        text = compose(record_id, body)
        problems = validate("failure", record_id, text)
        with tempfile.TemporaryDirectory(prefix="failure-body-") as tmp:
            draft = Path(tmp) / f"{record_id}.md"
            draft.write_text(text, encoding="utf-8")
            parsed = failure_checker.parse_record(draft)[0].fields
        problems.extend(failure_checker.record_shape(dict(parsed, status="recorded")))
        # Filing only writes the original fields, never trial metadata.
        if set(parsed) != set(failure_checker.FIELDS):
            problems.append("failure body must hold only the five original fields without id")
        if problems:
            raise SystemExit("record is not valid; no id was taken and nothing was written:\n" + "\n".join(problems))
        if (directory / failure_checker.RECORDS_DIR / f"{record_id}.json").exists():
            continue
        claims = claim_dir(directory)
        if claims is not None:
            try:
                os.close(os.open(claims / record_id, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            except FileExistsError:
                continue
        try:
            path = failure_checker.write_store(directory, failure_checker.RECORDS_DIR,
                                               {k: parsed[k] for k in failure_checker.FIELDS}, record_id)
        except ValueError:
            continue
        return path, record_id
    raise SystemExit(f"no free id within {MAX_STEPS}s")


def allocate_json(directory: Path, prefix: str, body: str, now: datetime) -> tuple[Path, str]:
    """Append the record under the first free id; return the file and that id."""
    path = directory / failure_checker.JSON_NAME
    with failure_checker.failure_lock(directory):
        contents = path.read_text(encoding="utf-8")
        records, issues = failure_checker.parse_json(contents, path)
        if issues:
            raise SystemExit("cannot append to invalid failures file")
        existing = {r.get("id") for r in records}
        for step in range(MAX_STEPS):
            stamp = now + timedelta(seconds=step)
            record_id = f"{prefix}{stamp:%Y%m%d-%H%M%S}"
            text = compose(record_id, body)
            problems = validate("failure", record_id, text)
            with tempfile.TemporaryDirectory(prefix="failure-body-") as tmp:
                draft = Path(tmp) / f"{record_id}.md"
                draft.write_text(text, encoding="utf-8")
                parsed = failure_checker.parse_record(draft)[0].fields
            record = dict(parsed, status="recorded")
            problems.extend(failure_checker.record_shape(record))
            # Filing only writes the original fields, never trial metadata.
            if set(parsed) != set(failure_checker.FIELDS):
                problems.append("failure body must hold only the five original fields without id")
            if problems:
                raise SystemExit("record is not valid; no id was taken and nothing was written:\n" + "\n".join(problems))
            if record_id in existing:
                continue
            claims = claim_dir(directory)
            if claims is not None:
                try:
                    os.close(os.open(claims / record_id, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
                except FileExistsError:
                    continue
            with path.open("a", encoding="utf-8") as stream:
                if contents and not contents.endswith("\n"):
                    stream.write("\n")
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return path, record_id
    raise SystemExit(f"no free id within {MAX_STEPS}s")


def git_locator(start: Path) -> str:
    """`<short sha>` plus `@<worktree name>` when the tree is a linked worktree,
    or UNKNOWN outside git. Captured, not asked for: the filer's answer to
    "which revision" is a memory and this is a measurement."""
    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(("git", "-C", str(start), *args),
                                  capture_output=True, text=True, check=False)
        except OSError:
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    sha = git("rev-parse", "--short", "HEAD")
    if sha is None:
        return "UNKNOWN"
    common = git("rev-parse", "--git-common-dir")
    top = git("rev-parse", "--show-toplevel")
    if common and top and Path(start, common).resolve().parent != Path(top).resolve():
        return f"{sha}@{Path(top).name}"
    return sha


def with_captured(body: str, observed: str, locator: str, run: str | None) -> str:
    """Append the tool-captured provenance keys the body does not carry."""
    lines = body.rstrip("\n").split("\n")
    for index, line in enumerate(lines):
        if line.startswith("- provenance:"):
            extra = []
            if "observed=" not in line:
                extra.append(f"observed={observed}")
            if "git=" not in line:
                extra.append(f"git={locator}")
            if run and "run=" not in line:
                extra.append(f"run={run}")
            if extra:
                lines[index] = line.rstrip().rstrip(";") + "; " + "; ".join(extra)
            return "\n".join(lines) + "\n"
    return body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted([*KINDS, "failure-link"]), help="what to write")
    parser.add_argument("--observed", default=None,
                        help="failure only: when reality contradicted the premise "
                             "(default: today), which is not the filing time the id carries")
    parser.add_argument("--run", default=None,
                        help="failure only: a locator for the run, test or session the "
                             "observation came from; records from one run share it")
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
    parser.add_argument("--subject", help="failure-link only: the record joining a group")
    parser.add_argument("--object", dest="object_", help="failure-link only: a record of that group")
    parser.add_argument("--actor", default="UNKNOWN", help="failure-link only: who decided the link")
    args = parser.parse_args(argv)

    if args.kind == "failure-link":
        if not args.subject or not args.object_:
            raise SystemExit("failure-link needs --subject and --object")
        base = args.root or find_root(Path.cwd())
        if base is None:
            raise SystemExit("no decisions root at or above the working directory; pass --root")
        directory = Path(os.path.normpath(base / "../failures"))
        store = failure_checker.record_store(directory)
        if not store and not (directory / failure_checker.JSON_NAME).is_file():
            raise SystemExit(f"neither {directory / failure_checker.RECORDS_DIR} nor "
                             f"{directory / failure_checker.JSON_NAME} exists")
        provenance = (f"date={datetime.now():%Y-%m-%d}; actor={' '.join(args.actor.split())}; "
                      f"git={git_locator(Path.cwd())}")
        try:
            failure_checker.append_link(directory, args.subject, args.object_, provenance)
        except ValueError as exc:
            raise SystemExit(f"failure link refused: {exc}")
        where = directory / (failure_checker.LINKS_DIR if store else failure_checker.RELATIONS_NAME)
        print(f"{where} {args.subject} same-failure {args.object_}")
        return 0

    root = args.root or find_root(Path.cwd())
    if root is None:
        raise SystemExit(
            "no decisions root at or above the working directory "
            f"(looked for units/ and relations/ under {', '.join(LEDGER_DIRS)}); "
            "pass --root"
        )
    subdir, letter, sibling = KINDS[args.kind]
    directory = Path(os.path.normpath(root / subdir))
    if args.kind == "failure":
        directory.mkdir(exist_ok=True)
    elif not directory.is_dir():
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
    if args.kind == "failure":
        observed = args.observed or f"{datetime.now():%Y-%m-%d}"
        body = with_captured(body, observed, git_locator(Path.cwd()), args.run)
    elif args.observed or args.run:
        raise SystemExit("--observed and --run belong to the failure kind")

    if args.kind == "failure" and failure_checker.record_store(directory):
        path, record_id = allocate_store(directory, prefix, body, datetime.now())
        print(f"{path} id {record_id}")
    elif args.kind == "failure" and (directory / failure_checker.JSON_NAME).is_file():
        # The shared file does not name the record, so the id is printed with it.
        path, record_id = allocate_json(directory, prefix, body, datetime.now())
        print(f"{path} id {record_id}")
    else:
        print(allocate(directory, prefix, body, args.kind, datetime.now()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
