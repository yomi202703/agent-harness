#!/usr/bin/env python3
"""Validate per-unit decision records and independent relation records.

A record is written once. The one change made to a record afterwards is the
mark of a replaced unit, `"relation": true` on a line of its own after the
unit's `id`, which new_decision.py writes (docs/specs/relation-auto.md
item 2). A unit may hold `relation` only as that JSON value and only when a
`supersedes` relation has it as its object; a replaced unit without the mark
is not reported.

Scope is only docs/decisions/units/ and docs/decisions/relations/. Frozen prose
ADRs under docs/decisions/ are out of scope by captain decision.

Contract source (in force over any restatement):
  - docs/decisions/README.md
  - docs/decisions/relations/README.md
  - harness/global/reference/governance-decisions.md (per-unit decision record)
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402

_GATE = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "gate_metrics.py"


def _load_gate():
    spec = importlib.util.spec_from_file_location("gate_metrics", _GATE)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

UNIT_FIELDS = (
    "id",
    "question",
    "choice",
    "rejected",
    "unknown-then",
    "retrigger",
    "provenance",
)

# Requirements added to the form after records already existed. The ledger is
# append-only, so a frozen record cannot grow a field it was never written
# with, and a flat requirement would fail the whole back catalogue on the day
# it lands. A late requirement therefore binds only records dated on or after
# the day it was adopted.
#
# The date is read off the record id (d-<namespace>-YYYYMMDD-NNN), never off provenance
# and never off the file: provenance carries a date the author typed, which is
# editable until the record is committed, and an mtime is a fact about the
# filesystem rather than about the decision.
VERSIONED_UNIT_FIELDS = (("confirmation", "20260731"),)

# Sub-keys required inside `provenance` from a given date, checked as a plain
# substring of the field value. `provenance` is otherwise unparsed prose.
# `date=` and `actor=` are dated forward for the same reason as the
# confirmation-content rule below, but the measurement points the other way:
# this is not a template that never described the corpus, it is a two-day
# regression. Measured 2026-10-01 over n=499 units: 460 carry both sub-keys and
# 39 carry neither, and all 39 are dated 2026-09-30 (19) or 2026-10-01 (20).
# Every record from 2026-07-26 through 2026-09-29 has them. The separator holds
# too -- 489 of 499 use the documented semicolon -- so the form is being
# enforced here rather than rewritten to match what drifted.
VERSIONED_PROVENANCE_KEYS = (
    ("model=", "20260731"),
    ("date=", "20261002"),
    ("actor=", "20261002"),
)

# From this date, the options in `rejected` are nested bullets beneath the
# field, which is the shape the contract shows. The field line itself carries
# nothing but an optional UNKNOWN. Measured 2026-10-01 over n=499 units, and
# dated forward for the same reason: through 2026-09-29 the split was 342
# nested against 2 on one line, then 30 against 37 on 2026-09-30 and 11 against
# 77 on 2026-10-01. The one-line form is this week's drift, not the convention.
VERSIONED_REJECTED_SHAPE = "20261002"

# What UNKNOWN means for each provenance sub-key, so the violation says what to
# write instead of repeating one key's wording for all of them.
PROVENANCE_KEY_FALLBACK = {
    "model=": "no model applies or none is known",
    "date=": "the day the decision was reached cannot be recovered",
    "actor=": "who reached it cannot be recovered",
}

# From this date, `confirmation` must say HOW the decision is checked, not
# merely be present. The contract already says what the field is for -- "how
# you would check the decision is in force, not whether it was right"
# (governance-decisions.md) -- and presence was the only thing enforced, so
# the field filled up with values that answer nothing. Measured 2026-10-01
# over n=491 units: 51 carry no field, 202 carry prose with no command, and of
# the 80 written that day 60 would fail this rule, 45 of them because the
# field is the literal UNKNOWN with nothing after it.
#
# Dated forward rather than at adoption, unlike the two rules above. Those
# were adopted on a day when the back catalogue predated them; this one would
# fail three quarters of the units written the same day it was written, in a
# tree whose index is shared with other sessions, and an append-only ledger
# cannot go back and fix them.
VERSIONED_CONFIRMATION_CONTENT = "20261002"

# A backticked span whose first token is one of these is a check a machine can
# re-run. Derived 2026-10-01 from the n=238 units whose confirmation already
# carries one: python3 in 178, grep in 72, git in 60, sh in 16, ls in 14, find
# in 6, test in 4, bash in 3, cat in 3, and one or two each of pytest, curl,
# diff, rg and wc. The list is what the record uses, not what a good check
# ought to look like -- the rule asks whether a machine can re-run the line,
# and judging whether the check is worth running stays the reader's.
CONFIRMATION_RUNNERS = (
    "python3", "python", "bash", "sh", "pytest", "grep", "rg", "git",
    "make", "find", "ls", "cat", "diff", "wc", "curl", "jq", "node",
    "npm", "sed", "awk", "test", "[",
)

# The reason floor on the UNKNOWN escape, in characters after the token. The
# note is the entire record of what was traded, so a bare token is the thing
# being refused. Without a floor the escape is the old behaviour spelled longer.
CONFIRMATION_REASON_FLOOR = 40

RELATION_FIELDS = ("id", "subject", "type", "object", "provenance")

RELATION_TYPES = frozenset({"supersedes", "constrained-by", "enabled-by"})

# Nested-relation smell: these names belong on relation records only.
UNIT_FORBIDDEN_FIELDS = frozenset(
    {
        "relations",
        "subject",
        "object",
        "type",
        "supersedes",
        "constrained-by",
        "enabled-by",
    }
)

# Mirror new_decision.py's ID_RE namespace and suffix shapes, with the record
# kind fixed to d/r. Importing it here would create a cycle: the allocator
# imports this validator (and temporarily overrides these two patterns).
UNIT_ID_RE = re.compile(r"^d-[a-z0-9]+-\d{8}-\d{3,}$")
RELATION_ID_RE = re.compile(r"^r-[a-z0-9]+-\d{8}-\d{3,}$")

# The date inside an id, read by pattern rather than by counting characters in
# from the left. The namespace prefix is per-repo, so an offset that is right
# for `d-ah-` is wrong for a repo whose prefix is a different length, and the
# two id shapes in use (a sequence suffix and a clock suffix) differ in length
# on the other side as well.
ID_DATE_RE = re.compile(r"-(\d{8})-\d{3,}$")

FIELD_LINE_RE = re.compile(r"^- ([^:]+):(.*)$")
NESTED_BULLET_RE = re.compile(r"^\s+- (.+)$")
BODY_FIELD_RE = re.compile(r"^(?:-\s+)?([A-Za-z][A-Za-z0-9_-]*)\s*:")

UNKNOWN = "UNKNOWN"
SKIP_NAMES = frozenset({"README.md"})

# Places a new decision may not cite (docs/specs/work-placement.md item 1).
# A tool-prepared place was made by the operating system, Claude Code or this
# harness's own code, not by the owner, so the owner does not know it and it
# does not persist; a drafts place is `_dev/`, which the repository shape
# calls drafts and whose gitignored part is removed when its row ends. A
# decision about such a directory names it in words; the path is in the code
# that makes or removes it. Records already on main are never judged.
_PATH_END = r"[^\s`'\"()\[\]<>,;]*"
_HOME_FORMS = r"(?:~|\$HOME|\$\{HOME\}|/Users/[^/\s`'\"]+|/home/[^/\s`'\"]+)"
PLACE_PATTERNS = (
    ("tool-prepared place", re.compile(
        r"(?<![\w.~/$-])/(?:tmp|var|private)(?![\w.-])" + _PATH_END)),
    ("tool-prepared place", re.compile(
        r"(?<![\w.-])" + _HOME_FORMS + r"/\.local(?![\w-])" + _PATH_END)),
    ("tool-prepared place", re.compile(
        r"(?<![\w.-])" + _HOME_FORMS + r"/\.claude/projects(?![\w-])" + _PATH_END)),
    ("tool-prepared place", re.compile(r"(?<![\w-])scratchpads?(?![\w-])", re.IGNORECASE)),
    ("drafts place", re.compile(r"(?<![\w.-])_dev/" + _PATH_END)),
)


def cited_places(text: str) -> list[tuple[str, str]]:
    """Each (kind, place as written) the text names, in order, once each."""
    home = re.escape(str(Path.home()))
    patterns = [*PLACE_PATTERNS,
                ("tool-prepared place", re.compile(
                    r"(?<![\w.-])" + home + r"/\.(?:local|claude/projects)(?![\w-])" + _PATH_END))]
    found: list[tuple[int, str, str]] = []
    for kind, pattern in patterns:
        for match in pattern.finditer(text):
            found.append((match.start(), kind, match.group(0).rstrip(".:")))
    seen: set[str] = set()
    result: list[tuple[str, str]] = []
    for _, kind, place in sorted(found):
        if place not in seen:
            seen.add(place)
            result.append((kind, place))
    return result


def place_message(kind: str, place: str) -> str:
    """The error for one cited place: what it is and how to fix the record."""
    return (f"cites {place!r}, a {kind}: put the content this decision draws "
            "from that place into the decision itself instead of citing the "
            "place (a decision about such a directory names it in words; the "
            "path is in the code that makes or removes it)")


# The mark of a replaced unit (docs/specs/relation-auto.md item 2).
MARK_FIELD = "relation"
_ID_LINE_RE = re.compile(r'^([ \t]*)"id"[ \t]*:[ \t]*"[^"\\\n]*"[ \t]*,[ \t]*(\r?\n)', re.M)


def marked_text(text: str) -> str | None:
    """`text`, a unit's `.json` file, with the mark on a line of its own after
    the line of its `id` and no other line changed; None when the unit already
    holds the field or the text has no such line to put it after."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    found = _ID_LINE_RE.search(text)
    if not isinstance(data, dict) or MARK_FIELD in data or found is None:
        return None
    indent, newline = found.groups()
    marked = f'{text[:found.end()]}{indent}"{MARK_FIELD}": true,{newline}{text[found.end():]}'
    keys = list(json.loads(marked))
    return marked if keys.index(MARK_FIELD) == keys.index("id") + 1 else None


