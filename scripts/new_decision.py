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

Usage, from a working directory at or below a directory holding the decisions
root (`docs/decisions`, `report/decisions` or `decisions` with `units/` in it,
found by walking up), or with --root; where `unit`, `relation` and
`failure` may run in a repository configured by `.agent-harness.json` is
limited as the paragraph on refusals below says:

    python3 scripts/new_decision.py unit < body.md
    python3 scripts/new_decision.py relation < body.md
    python3 scripts/new_decision.py failure [--observed WHEN] [--run LOCATOR] < body.md
    python3 scripts/new_decision.py show <unit id>
    python3 scripts/new_decision.py check
    python3 scripts/new_decision.py migrate

This is the one command that writes, reads and checks decisions
(docs/specs/decisions-json.md item 7). A unit or relation is one JSON file,
`units/<id>.json` or `relations/<id>.json`, created once. The one change made
to a record afterwards is the mark of a replaced unit (below).

The body on stdin is the field list without the title line and without the
`id` field; the id is written from the allocated one. `unit` and `relation`
write the JSON object `migrate` would make of that field list: each field a
string, and a `rejected` written as nested bullets an array with one string
per bullet. A new relation carries `- description: <how the subject relates
to the object>`, and a new `supersedes` relation `- extent: whole` or
`- extent: partial`.

The body `unit` reads may also hold, besides the fields of the unit, one line,
not indented, for each relation from the new unit to an existing one
(docs/specs/relation-auto.md item 1):

    - supersedes: ID EXTENT DESCRIPTION
    - constrained-by: ID DESCRIPTION
    - enabled-by: ID DESCRIPTION

ID is the existing unit, EXTENT is `whole` or `partial`, and DESCRIPTION is
the rest of the line. Each line becomes a relation record of its own, with the
new unit as its subject and the unit's provenance as its provenance; the unit
record holds none of them. The run refuses, before it takes an id or writes a
file, an ID naming no unit in the tree it writes into, a missing EXTENT or
DESCRIPTION, two lines of the same type and ID, an indented line between such a
line and the next unindented one, and a unit or relation that breaks a rule of
check_decision_records.py for new records.

A unit that a `supersedes` relation written by `unit` or `relation` has as its
object, when it is a `.json` file, gets the mark `"relation": true` directly
after its `id`, unless it already has it. It names no newer unit; `show` does.
A run whose writing fails part way removes the files it wrote and takes back
the marks it wrote.

`show <id>` prints the current answer to the unit's question: it follows the
`supersedes` relations from object to subject until units no relation
supersedes, and prints the walk under `# looked up`, `# superseded` and
`# current answer`, each unit with every relation that names it. `check` runs
check_decision_records.py on the root. `migrate` turns every markdown record
under the root's `units/` and `relations/` into its `.json` file and removes
the markdown file, writing nothing when the result would fail `check`. A failure record lives in
`failures/` beside the decisions root, takes the ledger's namespace with an
`f-` letter, and has `observed=` and `git=` added to its provenance here, so
the filer never looks them up: `observed=` defaults to the filing date and
`git=` is the HEAD revision plus the worktree when there is one. The record is validated
before any file is created, so a defective body costs no id and leaves
nothing behind. The path of the new record is printed on stdout; for a
failure it is followed by ` id <record id>`, and for a unit with relation
lines each relation's path follows the unit's, one on a line.

Failure filing writes one form in every repository, whatever else
`failures/` holds (docs/specs/new-repo-shape.md item 4): it creates
`failures/records/<id>.json` holding the six original fields, with O_EXCL
after the id is claimed, and creates `records/` in the tree it writes in when
it is absent.

In a repository configured by `.agent-harness.json`, `unit`, `relation` and
`failure` run where the refusals below do not apply (in its main checkout,
among others) in a checkout whose HEAD is main or detached commit and land
the records they write, as `todo_v3.py idea` does an idea row
(docs/specs/hands-off.md item 5): they are written in a worktree of its
own at that HEAD (`record_checkout` of `scripts/todo_v3.py`), committed
together with the units marked on a new branch of its own there and landed
with `scripts/land_records.py`, one PR per run, while the checkout's HEAD stays where it was. The landing
fast-forwards the main checkout, so the path printed is the record's path in
the main checkout; the landing result follows on stderr as `todo_v3.py idea`
prints it. Run in a lane's worktree (a linked worktree whose HEAD is a branch
under `refs/heads/lane/`) with the decisions root inside it, or in a main
checkout whose HEAD is another branch, the record is written and nothing is
committed; the lane's writer commits it with its work.

