#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser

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

VERSIONED_UNIT_FIELDS = (("confirmation", "20260731"),)

VERSIONED_PROVENANCE_KEYS = (
    ("model=", "20260731"),
    ("date=", "20261002"),
    ("actor=", "20261002"),
)

VERSIONED_REJECTED_SHAPE = "20261002"

PROVENANCE_KEY_FALLBACK = {
    "model=": "no model applies or none is known",
    "date=": "the day the decision was reached cannot be recovered",
    "actor=": "who reached it cannot be recovered",
}

VERSIONED_CONFIRMATION_CONTENT = "20261002"

CONFIRMATION_RUNNERS = (
    "python3", "python", "bash", "sh", "pytest", "grep", "rg", "git",
    "make", "find", "ls", "cat", "diff", "wc", "curl", "jq", "node",
    "npm", "sed", "awk", "test", "[",
)

CONFIRMATION_REASON_FLOOR = 40

RELATION_FIELDS = ("id", "subject", "type", "object", "provenance")

RELATION_TYPES = frozenset({"supersedes", "constrained-by", "enabled-by"})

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

UNIT_ID_RE = re.compile(r"^d-[a-z0-9]+-\d{8}-\d{3,}$")
RELATION_ID_RE = re.compile(r"^r-[a-z0-9]+-\d{8}-\d{3,}$")

ID_DATE_RE = re.compile(r"-(\d{8})-\d{3,}$")

FIELD_LINE_RE = re.compile(r"^- ([^:]+):(.*)$")
NESTED_BULLET_RE = re.compile(r"^\s+- (.+)$")
BODY_FIELD_RE = re.compile(r"^(?:-\s+)?([A-Za-z][A-Za-z0-9_-]*)\s*:")

UNKNOWN = "UNKNOWN"
SKIP_NAMES = frozenset({"README.md"})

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
    return (f"cites {place!r}, a {kind}: put the content this decision draws "
            "from that place into the decision itself instead of citing the "
            "place (a decision about such a directory names it in words; the "
            "path is in the code that makes or removes it)")


MARK_FIELD = "relation"
_ID_LINE_RE = re.compile(r'^([ \t]*)"id"[ \t]*:[ \t]*"[^"\\\n]*"[ \t]*,[ \t]*(\r?\n)', re.M)


def marked_text(text: str) -> str | None:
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
    if _git_out(root, "diff", "--cached", "--summary", "--", rel) != "":
        return False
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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import repo_policy
    config = repo_policy.settings(top)
    ref = repo_policy.selected_main_ref(config) if config else "refs/heads/main"
    return ref if _git_out(top, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") else None


def new_record_files(units_dir: Path, relations_dir: Path, suffix: str = ".md",
                     git_dirs: tuple[Path, Path] | None = None) -> list[Path] | None:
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
    parts: dict[str, list[tuple[bool, str]]] = field(default_factory=dict)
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
    return parse_text(path.read_text(encoding="utf-8"), path)


def parse_text(text: str, path: Path) -> tuple[ParsedRecord, list[Issue]]:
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

    commit()
    return ParsedRecord(path, fields, field_lines, order, body_lines, parts), issues


def json_object(record: ParsedRecord) -> dict:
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
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def render_text(record: dict) -> str:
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
        body_lines.extend((None, line) for line in value.splitlines()[1:])
    return ParsedRecord(path, fields, {}, list(data), body_lines, raw=data), issues


def record_values(record: dict) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name, value in record.items():
        items = value if isinstance(value, list) else [value]
        for item in items:
            found.extend((name, line) for line in str(item).splitlines())
    return found


def unit_file(units_dir: Path, unit_id: str) -> Path:
    json_path = units_dir / f"{unit_id}.json"
    markdown = units_dir / f"{unit_id}.md"
    if json_path.is_file() or not markdown.is_file():
        return json_path
    return json_path if any(units_dir.glob("*.json")) else markdown


def _record_date(record: ParsedRecord) -> str | None:
    value = record.fields.get("id", "")
    if not UNIT_ID_RE.match(value):
        return None
    found = ID_DATE_RE.search(value)
    return found.group(1) if found else None


def _unit_fields_for(record: ParsedRecord) -> tuple[str, ...]:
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
        return []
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
    date = _record_date(record)
    if date is None or date < VERSIONED_REJECTED_SHAPE:
        return []
    if record.raw is not None:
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
    for span in re.findall(r"`([^`]+)`", value):
        head = span.strip().split()
        if head and head[0] in CONFIRMATION_RUNNERS:
            return True
    return False


def _check_confirmation_content(record: ParsedRecord) -> list[Issue]:
    date = _record_date(record)
    if date is None or date < VERSIONED_CONFIRMATION_CONTENT:
        return []
    value = record.fields.get("confirmation")
    if value is None or value == "":
        return []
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
    edges: dict[str, list[ParsedRecord]] = {}
    for record in relations:
        if record.fields.get("type") == "supersedes":
            edges.setdefault(record.fields.get("object", ""), []).append(record)
    state: dict[str, int] = {}
    cycles: list[tuple[list[str], list[ParsedRecord]]] = []
    for start in sorted(edges):
        if state.get(start):
            continue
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
    return {
        record.fields["id"]
        for record in units
        if record.fields.get("id") not in (None, "", UNKNOWN)
        and UNIT_ID_RE.match(record.fields["id"] or "")
    }


def load_unit_records(units_dir: Path) -> list[ParsedRecord]:
    loaded = (load_json_record(path)[0] for path in _iter_record_files(units_dir, ".json"))
    return [record for record in loaded if record is not None]


def validate_tree(
    units_dir: Path,
    relations_dir: Path,
    *,
    staged_only: bool = True,
    git_dirs: tuple[Path, Path] | None = None,
) -> list[Issue]:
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

    if staged_only:
        staged_names = _staged_unit_names()
        for path in unit_files:
            if path.name in staged_names and not (path.suffix == ".json" and is_migrated(path)):
                issues.extend(_check_metric_claims(path))
        issues.extend(_staged_rewrites(units_dir, relations_dir))

    return issues


def default_dirs(start: Path | None = None) -> tuple[Path, Path]:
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
    parser = OneLineParser()
    parser.add_argument(
        "--units",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--relations",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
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