def _adds_only_the_mark(root: Path, rel: str) -> bool:
    """Whether what is staged for `rel` is its text at HEAD with the mark added
    and its file mode unchanged."""
    if _git_out(root, "diff", "--cached", "--summary", "--", rel) != "":
        return False  # a mode change, or a file HEAD does not hold
    texts = []
    for revision in (f"HEAD:{rel}", f":{rel}"):
        done = subprocess.run(("git", "-C", str(root), "show", revision), capture_output=True, check=False)
        if done.returncode != 0:
            return False
        texts.append(done.stdout.decode("utf-8", errors="replace"))
    return marked_text(texts[0]) == texts[1]


def _git_out(cwd: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(("git", "-C", str(cwd), *args),
                              capture_output=True, text=True, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def main_base(top: Path) -> str | None:
    """The selected main ref as available locally, or None if it does not resolve.

    For a repository with no configuration, inspect local `main`
    (docs/specs/work-placement.md item 1).
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import repo_policy
    config = repo_policy.settings(top)
    ref = repo_policy.selected_main_ref(config) if config else "refs/heads/main"
    return ref if _git_out(top, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") else None


def new_record_files(units_dir: Path, relations_dir: Path, suffix: str = ".md",
                     git_dirs: tuple[Path, Path] | None = None) -> list[Path] | None:
    """Record files the checked tree holds and main does not, or None when no
    main can be read (outside git, or no main ref). `git_dirs`, when given,
    are the directories whose repository and paths main is read for, while
    the files are listed from the two checked ones (a tree `migrate` builds
    elsewhere before it writes)."""
    pairs = list(zip((units_dir, relations_dir), git_dirs or (units_dir, relations_dir)))
    existing = [(d, g) for d, g in pairs if g.is_dir()]
    if not existing:
        return None
    top_text = _git_out(existing[0][1], "rev-parse", "--show-toplevel")
    if not top_text:
        return None
    top = Path(top_text.strip()).resolve()
    base = main_base(top)
    if base is None:
        return None
    fresh: list[Path] = []
    for directory, real in existing:
        try:
            relative = real.resolve().relative_to(top).as_posix()
        except ValueError:
            continue
        listed = _git_out(top, "ls-tree", "--name-only", base, relative + "/")
        if listed is None:
            continue
        on_main = {Path(line).name for line in listed.splitlines() if line.strip()}
        fresh.extend(path for path in _iter_record_files(directory, suffix) if path.name not in on_main)
    return fresh


def migrated_ids(units_dir: Path, relations_dir: Path) -> set[str]:
    """Ids whose `.md` record is in a commit reachable from the tree's HEAD:
    a `.json` record of such an id is a migrated record, judged as one
    already on main (docs/specs/decisions-json.md item 2). Empty outside git."""
    existing = [d for d in (units_dir, relations_dir) if d.is_dir()]
    if not existing:
        return set()
    top_text = _git_out(existing[0], "rev-parse", "--show-toplevel")
    if not top_text:
        return set()
    top = Path(top_text.strip()).resolve()
    relatives = []
    for directory in existing:
        try:
            relatives.append(directory.resolve().relative_to(top).as_posix())
        except ValueError:
            continue
    if not relatives:
        return set()
    # -m and --full-history: a record can enter history only in a merge,
    # whose diff git log otherwise neither shows nor follows.
    listed = _git_out(top, "log", "--format=", "--name-only", "--no-renames",
                      "--diff-filter=A", "-m", "--full-history", "HEAD", "--", *relatives)
    if listed is None:
        return set()
    return {Path(line).stem for line in listed.splitlines()
            if line.endswith(".md") and Path(line).name not in SKIP_NAMES}


def _check_cited_places(paths: list[Path]) -> list[Issue]:
    issues: list[Issue] = []
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for kind, place in cited_places(line):
                issues.append(Issue(path, place_message(kind, place), line=number))
    return issues


def fresh_issues(record: ParsedRecord, kind: str) -> list[Issue]:
    """The rules that bind only a `.json` record not yet on main and not
    migrated: no cited tool-prepared or drafts place
    (docs/specs/work-placement.md item 1), and on a relation a `description`
    and, on a `supersedes` relation, an `extent`
    (docs/specs/decisions-json.md items 5 and 6)."""
    issues: list[Issue] = []
    for name, line in record_values(record.raw or {}):
        for place_kind, place in cited_places(line):
            issues.append(Issue(record.path, f"field '{name}' {place_message(place_kind, place)}"))
    if kind == "relation":
        if "description" not in record.fields:
            issues.append(Issue(record.path, "missing field 'description': say how the "
                                "subject relates to the object (a relation not yet on main)"))
        if record.fields.get("type") == "supersedes" and "extent" not in record.fields:
            issues.append(Issue(record.path, "missing field 'extent': a 'supersedes' relation "
                                "not yet on main says 'whole' when the subject replaces all of "
                                "the object and 'partial' when only part of it"))
    return issues


@dataclass(frozen=True)
class Issue:
    path: Path
    message: str
    line: int | None = None

    def format(self) -> str:
        if self.line is None:
            return f"{self.path}: {self.message}"
        return f"{self.path}:{self.line}: {self.message}"


def _check_metric_claims(path: Path) -> list[Issue]:
    """Unqualified numeric claims in one unit file (paragraph-level gate). A
    `.json` unit is read as render_text gives it, so its line numbers count
    lines of that rendering."""
    gate = _load_gate()
    if gate is None:
        return []
    issues: list[Issue] = []
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        try:
            data = json.loads(text)
        except ValueError:
            return []
        text = render_text(data) if isinstance(data, dict) else ""
    for line_no, span, reason in gate.find_unqualified_claims(text):
        issues.append(
            Issue(
                path=path,
                message=f"numeric claim without freeze/n: {span} ({reason})",
                line=line_no,
            )
        )
    return issues


def _staged_unit_names() -> set[str]:
    """Basenames of decision unit files currently staged in git.

    Empty when not in a git tree or when the index has no unit paths. The
    numeric gate is forward-only: it never sweeps the whole existing tree, and
    a unit whose staged change only adds the mark is an existing one.
    """
    try:
        proc = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return set()
    if proc.returncode != 0:
        return set()
    root = _repo_root()
    names: set[str] = set()
    for line in proc.stdout.splitlines():
        rel = line.strip().replace("\\", "/")
        if not rel.endswith((".md", ".json")):
            continue
        parts = rel.split("/")
        if len(parts) >= 2 and parts[-2] == "units" and not (root and _adds_only_the_mark(root, rel)):
            names.add(parts[-1])
    return names


def _repo_root() -> Path | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    root = proc.stdout.strip()
    return Path(root) if root else None


def _staged_rewrites(units_dir: Path, relations_dir: Path) -> list[Issue]:
    """Staged modifications and deletions of records that already exist, other
    than a change that adds the mark to a unit and changes nothing else.

    The ledger is append-only, so a record is written once and never edited:
    a change to an existing file is either a rewrite of settled history or the
    tail of an id collision, where one session allocated an id another session
    had already used and overwrote it. Neither is visible to the form checks,
    which read whatever the file says now and find it well formed. This is the
    one signal that survives the overwrite, so it is read off the index.

    Correct a recorded decision by a new unit and a `supersedes` relation.
    Paths are matched by resolved parent directory, so a run whose validation
    target is somewhere other than this repo sees nothing from this repo's
    index.
    """
    root = _repo_root()
    if root is None:
        return []
    try:
        proc = subprocess.run(
            ["git", "diff", "--cached", "--name-status", "--no-renames", "--diff-filter=MD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return []
    if proc.returncode != 0:
        return []
    watched = {units_dir.resolve(): "unit", relations_dir.resolve(): "relation"}
    issues: list[Issue] = []
    for line in proc.stdout.splitlines():
        status, _, rel = line.partition("\t")
        rel = rel.strip()
        if not rel.endswith((".md", ".json")):
            continue
        path = (root / rel).resolve()
        if path.name in SKIP_NAMES:
            continue
        label = watched.get(path.parent)
        if label is None:
            continue
        # `migrate` removes a markdown record once its `.json` file holds it
        # (docs/specs/decisions-json.md item 2); that removal is no rewrite.
        if status.startswith("D") and path.suffix == ".md" and path.with_suffix(".json").is_file():
            continue
        if status == "M" and label == "unit" and path.suffix == ".json" and _adds_only_the_mark(root, rel):
            continue
        issues.append(
            Issue(
                path,
                f"staged change rewrites an existing {label} record; the ledger "
                "is append-only, so correct a decision with a new record and a "
                "'supersedes' relation, and never by editing one in place. An "
                "unintended rewrite here is an id collision: allocate ids with "
                "scripts/new_decision.py and restore this file with git checkout",
            )
        )
    return issues


@dataclass
class ParsedRecord:
    path: Path
    fields: dict[str, str]
    field_lines: dict[str, int]
    order: list[str]
    body_lines: list[tuple[int | None, str]]
    # Per field, its parts in order: (True, text) for a nested bullet,
    # (False, text) for the field line's own text or a wrapped continuation.
    parts: dict[str, list[tuple[bool, str]]] = field(default_factory=dict)
    # The JSON object a `.json` record holds; None for a markdown record.
    raw: dict | None = None


def _iter_record_files(directory: Path, suffix: str = ".md") -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix == suffix and path.name not in SKIP_NAMES
    )


def parse_record(path: Path) -> tuple[ParsedRecord, list[Issue]]:
    """Parse a markdown record file; see parse_text."""
    return parse_text(path.read_text(encoding="utf-8"), path)


def parse_text(text: str, path: Path) -> tuple[ParsedRecord, list[Issue]]:
    """Parse a top-level markdown field list into a record.

    Multi-line field bodies are the indented lines that follow a field: nested
    bullets (the rejected list shape) and wrapped continuations of the value.
    Free prose at column 0 after a field is not part of the form.
    """
    issues: list[Issue] = []
    lines = text.splitlines()
    fields: dict[str, str] = {}
    field_lines: dict[str, int] = {}
    order: list[str] = []
    body_lines: list[tuple[int | None, str]] = []
    parts: dict[str, list[tuple[bool, str]]] = {}
    current: str | None = None
    current_parts: list[tuple[bool, str]] = []

    def commit() -> None:
        nonlocal current, current_parts
        if current is None:
            return
        raw = "\n".join(value for _, value in current_parts).strip()
        fields[current] = raw
        parts[current] = current_parts
        current = None
        current_parts = []

    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        if line.startswith("#"):
            # Title line is allowed; it is not a field.
            continue
        match = FIELD_LINE_RE.match(line)
        if match:
            commit()
            name = match.group(1).strip()
            rest = match.group(2)
            if name in fields:
                issues.append(
                    Issue(path, f"duplicate field '{name}'", line=number)
                )
            current = name
            field_lines[name] = number
            order.append(name)
            current_parts = []
            stripped_rest = rest.strip()
            if stripped_rest:
                current_parts.append((False, stripped_rest))
            continue
        if current is not None and line[:1].isspace():
            nested = NESTED_BULLET_RE.match(line)
            value = nested.group(1).strip() if nested else line.strip()
            current_parts.append((nested is not None, value))
            body_lines.append((number, value))
            continue
        # Anything else at column 0 that is not a field is ignored for parsing
        # but nested-relation detection still sees field names collected above.

    commit()
    return ParsedRecord(path, fields, field_lines, order, body_lines, parts), issues


def json_object(record: ParsedRecord) -> dict:
    """The `.json` form of a parsed markdown record (docs/specs/decisions-json.md
    items 1 and 2): every field as parsed, each value a string, except a
    `rejected` written as nested bullets, which is an array holding one string
    per bullet. A wrapped line under a bullet stays in that bullet's string,
    joined by a newline as the parser joins every value."""
    result: dict = {}
    for name in record.order:
        value = record.fields[name]
        pieces = record.parts.get(name, [])
        if name == "rejected" and any(bullet for bullet, _ in pieces):
            options: list[str] = []
            for bullet, text in pieces:
                if bullet or not options:
                    options.append(text)
                else:
                    options[-1] += "\n" + text
            result[name] = options
        else:
            result[name] = value
    return result


def dump_json(record: dict) -> str:
    """The text of one record file, in the form failure records take."""
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def render_text(record: dict) -> str:
    """A record as a markdown field list, for readers that search its text: a
    multi-line value continues on indented lines and an array is one nested
    bullet per element."""
    lines = [f"# {record.get('id', '')}", ""]
    for name, value in record.items():
        if isinstance(value, list):
            lines.append(f"- {name}:")
            for item in value:
                first, *rest = str(item).split("\n")
                lines.append(f"  - {first}")
                lines.extend(f"    {more}" for more in rest)
        else:
            first, *rest = str(value).split("\n")
            lines.append(f"- {name}: {first}".rstrip())
            lines.extend(f"  {more}" for more in rest)
    return "\n".join(lines) + "\n"


def load_json_record(path: Path) -> tuple[ParsedRecord | None, list[Issue]]:
    """Read one `.json` record into the shape the form checks read.

    A `rejected` array is folded into the value with newlines, as the markdown
    parser folds nested bullets, so the field checks see one string; the array
    itself stays in `raw` for the rejected-shape rule.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        return None, [Issue(path, f"not a JSON record: {error}")]
    if not isinstance(data, dict):
        return None, [Issue(path, "a record file holds one JSON object")]
    issues: list[Issue] = []
    fields: dict[str, str] = {}
    body_lines: list[tuple[int | None, str]] = []
    for name, value in data.items():
        # The mark; validate_tree judges where it may stand.
        if name == MARK_FIELD and value is True:
            fields[name] = "true"
            continue
        if name == "rejected" and isinstance(value, list):
            if not all(isinstance(item, str) for item in value):
                issues.append(Issue(path, "field 'rejected' must be a string or an array of strings"))
                value = [str(item) for item in value]
            fields[name] = "\n".join(item.strip() for item in value).strip()
            body_lines.extend((None, line) for item in value for line in item.splitlines())
            continue
        if not isinstance(value, str):
            issues.append(Issue(path, f"field '{name}' must be a string"))
            value = json.dumps(value, ensure_ascii=False)
        fields[name] = value.strip()
        # Every line but the first, as the markdown form's body lines hold
        # every line but the field line's own text; validate_tree judges the
        # first line of a unit not migrated.
        body_lines.extend((None, line) for line in value.splitlines()[1:])
    return ParsedRecord(path, fields, {}, list(data), body_lines, raw=data), issues


def record_values(record: dict) -> list[tuple[str, str]]:
    """(field, line) for every line of every value, in order."""
    found: list[tuple[str, str]] = []
    for name, value in record.items():
        items = value if isinstance(value, list) else [value]
        for item in items:
            found.extend((name, line) for line in str(item).splitlines())
    return found


def unit_file(units_dir: Path, unit_id: str) -> Path:
    """Where the unit `unit_id` is read: its `.json` file, or its `.md` file
    in a ledger holding no `.json` record (docs/specs/decisions-json.md
    item 1)."""
    json_path = units_dir / f"{unit_id}.json"
    markdown = units_dir / f"{unit_id}.md"
    if json_path.is_file() or not markdown.is_file():
        return json_path
    return json_path if any(units_dir.glob("*.json")) else markdown


def _record_date(record: ParsedRecord) -> str | None:
    """The YYYYMMDD embedded in the record id, or None when the id is absent
    or malformed. A record whose id cannot be read carries no late
    requirement: the id-shape check reports that defect on its own, and
    stacking a second failure on it would hide the first."""
    value = record.fields.get("id", "")
    if not UNIT_ID_RE.match(value):
        return None
    found = ID_DATE_RE.search(value)
    return found.group(1) if found else None


def _unit_fields_for(record: ParsedRecord) -> tuple[str, ...]:
    """UNIT_FIELDS plus every versioned field already in force for this
    record's own date."""
    date = _record_date(record)
    if date is None:
        return UNIT_FIELDS
    late = tuple(name for name, since in VERSIONED_UNIT_FIELDS if date >= since)
    return UNIT_FIELDS + late


def _check_provenance_keys(record: ParsedRecord) -> list[Issue]:
    date = _record_date(record)
    if date is None:
        return []
    value = record.fields.get("provenance")
    if value is None or value == "":
        return []  # absence is already reported by the required-field check
    issues: list[Issue] = []
    for key, since in VERSIONED_PROVENANCE_KEYS:
        if date >= since and key not in value:
            issues.append(
                Issue(
                    record.path,
                    f"provenance is missing '{key}' (required from {since}); "
                    f"write {key}{UNKNOWN} when "
                    f"{PROVENANCE_KEY_FALLBACK.get(key, 'it is not known')}",
                    line=record.field_lines.get("provenance"),
                )
            )
    return issues


def _check_rejected_shape(record: ParsedRecord) -> list[Issue]:
    """One option per nested bullet, or UNKNOWN. Binds records dated on or
    after VERSIONED_REJECTED_SHAPE.

    The parser folds nested bullets into the field value, so the shape is only
    visible in the raw line: this reads the one line the field sits on rather
    than re-parsing the record.
    """
    date = _record_date(record)
    if date is None or date < VERSIONED_REJECTED_SHAPE:
        return []
    if record.raw is not None:
        # The `.json` form: an array, one option per element, or one string
        # opening with UNKNOWN (docs/specs/decisions-json.md item 10).
        value = record.raw.get("rejected")
        if not isinstance(value, str) or not value.strip() or value.strip().upper().startswith(UNKNOWN):
            return []
        return [
            Issue(
                record.path,
                "rejected is one string (required from "
                f"{VERSIONED_REJECTED_SHAPE}): hold one option per element of a "
                "JSON array (one nested bullet each under '- rejected:' in a "
                "body for new_decision.py), each with the criterion that ruled "
                "it out, or write UNKNOWN when no alternative was considered",
            )
        ]
    number = record.field_lines.get("rejected")
    if number is None:
        return []
    try:
        raw = record.path.read_text(encoding="utf-8").splitlines()[number - 1]
    except (OSError, UnicodeError, IndexError):
        return []
    inline = raw.split(":", 1)[1].strip() if ":" in raw else ""
    if not inline or inline.upper().startswith("UNKNOWN"):
        return []
    return [
        Issue(
            record.path,
            "rejected carries its options on the field line (required from "
            f"{VERSIONED_REJECTED_SHAPE}): put one option per nested bullet "
            "beneath '- rejected:', each with the criterion that ruled it "
            "out, or write UNKNOWN when no alternative was considered",
            line=number,
        )
    ]


def _names_a_runnable_check(value: str) -> bool:
    """True if some backticked span in the field opens with a known runner.

    Backticks because that is how every unit in the ledger already writes a
    command, and the first token because a span like `--staged` is a flag the
    prose quotes rather than a line anyone can run.
    """
    for span in re.findall(r"`([^`]+)`", value):
        head = span.strip().split()
        if head and head[0] in CONFIRMATION_RUNNERS:
            return True
    return False


def _check_confirmation_content(record: ParsedRecord) -> list[Issue]:
    """`confirmation` names a check a machine can re-run, or says UNKNOWN and
    why. Binds records dated on or after VERSIONED_CONFIRMATION_CONTENT.

    Both arms exist because the asymmetry is real. A work item that cannot
    state its finish is not a work item; a
    decision that cannot be mechanically confirmed still happened, and the
    record of it is worth keeping. So the rule cannot be "there must be a
    check" -- forcing one where none is possible produces a fake check, which
    is worse than prose because it reads as enforcement. It can only be: name
    the enforcer, or record that there is none, greppably.

    `grep -l '"confirmation": "UNKNOWN' docs/decisions/units/*.json` is what the
    second arm buys: the units with no mechanical check become countable, and
    the ones whose check exists but is never run stay visible as the larger
    problem they are.
    """
    date = _record_date(record)
    if date is None or date < VERSIONED_CONFIRMATION_CONTENT:
        return []
    value = record.fields.get("confirmation")
    if value is None or value == "":
        return []  # absence and emptiness are already reported elsewhere
    if _names_a_runnable_check(value):
        return []
    if value.startswith(UNKNOWN):
        reason = value[len(UNKNOWN):].lstrip(" :-\u2014")
        if len(reason) >= CONFIRMATION_REASON_FLOOR:
            return []
        return [
            Issue(
                record.path,
                f"confirmation is {UNKNOWN} with no reason; write "
                f"'{UNKNOWN}: <why no check is possible>' in at least "
                f"{CONFIRMATION_REASON_FLOOR} characters, because that "
                "sentence is the whole record of what is unenforced",
                line=record.field_lines.get("confirmation"),
            )
        ]
    return [
        Issue(
            record.path,
            "confirmation states no runnable check (required from "
            f"{VERSIONED_CONFIRMATION_CONTENT}): name the command in "
            "backticks, or write "
            f"'{UNKNOWN}: <why no check is possible>'. The field says how the "
            "decision is checked, not that it was right, and a claim a grep "
            "could decide written as prose is the shape this rule refuses",
            line=record.field_lines.get("confirmation"),
        )
    ]


def _require_fields(
    record: ParsedRecord, required: tuple[str, ...]
) -> list[Issue]:
    issues: list[Issue] = []
    for name in required:
        if name not in record.fields:
            issues.append(
                Issue(
                    record.path,
                    f"missing field '{name}' "
                    f"(use the literal token {UNKNOWN} if it cannot be filled honestly)",
                )
            )
            continue
        value = record.fields[name]
        if value == "":
            issues.append(
                Issue(
                    record.path,
                    f"field '{name}' is empty; absent and {UNKNOWN} are different "
                    f"states - write {UNKNOWN} when the value cannot be stated honestly",
                    line=record.field_lines.get(name),
                )
            )
    return issues


def _check_id_shape(
    record: ParsedRecord, pattern: re.Pattern[str], namespace: str
) -> list[Issue]:
    issues: list[Issue] = []
    record_id = record.fields.get("id")
    if not record_id:
        return issues
    if record_id == UNKNOWN:
        issues.append(
            Issue(
                record.path,
                f"field 'id' cannot be {UNKNOWN}; identifiers must be stable and opaque",
                line=record.field_lines.get("id"),
            )
        )
        return issues
    stem = record.path.stem
    if record_id != stem:
        issues.append(
            Issue(
                record.path,
                f"filename stem '{stem}' does not match id field '{record_id}'",
                line=record.field_lines.get("id"),
            )
        )
    if not pattern.match(record_id):
        issues.append(
            Issue(
                record.path,
                f"id '{record_id}' is outside the {namespace} namespace pattern "
                f"({pattern.pattern})",
                line=record.field_lines.get("id"),
            )
        )
    return issues


def _check_nested_relation(record: ParsedRecord) -> list[Issue]:
    hits: list[tuple[int | None, str]] = []
    for name in record.order:
        if name in UNIT_FORBIDDEN_FIELDS:
            hits.append((record.field_lines.get(name), name))
    for number, value in record.body_lines:
        match = BODY_FIELD_RE.match(value)
        if match and match.group(1) in UNIT_FORBIDDEN_FIELDS:
            hits.append((number, match.group(1)))
    if not hits:
        return []

    hits.sort(key=lambda hit: (hit[0] is None, hit[0] or 0))
    names: list[str] = []
    for _, name in hits:
        if name not in names:
            names.append(name)
    quoted = ", ".join(f"'{name}'" for name in names)
    label = "field" if len(names) == 1 else "fields"
    return [
        Issue(
            record.path,
            f"nested relation {label} {quoted} inside a unit record; "
            "relations are independent files under docs/decisions/relations/",
            line=hits[0][0],
        )
    ]


MIGRATE_MESSAGE = (
    "a markdown record in a ledger that holds .json records: run "
    "`python3 scripts/new_decision.py migrate` in this tree, which turns it "
    "into its .json file and removes it (docs/specs/decisions-json.md item 4)"
)

EXTENTS = ("whole", "partial")


def supersedes_cycles(relations: list[ParsedRecord]) -> list[tuple[list[str], list[ParsedRecord]]]:
    """Each cycle of `supersedes` relations, as (unit ids around it, the
    relations forming it), found once."""
    edges: dict[str, list[ParsedRecord]] = {}
    for record in relations:
        if record.fields.get("type") == "supersedes":
            edges.setdefault(record.fields.get("object", ""), []).append(record)
    state: dict[str, int] = {}
    cycles: list[tuple[list[str], list[ParsedRecord]]] = []
    for start in sorted(edges):
        if state.get(start):
            continue
        # Iterative depth-first walk from object to subject; a node met again
        # while still on the path closes a cycle.
        path: list[str] = [start]
        via: list[ParsedRecord] = []
        state[start] = 1
        stack = [iter(sorted(edges.get(start, []), key=lambda r: r.fields.get("id", "")))]
        while stack:
            relation = next(stack[-1], None)
            if relation is None:
                stack.pop()
                state[path.pop()] = 2
                if via:
                    via.pop()
                continue
            target = relation.fields.get("subject", "")
            if state.get(target) == 1:
                at = path.index(target)
                cycles.append(([*path[at:], target], [*via[at:], relation]))
                continue
            if state.get(target) == 2:
                continue
            state[target] = 1
            path.append(target)
            via.append(relation)
            stack.append(iter(sorted(edges.get(target, []), key=lambda r: r.fields.get("id", ""))))
    return cycles


def resolvable_unit_ids(units: list[ParsedRecord]) -> set[str]:
    """The unit ids a relation's subject or object may name: those of `units`
    carrying a well-formed id. `validate_tree` resolves endpoints against this
    set, and `new_decision.py relation` refuses against the same one."""
    return {
        record.fields["id"]
        for record in units
        if record.fields.get("id") not in (None, "", UNKNOWN)
        and UNIT_ID_RE.match(record.fields["id"] or "")
    }


def load_unit_records(units_dir: Path) -> list[ParsedRecord]:
    """The unit records `validate_tree` reads from `units_dir` in the JSON
    form: every `.json` file that loads."""
    loaded = (load_json_record(path)[0] for path in _iter_record_files(units_dir, ".json"))
    return [record for record in loaded if record is not None]


def validate_tree(
    units_dir: Path,
    relations_dir: Path,
    *,
    staged_only: bool = True,
    git_dirs: tuple[Path, Path] | None = None,
) -> list[Issue]:
    """Validate every unit and relation file under the two directories.

    A ledger holding a `.json` record is read in that form and refuses every
    markdown record (docs/specs/decisions-json.md items 4 and 10); a ledger
    holding none is read in the markdown form as before.

    The two gates that read the git index - the numeric-claim gate and the
    append-only rewrite guard - run when staged_only is true (the default).
    Neither sweeps the whole existing tree: existing units are forward-only
    and are not retro-fixed. Pass staged_only=False to skip both (form checks
    still run). `git_dirs` names the real directories whose repository main
    and history are read, when the checked ones are a copy.
    """
    issues: list[Issue] = []
    units: list[ParsedRecord] = []
    relations: list[ParsedRecord] = []

    missing = [
        Issue(
            directory,
            f"{label} directory does not exist; a gate that validates nothing "
            "cannot report a pass",
        )
        for label, directory in (("units", units_dir), ("relations", relations_dir))
        if not directory.is_dir()
    ]
    if missing:
        return missing

    unit_files = _iter_record_files(units_dir, ".json")
    relation_files = _iter_record_files(relations_dir, ".json")
    markdown = [*_iter_record_files(units_dir), *_iter_record_files(relations_dir)]
    json_form = bool(unit_files or relation_files)
    if json_form:
        issues.extend(Issue(path, MIGRATE_MESSAGE) for path in markdown)
        load = load_json_record
    else:
        unit_files = _iter_record_files(units_dir)
        relation_files = _iter_record_files(relations_dir)
        load = parse_record
    if not unit_files and not relation_files:
        return [
            Issue(
                units_dir,
                "no decision records found under this directory or "
                f"{relations_dir}; a gate that validates nothing cannot report a pass",
            )
        ]

    # A migrated record is judged as one already on main
    # (docs/specs/decisions-json.md item 2). Read lazily: it walks history.
    migrated: set[str] | None = None

    def is_migrated(path: Path) -> bool:
        nonlocal migrated
        if migrated is None:
            migrated = migrated_ids(*(git_dirs or (units_dir, relations_dir)))
        return path.stem in migrated

    for path in unit_files:
        record, parse_issues = load(path)
        issues.extend(parse_issues)
        if record is None:
            continue
        units.append(record)
        issues.extend(_require_fields(record, _unit_fields_for(record)))
        issues.extend(_check_provenance_keys(record))
        issues.extend(_check_confirmation_content(record))
        issues.extend(_check_rejected_shape(record))
        issues.extend(_check_id_shape(record, UNIT_ID_RE, "d-<namespace>-"))
        nested = _check_nested_relation(record)
        if json_form and not nested:
            # A value's first line may have been a nested bullet; a migrated
            # unit passed the markdown rule, where it was the field line.
            first = [(None, value.splitlines()[0]) for value in record.fields.values() if value]
            nested = _check_nested_relation(ParsedRecord(path, {}, {}, [], first))
            if nested and is_migrated(path):
                nested = []
        issues.extend(nested)

    for path in relation_files:
        record, parse_issues = load(path)
        issues.extend(parse_issues)
        if record is None:
            continue
        relations.append(record)
        issues.extend(_require_fields(record, RELATION_FIELDS))
        for name in ("description", "extent"):
            if record.fields.get(name) == "":
                issues.append(Issue(record.path, f"field '{name}' is empty",
                                    line=record.field_lines.get(name)))
        extent = record.fields.get("extent")
        if extent and extent not in EXTENTS:
            issues.append(Issue(record.path, f"field 'extent' is '{extent}'; it is "
                                f"one of: {', '.join(EXTENTS)}",
                                line=record.field_lines.get("extent")))
        issues.extend(_check_id_shape(record, RELATION_ID_RE, "r-<namespace>-"))
        if record.raw is not None and record.raw.get(MARK_FIELD) is True:
            issues.append(Issue(record.path, f"field '{MARK_FIELD}' must be a string"))
        rel_type = record.fields.get("type")
        if rel_type is not None and rel_type != "":
            if rel_type == UNKNOWN:
                issues.append(
                    Issue(
                        record.path,
                        f"field 'type' cannot be {UNKNOWN}; "
                        f"type must be one of: {', '.join(sorted(RELATION_TYPES))}",
                        line=record.field_lines.get("type"),
                    )
                )
            elif rel_type not in RELATION_TYPES:
                issues.append(
                    Issue(
                        record.path,
                        f"unknown relation type '{rel_type}' "
                        f"(allowed: {', '.join(sorted(RELATION_TYPES))})",
                        line=record.field_lines.get("type"),
                    )
                )

    # One namespace per ledger, read from a well-formed unit id first. A
    # relation-only tree can still be checked (the allocator uses one), but
    # its relations must also agree. Malformed ids are reported above.
    namespace: str | None = None
    for records, pattern, kind in (
        (units, UNIT_ID_RE, "d"),
        (relations, RELATION_ID_RE, "r"),
    ):
        for record in records:
            record_id = record.fields.get("id", "")
            if not pattern.match(record_id):
                continue
            prefix = record_id.rsplit("-", 2)[0] + "-"
            if namespace is None:
                namespace = prefix[2:]
            expected = f"{kind}-{namespace}"
            if prefix != expected:
                issues.append(
                    Issue(
                        record.path,
                        f"mixed ledger namespace: id prefix '{prefix}' must "
                        f"match '{expected}'; units and relations must share "
                        "one namespace",
                        line=record.field_lines.get("id"),
                    )
                )

    # Identifier reuse across the whole set (units and relations together).
    seen: dict[str, Path] = {}
    for record in (*units, *relations):
        record_id = record.fields.get("id")
        if not record_id or record_id in ("", UNKNOWN):
            continue
        if record_id in seen:
            issues.append(
                Issue(
                    record.path,
                    f"identifier '{record_id}' is reused "
                    f"(also defined in {seen[record_id]}); ids are never reused",
                    line=record.field_lines.get("id"),
                )
            )
        else:
            seen[record_id] = record.path

    replaced = {r.fields.get("object") for r in relations if r.fields.get("type") == "supersedes"}
    for record in units:
        if MARK_FIELD not in record.fields:
            continue
        if record.raw is None or record.raw[MARK_FIELD] is not True:
            issues.append(Issue(record.path, f"field '{MARK_FIELD}' is only the JSON value true, the "
                                "mark new_decision.py writes into a replaced unit; a body holds no "
                                "such field", line=record.field_lines.get(MARK_FIELD)))
        elif record.fields.get("id") not in replaced:
            issues.append(Issue(record.path, f"marked '\"{MARK_FIELD}\": true' but no 'supersedes' "
                                "relation has this unit as its object"))

    unit_ids = resolvable_unit_ids(units)

    for record in relations:
        for endpoint in ("subject", "object"):
            value = record.fields.get(endpoint)
            if value in (None, "", UNKNOWN):
                continue
            if value not in unit_ids:
                issues.append(
                    Issue(
                        record.path,
                        f"{endpoint} '{value}' does not resolve to an existing "
                        "decision unit under docs/decisions/units/",
                        line=record.field_lines.get(endpoint),
                    )
                )

    for ids, cycle in supersedes_cycles(relations):
        issues.append(Issue(cycle[0].path, "cycle of 'supersedes' relations: "
                            + " -> ".join(ids) + " (relations "
                            + ", ".join(r.fields.get("id", "?") for r in cycle) + ")"))

    # A record not yet on main may not cite a tool-prepared or drafts place
    # (docs/specs/work-placement.md item 1); a record on main never fails.
    if json_form:
        fresh = new_record_files(units_dir, relations_dir, ".json", git_dirs)
        kinds = {record.path: (record, "unit") for record in units}
        kinds.update({record.path: (record, "relation") for record in relations})
        for path in fresh or []:
            if path in kinds and not is_migrated(path):
                issues.extend(fresh_issues(*kinds[path]))
    else:
        fresh = new_record_files(units_dir, relations_dir)
        if fresh:
            issues.extend(_check_cited_places(fresh))

    # Index-reading gates. Both look at what is staged rather than at the
    # tree, and both are off with staged_only=False.
    if staged_only:
        staged_names = _staged_unit_names()
        for path in unit_files:
            if path.name in staged_names and not (path.suffix == ".json" and is_migrated(path)):
                issues.extend(_check_metric_claims(path))
        issues.extend(_staged_rewrites(units_dir, relations_dir))

    return issues


def default_dirs(start: Path | None = None) -> tuple[Path, Path]:
    """Resolve units/ and relations/ from a repo root or a decisions root."""
    base = start or Path.cwd()
    candidates = [
        base / "docs" / "decisions",
        base,
    ]
    for candidate in candidates:
        units = candidate / "units"
        relations = candidate / "relations"
        if units.is_dir() or relations.is_dir():
            return units, relations
    return base / "docs" / "decisions" / "units", base / "docs" / "decisions" / "relations"


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description=__doc__)
    parser.add_argument(
        "--units",
        type=Path,
        default=None,
        help="directory of decision unit records (default: docs/decisions/units)",
    )
    parser.add_argument(
        "--relations",
        type=Path,
        default=None,
        help="directory of relation records (default: docs/decisions/relations)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="decisions root containing units/ and relations/ "
        "(ignored when --units/--relations are set)",
    )
    args = parser.parse_args(argv)

    if args.units is not None or args.relations is not None:
        units = args.units
        relations = args.relations
        if units is None:
            units = relations.parent / "units"
        if relations is None:
            relations = units.parent / "relations"
    else:
        units, relations = default_dirs(args.root)

    failed = False
    for issue in validate_tree(units, relations):
        print(issue.format(), file=sys.stderr)
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