`unit` and `relation` say on stderr what to do when their record does not reach
main (docs/specs/stay-in-main.md item 4): a run that lands prints the record's
id and that instruction before it commits, so a run killed while it lands has
said it; a run in a main checkout whose HEAD is another branch prints the files
it wrote, that they are not committed, and the instruction; a run that refuses
the body says also that nothing was written and to correct the body. `failure`,
and a run in a lane's worktree, print none of this.

In a repository configured by `.agent-harness.json` whose main checkout has a
`.git` directory (not a file, not bare), `unit`, `relation` and `failure`
refuse, before the body is read and before an id is claimed or anything is
created, and exit 1: when the working tree holding the decisions root is a
linked worktree whose HEAD is not a `lane/` branch (an investigation's
worktree among them), the message names the repository's main checkout to run
the command in, with HEAD on main or detached, or to name with --root; and when
the root lies outside the working directory's tree and either of them is a
lane's worktree, the message says a lane's worktree takes a record only from a
run inside it whose root is inside it. `show`, `check` and `migrate` are not
refused. Anywhere else, such as a repository not configured by
`.agent-harness.json` or a main checkout whose `.git` is a file, the commands
write as before. When no decisions root is found the working directory's tree is
tested in its place, so a refused run is not told "no decisions root".

Nothing about the ledger is assumed. The decisions root, the first
`docs/decisions`, `report/decisions` or `decisions` directory holding `units/`,
is found by walking up from the working directory, because repos put it in different places
(`docs/decisions` here, `report/decisions` in MSprimary). For `unit`,
`relation` and `failure` run without --root from inside a git working tree,
the walk goes no higher than the top of that tree, and when git ignores the
working directory there (a worker's scratch under `_dev/farm/rounds/`,
anything under `_dev/explore/`) they refuse, before the body is read and before
an id is claimed or anything is created: run the command from the tree itself
or name the root with --root. Outside any git working tree the walk goes up to
the filesystem root. The namespace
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

class BodyRefused(SystemExit):
    """A run that refuses the body, before anything is written."""


# What `unit` and `relation` say of a record that has not reached main
# (docs/specs/stay-in-main.md item 4).
NOT_AGAIN = ("do not run this command again for this record or a newer one in its place; tell the owner the "
             "reason and what the run left, and wait for what the owner says.")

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


def find_root(start: Path, top: Path | None = None) -> Path | None:
    """The decisions root at or above `start`, and not above `top` when it is
    given (resolved, `start` or one of its parents), or None.

    A root is a directory holding `units/`, whether or not it holds
    `relations/` (git does not carry an empty directory, so a new repository's
    linked worktree has none). The walk stops at the filesystem root, so a
    call made outside any repository finds nothing and says so rather than
    writing somewhere surprising.
    """
    for base in (start.resolve(), *start.resolve().parents):
        for relative in LEDGER_DIRS:
            candidate = base / relative
            if (candidate / "units").is_dir():
                return candidate
        if base == top:
            break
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
    for path in (*directory.glob("*.md"), *directory.glob("*.json")):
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

    A relation names unit ids that exist in the tree and not in the throwaway
    one, so endpoint resolution is not checked here; `refuse_unresolved_ends`
    checks it against the tree's units before an id is taken.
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
            path = directory / f"{record_id}.json"
            path.write_text(markdown_to_json_text(text, record_id), encoding="utf-8")
            issues = checker.validate_tree(units, relations, staged_only=False)
            # A new record is not on main: it may not cite a tool-prepared or
            # drafts place, and a relation says how its ends relate.
            record, _ = checker.load_json_record(path)
            if record is not None:
                issues.extend(checker.fresh_issues(record, kind))
    finally:
        checker.UNIT_ID_RE, checker.RELATION_ID_RE = saved
    keep = []
    for issue in issues:
        message = issue.message
        if kind == "relation" and "does not resolve to an existing" in message:
            continue
        keep.append(f"{record_id}: {message}")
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


