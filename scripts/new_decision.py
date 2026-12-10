#!/usr/bin/env python3

from __future__ import annotations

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
from one_line_parser import OneLineParser

class BodyRefused(SystemExit):

    def __init__(self, what: str, step: str, detail: str = ""):
        self.what, self.detail = what, f": {detail}" if detail else ""
        super().__init__(f"{what}, so {step}{self.detail}")


NOT_AGAIN = ('unless this run ends with a result that says "landed": true, run this command neither again for '
             "this record nor for a newer one in its place, tell the owner the reason and what the run left, and "
             "wait for what the owner says")

KINDS = {
    "unit": ("units", "d", "relation"),
    "relation": ("relations", "r", "unit"),
    "failure": ("../failures", "f", "unit"),
}

ID_RE = re.compile(r"^([a-z][a-z0-9]*-[a-z0-9]+-)\d{8}-\d{3,}$")

SKIP_NAMES = frozenset({"README.md"})

LEDGER_DIRS = ("docs/decisions", "report/decisions", "decisions")

MAX_STEPS = 120


def find_root(start: Path, top: Path | None = None) -> Path | None:
    for base in (start.resolve(), *start.resolve().parents):
        for relative in LEDGER_DIRS:
            candidate = base / relative
            if (candidate / "units").is_dir():
                return candidate
        if base == top:
            break
    return None


def infer_prefix(directory: Path, letter: str) -> str | None:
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
    lines = [f"# {record_id}", "", f"- id: {record_id}"]
    text = body.strip("\n")
    if text:
        lines.extend(text.split("\n"))
    return "\n".join(lines) + "\n"


def validate(kind: str, record_id: str, text: str) -> list[str]:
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
    record, _ = checker.parse_text(text, Path(f"{record_id}.md"))
    return checker.json_object(record)


def markdown_to_json_text(text: str, record_id: str) -> str:
    return checker.dump_json(to_json(record_id, text))


def refuse_unresolved_ends(directory: Path, body: str) -> None:
    record, _ = checker.parse_text(compose("r-x-00000000-000000", body), Path("relation.md"))
    units_dir = directory.parent / KINDS["unit"][0]
    known = checker.resolvable_unit_ids(checker.load_unit_records(units_dir))
    for end in ("subject", "object"):
        value = record.fields.get(end)
        if value in (None, "", checker.UNKNOWN) or value in known:
            continue
        raise BodyRefused(f"relation {end} '{value}' names no unit under {units_dir} yet and nothing was written",
                          "file the relation again once the unit is in this tree")


def allocate(directory: Path, prefix: str, body: str, kind: str, now: datetime) -> Path:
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
            raise BodyRefused("record is not valid and nothing was written", "correct the body and run again",
                              ", ".join(problems))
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
        + ", ".join(last_error)
    )


def allocate_store(directory: Path, prefix: str, body: str, now: datetime) -> tuple[Path, str]:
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
        if set(parsed) != set(failure_checker.FIELDS):
            problems.append("failure body must hold only the five original fields without id")
        if problems:
            raise SystemExit("record is not valid and nothing was written, so correct the body and run again: "
                             + ", ".join(problems))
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


RelationLine = collections.namedtuple("RelationLine", "number type object extent description")


def split_relation_lines(body: str) -> tuple[str, list[RelationLine], list[str]]:
    lines = body.splitlines()
    kept: list[str] = []
    found: list[RelationLine] = []
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    after: int | None = None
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
    first, *rest = provenance.split("\n")
    fields = [f"- subject: {subject}", f"- type: {line.type}", f"- object: {line.object}",
              f"- description: {line.description}",
              *([f"- extent: {line.extent}"] if line.extent else []),
              f"- provenance: {first}", *(f"  {more}" for more in rest)]
    return "\n".join(fields) + "\n"


def allocate_unit(directory: Path, prefix: str, body: str, now: datetime, created: list[Path]) -> None:
    unit_body, lines, problems = split_relation_lines(body)
    if not lines and not problems:
        created.append(allocate(directory, prefix, body, "unit", now))
        return
    units = checker.resolvable_unit_ids(checker.load_unit_records(directory))
    problems += [f"line {line.number}: {line.type} names no unit under {directory}: {line.object}"
                 for line in lines if line.object not in units]
    relation_prefix = "r" + prefix[1:]
    if not problems:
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
        raise BodyRefused("record is not valid and nothing was written", "correct the body and run again",
                          ", ".join(problems))
    unit = allocate(directory, prefix, unit_body, "unit", now)
    created.append(unit)
    relations = directory.parent / KINDS["relation"][0]
    relations.mkdir(exist_ok=True)
    for line in lines:
        created.append(allocate(relations, relation_prefix, relation_body(unit.stem, line, provenance),
                                "relation", datetime.now()))


def mark_replaced(relation: Path, marked: dict[Path, bytes]) -> None:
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
        for path in created:
            path.unlink(missing_ok=True)
        for unit, original in marked.items():
            unit.write_bytes(original)
        raise
    return created, list(marked)


def git_locator(start: Path) -> str:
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
    directories = (root / "units", root / "relations")
    pending: list[tuple[Path, Path, str]] = []
    for directory in directories:
        for source in checker._iter_record_files(directory):
            target = source.with_suffix(".json")
            if target.exists():
                raise SystemExit(f"{target} already exists beside {source.name}, so nothing was written")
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
        raise SystemExit("the migrated ledger would fail check, so nothing was written: "
                         + ", ".join(issue.format() for issue in issues))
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
    pass


def load_ledger(root: Path) -> tuple[dict[str, dict], list[dict]]:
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
    return relation.get("extent", "partial")