def to_json(record_id: str, text: str) -> dict:
    """The JSON object of a markdown record: the fields as
    check_decision_records.py parses them (docs/specs/decisions-json.md
    item 2)."""
    record, _ = checker.parse_text(text, Path(f"{record_id}.md"))
    return checker.json_object(record)


def markdown_to_json_text(text: str, record_id: str) -> str:
    """The text of the `.json` file `migrate` makes of a markdown record."""
    return checker.dump_json(to_json(record_id, text))


def refuse_unresolved_ends(directory: Path, body: str) -> None:
    """Refuse a relation whose subject or object names no unit in the tree.

    `directory` is the `relations/` directory the relation is written into; the
    units are the unit files under its sibling `units/`, whether or not they
    are staged or committed. The ids that resolve are the set `validate_tree`
    resolves endpoints against. Nothing is fetched, so a unit that is not in
    this tree is refused, however it was landed elsewhere.
    """
    record, _ = checker.parse_text(compose("r-x-00000000-000000", body), Path("relation.md"))
    units_dir = directory.parent / KINDS["unit"][0]
    known = checker.resolvable_unit_ids(checker.load_unit_records(units_dir))
    for end in ("subject", "object"):
        value = record.fields.get(end)
        if value in (None, "", checker.UNKNOWN) or value in known:
            continue
        raise BodyRefused(
            f"relation {end} '{value}' names no unit under {units_dir}; no id was taken and "
            "nothing was written. File the relation again once the unit is in this tree "
            "(from the main checkout, once it has followed the landing of the unit).")


def allocate(directory: Path, prefix: str, body: str, kind: str, now: datetime) -> Path:
    """Write the record under the first free second-stamped id from `now`."""
    if kind == "relation":
        refuse_unresolved_ends(directory, body)
    last_error: list[str] = []
    claims = claim_dir(directory)
    for step in range(MAX_STEPS):
        stamp = now + timedelta(seconds=step)
        record_id = f"{prefix}{stamp:%Y%m%d-%H%M%S}"
        text = compose(record_id, body)
        problems = validate(kind, record_id, text)
        if problems:
            raise BodyRefused(
                "record is not valid; no id was taken and nothing was written:\n"
                + "\n".join(f"  {line}" for line in problems)
            )
        text = markdown_to_json_text(text, record_id)
        path = directory / f"{record_id}.json"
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
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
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
        problems.extend(failure_checker.record_problems(parsed))
        # Filing only writes the six original fields.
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


# A line of a unit's body that asks for a relation from the new unit
# (docs/specs/relation-auto.md item 1).
RelationLine = collections.namedtuple("RelationLine", "number type object extent description")


def split_relation_lines(body: str) -> tuple[str, list[RelationLine], list[str]]:
    """The body without its relation lines, those lines, and what is wrong with
    their form."""
    lines = body.splitlines()
    kept: list[str] = []
    found: list[RelationLine] = []
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    after: int | None = None  # the relation line no unindented line has followed yet
    for number, line in enumerate(lines, start=1):
        match = checker.FIELD_LINE_RE.match(line)
        kind = match.group(1).strip() if match else None
        if line.strip() and not line[:1].isspace():
            after = number if kind in checker.RELATION_TYPES else None
        elif line.strip() and after is not None:
            problems.append(f"line {number}: an indented line follows the relation on line {after}; "
                            "a relation is one line, not indented")
        if kind not in checker.RELATION_TYPES:
            kept.append(line)
            continue
        names = ["ID", "EXTENT", "DESCRIPTION"] if kind == "supersedes" else ["ID", "DESCRIPTION"]
        values = match.group(2).strip().split(None, len(names) - 1)
        if len(values) < len(names):
            problems.append(f"line {number}: {kind} is missing {' and '.join(names[len(values):])}; "
                            f"write `- {kind}: {' '.join(names)}`")
            continue
        target, extent_word = values[0], values[1] if kind == "supersedes" else None
        if extent_word is not None and extent_word not in checker.EXTENTS:
            problems.append(f"line {number}: EXTENT is '{extent_word}'; it is one of: "
                            f"{', '.join(checker.EXTENTS)}")
        if (kind, target) in seen:
            problems.append(f"line {number}: a second {kind} line names {target}")
        seen.add((kind, target))
        found.append(RelationLine(number, kind, target, extent_word, values[-1]))
    return "\n".join(kept) + "\n", found, problems


def relation_body(subject: str, line: RelationLine, provenance: str) -> str:
    """The field list of the relation one line of a unit's body asks for."""
    first, *rest = provenance.split("\n")
    fields = [f"- subject: {subject}", f"- type: {line.type}", f"- object: {line.object}",
              f"- description: {line.description}",
              *([f"- extent: {line.extent}"] if line.extent else []),
              f"- provenance: {first}", *(f"  {more}" for more in rest)]
    return "\n".join(fields) + "\n"


def allocate_unit(directory: Path, prefix: str, body: str, now: datetime, created: list[Path]) -> None:
    """Write the unit of `body` and a relation for each of its relation lines,
    adding each file to `created`. Everything is judged before an id is taken."""
    unit_body, lines, problems = split_relation_lines(body)
    if not lines and not problems:
        created.append(allocate(directory, prefix, body, "unit", now))
        return
    units = checker.resolvable_unit_ids(checker.load_unit_records(directory))
    problems += [f"line {line.number}: {line.type} names no unit under {directory}: {line.object}"
                 for line in lines if line.object not in units]
    relation_prefix = "r" + prefix[1:]
    if not problems:
        # The id the unit would take now stands for the one it will take.
        unit_id = f"{prefix}{now:%Y%m%d-%H%M%S}"
        text = compose(unit_id, unit_body)
        problems = validate("unit", unit_id, text)
    if not problems:
        provenance = to_json(unit_id, text)["provenance"]
        relation_id = f"{relation_prefix}{now:%Y%m%d-%H%M%S}"
        for line in lines:
            composed = compose(relation_id, relation_body(unit_id, line, provenance))
            problems += [f"line {line.number}: {problem}"
                         for problem in validate("relation", relation_id, composed)]
    if problems:
        raise BodyRefused("record is not valid; no id was taken and nothing was written:\n"
                          + "\n".join(f"  {problem}" for problem in problems))
    unit = allocate(directory, prefix, unit_body, "unit", now)
    created.append(unit)
    relations = directory.parent / KINDS["relation"][0]
    relations.mkdir(exist_ok=True)
    for line in lines:
        created.append(allocate(relations, relation_prefix, relation_body(unit.stem, line, provenance),
                                "relation", datetime.now()))


def mark_replaced(relation: Path, marked: dict[Path, bytes]) -> None:
    """Mark the unit the relation in `relation` supersedes, keeping in `marked`
    what its file held. A record that supersedes nothing, a unit that is no
    `.json` file and a unit already marked are left as they are."""
    record = json.loads(relation.read_text(encoding="utf-8"))
    if record.get("type") != "supersedes":
        return
    unit = relation.parent.parent / KINDS["unit"][0] / f"{record['object']}.json"
    if not unit.is_file():
        return
    original = unit.read_bytes()
    if checker.MARK_FIELD in json.loads(original):
        return
    text = checker.marked_text(original.decode("utf-8"))
    if text is None:
        raise SystemExit(f"cannot mark {unit}: its id is not on a line of its own to put the mark after")
    marked[unit] = original
    unit.write_bytes(text.encode("utf-8"))


def write_records(kind: str, directory: Path, prefix: str, body: str) -> tuple[list[Path], list[Path]]:
    """Write a `unit` with its relations, or a `relation`, into `directory` and
    mark the units they replace; return the records written, in the order
    printed, and the units marked. A failure part way takes all of it back."""
    created: list[Path] = []
    marked: dict[Path, bytes] = {}
    try:
        if kind == "unit":
            allocate_unit(directory, prefix, body, datetime.now(), created)
        else:
            created.append(allocate(directory, prefix, body, kind, datetime.now()))
        for path in created:
            mark_replaced(path, marked)
    except BaseException:
        # The files first: a unit that could not be written may refuse again.
        for path in created:
            path.unlink(missing_ok=True)
        for unit, original in marked.items():
            unit.write_bytes(original)
        raise
    return created, list(marked)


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