def show(root: Path, unit_id: str) -> list[str]:
    units, relations = load_ledger(root)
    if unit_id not in units:
        raise Unreachable(f"cannot reach {unit_id}: no unit record with this id under {root / 'units'}")
    superseding: dict[str, list[dict]] = {}
    for relation in relations:
        if relation.get("type") == "supersedes":
            superseding.setdefault(str(relation.get("object")), []).append(relation)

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
    parser = OneLineParser()
    parser.add_argument("kind", choices=sorted([*KINDS, "show", "check", "migrate"]))
    parser.add_argument("unit_id", nargs="?", default=None)
    parser.add_argument("--observed", default=None)
    parser.add_argument("--run", default=None)
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--prefix",
        default=None,
    )
    args = parser.parse_args(argv)

    here = tree_holding(Path.cwd()) if args.kind in KINDS and args.root is None else None
    root = args.root or find_root(Path.cwd(), here)
    if args.kind in KINDS:
        refuse_outside_filing_places(root)
        if here is not None:
            refuse_ignored_directory(here)
    if root is None:
        raise SystemExit(
            f"no decisions root with units/ under {', '.join(LEDGER_DIRS)} at or above the working "
            "directory, so pass --root"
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
    directory.mkdir(exist_ok=True)
    prefix = args.prefix
    if prefix is None:
        prefix = infer_prefix(directory, letter)
    if prefix is None:
        prefix = infer_prefix(root / KINDS[sibling][0], letter)
    if prefix is None:
        raise SystemExit(
            f"{directory} holds no record to read a namespace prefix from, so pass --prefix, "
            f"as in --prefix {letter}-ah-"
        )
    if not ID_RE.match(f"{prefix}20260101-001"):
        raise SystemExit(
            f"prefix {prefix!r} is not a namespace prefix, so give letters, a dash, letters and a dash, "
            "as in d-ah-"
        )

    checkout = toplevel(root)
    advises = args.kind != "failure" and not (checkout is not None and lane_worktree(checkout))
    try:
        return file_record(args, root, directory, prefix, checkout, advises)
    except BodyRefused as refused:
        if not advises:
            raise
        raise SystemExit(f"{refused.what}, so correct the body and run again{refused.detail}") from None


def file_record(args, root: Path, directory: Path, prefix: str, checkout: Path | None, advises: bool) -> int:
    body = sys.stdin.read()
    if not body.strip():
        raise BodyRefused("no record body on stdin and nothing was written", "give the record body on stdin")
    if "- id:" in body:
        raise BodyRefused("the body carries an 'id' field, which this command allocates, and nothing was written",
                          "write the body without it")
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
                print(f"{args.kind} {record_id} is written in {', '.join(str(path) for path in changed)} and not "
                      f"committed, as HEAD of the main checkout {checkout} is {branch}, and {NOT_AGAIN}",
                      file=sys.stderr)
            return 0
        target = tree / directory.resolve().relative_to(checkout)
        target.mkdir(parents=True, exist_ok=True)
        lines, changed, record_id = write_record(args.kind, target, prefix, body)
        if advises:
            print(f"{args.kind} {record_id} is being committed and landed, and {NOT_AGAIN}",
                  file=sys.stderr, flush=True)
        todo_v3.commit_paths(tree, [path.relative_to(tree).as_posix() for path in changed],
                             f"Record {args.kind} {record_id}")
        landing = todo_v3.land_row(checkout, tree, args.kind)
    main_tree = str(records.main_checkout(checkout))
    print("\n".join(line.replace(str(tree), main_tree, 1) for line in lines), flush=True)
    print(json.dumps(landing, ensure_ascii=False), file=sys.stderr)
    return 0


def other_branch(checkout: Path) -> str | None:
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
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["LC_ALL"] = "C"
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, env=env)


LANE_REF_PREFIX = "refs/heads/lane/"


def tree_holding(path: Path) -> Path | None:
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
    if not linked_worktree(tree):
        return False
    head = _git(tree, "symbolic-ref", "-q", "HEAD").stdout.strip()
    return head.startswith(LANE_REF_PREFIX)


def refuse_outside_filing_places(root: Path | None) -> None:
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
            f"{subject} is a linked worktree that is not a lane's, so file the record from the repository's main "
            f"checkout {main}, its HEAD on {repo_policy.main_ref(main)} or detached, with --root {ledger}")
    if root is not None and holder != here:
        lane = here if here is not None and lane_worktree(here) else holder if holder is not None and lane_worktree(holder) else None
        if lane is not None:
            raise SystemExit(
                f"{lane} is a lane's worktree, which takes a record only from a run inside it whose decisions root "
                "is inside it, so file from inside it without a --root outside it")


def refuse_ignored_directory(tree: Path) -> None:
    here = Path.cwd().resolve()
    done = _git(here, "check-ignore", "-q", "--", ".")
    if done.returncode == 1:
        return
    if done.returncode != 0:
        raise SystemExit(done.stderr.strip() or f"git check-ignore failed on {here}")
    raise SystemExit(
        f"git ignores the working directory {here} in {tree} and nothing was written, so run this command "
        "from the tree itself")


def toplevel(root: Path) -> Path | None:
    done = subprocess.run(("git", "-C", str(root), "rev-parse", "--show-toplevel"),
                          capture_output=True, text=True, check=False)
    return Path(done.stdout.strip()).resolve() if done.returncode == 0 and done.stdout.strip() else None


def write_record(kind: str, directory: Path, prefix: str, body: str) -> tuple[list[str], list[Path], str]:
    if kind == "failure":
        path, record_id = allocate_store(directory, prefix, body, datetime.now())
        return [f"{path} id {record_id}"], [path], record_id
    created, marked = write_records(kind, directory, prefix, body)
    return [str(path) for path in created], [*created, *marked], created[0].stem


if __name__ == "__main__":
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