def migrate(root: Path) -> list[Path]:
    """Turn every markdown record under `root`'s units/ and relations/ into
    its `.json` file and remove the markdown file; return the files written.

    The resulting ledger is built and checked in a throwaway copy first,
    judged against this tree's main and history, so a result that would fail
    `check` writes nothing (docs/specs/decisions-json.md item 2).
    """
    directories = (root / "units", root / "relations")
    pending: list[tuple[Path, Path, str]] = []
    for directory in directories:
        for source in checker._iter_record_files(directory):
            target = source.with_suffix(".json")
            if target.exists():
                raise SystemExit(f"{target} already exists beside {source.name}; nothing was written")
            pending.append((source, target, markdown_to_json_text(
                source.read_text(encoding="utf-8"), source.stem)))
    if not pending:
        return []
    with tempfile.TemporaryDirectory(prefix="decisions-migrate-") as tmp:
        copies = (Path(tmp) / "units", Path(tmp) / "relations")
        for directory, copy in zip(directories, copies):
            copy.mkdir()
            for path in checker._iter_record_files(directory, ".json"):
                (copy / path.name).write_bytes(path.read_bytes())
        for source, target, text in pending:
            (Path(tmp) / source.parent.name / target.name).write_text(text, encoding="utf-8")
        issues = checker.validate_tree(*copies, staged_only=False, git_dirs=directories)
    if issues:
        raise SystemExit("the migrated ledger would fail check; nothing was written:\n"
                         + "\n".join(f"  {issue.format()}" for issue in issues))
    written: list[Path] = []
    for source, target, text in pending:
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        written.append(target)
    for source, _, _ in pending:
        source.unlink()
    return written


class Unreachable(Exception):
    """An id `show` could not reach."""


def load_ledger(root: Path) -> tuple[dict[str, dict], list[dict]]:
    """Every `.json` unit by id, and every `.json` relation."""
    units: dict[str, dict] = {}
    relations: list[dict] = []
    for kind, directory in (("unit", root / "units"), ("relation", root / "relations")):
        for path in checker._iter_record_files(directory, ".json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError) as error:
                raise Unreachable(f"{path} is not a JSON record: {error}") from error
            if not isinstance(data, dict):
                raise Unreachable(f"{path} does not hold one JSON object")
            if kind == "unit":
                units[path.stem] = data
            else:
                relations.append(data)
    relations.sort(key=lambda r: str(r.get("id", "")))
    return units, relations


def extent(relation: dict) -> str:
    """A `supersedes` relation without `extent` predates the field and is
    read as `partial` (docs/specs/decisions-json.md item 6)."""
    return relation.get("extent", "partial")


def show(root: Path, unit_id: str) -> list[str]:
    """The lines `show` prints for `unit_id` (docs/specs/decisions-json.md
    item 8); raises Unreachable for an id it cannot reach."""
    units, relations = load_ledger(root)
    if unit_id not in units:
        raise Unreachable(f"cannot reach {unit_id}: no unit record with this id under {root / 'units'}")
    superseding: dict[str, list[dict]] = {}
    for relation in relations:
        if relation.get("type") == "supersedes":
            superseding.setdefault(str(relation.get("object")), []).append(relation)

    # Check the walk from object to subject, along every successor, before
    # printing it: a successor met again on its own path is a cycle.
    done: set[str] = set()

    def visit(current: str, path: list[str]) -> None:
        if current in path:
            raise Unreachable(f"cannot reach {current}'s current answer: cycle of supersedes "
                              "relations " + " -> ".join([*path[path.index(current):], current]))
        if current not in units:
            raise Unreachable(f"cannot reach {current}: it supersedes {path[-1]} and has no "
                              f"unit record under {root / 'units'}")
        if current in done:
            return
        done.add(current)
        for relation in superseding.get(current, []):
            visit(str(relation.get("subject")), [*path, current])

    visit(unit_id, [])
    # Breadth order reads better than depth order: successors after their
    # objects, generation by generation.
    order: list[str] = []
    frontier = [unit_id]
    while frontier:
        following: list[str] = []
        for current in frontier:
            if current in order:
                continue
            order.append(current)
            following.extend(str(r.get("subject")) for r in superseding.get(current, []))
        frontier = following

    def relation_line(relation: dict) -> str:
        keys = ("id", "subject", "type", "object", "description", "extent")
        return json.dumps({k: relation[k] for k in keys if k in relation}, ensure_ascii=False)

    def block(current: str) -> list[str]:
        whole = [r for r in superseding.get(current, []) if extent(r) == "whole"]
        lines = ([f"superseded: {current} by {r.get('subject')}" for r in whole] if whole
                 else [json.dumps(units[current], ensure_ascii=False)])
        lines.extend(relation_line(r) for r in relations
                     if current in (r.get("subject"), r.get("object")))
        return lines

    current_answers = [u for u in order if u not in superseding]
    lines = ["# looked up", *block(unit_id), "# superseded"]
    for current in order:
        if current != unit_id and current in superseding:
            lines.extend(block(current))
    lines.append("# current answer")
    if unit_id in current_answers:
        lines.append(f"same as looked up: {unit_id}")
    else:
        for current in current_answers:
            lines.extend(block(current))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted([*KINDS, "show", "check", "migrate"]),
                        help="what to write, or show, check or migrate")
    parser.add_argument("unit_id", nargs="?", default=None, help="show only: the unit to look up")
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
        help="decisions root holding units/ "
        "(default: found by walking up from the working directory)",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="namespace prefix such as d-ah- "
        "(default: read off the ids already in the directory)",
    )
    args = parser.parse_args(argv)

    # A record filed without --root belongs to the tree the run is in.
    here = tree_holding(Path.cwd()) if args.kind in KINDS and args.root is None else None
    root = args.root or find_root(Path.cwd(), here)
    if args.kind in KINDS:
        refuse_outside_filing_places(root)
        if here is not None:
            refuse_ignored_directory(here)
    if root is None:
        raise SystemExit(
            "no decisions root at or above the working directory "
            f"(looked for units/ under {', '.join(LEDGER_DIRS)}); "
            "pass --root"
        )
    if args.kind != "show" and args.unit_id is not None:
        raise SystemExit(f"{args.kind} takes no unit id")
    if args.kind == "show":
        if args.unit_id is None:
            raise SystemExit("show needs the id of the unit to look up")
        try:
            lines = show(root, args.unit_id)
        except Unreachable as error:
            print(f"show: {error}", file=sys.stderr)
            return 1
        print("\n".join(lines))
        return 0
    if args.kind == "check":
        return checker.main(["--root", str(root)])
    if args.kind == "migrate":
        for path in migrate(root):
            print(path)
        return 0
    subdir, letter, sibling = KINDS[args.kind]
    directory = Path(os.path.normpath(root / subdir))
    # A repository's first unit, relation or failure creates its directory.
    directory.mkdir(exist_ok=True)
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
            f"pass --prefix (for example --prefix {letter}-ah-)"
        )
    if not ID_RE.match(f"{prefix}20260101-001"):
        raise SystemExit(
            f"prefix {prefix!r} is not a namespace prefix; "
            "expected something like d-ah- (letters, a dash, letters, a dash)"
        )

    checkout = toplevel(root)
    # `failure`, and a run in a lane's worktree, say nothing more than before.
    advises = args.kind != "failure" and not (checkout is not None and lane_worktree(checkout))
    try:
        return file_record(args, root, directory, prefix, checkout, advises)
    except BodyRefused as refused:
        if not advises:
            raise
        raise SystemExit(f"{refused.code}\nNothing was written: correct the body and run again.") from None


def file_record(args, root: Path, directory: Path, prefix: str, checkout: Path | None, advises: bool) -> int:
    """Read the body, write the record and, where it can, commit and land it."""
    body = sys.stdin.read()
    if not body.strip():
        raise BodyRefused("no record body on stdin; see --help")
    if "- id:" in body:
        raise BodyRefused(
            "the body carries an 'id' field; the id is allocated here, "
            "so write the body without one"
        )
    if args.kind == "failure":
        observed = args.observed or f"{datetime.now():%Y-%m-%d}"
        body = with_captured(body, observed, git_locator(Path.cwd()), args.run)
    elif args.observed or args.run:
        raise SystemExit("--observed and --run belong to the failure kind")

    if checkout is None:
        print("\n".join(write_record(args.kind, directory, prefix, body)[0]))
        return 0
    import records
    import todo_v3
    with todo_v3.record_checkout(checkout) as tree:
        if tree == checkout:
            lines, changed, record_id = write_record(args.kind, directory, prefix, body)
            print("\n".join(lines), flush=True)
            if advises and (branch := other_branch(checkout)):
                print(f"{args.kind} {record_id} is written and not committed, as HEAD of the main checkout "
                      f"{checkout} is {branch}, not main. The run wrote:\n"
                      + "".join(f"  {path}\n" for path in changed)
                      + NOT_AGAIN.capitalize(), file=sys.stderr)
            return 0
        # A worktree of its own at the checkout's HEAD: the records are written,
        # committed and landed there (docs/specs/hands-off.md item 5).
        target = tree / directory.resolve().relative_to(checkout)
        # A worktree made from a main that never held a file there has no
        # directory for the first unit or relation (docs/specs/setup.md item 6).
        target.mkdir(parents=True, exist_ok=True)
        lines, changed, record_id = write_record(args.kind, target, prefix, body)
        if advises:
            # Before the commit, so a run killed while it lands has said it.
            print(f"{args.kind} {record_id} is being committed and landed. Unless this run ends with a result "
                  f'that says "landed": true, {NOT_AGAIN}', file=sys.stderr, flush=True)
        todo_v3.commit_paths(tree, [path.relative_to(tree).as_posix() for path in changed],
                             f"Record {args.kind} {record_id}")
        landing = todo_v3.land_row(checkout, tree, args.kind)
    # The landing fast-forwards the main checkout, where the records then are.
    main_tree = str(records.main_checkout(checkout))
    print("\n".join(line.replace(str(tree), main_tree, 1) for line in lines), flush=True)
    print(json.dumps(landing, ensure_ascii=False), file=sys.stderr)
    return 0


def other_branch(checkout: Path) -> str | None:
    """The branch HEAD of `checkout` is on, when that is a main checkout of a
    configured repository and the branch is not main; else None."""
    import records
    import repo_policy
    main = records.main_checkout(checkout)
    if main.resolve() != checkout or not (main / records.POLICY_FILE).is_file():
        return None
    head = _git(checkout, "symbolic-ref", "-q", "HEAD").stdout.strip()
    if not head or head == repo_policy.main_ref(checkout):
        return None
    return head.removeprefix("refs/heads/")


def _git(path: Path, *args: str) -> subprocess.CompletedProcess:
    """git run on `path` as `records._git` runs it (GIT_DIR, GIT_WORK_TREE and
    GIT_INDEX_FILE removed), with git's untranslated messages."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["LC_ALL"] = "C"
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, env=env)


# A lane's worktree has its HEAD on a branch under this prefix
# (harness/farm/open_lane.py LANE_REF_PREFIX).
LANE_REF_PREFIX = "refs/heads/lane/"


def tree_holding(path: Path) -> Path | None:
    """The working tree holding `path`, resolved, or None when it is in none.

    A path that does not exist is judged by its nearest existing ancestor. A
    path in a repository's `.git` directory or in a bare repository, and a path
    outside any repository, is in no tree; any other git failure stops the
    command with git's message, so no failure is hidden.
    """
    start = Path(path).resolve()
    while not start.is_dir():
        start = start.parent
    inside = _git(start, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0:
        if inside.stderr.startswith("fatal: not a git repository"):
            return None
        raise SystemExit(inside.stderr.strip() or f"git failed on {start}")
    if inside.stdout.strip() != "true":
        return None
    top = _git(start, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise SystemExit(top.stderr.strip() or f"git failed on {start}")
    return Path(top.stdout.strip()).resolve()


def linked_worktree(tree: Path) -> bool:
    """Whether `tree` is a linked worktree of a main checkout of a repository
    configured by `.agent-harness.json`: its `records.main_checkout` is another
    working tree and the first entry of `git worktree list` is not bare."""
    import records
    main = records.main_checkout(tree)
    if main.resolve() == tree or not (main / records.POLICY_FILE).is_file():
        return False
    listing = _git(tree, "worktree", "list", "--porcelain")
    if listing.returncode != 0:
        raise SystemExit(listing.stderr.strip() or f"git worktree list failed on {tree}")
    first = listing.stdout.split("\n\n", 1)[0].splitlines()
    return "bare" not in first


def lane_worktree(tree: Path) -> bool:
    """A linked worktree whose HEAD is a branch under `refs/heads/lane/`."""
    if not linked_worktree(tree):
        return False
    head = _git(tree, "symbolic-ref", "-q", "HEAD").stdout.strip()
    return head.startswith(LANE_REF_PREFIX)


def refuse_outside_filing_places(root: Path | None) -> None:
    """Refuse a `unit`, `relation` or `failure` run where its record would
    have no route to main (docs/specs/worktree-records.md item 1)."""
    import records
    import repo_policy
    here = tree_holding(Path.cwd())
    holder = tree_holding(root) if root is not None else None
    subject = holder if root is not None else here
    if subject is not None and linked_worktree(subject) and not lane_worktree(subject):
        main = records.main_checkout(subject).resolve()
        ledger = (main / Path(root).resolve().relative_to(subject)
                  if root is not None and Path(root).resolve().is_relative_to(subject) else "<its decisions root>")
        raise SystemExit(
            f"{subject} is a linked worktree that is not a lane's, and a record written there has no route to main. "
            f"File from the repository's main checkout, {main}: run this command there, or from a working "
            f"directory outside every lane's worktree with --root {ledger}. "
            f"That checkout's HEAD must be on {repo_policy.main_ref(main)} or detached; with its HEAD on another "
            "branch file nothing, do not switch that checkout, and tell the owner the premise. "
            "A lane's writer files in its own lane's worktree, with HEAD on its lane/ branch (switch back to it "
            "with `git switch lane/LANE` if you left it). "
            "A worker on a brief with no Spec records nothing and states the premise in its report.")
    if root is not None and holder != here:
        lane = here if here is not None and lane_worktree(here) else holder if holder is not None and lane_worktree(holder) else None
        if lane is not None:
            raise SystemExit(
                f"{lane} is a lane's worktree: it takes a record only from a run inside it whose decisions root is "
                "inside it, with no --root outside it. A session outside that lane files from its repository's "
                "main checkout, without a --root in a lane's worktree.")


def refuse_ignored_directory(tree: Path) -> None:
    """Refuse a `unit`, `relation` or `failure` run without --root from a
    directory git ignores in `tree`, a scratch directory rather than the tree
    whose record it would write (docs/specs/row-queue.md item 5)."""
    here = Path.cwd().resolve()
    done = _git(here, "check-ignore", "-q", "--", ".")
    if done.returncode == 1:
        return
    if done.returncode != 0:
        raise SystemExit(done.stderr.strip() or f"git check-ignore failed on {here}")
    raise SystemExit(
        f"git ignores the working directory {here} in {tree}; no id was taken and nothing was written. "
        "Run this command from the tree itself, or name the decisions root with --root.")


def toplevel(root: Path) -> Path | None:
    """The working tree holding the decisions root, or None outside git."""
    done = subprocess.run(("git", "-C", str(root), "rev-parse", "--show-toplevel"),
                          capture_output=True, text=True, check=False)
    return Path(done.stdout.strip()).resolve() if done.returncode == 0 and done.stdout.strip() else None


def write_record(kind: str, directory: Path, prefix: str, body: str) -> tuple[list[str], list[Path], str]:
    """Write what the run asks for into `directory`; return the lines to print,
    the files written or marked, and the id of the first record."""
    if kind == "failure":
        path, record_id = allocate_store(directory, prefix, body, datetime.now())
        return [f"{path} id {record_id}"], [path], record_id
    created, marked = write_records(kind, directory, prefix, body)
    return [str(path) for path in created], [*created, *marked], created[0].stem


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
