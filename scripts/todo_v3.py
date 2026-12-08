#!/usr/bin/env python3
"""Spec-driven TODO operations (docs/specs/todo-v3.md).

The controller uses admit, drop, contract, ready and reconcile; workers only
read the spec and run acceptance. `ready` lists adopted rows and `ideas` the
rows not yet adopted. An idea row is recorded with `idea` and reshaped with
`merge` (with one row it adds to that row, which keeps its id), `split` and
`reopen`, each one run that commits and lands what it writes; its text is never
rewritten (docs/specs/idea-flex.md). Every row change is one new state record
under docs/rows/ and every human-input item, answer and withdrawal one new file
under docs/human-input/ (scripts/records.py); nothing is rewritten.
--root makes copied rehearsals explicit.
"""
from __future__ import annotations

import sys as _supervisor_sys
from pathlib import Path as _SupervisorPath
_supervisor_sys.path.insert(0, str(_SupervisorPath(__file__).resolve().parents[1]))

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402

INSTALL_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "docs/archive/TODO.v2.jsonl"
FIELDS = {"id", "spec", "status", "depends_on", "reason"}
OPTIONAL_FIELDS = {"runtime", "session", "hold", "summary", "summary_date", "owner_words", "owner_date",
                   "landed", "yolo", "merged_from", "split_from", "failures"}
# Fields of a state record that are not the row's: a reconciliation's note.
RECORD_ONLY = {"note"}
# `idea` is a row with no Spec yet: the session's summary of a topic and its
# date (a row recorded before docs/specs/discard-words.md holds `owner_words`
# and `owner_date` instead), never handed to a lane. Owner, 2026-11-07: 「todoってstatusがまだ構想段階なら
# specなしでも受け入れるんじゃないの？……statusを追加するべきだと思う。」
IDEA = "idea"
STATUSES = {"open", "blocked", "done", "dropped", IDEA}
TERMINAL = {"done", "dropped"}
HEADINGS = ("Scope",)
# A lane is judged by the repository's common check, not by a check its Spec
# names; a Spec carries no test case (owner, 2026-11-08: 「specでtestを作成する
# こと自体が間違いだろう」, 「共通の検査で判定」; d-ah-20261108-054540).
COMMON_CHECK = "python3 scripts/check.py"
# A repository sets the command that judges its lanes here, at the root of its
# tree; its first nonblank line is run as a shell command string from that
# root. Absent, the common check judges it (docs/specs/farm-any-repo.md item 5).
CHECK_FILE = ".agent-harness-check"
# `records.ROW_ID`; the date and time of an id made from the clock is checked.
ID_RE = re.compile(r"t-ah-(?:(\d{8}-\d{6})|[0-9a-f]{32})\Z")
# An idea row's text and its date: `summary` from docs/specs/discard-words.md
# on, `owner_words` on a row recorded before it.
IDEA_PAIRS = (("summary", "summary_date"), ("owner_words", "owner_date"))


class V3Error(ValueError):
    pass


def read_utf8(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def object_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise V3Error(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def rows_from(text: str) -> list[dict]:
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            raise V3Error(f"queue line {number} is empty")
        try:
            row = json.loads(line, object_pairs_hook=object_pairs)
        except (ValueError, V3Error) as error:
            raise V3Error(f"queue line {number}: {error}") from error
        if not isinstance(row, dict):
            raise V3Error(f"queue line {number} must be an object")
        rows.append(row)
    return rows


def queue_root(queue: Path) -> Path:
    queue = queue.resolve()
    return queue.parent.parent if queue.parent.name == "docs" else queue.parent


def v3_queue(queue: Path) -> bool:
    """Whether the repository a queue path names keeps its rows as state records.

    The path is only a locator now: `docs/TODO.jsonl` is read by no tool."""
    return (queue_root(queue) / records.ROWS).is_dir()


def git(root: Path, *args: str, check=True, input: bytes | None = None) -> subprocess.CompletedProcess:
    # Like check_failure_records: a linked-worktree hook inherits GIT_DIR with
    # no GIT_WORK_TREE, so drop both; GIT_INDEX_FILE stays, since a partial
    # commit stages into a temporary index the staged guard has to read.
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    result = subprocess.run(["git", "-C", str(root), *args], env=env,
                            capture_output=True, input=input)
    if check and result.returncode:
        raise V3Error(result.stderr.decode(errors="replace").strip() or "git failed")
    return result


def normal_path(name: str, *, spec=False) -> str:
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
        raise V3Error(f"invalid relative path {name!r}")
    pure = PurePosixPath(name)
    if not pure.parts or pure.is_absolute() or pure.as_posix() != name or ".." in pure.parts:
        raise V3Error(f"path must be normalized and repository relative: {name!r}")
    # Directly under docs/specs/, the only place check_repo_shape admits one.
    if spec and (pure.parent.as_posix() != "docs/specs" or pure.suffix != ".md"):
        raise V3Error(f"spec must be a Markdown file directly under docs/specs/: {name!r}")
    return name


def file_text(root: Path, name: str) -> str:
    normal_path(name)
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise V3Error(f"path escapes repository: {name}")
    return read_utf8(path)


def unfenced_lines(text: str):
    """Each line outside a code fence: its number, its offset and the line with its end."""
    fence, offset = None, 0
    for number, raw in enumerate(text.splitlines(keepends=True), 1):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", raw)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif (token[0] == fence[0] and len(token) >= len(fence)
                  and not raw[marker.end():].strip(" \t\r\n")):
                fence = None
        elif fence is None:
            yield number, offset, raw
        offset += len(raw)


def header_positions(text: str):
    """Exact level-two headings outside fences, stopping at opaque source."""
    headers = []
    for _, offset, raw in unfenced_lines(text):
        heading = re.fullmatch(r"## ([^\r\n]+)", raw.rstrip("\r\n"))
        if heading:
            headers.append((heading.group(1), offset, offset + len(raw)))
            if heading.group(1) == "Source text":
                break
    return headers


def sections(text: str) -> dict[str, str]:
    """Exact level-two headings, outside fences; Source text is opaque."""
    found, headers = {}, header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Source text":
            break
        if name in found:
            raise V3Error(f"duplicate heading ## {name}")
        end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
        found[name] = text[body:end].strip()
    return found


# The headings of a Spec, in their order (docs/specs/spec-form.md item 1).
SPEC_HEADINGS = ("Aim", "Scope", "Verification", "Preconditions", "Narrow path", "Constraints",
                 "Non-goals", "Follow-ups")
# What `## Narrow path` holds (docs/specs/narrow-path.md item 1): items whose
# fixes reach main at the Spec's adoption, before its lane opens. Every break
# of the form says it, as it says the order of the headings.
NARROW_PATH_FIELDS = ("change", "reason", "script")
NARROW_ITEM_ID = re.compile(r"N[1-9][0-9]*")
NARROW_FIELD = re.compile(r"- ([^\s:]+): ")
NARROW_PATH_HOLDS = (
    "`## Narrow path` may be empty and otherwise holds items and nothing else but blank lines. An item begins "
    "with a level-three heading whose text is its id, the letter `N` followed directly by a positive whole number "
    "in digits without a leading zero, used once in the Spec; after the heading come exactly the fields `change` "
    "(what the fix changes into what), `reason` (why the fix may reach main without a lane; a Spec gives a reason "
    "here and nowhere else) and `script` (the path, relative to the top of the main checkout, of the file under "
    "the investigation's `_dev/explore/NAME/` that makes the fix), in this order, each a line beginning `- `, the "
    "field's name and `: `, going on over the indented lines after it. Scope is written with each item's change "
    "as done")
# What `## Verification` holds (docs/specs/real-env-tests.md item 6). A break of
# it says all of this, so an agent whose start brief is older can write it.
VERIFICATION_HOLDS = (
    "`## Verification` holds one or more items and nothing else but blank lines. An item begins a line with "
    "`- Test: ` (what a test can decide before the work lands) or `- Owner: ` (what only the owner's eye can "
    "decide) followed by its text, and goes on over the indented lines after it. Each item says what is "
    "checked, as behaviour seen in use, and where it is checked; an `Owner:` item names a reference as "
    "`_dev/explore/references/` followed by the file's name")
VERIFICATION_ITEM = re.compile(r"- (Test|Owner): \s*\S")


def has_verification(text: str) -> bool:
    """Whether the Spec `text` holds `## Verification`; one without it is an
    earlier Spec (docs/specs/real-env-tests.md), and a lane keeps that kind."""
    return any(heading == "Verification" for heading, _, _ in header_positions(text))


def verification_items(lines: list[str]) -> tuple[list[tuple[str, str]], list[int]]:
    """(each item of the lines of `## Verification` as its kind and its whole
    text, the index of each non-blank line that belongs to no item)."""
    items: list[tuple[str, list[str]]] = []
    strays = []
    for index, line in enumerate(lines):
        found = VERIFICATION_ITEM.match(line)
        if found:
            items.append((found.group(1), [line]))
        elif items and line[:1] in (" ", "\t"):
            items[-1][1].append(line)
        elif line.strip():
            strays.append(index)
    return [(kind, "\n".join(held).rstrip()) for kind, held in items], strays


def heading_lines(text: str) -> list[tuple[int, str]]:
    """The headings of `text` with their line numbers: each line outside a code
    fence that begins with one to six `#` and a space."""
    return [(number, raw.rstrip("\r\n")) for number, _, raw in unfenced_lines(text)
            if re.match(r"#{1,6} ", raw)]


def narrow_path_items(lines: list[str], first: int, heading_numbers=None) -> tuple[list[dict], list[str]]:
    """(the items of `## Narrow path`, the breaks of its form), for `lines`, the
    lines of the section after its heading, the first of them line `first` of
    the Spec. `heading_numbers` are the numbers of the Spec's heading lines (all
    lines that look like one when None). Each item is a dict of `id`, `number`,
    `line` and the fields of NARROW_PATH_FIELDS, each field's text its lines
    with the indentation of the continued ones taken off, joined by spaces."""
    items, breaks, ids = [], [], {}
    current = None
    for index, line in enumerate(lines):
        number = first + index
        is_heading = (number in heading_numbers if heading_numbers is not None
                      else bool(re.match(r"#{1,6} ", line)))
        if not line.strip():
            continue
        if is_heading:
            current = None
            if not line.startswith("### "):
                continue  # Not a heading a Spec holds, which the headings' check names.
            text = line[4:]
            if not NARROW_ITEM_ID.fullmatch(text):
                breaks.append(f"`{line}` in ## Narrow path is not the heading of an item, `### N` followed "
                              f"directly by a positive whole number without a leading zero (line {number})")
                current = {"skip": True}
                continue
            if text in ids:
                breaks.append(f"`{line}` repeats the id {text} of the item on line {ids[text]} (line {number})")
            ids.setdefault(text, number)
            current = {"id": text, "number": int(text[1:]), "line": number, "fields": []}
            items.append(current)
            continue
        if current is not None and current.get("skip"):
            continue
        field = NARROW_FIELD.match(line)
        if field and current is not None:
            current["fields"].append([field.group(1), number, [line[field.end():].strip()]])
        elif current is not None and current["fields"] and line[:1] in (" ", "\t"):
            current["fields"][-1][2].append(line.strip())
        else:
            breaks.append(f"`{line}` belongs to no field of an item of ## Narrow path (line {number})")
    found = []
    for item in items:
        names = [name for name, _, _ in item["fields"]]
        where = f"item {item['id']} (line {item['line']})"
        for name, number, _ in item["fields"]:
            if name not in NARROW_PATH_FIELDS:
                breaks.append(f"`{name}` is not a field of an item of ## Narrow path, in {where} (line {number})")
        for name in NARROW_PATH_FIELDS:
            if names.count(name) > 1:
                again = [number for each, number, _ in item["fields"] if each == name][1]
                breaks.append(f"the field `{name}` is repeated in {where} (line {again})")
            elif not names.count(name):
                breaks.append(f"the field `{name}` is missing from {where}")
        known = [name for name in dict.fromkeys(names) if name in NARROW_PATH_FIELDS]
        if known != [name for name in NARROW_PATH_FIELDS if name in known]:
            breaks.append(f"the fields of {where} are out of order: "
                          f"{', '.join(f'`{name}`' for name in known)}")
        values = {name: " ".join(part for part in held if part) for name, _, held in item["fields"]}
        found.append({"id": item["id"], "number": item["number"], "line": item["line"],
                      **{name: values.get(name, "") for name in NARROW_PATH_FIELDS}})
    return found, breaks


def narrow_path(text: str) -> list[dict]:
    """The items of the Spec `text`'s `## Narrow path`, in the increasing order of
    the number of their ids; V3Error when the section breaks its form."""
    lines = text.splitlines()
    headings = heading_lines(text)
    start = next((number for number, line in headings if line == "## Narrow path"), None)
    if start is None:
        return []
    end = next((n for n, line in headings if n > start and line.startswith("## ")), len(lines) + 1)
    items, breaks = narrow_path_items(lines[start:end - 1], start + 1, {n for n, _ in headings})
    if breaks:
        raise V3Error("; ".join(breaks) + f"; {NARROW_PATH_HOLDS}")
    return sorted(items, key=lambda item: item["number"])


def spec_form_breaks(text: str, name: str) -> list[str]:
    """Each way `text`, the Spec of the file `name`.md, breaks the form: the line
    `# NAME`, then SPEC_HEADINGS as level-two headings, each once and in order,
    with no other heading, an item's heading in `## Narrow path` aside, and
    nothing before the first of them; `Scope` holds text, `Verification` holds
    items and nothing else (`verification_items`), `Narrow path` holds items
    of its form and nothing else (`narrow_path_items`), and `Follow-ups` that
    holds text gives an item to `follow_ups`. Each break names its line where
    it has one, and says the headings in order and the form of a narrow-path
    item. A missing `## Narrow path` is no break (docs/specs/inv-toolkit.md
    item 9)."""
    lines, breaks = text.splitlines(), []
    headings = heading_lines(text)
    title = f"# {name}"
    titled = bool(lines) and lines[0] == title
    if not titled:
        breaks.append(f"the first line is not `{title}` (line 1)")
        # A level-one heading in its place is the title written wrong, not one more heading.
        titled = bool(headings) and headings[0][0] == 1 and headings[0][1].startswith("# ")
    if titled:
        headings = [item for item in headings if item[0] != 1]
    known = {f"## {heading}": heading for heading in SPEC_HEADINGS}
    found: dict[str, int] = {}
    order = []
    # The lines of the first `## Narrow path`, up to the next level-two heading,
    # where a level-three heading is an item's (narrow_path_items judges it).
    narrow_start = next((number for number, line in headings if line == "## Narrow path"), None)
    narrow_end = (next((n for n, line in headings if n > narrow_start and line.startswith("## ")), len(lines) + 1)
                  if narrow_start is not None else None)
    for number, line in headings:
        heading = known.get(line)  # Exactly, as `header_positions` reads a section.
        if heading is None and narrow_start is not None and narrow_start < number < narrow_end \
                and line.startswith("### "):
            continue
        if heading is None:
            breaks.append(f"`{line}` is not a heading a Spec holds (line {number})")
        elif heading in found:
            breaks.append(f"## {heading} is repeated (line {number})")
        else:
            found[heading] = number
            order.append((heading, number))
    latest = -1
    for heading, number in order:
        if SPEC_HEADINGS.index(heading) < latest:
            breaks.append(f"## {heading} is out of order (line {number})")
        latest = max(latest, SPEC_HEADINGS.index(heading))
    breaks += [f"## {heading} is missing" + (f"; {VERIFICATION_HOLDS}" if heading == "Verification" else "")
               for heading in SPEC_HEADINGS
               if heading not in found and heading != "Narrow path"]
    first = headings[0][0] if headings else len(lines) + 1
    for number in range(2 if titled else 1, first):
        if lines[number - 1].strip() and not (number == 1 and not titled):
            breaks.append(f"text stands before the first heading (line {number})")
            break

    def body(heading):
        end = next((n for n, line in headings if n > found[heading] and line.startswith("## ")),
                   len(lines) + 1)
        return "\n".join(lines[found[heading]:end - 1])

    if "Scope" in found and not body("Scope").strip():
        breaks.append(f"## Scope is empty (line {found['Scope']})")
    if "Verification" in found:
        held = body("Verification").split("\n")
        items, strays = verification_items(held)
        if not items:
            breaks.append(f"## Verification gives no item (line {found['Verification']}); {VERIFICATION_HOLDS}")
        breaks += [f"`{held[index]}` belongs to no item of ## Verification "
                   f"(line {found['Verification'] + 1 + index}); {VERIFICATION_HOLDS}" for index in strays]
    if "Narrow path" in found:
        breaks += narrow_path_items(body("Narrow path").split("\n"), found["Narrow path"] + 1,
                                    {n for n, _ in heading_lines(text)})[1]
    if ("Follow-ups" in found and body("Follow-ups").strip()
            and not follow_ups("## Follow-ups\n" + body("Follow-ups"))):
        breaks.append(f"## Follow-ups gives no item (line {found['Follow-ups']})")
    if not breaks:
        return []
    # `## Narrow path` is held only when wanted (docs/specs/inv-toolkit.md item 9).
    order_said = ", ".join(f"`## {heading}`" + (" (which a Spec may leave out)" if heading == "Narrow path" else "")
                           for heading in SPEC_HEADINGS)
    return [f"{each}; after `{title}` the headings are, in order, {order_said}; {NARROW_PATH_HOLDS}"
            for each in breaks]


def farm_scope():
    # Reuse the farm's glob semantics for forbidden paths.
    if str(INSTALL_ROOT) not in sys.path:
        sys.path.insert(0, str(INSTALL_ROOT))
    from harness.farm import scope
    return scope


@dataclass(frozen=True)
class Spec:
    path: str
    text: str
    command: list[str]


def read_spec(root: Path, path: str, texts: dict[str, str] | None = None) -> Spec:
    normal_path(path, spec=True)
    if not (root / path).resolve().is_relative_to(root.resolve()):
        raise V3Error(f"spec path escapes repository: {path}")
    try:
        text = texts[path] if texts is not None and path in texts else file_text(root, path)
    except (OSError, UnicodeError) as error:
        raise V3Error(f"{path}: cannot read spec: {error}") from error
    parts = sections(text)
    if not parts.get("Scope", "").strip():
        raise V3Error(f"{path}: missing or empty ## Scope")
    return Spec(path, text, shlex.split(check_command(root)))


def check_command(root: Path) -> str:
    """The command that judges a lane of the tree at `root` (farm-any-repo item 5)."""
    try:
        text = read_utf8(Path(root) / CHECK_FILE)
    except FileNotFoundError:
        return COMMON_CHECK
    except (OSError, UnicodeError) as error:
        raise V3Error(f"{CHECK_FILE}: cannot read: {error}") from error
    line = next((line.strip() for line in text.splitlines() if line.strip()), None)
    if line is None:
        raise V3Error(f"{CHECK_FILE}: holds no command")
    return line


def validate_rows(root: Path, rows: list[dict], texts=None) -> dict[str, Spec]:
    seen, specs, paths = {}, {}, set()
    for row in rows:
        if not FIELDS <= set(row) or set(row) - FIELDS - OPTIONAL_FIELDS:
            raise V3Error(f"{row.get('id', '?')}: expected five required v3 fields and optional session/hold; "
                          f"missing={sorted(FIELDS - set(row))}, "
                          f"extra={sorted(set(row) - FIELDS - OPTIONAL_FIELDS)}")
        identity = row["id"]
        match = ID_RE.fullmatch(identity) if isinstance(identity, str) else None
        try:
            if match is None:
                raise ValueError()
            if match.group(1):
                datetime.strptime(match.group(1), "%Y%m%d-%H%M%S")
        except ValueError:
            raise V3Error(f"invalid row id {identity!r}") from None
        if identity in seen:
            raise V3Error(f"duplicate row id {identity}")
        seen[identity] = row
        if "session" in row and (not isinstance(row["session"], str) or not row["session"].strip()):
            raise V3Error(f"{identity}: session must be a nonempty string")
        if "runtime" in row and (row["runtime"] not in {"claude", "codex"} or not row.get("session")):
            raise V3Error(f"{identity}: runtime needs a supported runtime and session")
        if "hold" in row and type(row["hold"]) is not bool:
            raise V3Error(f"{identity}: hold must be a boolean")
        if not isinstance(row["status"], str) or row["status"] not in STATUSES:
            raise V3Error(f"{identity}: invalid status")
        for text, day in IDEA_PAIRS:
            if text in row and (not isinstance(row[text], str) or not row[text].strip()):
                raise V3Error(f"{identity}: {text} must be a nonempty string")
            if day in row and not valid_day(row[day]):
                raise V3Error(f"{identity}: {day} must be a YYYY-MM-DD date")
        if "landed" in row and (row["status"] != "done" or row["spec"] is not None
                                or not isinstance(row["landed"], str) or not row["landed"].strip()):
            raise V3Error(f"{identity}: landed names the PR that finished a spec-less idea row")
        if row["status"] == IDEA or row["spec"] is None:
            # An idea row has no Spec; dropping it, or landing it by a PR, keeps none (section 3.7).
            if row["status"] not in {IDEA, "dropped"} and "landed" not in row:
                raise V3Error(f"{identity}: only an idea row, a dropped one or a landed one has no Spec")
            if row["spec"] is not None:
                raise V3Error(f"{identity}: an idea row has no Spec; adoption makes it open")
            if not any(text in row and day in row for text, day in IDEA_PAIRS):
                raise V3Error(f"{identity}: an idea row carries summary and summary_date "
                              "(or, recorded before them, owner_words and owner_date)")
            if row.get("hold"):
                raise V3Error(f"{identity}: an idea row is never ready, so it takes no hold")
        if not isinstance(row["reason"], str):
            raise V3Error(f"{identity}: reason must be a string")
        if row["status"] in {"blocked", "dropped"} and not row["reason"].strip():
            raise V3Error(f"{identity}: {row['status']} needs a reason")
        deps = row["depends_on"]
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise V3Error(f"{identity}: depends_on must be a list of row ids")
        if len(set(deps)) != len(deps):
            raise V3Error(f"{identity}: duplicate dependency")
        if row["spec"] is None:
            continue
        path = normal_path(row["spec"], spec=True)
        if path in paths:
            raise V3Error(f"multiple rows point to {path}")
        paths.add(path)
        specs[path] = read_spec(root, path, texts)
    failure_ids = None
    for row in rows:
        if "failures" in row:
            named = row["failures"]
            if not isinstance(named, list) or not named or not all(isinstance(f, str) for f in named):
                raise V3Error(f"{row['id']}: failures must be a nonempty list of failure ids")
            if failure_ids is None:
                failure_ids = known_failure_ids(root)
            absent = [f for f in named if f not in failure_ids]
            if absent:
                raise V3Error(f"{row['id']}: failures names {', '.join(absent)}, "
                              "not a failure record of this repository")
        if "merged_from" in row:
            merged = row["merged_from"]
            if (not isinstance(merged, list) or not merged
                    or not all(isinstance(m, str) and m in seen for m in merged)):
                raise V3Error(f"{row['id']}: merged_from must be a nonempty list of existing row ids")
            if row["id"] in merged:
                raise V3Error(f"{row['id']}: merged_from names the row itself")
        if "split_from" in row:
            origin = row["split_from"]
            if not isinstance(origin, str) or origin not in seen or origin == row["id"]:
                raise V3Error(f"{row['id']}: split_from must be the id of another existing row")
    visiting, visited = set(), set()

    def visit(identity):
        if identity in visiting:
            raise V3Error(f"dependency cycle at {identity}")
        if identity in visited:
            return
        visiting.add(identity)
        for dep in seen[identity]["depends_on"]:
            if dep not in seen:
                raise V3Error(f"{identity}: unknown dependency {dep}")
            visit(dep)
        visiting.remove(identity)
        visited.add(identity)

    for identity in seen:
        visit(identity)
    return specs


def failure_checker():
    import check_failure_records
    return check_failure_records


def main_failures(root: Path) -> list[dict]:
    """The repository's failure records committed on its main, as
    `scripts/check_failure_records.py` reads them there (six fields each)."""
    reference = main_ref(root)
    if git(root, "rev-parse", "--verify", "--quiet", reference + "^{commit}", check=False).returncode:
        raise V3Error(f"{reference} does not resolve; failures are read from main")
    return failure_checker().committed_failures(root, reference)


def known_failure_ids(root: Path) -> set[str]:
    """Ids a row's `failures` may name: the failure records on main, and
    those of this checkout's HEAD, which a row reaching main lands beside."""
    found = set()
    try:
        found |= {r["id"] for r in main_failures(root)}
    except V3Error:
        pass
    if not git(root, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode:
        found |= {r["id"] for r in failure_checker().committed_failures(root, "HEAD")}
    return found


def discarded_failures(root: Path) -> set[str]:
    """The failure ids the discard records committed on main name
    (docs/specs/october-failures.md item 3), read at the ref the failures
    are read at."""
    reference = main_ref(root)
    parent, sub = records.FAILURE_DISCARDS.rsplit("/", 1)
    found = set()
    for path, text in failure_checker().git_files(root, reference, parent)(sub):
        record = json.loads(text)
        found |= set(record["failures"])
    return found


def unmerged_failures(root: Path) -> list[dict]:
    """Each failure on main that no row but a dropped one names in `failures`
    and no discard record on main names, oldest observed first: id, observed,
    premise and broke. A discarded failure stays off the list whatever later
    happens to the rows that name it."""
    held = {f for r in joined_rows(root) if r["status"] != "dropped" for f in r.get("failures", [])}
    held |= discarded_failures(root)
    checker = failure_checker()
    found = [dict(id=r["id"], observed=checker.observed_day(r), premise=r["premise"], broke=r["broke"])
             for r in main_failures(root) if r["id"] not in held]
    return sorted(found, key=lambda r: (r["observed"], r["id"]))


def valid_day(value) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def spec_of(row: dict) -> str:
    """The row's Spec path; an idea row has none to implement, brief or accept."""
    if row["spec"] is None:
        raise V3Error(f"{row['id']} is an idea row with no Spec; it is never handed to a lane")
    return row["spec"]


def dump_rows(rows: list[dict]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def new_row(identity, path) -> dict:
    return dict(id=identity, spec=path, status="open", depends_on=[], reason="")


ROW_PREFIX = "t-ah-"


def new_row_id() -> str:
    """A new row's id, from the system's source of randomness."""
    return ROW_PREFIX + secrets.token_hex(16)


def input_records(root: Path, read=None) -> list[dict]:
    """Human-input items with their derived status, from the main checkout.

    Items, answers and withdrawals are written as new files in the main
    checkout's working tree, so an item and its answer are seen before the PR
    that carries them merges (local-main-pr-only item 2).
    """
    try:
        return records.input_items(records.main_checkout(root))
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def write_input(root: Path, directory: str, record: dict) -> Path:
    try:
        return records.write(records.main_checkout(root), directory, record)
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def owner_inputs(root: Path) -> list[dict]:
    """Pending controller escalations for either recipient."""
    return [item for item in input_records(root) if item.get("status") == "pending"
            and item.get("type") == "ESCALATION"]


def main_ref(root: Path) -> str:
    """Main's ref as `.agent-harness.json` configures it."""
    import repo_policy
    try:
        return repo_policy.main_ref(root)
    except repo_policy.PolicyError as error:
        # A missing or invalid setting fails closed as this tool's refusal.
        raise V3Error(str(error)) from error


def selected_main_ref(root: Path) -> str:
    """The selected main as the repository holds it, fetching nothing."""
    import repo_policy
    try:
        return repo_policy.selected_main_ref(repo_policy.settings(root, required=True))
    except repo_policy.PolicyError as error:
        raise V3Error(str(error)) from error


def lane_records(root: Path, issues: list[str] | None = None) -> list[dict]:
    """Every lane's open record, closed ones with their close fields.

    Read from the main checkout, where open_lane.py writes the open record
    and contract and they stay uncommitted until the lane's PR merges, and
    where a lane closed without a merge gets its close record
    (local-main-pr-only item 5); a configured repository keeps them under
    `_dev/farm/records/` there (controller-no-main items 3 and 4). A close record carried only by an unmerged
    lane branch is not there, so it does not close the lane.
    """
    # The setting names main; an invalid one is refused here as its own error.
    main_ref(root)
    try:
        found = records.lanes(records.main_checkout(root))
    except records.RecordError as error:
        if issues is not None:
            issues.append(str(error))
        return []
    out = []
    for record in found:
        if not isinstance(record.get("lane"), str):
            if issues is not None:
                issues.append(f"{records.LANES_OPENED}: a record names no lane")
            continue
        out.append(record)
    return out


def admission_lane(root: Path, identity: str | None = None, spec: str | None = None) -> dict | None:
    """The unclosed lane record of a row admitted on its investigation's
    branch, which carries its admission commit (`admitted`), or None.

    Until that lane lands, main holds the row as the idea row it was, and the
    row, its Spec and its admission are the lane branch's
    (docs/specs/branch-lanes.md items 4 and 5)."""
    try:
        found = lane_records(root)
    except V3Error:
        return None
    for record in found:
        if (record.get("admitted") and not record.get("closed_at")
                and (identity is None or record.get("row_id") == identity)
                and (spec is None or record.get("spec") == spec)):
            return record
    return None


def row_tree(root: Path, identity: str | None) -> Path:
    """The tree the farm reads `identity`'s row and Spec from.

    For a read made from the main checkout, that is the worktree of the row's
    branch lane while it has not landed (docs/specs/branch-lanes.md item 5);
    every other read, and a read made in any other tree, keeps `root`."""
    root = Path(root)
    if not identity:
        return root
    try:
        if records.main_checkout(root).resolve() != root.resolve():
            return root
    except OSError:
        return root
    record = admission_lane(root, identity)
    if record is None or not isinstance(record.get("worktree"), str):
        return root
    tree = Path(os.path.expanduser(record["worktree"]))
    return tree if tree.is_dir() else root


def record_rows(root: Path, *others: Path) -> list[dict]:
    """Every row, swept v2 rows included, as its latest state record holds it,
    in the order of each row's first record; with `others`, their records too."""
    try:
        return [{k: v for k, v in row.items() if k not in RECORD_ONLY}
                for row in records.current_rows(root, *others)]
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def load(root: Path, queue: Path | None = None):
    """The v3 rows of this tree's state records, validated.

    A swept v2 row (migrated from TODO.done.jsonl) has no `spec` and is kept
    only so its id is never reused.
    """
    rows = [row for row in record_rows(root) if "spec" in row]
    return rows, validate_rows(root, rows, conflicted_specs(root))


def conflicted_specs(root: Path) -> dict[str, str]:
    """Each Spec a merge in progress left conflicted, as this checkout's last
    commit has it: its file holds both sides, and the worker who resolves it is
    started from the rows and Specs (docs/specs/automerge.md item 8)."""
    listed = git(root, "ls-files", "--unmerged", "-z", "--", "docs/specs", check=False)
    if listed.returncode:
        return {}
    # Each entry is `MODE BLOB STAGE<TAB>PATH`; stage 2 is this checkout's side.
    entries = [entry.split("\t", 1) for entry in listed.stdout.decode().split("\0") if entry]
    return {path: git(root, "cat-file", "blob", meta.split()[1]).stdout.decode()
            for meta, path in entries if meta.split()[2] == "2"}


atomic_write = records.replace_whole


@contextmanager
def queue_lock(root: Path):
    """Serialize controller writes using the existing worktree git directory.

    Copied non-git rehearsals use the docs directory's descriptor instead.
    This is a queue transaction lock, not another lane/ownership manager.
    """
    result = git(root, "rev-parse", "--absolute-git-dir", check=False)
    if result.returncode == 0:
        path = Path(result.stdout.decode().strip()) / "todo-v3.lock"
        with path.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield
    else:
        descriptor = os.open(root / "docs", os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)


def snapshot(rows: list[dict]) -> dict[str, str]:
    """What each row held when an operation read it, to find what it changed."""
    return {row["id"]: json.dumps(row, sort_keys=True) for row in rows}


@contextmanager
def locked_rows(root: Path):
    """The validated rows, their Specs and their snapshot, under the queue lock."""
    with queue_lock(root):
        rows, specs = load(root)
        yield rows, specs, snapshot(rows)


def row_named(rows: list[dict], identity: str) -> dict:
    row = next((r for r in rows if r["id"] == identity), None)
    if row is None:
        raise V3Error(f"no row {identity}")
    return row


def unfinished_row(rows: list[dict], identity: str) -> dict:
    row = row_named(rows, identity)
    if row["status"] in TERMINAL:
        if row["status"] == "dropped" and row["spec"] is None:
            raise V3Error(not_idea(rows, identity))
        raise V3Error(f"{identity} is terminal; returning work needs another spec")
    return row


def publish(root: Path, before: dict[str, str], rows: list[dict], texts=None,
            notes: dict[str, str] | None = None) -> list[str]:
    """Write one new state record for each row the operation added or changed.

    No record is rewritten: a changed row is a new record, and the newest
    record by the clock is the row's current state. `notes` are fields of the
    state records written here, never Spec edits. Returns the paths written.
    """
    validate_rows(root, rows, texts)
    for name, text in (texts or {}).items():
        normal_path(name, spec=True)
        path = root / name
        if path.exists() and read_utf8(path) != text:
            raise V3Error(f"refusing to overwrite existing spec {name}")
    for name, text in (texts or {}).items():
        path = root / name
        if not path.exists():
            atomic_write(path, text)
    written = []
    for row in rows:
        if before.get(row["id"]) == json.dumps(row, sort_keys=True) and row["id"] not in (notes or {}):
            continue
        record = dict(row)
        if notes and row["id"] in notes:
            record["note"] = notes[row["id"]]
        try:
            path = records.write(root, records.ROWS, record)
        except records.RecordError as error:
            raise V3Error(str(error)) from error
        written.append(records.repo_path(root, path))
    return written


def migrate(root: Path):
    """Turn the old shared files into record files (records.py migrate)."""
    with queue_lock(root):
        try:
            records.migrate(root)
        except records.RecordError as error:
            raise V3Error(str(error)) from error
        load(root)
        return True


def active_contracts(root: Path) -> list[dict]:
    """Unclosed lanes with their contracts. A lane whose contract cannot be
    read carries `error` and no contract; it is reported on stderr and only
    validation of that lane fails on it.

    The lane's open record and contract are read from the main checkout,
    where open_lane.py wrote them, committed or kept under
    `_dev/farm/records/` (records.locate; controller-no-main item 4)."""
    refs = git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/lane/", check=False)
    names = {r.removeprefix("lane/") for r in refs.stdout.decode().splitlines()}
    issues = []
    records_ = {r["lane"]: r for r in lane_records(root, issues)}
    checkout = records.main_checkout(root)
    contracts = []
    for name in sorted(names):
        entry = records_.get(name, {})
        if entry.get("closed_at"):
            continue
        path = entry.get("contract", f"contracts/{name}.toml")
        try:
            if not isinstance(path, str):
                raise V3Error("contract path is not a string")
            normal_path(path)
            located = records.locate(checkout, path)
            text = read_utf8(located) if located.is_file() else file_text(root, path)
            data = tomllib.loads(text)
        except (OSError, ValueError) as error:
            message = f"active lane {name}: cannot read its contract: {error}"
            issues.append(message)
            contracts.append(dict(lane=name, row_id=None, base_commit=entry.get("base_commit"),
                                  contract={}, error=message))
            continue
        identity = data.get("row_id")
        contracts.append(dict(lane=name, row_id=identity, **{
            "base_commit": entry.get("base_commit"), "contract": data}))
    for issue in issues:
        print(f"WARNING: {issue}", file=sys.stderr)
    return contracts


def readmitted_rows(root: Path) -> set[str]:
    """Rows whose lane `--readmit` closed while local main still lacks that close.

    Local main holds the row's old Spec until the records PR carrying the
    readmission merges, so the row waits for the fast-forward that brings
    the close record in with the rewritten Spec (local-main-pr-only item 6).
    """
    checkout = records.main_checkout(root)
    held = set()
    for identity, record in records.listing(checkout, records.LANES_CLOSED):
        if not record.get("readmit"):
            continue
        name = f"{records.LANES_CLOSED}/{identity}.json"
        if git(checkout, "cat-file", "-e", f"{main_ref(checkout)}:{name}", check=False).returncode == 0:
            continue
        lane = next((r for r in lane_records(root) if r.get("lane") == record.get("lane")), {})
        if lane.get("row_id"):
            held.add(lane["row_id"])
    return held


def ready_rows(root: Path):
    rows, specs = load(root)
    by_id = {r["id"]: r for r in rows}
    lanes = active_contracts(root)
    busy = held_rows(lanes) | readmitted_rows(root)
    # Only open rows are ready: an idea row has no Spec and never is.
    return [r for r in rows
            if r["status"] == "open" and not r.get("hold") and r["id"] not in busy
            and all(by_id[d]["status"] == "done" for d in r["depends_on"])]


def contract_for(root: Path, identity: str, lane: str, *, committed=True) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", lane):
        raise V3Error("invalid lane name")
    rows, specs = load(root)
    row = next((r for r in rows if r["id"] == identity), None)
    if row is None or row not in ready_rows(root):
        raise V3Error(f"{identity} is not executable (state, dependency or active lane)")
    spec = specs[row["spec"]]
    if committed:
        result = git(root, "show", f"HEAD:{spec.path}", check=False)
        if result.returncode or result.stdout != spec.text.encode():
            raise V3Error(f"dispatch requires the committed Markdown spec: {spec.path}")
    forbidden = ["contracts/**"]
    # registry.toml stays forbidden unless the Spec's Scope names it.
    if not re.search(r"(?<![\w./-])registry\.toml\b", sections(spec.text).get("Scope", "")):
        forbidden.append("registry.toml")
    quote = lambda x: json.dumps(x, ensure_ascii=False)
    return (f"lane = {quote(lane)}\nrow_id = {quote(identity)}\nspec = {quote(spec.path)}\n"
            f"forbidden_paths = {quote(forbidden)}\n"
            "on_deviation = \"stop_and_report\"\n\n[[acceptance]]\n"
            "name = \"spec-acceptance\"\n"
            # Farm runs argv without a shell. The adapter resolves the spec's
            # single invocation (including legacy glob arguments) at run time.
            f"command = {quote(['python3', 'scripts/todo_v3.py', 'acceptance', '--row', identity])}\n"
            "red_at_base = \"This lane implements the Spec; its outcome check may fail before implementation.\"\n")


# A Spec's `## Follow-ups` items are later work the owner decided, made into
# idea rows on admission, not the implementing lane's (docs/specs/row-queue.md).
FOLLOW_UPS_NOT_LANE_WORK = ("A Spec's `## Follow-ups` items are later work, not this lane's: "
                            "neither its worker nor any check of it judges the lane by them.")


def follow_ups(text: str) -> list[str]:
    """The items of a Spec's `## Follow-ups`: each top-level `- ` item, its
    continuation lines joined by single spaces."""
    items = []
    for line in sections(text).get("Follow-ups", "").splitlines():
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif line.strip() and items:
            items[-1] += " " + line.strip()
    return items


# What a lane's writer is told first among its instructions, after the Spec
# and the round's texts (docs/specs/lane-review-text.md item 6).
WRITER_PREFACE = ("Implement the Spec above. Read relevant code, implement, and report results, and any premise "
                  "that turned out wrong, with concise Execution notes. Do not create Design, Phase, review-plan "
                  "or questionnaire deliverables. " + FOLLOW_UPS_NOT_LANE_WORK
                  + " Landing is the farm's, which merges the finished lane's PR, and not yours. ")


def worker_brief(root: Path, identity: str) -> str:
    """The row's Spec between its tags, which opens the task of a lane's writer
    and reviewer (docs/specs/lane-review-text.md items 5 and 6)."""
    rows, specs = load(root)
    spec = specs[spec_of(row_named(rows, identity))]
    text = spec.text if spec.text.endswith("\n") else spec.text + "\n"
    return f'<spec row="{identity}" path="{spec.path}">\n{text}</spec>\n'


def held_rows(lanes):
    """The rows the open lanes implement."""
    return {c["row_id"] for c in lanes if c["row_id"] is not None}


def close_for_readmission(root: Path, lane: str, *, check: bool):
    """Close a lane an owner's readmission of a Spec goes over, or only check it can be.

    close_lane.py --readmit abandons unlanded commits and discards uncommitted
    changes; every other refusal it makes, a working worker tab among them,
    refuses the readmission before anything is written."""
    command = [sys.executable, str(INSTALL_ROOT / "harness/farm/close_lane.py"), lane,
               "--repo", str(root), "--target", main_ref(root), "--readmit",
               *(["--check-only"] if check else [])]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if "CLOSE-LANE-OK" not in result.stdout:
        reason = " ".join(result.stderr.split()) or f"close_lane.py exited {result.returncode}"
        raise V3Error(f"lane {lane} cannot be closed for readmission; "
                      + ("nothing written" if check else
                         "the readmission is not written, and the lane's close may be "
                         "partly done (see close-lane above)") + f": {reason}")
    print(result.stdout, end="", file=sys.stderr)


def without_notes(text: str) -> str:
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Execution notes":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return (text[:start] + text[end:]).rstrip()
    return text.rstrip()


def admission_files(root: Path, commit: str) -> list[str]:
    """The paths an admission commit added or changed."""
    listed = git(root, "diff-tree", "--no-commit-id", "--no-renames", "--name-only", "-r", "-z",
                 "--root", commit, check=False)
    return [p for p in listed.stdout.decode().split("\0") if p] if not listed.returncode else []


def validate_lane(root: Path, lane: str, rows, specs):
    entries = {r["lane"]: r for r in lane_records(root)}
    entry = entries.get(lane)
    if entry is None:
        raise V3Error(f"no lane {lane}")
    active = active_contracts(root)
    current = next((c for c in active if c["lane"] == lane), None)
    if current is None:
        raise V3Error(f"lane {lane} is not active")
    if current.get("error"):
        raise V3Error(current["error"])
    row = next((r for r in rows if r["id"] == current["row_id"]), None)
    if row is None:
        raise V3Error(f"lane {lane} has no bound row and spec")
    spec = specs[row["spec"]]
    if any(c["lane"] != lane and c["row_id"] == row["id"] for c in active):
        raise V3Error(f"row {row['id']} has more than one active lane")
    base, head = entry.get("base_commit"), f"refs/heads/lane/{lane}"
    if not isinstance(base, str) or not base:
        raise V3Error(f"lane {lane} records no base_commit")
    # Main merged into the lane is main's change, not the lane's: judge from
    # where the lane last joined main, when that is at or after its base.
    joined = git(root, "merge-base", head, selected_main_ref(root), check=False)
    if not joined.returncode:
        joined = joined.stdout.decode().strip()
        if not git(root, "merge-base", "--is-ancestor", base, joined, check=False).returncode:
            base = joined
    # --no-renames yields both sides of a rename, even with odd path bytes.
    paths = git(root, "diff", "--no-renames", "--name-only", "-z", f"{base}..{head}").stdout
    # The lane's own contract and open record, which open_lane.py committed on
    # the lane branch, are the farm's, not the worker's change; integrate.py
    # judges them against the open commit (local-main-pr-only item 4).
    # A lane opened before they were committed there has none of its own.
    home = records.main_checkout(root)
    own = set()
    opened = records.lane_open_record(home, lane)
    if opened is not None:
        record = records.repo_path(home, opened)
        if git(root, "log", "--format=%H", "--diff-filter=A", f"{base}..{head}", "--", record).stdout.strip():
            own = {entry.get("contract"), record}
    # A branch lane's admission commit is the admission's, not the worker's
    # change: its row state record and decision unit are judged as the open
    # record is, and its Spec against the admission's content
    # (docs/specs/branch-lanes.md item 4).
    admitted = entry.get("admitted") if isinstance(entry.get("admitted"), str) else ""
    if admitted:
        own |= set(admission_files(root, admitted)) - {spec.path}
    # An amendment is the owner's, not the worker's: its decision unit is judged
    # as the admission's, and the Spec against its content
    # (docs/specs/keep-investigate.md item 7).
    amended = amendments(home, lane)
    for commit in amended:
        own |= set(admission_files(root, commit)) - {spec.path}
    judged_at = amended[-1] if amended else admitted
    scope = farm_scope()
    for name in [p.decode() for p in paths.split(b"\0") if p and p.decode() not in own]:
        if name == spec.path:
            old = git(root, "show", f"{judged_at or base}:{name}", check=False)
            new = git(root, "show", f"{head}:{name}", check=False)
            if not old.returncode and not new.returncode and without_notes(old.stdout.decode()) == without_notes(new.stdout.decode()):
                continue
            raise V3Error(f"{name}: only Execution notes are implicitly owned")
        issues = scope.check_scope([name], current["contract"].get("forbidden_paths", []))
        if issues:
            raise V3Error("; ".join(issues))


def amendments(main: Path, lane: str) -> list[str]:
    """The commits that amended this lane's adopted Spec, in order."""
    try:
        data = json.loads((Path(main) / "_dev/farm/controller/kept" / f"{lane}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [entry["commit"] for entry in data.get("amendments", [])]


def acceptance_command(root: Path, row: dict) -> str:
    # Every row of a tree has the same check, its `.agent-harness-check` or
    # the common one; an Acceptance left in an older Spec is not run
    # (d-ah-20261108-054540).
    read_spec(root, spec_of(row))
    return check_command(root)


def notes_only_issue(root: Path, spec: Spec) -> str | None:
    """A lane edit of its own Spec outside Execution notes (sections 2.6, 5.4).

    Reviewers
    judge the meaning of Scope and Non-goals; the structural gate only grants
    workers Execution notes (sections 2.6 and 5.4).
    """
    # A branch lane's Spec is judged against its admission commit, which
    # added it (docs/specs/branch-lanes.md item 4), or its latest amendment.
    entry = admission_lane(root, spec=spec.path) or {}
    admitted = entry.get("admitted")
    amended = amendments(records.main_checkout(root), entry["lane"]) if entry.get("lane") else []
    if amended:
        reference = amended[-1]
    elif isinstance(admitted, str) and admitted:
        reference = admitted
    else:
        base = git(root, "merge-base", "HEAD", selected_main_ref(root), check=False)
        if base.returncode:
            return None
        reference = base.stdout.decode().strip()
    old = git(root, "show", f"{reference}:{spec.path}", check=False)
    if old.returncode:
        return None
    if without_notes(old.stdout.decode()) != without_notes(spec.text):
        return f"{spec.path}: only Execution notes are implicitly owned"
    return None


KILL_GRACE_S = 5  # between SIGTERM to the group and SIGKILL


def end_group(process: subprocess.Popen, grace: float) -> None:
    """Terminate the process group led by process, then kill what remains."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        process.poll()  # reap the leader so it no longer counts as a member
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            break
        except PermissionError:  # a member we may not signal; still present
            pass
        time.sleep(0.05)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    process.wait()


def run_in_group(command: str, *, cwd: Path):
    """Run command through the shell in a new session, with no time limit.

    Output is captured as subprocess.run(capture_output=True) captures it,
    so the command has answered only when every holder of its output has
    closed it and the shell has exited. When the wait is interrupted the
    group is ended and the pipes are closed unread rather than drained,
    since a holder outside the group could keep them open forever.
    """
    # Under a non-live `todo_v3.py acceptance` run by harness/verify/run.sh in
    # this checkout, the Spec's command goes through the fingerprinting runner
    # so an unchanged result may be reused. Any other run cannot prove outside
    # state unchanged and runs the command itself.
    nested = os.environ.get("HARNESS_VERIFY_NESTED")
    receipt = None
    argv = command
    if nested and Path(nested).resolve() == cwd.resolve():
        handle, receipt = tempfile.mkstemp(prefix="done-receipt-", suffix=".json")
        os.close(handle)
        argv = ["bash", str(INSTALL_ROOT / "harness" / "verify" / "run.sh"), "--out",
                receipt, "--", "/bin/sh", "-c", command]
    try:
        process = subprocess.Popen(
            argv, shell=receipt is None, cwd=cwd, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            stdout, stderr = process.communicate()
        except BaseException:
            end_group(process, KILL_GRACE_S)
            process.stdout.close()
            process.stderr.close()
            raise
    finally:
        if receipt is not None:
            Path(receipt).unlink(missing_ok=True)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def run_acceptance(root: Path, row: dict):
    # run_in_group owns the process group and child cleanup; acceptance has
    # no time limit (docs/specs/escalation.md item 9).
    completed = run_in_group(acceptance_command(root, row), cwd=root)
    detail = (completed.stdout + completed.stderr).strip()
    if completed.returncode:
        return completed.returncode, f"{row['id']}: acceptance failed\n{detail}"
    return 0, f"{row['id']}: {detail}" if detail else ""


def landed(root: Path, commit: str) -> str:
    """The commit a reconciliation names.

    Reconciliation runs before the merge, in the farm's temporary detached
    checkout of the judged head, whose HEAD must be that head, and its records
    go into the lane's PR (local-main-pr-only item 4); the merge commit does
    not exist yet.
    """
    revision = git(root, "rev-parse", "--verify", f"{commit}^{{commit}}").stdout.decode().strip()
    head = git(root, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    if git(root, "symbolic-ref", "-q", "HEAD", check=False).stdout.strip() or head != revision:
        raise V3Error("reconciliation runs in a checkout whose HEAD is the judged head it names")
    return revision


def unmet_dependencies(rows, row) -> list[tuple[str, str]]:
    """The rows `row` waits for that are not done."""
    by_id = {r["id"]: r for r in rows}
    return [(row["id"], dep) for dep in row["depends_on"] if by_id[dep]["status"] != "done"]


def reconcile(root: Path, identity: str, outcome: str, commit: str, *, note: str,
              lane: str | None = None):
    """Apply one controller judgement at the judged head; never perform a merge.

    Writes only new state records: the reconciliation note is a field of
    the state records, so two lane PRs never conflict over it. With `lane`,
    each reason names the lane beside the judged head, since the merge commit
    does not exist yet (local-main-pr-only item 4)."""
    revision = landed(root, commit)
    if outcome not in {"DONE", "CONTINUE"} or not note.strip():
        raise V3Error("reconciliation needs a named outcome and evidence/reason in note")
    named = f" (lane {lane})" if lane else ""
    note = note + named
    with locked_rows(root) as (rows, specs, before):
        row = row_named(rows, identity)
        marker = f"Reconciliation {revision} {identity} {outcome}:"
        # The retry check is the row's state record, never a Spec note.
        if row["reason"].startswith(marker):
            return row
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal")
        spec_of(row)
        notes: dict[str, str] = {}
        if outcome == "DONE":
            unmet = unmet_dependencies(rows, row)
            if unmet:
                raise V3Error(f"unfinished dependencies: {unmet}")
            code, detail = run_acceptance(root, row)
            if code != 0:
                raise V3Error(f"acceptance failed: {detail}")
            row.update(status="done", reason=f"{marker} {note}")
        elif outcome == "CONTINUE":
            row.update(status="open", reason=f"{marker} {note}")
        # Notes are fields of the state records, not Spec edits (item 4).
        notes[identity] = f"{marker} {note}"
        publish(root, before, rows, notes=notes)
        return row


def add_note(text: str, note: str) -> str:
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Execution notes":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:end].rstrip("\r\n") + "\n\n" + note + "\n\n" + text[end:]
    source = next((start for name, start, body in headers if name == "Source text"), len(text))
    return text[:source].rstrip("\r\n") + "\n\n## Execution notes\n\n" + note + "\n\n" + text[source:]


# Another session's commit can hold index.lock for minutes (f-ah-20261024-193840).
INDEX_LOCK_WAIT_S = 600


def commit_paths(root: Path, paths: list[str], message: str):
    """Commit just these paths; the caller holds the queue lock when needed.

    A copied non-git rehearsal has nothing to commit into, as in queue_lock.
    """
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode:
        return
    dirty = git(root, "status", "--porcelain", "--", *paths).stdout
    if not dirty:
        return
    # --only includes worktree contents, so unrelated staged paths stay staged.
    tracked = set(git(root, "ls-files", "-z", "--", *paths).stdout.decode().split("\0"))
    new = [p for p in paths if p not in tracked and (root / p).exists()]
    if new:
        git(root, "add", "--", *new)
    try:
        deadline = time.monotonic() + INDEX_LOCK_WAIT_S
        while True:
            result = git(root, "commit", "--only", "-m", message, "--", *paths, check=False)
            if not result.returncode:
                break
            error = result.stderr.decode(errors="replace").strip() or "git failed"
            if "index.lock" not in error or time.monotonic() >= deadline:
                raise V3Error(error)
            time.sleep(1)
    except BaseException:
        if new:
            git(root, "rm", "-q", "--cached", "--", *new, check=False)
        raise


def resolve_input(root: Path, identity: str, answer: str):
    """Record an answer as a new answer file naming the item.

    The item's file is not changed; the item is answered because the answer
    file exists. Nothing is committed: the file is written in the main
    checkout and reaches main in the PR that carries it.
    """
    if not answer.strip():
        raise V3Error("an answer must be nonempty")
    with queue_lock(root):
        records_ = input_records(root)
        item = next((r for r in records_ if r.get("id") == identity), None)
        if item is None:
            raise V3Error(f"no human input {identity}")
        if item.get("status") == "answered":
            if item.get("answer") != answer:
                raise V3Error("answered input is retained; a changed request is a new item")
            return item
        if item.get("status") == "withdrawn":
            raise V3Error(f"human input {identity} was withdrawn")
        write_input(root, records.INPUT_ANSWERS, dict(
            input=identity, answer=answer, closed_at=datetime.now().astimezone().isoformat()))
        item.update(status="answered", answer=answer)
        # Recording an answer is not a merge or permission to mark done. The
        # controller carries out the approved operation and reconciles it.
        return item


def withdraw_input(root: Path, identity: str, reason: str) -> bool:
    """Withdraw a pending item with a withdrawal file naming it; False for an
    item that is not pending. Of an answer and a withdrawal only the one
    recorded first stands: both are written under the queue lock."""
    with queue_lock(root):
        item = next((r for r in input_records(root) if r.get("id") == identity), None)
        if item is None or item.get("status") != "pending":
            return False
        write_input(root, records.INPUT_WITHDRAWALS, dict(
            input=identity, reason=reason, closed_at=datetime.now().astimezone().isoformat()))
        return True


def drop_command(main: Path, row: str) -> str:
    """The drop that ends a row's work in the repository whose main checkout
    is `main`, run by this agent-harness checkout (docs/specs/row-end.md item 2)."""
    return shlex.join(["python3", str(INSTALL_ROOT / "scripts" / "todo_v3.py"), "drop",
                       "--root", str(main), "--row", row]) + " --reason TEXT"


def drop(root: Path, identity: str, reason: str):
    """Drop one unfinished row by one new state record holding the session's
    reason.

    In a repository configured by `.agent-harness.json` the record is written
    only in the main checkout, where the Supervisor reads it and removes the
    row's material, its open lane included
    (docs/specs/farm-rebuild.md item 8); any other root is refused.
    """
    main = records.main_checkout(Path(root))
    if Path(root).resolve() != main.resolve() and (Path(main) / records.POLICY_FILE).is_file():
        raise V3Error(f"{root} is not the main checkout {main}; a drop is written there, "
                      f"where the Supervisor and the removal of the row's material see it: "
                      f"{drop_command(main, identity)}")
    if not reason.strip():
        raise V3Error("dropping a row requires a reason")
    with queue_lock(root):
        complete_note_locked(main)
        rows, _ = load(root)
        before = snapshot(rows)
        row = unfinished_row(rows, identity)
        row.update(status="dropped", reason=reason)
        publish(root, before, rows)
        return row


def material_left(main: Path, identity: str) -> str | None:
    """What of the row's material is still being removed, or None."""
    from investigate import stopping_rows
    import investigation_states
    if identity in (leaving := stopping_rows(main)):
        return f"investigation {leaving[identity]} is being removed"
    if identity in (held := lanes_by_row(main)):
        return f"lane {held[identity]} is not closed"
    requests, steps = investigation_states.supervisor_rows()
    for _, entry in [*requests, *steps]:
        if (entry.get("row") == identity and Path(entry.get("repository", "")).resolve() == main.resolve()
                and (entry.get("name") in ("row-material", "investigate-stop")
                     or entry.get("kind") == "stop-investigation")):
            return "the Supervisor holds its removal"
    return None


# --- idea rows (docs/specs/idea-flex.md) ------------------------------------
# A row's states are item 9's: an idea row is "idea", "investigated" or
# "held" by what has taken it up, and `merge` and `split` end it.


def idea_text(row: dict) -> tuple[str, str]:
    """An idea row's (date, text): its summary, or, recorded before
    docs/specs/discard-words.md, its owner words."""
    return ((row["summary_date"], row["summary"]) if "summary" in row
            else (row["owner_date"], row["owner_words"]))


# The date a merged piece, and a follow-up's path, put before a row's text.
DATE_PREFIX = re.compile(r"\d{4}-\d{2}-\d{2}: ")
FROM_PREFIX = re.compile(r"From docs/specs/[^\s,]+\.md(?:, docs/specs/[^\s,]+\.md)*(?:: |\.\n\n)")


def without_prefixes(text: str) -> str:
    """A row's text without the dates and `From` paths it begins with."""
    text = text.strip()
    while found := DATE_PREFIX.match(text) or FROM_PREFIX.match(text):
        text = text[found.end():].strip()
    return text


def paragraphs(text: str) -> list[str]:
    """The parts of a text that a blank line separates, word for word."""
    found, current = [], []
    for line in text.split("\n"):
        if line.strip():
            current.append(line)
        elif current:
            found.append("\n".join(current))
            current = []
    if current:
        found.append("\n".join(current))
    return found


def undated(paragraph: str) -> str:
    """A paragraph without a date before it."""
    found = DATE_PREFIX.match(paragraph)
    return (paragraph[found.end():] if found else paragraph).strip()


def date_of(paragraph: str) -> str | None:
    """The date a paragraph begins with, or None."""
    return paragraph[:10] if DATE_PREFIX.match(paragraph) and valid_day(paragraph[:10]) else None


def dated(text: str, day: str) -> str:
    """The text with the date before its first paragraph, unless that begins
    with one; blank lines before it stay before the date."""
    start = re.match(r"(?:[^\S\n]*\n)*", text).end()
    return text if DATE_PREFIX.match(text, start) else f"{text[:start]}{day}: {text[start:]}"


def row_piece(row: dict) -> str:
    """A row's text as merging and adding keep it: its date is put before it,
    unless it begins with one or its paragraphs hold the dates they have."""
    day, text = idea_text(row)
    return text if "merged_from" in row or "split_from" in row else dated(text, day)


def holds_already(text: str, addition: str) -> bool:
    """Whether `addition` is, apart from a date before either, one whole
    paragraph of `text` or several that follow one another there."""
    def comparable(parts):
        return [undated(parts[0]), *(part.strip() for part in parts[1:])]

    wanted, held = paragraphs(addition), paragraphs(text)
    return bool(wanted) and any(comparable(held[start:start + len(wanted)]) == comparable(wanted)
                                for start in range(len(held) - len(wanted) + 1))


def dated_paragraphs(row: dict) -> list[tuple[str, str | None]]:
    """Each paragraph of an idea row with its date: the one it begins with, or
    that of the nearest paragraph before it that begins with one. Where none
    does, the row's date, or none for a row that was merged or split off."""
    day, text = idea_text(row)
    current = None if "merged_from" in row or "split_from" in row else day
    out = []
    for paragraph in paragraphs(text):
        current = date_of(paragraph) or current
        out.append((paragraph, current))
    return out


def compose(selected: list[tuple[str, str | None]]) -> list[str]:
    """The paragraphs of a new row: one whose date it does not begin with gets
    it when it is the first or the one before it has another date or none."""
    out, before = [], None
    for number, (paragraph, day) in enumerate(selected):
        if day and not date_of(paragraph) and (number == 0 or before != day):
            paragraph = f"{day}: {paragraph}"
        out.append(paragraph)
        before = day
    return out


def current_of(by_id: dict[str, dict], identity: str) -> list[str]:
    """The current rows of a row: the reasons of `merge` and `split` followed
    until a row neither of them ended."""
    found, seen = [], set()

    def follow(each):
        if each in seen:
            return
        seen.add(each)
        ended = records.ended_into(by_id.get(each, {}))
        if ended:
            for following in ended[1]:
                follow(following)
        else:
            found.append(each)

    follow(identity)
    return found


def not_idea(rows: list[dict], identity: str) -> str:
    """Why a row that is no idea row is refused, and the run that does what was
    wanted, when there is one."""
    by_id = {r["id"]: r for r in rows}
    row = by_id[identity]
    ended = records.ended_into(row)
    if ended:
        how, into = ended
        now = ", ".join(
            f"{i} ({by_id.get(i, {}).get('status', 'unknown')}"
            + (f", {by_id[i]['spec']}" if by_id.get(i, {}).get("spec") else "") + ")"
            for i in current_of(by_id, identity))
        again = (f"`todo_v3.py split --row {into[0]} --merged` puts it back" if how == "Merged" else
                 "its parts are put together again by merging them (`todo_v3.py merge --row ID --row ID`)")
        return (f"{identity} was {how.lower()} into {', '.join(into)}; its current rows are {now}; {again}")
    if row["status"] == "dropped" and row.get("spec") is None:
        return f"{identity} is dropped; `todo_v3.py reopen --row {identity} --reason TEXT` makes it an idea row again"
    return (f"{identity} is not an idea row; it is {row['status']}"
            + (f" with Spec {row['spec']}" if row.get("spec") else "")
            + ". A further matter is recorded as an idea of its own with `todo_v3.py idea --summary TEXT`")


def dropped_refusal(root: Path, identity: str) -> str | None:
    """`not_idea` of a row that is no idea row, as the checkouts of `root` read
    it; None for an idea row or an unknown id."""
    rows = joined_rows(root)
    row = next((r for r in rows if r["id"] == identity), None)
    return None if row is None or row["status"] == IDEA else not_idea(rows, identity)


def investigations_by_row(root: Path) -> dict[str, list[str]]:
    """The investigations present for each row: the names, in order, of the
    `_dev/explore/*/status.json` of the repository's main checkout that name
    it as their `idea_row`, whether or not their agent still runs."""
    found: dict[str, list[str]] = {}
    for status in sorted((records.main_checkout(root) / "_dev/explore").glob("*/status.json")):
        try:
            value = json.loads(read_utf8(status))
        except (OSError, ValueError):
            continue
        row = value.get("idea_row") if isinstance(value, dict) else None
        if isinstance(row, str):
            found.setdefault(row, []).append(status.parent.name)
    return found


def lanes_by_row(root: Path) -> dict[str, str]:
    """The unclosed lane that holds each row. An unreadable lane record is
    refused, never read as no lane."""
    import repo_policy
    # A lane's main is named by `.agent-harness.json`: a repository without it
    # holds no lane, and a run there must still commit.
    if not repo_policy.enabled(records.main_checkout(root)):
        return {}
    issues: list[str] = []
    found: dict[str, str] = {}
    for record in lane_records(root, issues):
        if not record.get("closed_at") and isinstance(record.get("row_id"), str):
            found.setdefault(record["row_id"], record["lane"])
    if issues:
        raise V3Error("; ".join(issues))
    return found


def standing(root: Path, identity: str, held: ExitStack | None = None, gone=()):
    """(state, investigations, lane) of an idea row: "idea", "investigated"
    (each investigation in escalation or checking, and no unclosed lane) or
    "held". `investigations` are (name, directory, state). With `held`, the
    lock of each is taken before its state is read and kept there. `gone`
    names investigations that were removed."""
    import investigation_lock
    import investigation_states
    main = records.main_checkout(root)
    found = []
    for name in investigations_by_row(root).get(identity, []):
        if name in gone:
            continue
        directory = main / "_dev/explore" / name
        # A removal holds the lock for long and has ended the investigation.
        if (directory / investigation_lock.ENDING).exists():
            found.append((name, directory, "ended"))
            continue
        if held is not None and held.enter_context(
                investigation_lock.locked(directory, missing_ok=True)) is None:
            continue
        try:
            status = json.loads(read_utf8(directory / "status.json"))
        except FileNotFoundError:
            continue
        found.append((name, directory, investigation_states.current(main, name, status)))
    lane = lanes_by_row(root).get(identity)
    if not found and not lane:
        state = IDEA
    elif not lane and all(each in ("escalation", "checking") for _, _, each in found):
        state = "investigated"
    else:
        state = "held"
    return state, found, lane


def taken_by(identity: str, investigations, lane) -> list[str]:
    return ([f"{identity} has investigation {name}" for name, _, _ in investigations]
            + ([f"{identity} is held by unclosed lane {lane}"] if lane else []))


def refuse_taken_up(root: Path, identities: list[str], what: str = "merged"):
    """Refuse to merge, split or reopen a row an investigation was started
    from, or an unclosed lane holds (docs/specs/idea-flex.md item 9)."""
    found, states, lanes = [], set(), False
    for identity in identities:
        state, investigations, lane = standing(root, identity)
        if state == IDEA:
            continue
        found += taken_by(identity, investigations, lane)
        states.add(state)
        lanes = lanes or bool(lane)
    if not found:
        return
    ends = []
    if "investigated" in states:
        ends.append("A further matter is added to a row under investigation with `todo_v3.py merge --row ID "
                    "--summary TEXT`, or goes to its agent with `investigate.py tell`; `investigate.py state "
                    "--name NAME stopped` gives an investigation up.")
    if "held" in states:
        ends.append("A further matter of a held row is recorded as an idea of its own with `todo_v3.py idea`, "
                    "or goes to the agent with `investigate.py tell`.")
        ends.append(("Dropping the row ends the lane." if lanes else
                     "Dropping the row ends the investigation when it is to be given up.")
                    + " `todo_v3.py reopen` makes a dropped row that never held a Spec an idea row again.")
    raise V3Error(f"not {what}: {'; '.join(found)}. {' '.join(ends)}")


# --- one run does the whole (item 7) ----------------------------------------


def configured(root: Path) -> bool:
    """Whether `root` is a checkout of a repository with `.agent-harness.json`."""
    main = records.main_checkout(Path(root))
    return records.common_dir(main) is not None and (main / records.POLICY_FILE).is_file()


def read_roots(root: Path) -> tuple[Path, ...]:
    """The checkouts whose records are read together for `root`: in a
    configured repository, the main checkout, stored records included, and
    `root`; anywhere else, `root`."""
    root = Path(root)
    if not configured(root):
        return (root,)
    main = records.main_checkout(root)
    return (main,) if main.resolve() == root.resolve() else (main, root)


def joined_rows(root: Path) -> list[dict]:
    """The v3 rows by their newest state in the checkouts of `read_roots`, in
    the order of each row's first record; not validated."""
    return [row for row in record_rows(*read_roots(root)) if "spec" in row]


def complete_note_locked(main: Path):
    try:
        records.complete_row_note(main)
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def complete_note(root: Path):
    """What a completing run does before it reads a row: store what an earlier
    run noted and did not store (rows T19 and T20)."""
    if records.common_dir(root) is None:
        return
    main = records.main_checkout(root)
    with queue_lock(main):
        complete_note_locked(main)


def bring_records(tree: Path, root: Path, rows: list[dict]) -> tuple[list[str], list[Path]]:
    """Write into `tree` every state record its HEAD lacks of each row in
    `rows` and of each row their `merged_from`, `split_from` and `depends_on`
    name, followed to the end, as the checkouts of `read_roots(root)` hold
    them. Returns the paths HEAD lacks and the files made here."""
    roots = read_roots(root)
    states = records.row_states(*roots)
    held_files = {path.name: path for path in records.row_files(*roots)}
    latest = {identity: found[-1][1] for identity, found in states.items()}
    latest.update({row["id"]: row for row in rows})
    reached, waiting = set(), [row["id"] for row in rows]
    while waiting:
        identity = waiting.pop()
        if identity in reached or identity not in latest:
            continue
        reached.add(identity)
        row = latest[identity]
        waiting += [*row.get("merged_from", []), *row.get("depends_on", [])]
        if "split_from" in row:
            waiting.append(row["split_from"])
    head = set(git(tree, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--",
                   records.ROWS).stdout.decode().split("\0"))
    lacking, made = [], []
    for identity in reached:
        for record_id, _ in states.get(identity, []):
            rel = f"{records.ROWS}/{record_id}.json"
            if rel in head:
                continue
            lacking.append(rel)
            if not (tree / rel).exists():
                atomic_write(tree / rel, held_files[f"{record_id}.json"].read_bytes())
                made.append(tree / rel)
    return sorted(lacking), made


@dataclass
class Change:
    """What a run decided: the new and changed rows in the order they are
    stored (new rows first, ended rows last), and the rows it prints."""
    message: str
    rows: list
    printed: list
    notes: dict | None = None
    after: object = None  # Runs once the rows are stored, before the landing.


def applied(rows: list[dict], changed: list[dict]) -> list[dict]:
    identities = {row["id"] for row in changed}
    return [row for row in rows if row["id"] not in identities] + changed


def commit_rows(root: Path, rows: list[dict], change: Change, brought: list[str]) -> list[str]:
    """Publish the change's rows at `root` and commit them in one commit."""
    written = publish(root, snapshot(rows), applied(rows, change.rows), notes=change.notes)
    try:
        commit_paths(root, [*brought, *written], change.message)
    except BaseException:
        for name in written:
            (root / name).unlink(missing_ok=True)
        raise
    return written


def store_rows(main: Path, root: Path, tree: Path, kind: str, change: Change):
    """Commit the change on a new `records/` branch in `tree`, a worktree of
    its own, then store in the main checkout each record of the commit it
    lacks, under a note that a later run completes (rows T16 to T21)."""
    brought, _ = bring_records(tree, root, change.rows)
    held = [row for row in record_rows(tree) if "spec" in row]
    written = commit_rows(tree, held, change, brought)
    git(tree, "switch", "--quiet", "-c",
        f"records/{kind}-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}-{secrets.token_hex(3)}")
    entries = [(Path(rel).name, git(tree, "show", f"HEAD:{rel}").stdout.decode("utf-8"))
               for rel in [*brought, *written] if not records.locate(main, rel).is_file()]
    try:
        records.write_row_note(main, entries)
    except (OSError, records.RecordError) as error:
        raise V3Error(f"nothing is stored or landed: the note of the records to store cannot be written: "
                      f"{error}") from error
    complete_note_locked(main)


def run_rows(root: Path, kind: str, decide) -> tuple[list[dict], dict | None]:
    """One run that changes rows (docs/specs/idea-flex.md item 7).

    `decide(rows, held)` judges the rows and returns a `Change`, or refuses;
    locks it enters into `held` are kept until `Change.after` has run. Returns
    the rows to print and the landing's result, None when nothing was
    committed. In a repository without `.agent-harness.json` the run commits
    in the checkout it is given."""
    root = Path(root)
    if not configured(root):
        with ExitStack() as held, locked_rows(root) as (rows, _, _before):
            change = decide(rows, held)
            if change.rows:
                commit_rows(root, rows, change, [])
        return change.printed, land_row(root, root, kind) if change.rows else None
    import land_records
    main = records.main_checkout(root)
    with ExitStack() as trees:
        tree = None
        with ExitStack() as held, queue_lock(main):
            complete_note_locked(main)
            change = decide(joined_rows(root), held)
            if change.rows:
                tree = trees.enter_context(own_worktree(main))
                store_rows(main, root, tree, kind, change)
            if change.after:
                change.after()
        # Outside the queue lock: following main after the landing takes it.
        landing = land_records.land_quietly(tree) if tree else None
    return change.printed, landing


def carry_hint(root: Path) -> str:
    command = shlex.join(["python3", str(INSTALL_ROOT / "scripts" / "records.py"), "carry",
                          "--root", str(records.main_checkout(Path(root)))])
    return f"The new records are stored in the main checkout; `{command}` takes them to main."


def print_run(root: Path, printed: list[dict], landing: dict | None):
    for row in printed:
        print(json.dumps(row, ensure_ascii=False), flush=True)
    if landing is None:
        return
    print(json.dumps(landing, ensure_ascii=False), file=sys.stderr)
    if not landing.get("landed") and configured(root):
        print(carry_hint(root), file=sys.stderr)


def reopen(root: Path, identity: str, reason: str):
    """Make a dropped row that never held a Spec an idea row again, and take it
    to main in the same run (docs/specs/idea-flex.md item 6)."""
    if not reason.strip():
        raise V3Error("reopening a row requires a reason")

    def decide(rows, held):
        row = row_named(rows, identity)
        if records.ended_into(row):
            raise V3Error(not_idea(rows, identity))
        if row["status"] == IDEA:
            refuse_taken_up(root, [identity], "reopened")
            raise V3Error(f"{identity} is not dropped; it is an idea row, and `todo_v3.py merge --row {identity} "
                          "--summary TEXT` adds to it")
        if row["status"] != "dropped":
            raise V3Error(f"{identity} is not dropped; it is {row['status']}")
        if row["spec"] is not None:
            raise V3Error(f"{identity} held a Spec; returning work needs another spec")
        if left := material_left(records.main_checkout(Path(root)), identity):
            raise V3Error(f"the material of {identity} is still being removed: {left}")
        row = dict(row, status=IDEA, reason="")
        row.pop("hold", None)
        return Change(f"Reopen idea row {identity}", [row], [row],
                      notes={identity: f"Reopened: {' '.join(reason.split())}"})

    return run_rows(root, "reopen", decide)


def check_on_main(root: Path, failures: list[str]):
    if not failures:
        return
    on_main = {r["id"] for r in main_failures(root)}
    absent = [f for f in failures if f not in on_main]
    if absent:
        raise V3Error(f"{', '.join(absent)}: not a failure record committed on main")


def refuse_whole_text(summary: str, rows: list[dict]):
    for r in rows:
        held = without_prefixes(idea_text(r)[1])
        if held and held in summary:
            raise V3Error(f"--summary holds the whole text of {r['id']}, which the row "
                          "takes by itself; give only the addition")


def add(root: Path, identity: str, summary: str | None = None, *, failures: list[str] = (), gone=(),
        whole_refused: bool = True):
    """Add to one idea row, which keeps its id (items 1 and 2): one more dated
    piece after its text, and failures after those it names. What the row holds
    is not added again. The agent of each investigation of the row is given
    what the row has gained."""
    given = list(dict.fromkeys(failures))

    def decide(rows, held):
        row = row_named(rows, identity)
        if row["status"] != IDEA:
            raise V3Error(not_idea(rows, identity))
        state, investigations, lane = standing(root, identity, held, gone)
        if state == "held":
            raise V3Error(f"not added: {'; '.join(taken_by(identity, investigations, lane))}. Record the matter "
                          "as an idea of its own with `todo_v3.py idea`, or give it to the agent with "
                          "`investigate.py tell`")
        day, text = idea_text(row)
        new = summary if summary and summary.strip() and not holds_already(text, summary) else None
        left = [f for f in given if f not in row.get("failures", [])]
        check_on_main(root, left)
        if new is not None and whole_refused:
            refuse_whole_text(new, [row])
        changed = dict(row)
        if new is not None:
            pieces = [row_piece(row), dated(new, f"{datetime.now():%Y-%m-%d}")]
            changed.pop("owner_words", None)
            changed.pop("owner_date", None)
            changed.update(summary="\n\n".join(pieces), summary_date=day)
        if left:
            changed["failures"] = [*row.get("failures", []), *left]
        written = [changed] if new is not None or left else []

        def tell():
            import investigation_states
            for name, directory, _ in investigations:
                investigation_states.tell_row(records.main_checkout(Path(root)), name, directory,
                                              again=not written)

        return Change(f"Add to idea row {identity}", written, [changed], after=tell)

    return run_rows(root, "idea", decide)


def add_to_idea(root: Path, identity: str, summary: str, *, gone=()):
    """Add to an idea row what is to be kept of an investigation given up and
    removed, which `gone` names (item 9, "Adding")."""
    return add(root, identity, summary, gone=gone, whole_refused=False)


def new_idea(identity: str, text: str, day: str, failures: list[str], **fields) -> dict:
    row = dict(id=identity, spec=None, status=IDEA, depends_on=[], reason="", summary=text,
               summary_date=day, **fields)
    if failures:
        row["failures"] = failures
    return row


def merge(root: Path, identities: list[str], summary: str | None = None, *, failures: list[str] = ()):
    """With one row, add to it (`add`). With several, gather them, optionally
    failure records on main and the session's further summary, into one new
    idea row; each merged row becomes dropped (docs/specs/idea-merge.md,
    docs/specs/failure-merge.md).

    Each merged row gives one piece, the new summary one more, each placed by
    one date; a failure gives no piece. The summary is only what is added, and
    a row already taken up is not merged."""
    order = list(dict.fromkeys(identities))
    given = list(dict.fromkeys(failures))
    if not order:
        raise V3Error("merge needs at least one --row; failures are gathered into idea rows")
    if summary is not None and not summary.strip():
        raise V3Error("--summary must be nonempty")
    if len(order) == 1:
        if summary is None and not given:
            raise V3Error("merging one row needs --summary or a --failure")
        return add(root, order[0], summary, failures=given)
    check_on_main(root, given)

    def decide(rows, held):
        by_id = {r["id"]: r for r in rows}
        for identity in order:
            if row_named(rows, identity)["status"] != IDEA:
                raise V3Error(not_idea(rows, identity))
        merged = [by_id[i] for i in order]
        refuse_taken_up(root, order)
        if summary is not None:
            refuse_whole_text(summary, merged)
        pieces = [(idea_text(r)[0], row_piece(r)) for r in merged]
        if summary is not None:
            today = datetime.now().strftime("%Y-%m-%d")
            pieces.append((today, dated(summary, today)))
        # sorted() is stable: equal dates keep --row order, the new summary last.
        pieces = sorted(pieces, key=lambda piece: piece[0])
        identity = new_row_id()
        row = new_idea(identity, "\n\n".join(text for _, text in pieces), pieces[0][0],
                       list(dict.fromkeys([*given, *(f for r in merged for f in r.get("failures", []))])),
                       merged_from=order)
        ended = [dict(old, status="dropped", reason=f"Merged into {identity}") for old in merged]
        waiting = [dict(other, depends_on=list(dict.fromkeys(
                       identity if d in order else d for d in other["depends_on"])))
                   for other in rows if other["id"] not in order and other["status"] not in TERMINAL
                   and any(d in order for d in other["depends_on"])]
        changed = [row, *waiting, *ended]
        return Change(f"Merge idea rows {', '.join(order)}"
                      + (f" and failures {', '.join(given)}" if given else "") + f" into {identity}",
                      changed, changed)

    return run_rows(root, "idea", decide)


def merge_investigated(root: Path, kept: str, other: str, taken) -> str:
    """The merge of two idea rows that two investigations hold, which `merge`
    refuses, for the merge of investigation OTHER into NAME only
    (docs/specs/inv-toolkit.md item 7): one new idea row holding both texts and
    failures, `merged_from` the two rows (KEPT, NAME's, first) and an empty
    `depends_on`. `taken(ID)` runs once the new row is stored and before the
    two rows end, so that NAME holds the new row first; then each of the two
    ends with the reason `Merged into ID`, and each row that waited for one of
    them waits for the new row. Returns the new row's id."""
    order = [kept, other]
    if kept == other:
        raise V3Error("the two investigations share an idea row")

    def decide_new(rows, held):
        by_id = {r["id"]: r for r in rows}
        for identity in order:
            if row_named(rows, identity)["status"] != IDEA:
                raise V3Error(not_idea(rows, identity))
        merged = [by_id[i] for i in order]
        pieces = sorted([(idea_text(r)[0], row_piece(r)) for r in merged], key=lambda piece: piece[0])
        identity = new_row_id()
        row = new_idea(identity, "\n\n".join(text for _, text in pieces), pieces[0][0],
                       list(dict.fromkeys(f for r in merged for f in r.get("failures", []))), merged_from=order)
        return Change(f"Merge idea rows {', '.join(order)} of two investigations into {identity}", [row], [row])

    printed, _ = run_rows(root, "idea", decide_new)
    identity = printed[0]["id"]
    taken(identity)

    def decide_end(rows, held):
        for each in order:
            if row_named(rows, each)["status"] != IDEA:
                raise V3Error(not_idea(rows, each))
        ended = [dict(row_named(rows, each), status="dropped", reason=f"Merged into {identity}") for each in order]
        waiting = [dict(row, depends_on=list(dict.fromkeys(identity if d in order else d for d in row["depends_on"])))
                   for row in rows if row["id"] not in order and row["id"] != identity
                   and row["status"] not in TERMINAL and any(d in order for d in row["depends_on"])]
        changed = [*waiting, *ended]
        return Change(f"End idea rows {', '.join(order)}, merged into {identity}", changed, changed)

    run_rows(root, "idea", decide_end)
    return identity


def read_parts(source: str) -> list[dict]:
    """The parts `split --parts` takes from a file, or standard input for `-`."""
    try:
        text = sys.stdin.read() if source == "-" else read_utf8(Path(source))
        return json.loads(text, object_pairs_hook=object_pairs)
    except (OSError, ValueError) as error:
        raise V3Error(f"--parts {source}: {error}") from error


def check_parts(parts) -> None:
    form = ("--parts must be a JSON list with one object for each part, holding `paragraphs`, a list of "
            "paragraph numbers, or `text`, a string, or both, and optionally `failures`, a list of failure ids")
    if not isinstance(parts, list):
        raise V3Error(form)
    for part in parts:
        if not isinstance(part, dict) or set(part) - {"paragraphs", "text", "failures"}:
            raise V3Error(form)
        numbers, failures = part.get("paragraphs", []), part.get("failures", [])
        if (not isinstance(numbers, list) or not all(type(n) is int for n in numbers)
                or not isinstance(failures, list) or not all(isinstance(f, str) for f in failures)
                or ("text" in part and (not isinstance(part["text"], str) or not part["text"].strip()))
                or not (numbers or "text" in part)):
            raise V3Error(form)


def parts_rows(row: dict, parts: list[dict], rest: bool, leave: bool) -> list[dict]:
    """The new rows `split --parts` makes of an idea row (item 4)."""
    identity, held, failures = row["id"], dated_paragraphs(row), row.get("failures", [])
    wanted = [(sorted(set(p.get("paragraphs", []))), p.get("text"), set(p.get("failures", [])))
              for p in parts]
    for numbers, _, named in wanted:
        if absent := [n for n in numbers if not 1 <= n <= len(held)]:
            raise V3Error(f"{identity} has no paragraph {', '.join(map(str, absent))}")
        if absent := sorted(named - set(failures)):
            raise V3Error(f"{identity} names no failure {', '.join(absent)}")
    loose = [n for n in range(1, len(held) + 1) if not any(n in numbers for numbers, _, _ in wanted)]
    unnamed = [f for f in failures if not any(f in named for _, _, named in wanted)]
    if (loose or unnamed) and not rest and not leave:
        left = [f"paragraph {n}" for n in loose] + [f"failure {f}" for f in unnamed]
        raise V3Error(f"given to no part: {', '.join(left)}; --rest makes one more row of them, "
                      "--leave leaves them to the ended row")
    if rest and unnamed and not loose:
        raise V3Error(f"--rest has no paragraph to go with failure {', '.join(unnamed)}")
    if rest and loose:
        wanted.append((loose, None, set(unnamed)))
    if len(wanted) < 2:
        raise V3Error("a split makes at least two rows")
    today = datetime.now().strftime("%Y-%m-%d")
    made = []
    for numbers, text, named in wanted:
        selected = [held[n - 1] for n in numbers]
        body = compose(selected)
        if text is not None:
            body.append(dated(text.strip("\n"), today))
        days = [day for _, day in selected if day]
        day = today if not numbers else min(days) if days else idea_text(row)[0]
        made.append(new_idea(new_row_id(), "\n\n".join(body), day,
                             [f for f in failures if f in named], split_from=identity))
    return made


def unmerged_rows(rows: list[dict], row: dict) -> tuple[list[dict], list[dict]]:
    """(the rows `split --merged` makes idea rows again, the new row for what
    came from none of them) (item 5)."""
    identity, sources = row["id"], row.get("merged_from")
    if not sources:
        raise V3Error(f"{identity} has no merged_from; `split --parts` splits it")
    by_id = {r["id"]: r for r in rows}
    for source in sources:
        if records.ended_into(by_id.get(source, {})) != ("Merged", [identity]):
            raise V3Error(f"the newest state of {source} is not its merge into {identity}")
    held, used, start = dated_paragraphs(row), set(), 0
    # The merge laid the rows' texts one after another, the oldest first.
    for source in sorted(sources, key=lambda each: idea_text(by_id[each])[0]):
        day, text = idea_text(by_id[source])
        first, *others = paragraphs(text)
        # It may have put the row's date before its text.
        forms = [[first, *others], [f"{day}: {first}", *others]]
        length = len(forms[0])
        found = next((i for i in range(start, len(held) - length + 1)
                      if [each for each, _ in held[i:i + length]] in forms), None)
        if found is None:
            raise V3Error(f"the text of {identity} does not hold all the paragraphs of {source}")
        start = found + length
        used.update(range(found, start))
    again = []
    for source in sources:
        back = dict(by_id[source], status=IDEA, reason="")
        back.pop("hold", None)
        again.append(back)
    selected = [each for i, each in enumerate(held) if i not in used]
    if not selected:
        return again, []
    taken = {f for source in sources for f in by_id[source].get("failures", [])}
    days = [day for _, day in selected if day]
    new = new_idea(new_row_id(), "\n\n".join(compose(selected)), min(days) if days else idea_text(row)[0],
                   [f for f in row.get("failures", []) if f not in taken], split_from=identity)
    return again, [new]


def split(root: Path, identity: str, *, parts=None, merged: bool = False, rest: bool = False,
          leave: bool = False):
    """End an idea row: make a new idea row for each part of `parts` (item 4),
    or, with `merged`, put it back to the rows it was merged from (item 5)."""
    if merged == (parts is not None):
        raise V3Error("split takes either --parts or --merged")
    if rest and leave:
        raise V3Error("--rest and --leave are not given together")
    if merged and (rest or leave):
        raise V3Error("--rest and --leave go with --parts only")
    if not merged:
        check_parts(parts)

    def decide(rows, held):
        row = row_named(rows, identity)
        if row["status"] != IDEA:
            raise V3Error(not_idea(rows, identity))
        refuse_taken_up(root, [identity], "split")
        if waiting := [r["id"] for r in rows if r["status"] not in TERMINAL and identity in r["depends_on"]]:
            raise V3Error(f"not split: the depends_on of {', '.join(waiting)} names {identity}")
        again, new = (unmerged_rows(rows, row) if merged else ([], parts_rows(row, parts, rest, leave)))
        into = [r["id"] for r in [*again, *new]]
        ended = dict(row, status="dropped", reason=f"Split into {', '.join(into)}")
        ended.pop("hold", None)
        changed = [*new, *again, ended]
        return Change(f"Split idea row {identity} into {', '.join(into)}", changed, changed)

    return run_rows(root, "split", decide)


def idea(root: Path, summary: str):
    """Record an idea row holding the session's summary of a topic; no Spec,
    never ready. An investigation of it is adopted by itself once a review finds nothing.

    Like an admission, it is committed on the branch the checkout names (the
    session's own branch, or the one `record_checkout` makes)."""
    if not summary.strip():
        raise V3Error("an idea row requires a nonempty --summary")
    complete_note(root)
    with locked_rows(root) as (rows, _, before):
        same = next((r for r in joined_rows(root) if r["status"] == IDEA and idea_text(r)[1] == summary), None)
        if same is not None:
            return same
        row = new_idea(new_row_id(), summary, datetime.now().strftime("%Y-%m-%d"), [])
        identity = row["id"]
        written = publish(root, before, [*rows, row])
        try:
            commit_paths(root, written, f"Record idea row {identity}")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


# A paragraph is cut to this many characters in the `ideas` listing.
IDEA_CUT = 150


def idea_listing(root: Path, only: list[str] = ()) -> list[dict]:
    """The idea rows, oldest first, as `ideas` prints them; writes nothing.

    Each paragraph of a text is cut to its first IDEA_CUT characters. With
    `only`, the rows it names, any rows, are given instead, each paragraph
    whole with its number; one that is no idea row also gives its status,
    reason and Spec, and one `merge` or `split` ended its current rows."""
    rows = record_rows(*read_roots(root))
    by_id = {r["id"]: r for r in rows}
    for identity in only:
        if identity not in by_id:
            raise V3Error(f"no row {identity}")
    investigations, lanes = investigations_by_row(root), lanes_by_row(root)
    listed = []
    for row in rows:
        identity = row["id"]
        if (identity not in only) if only else row.get("status") != IDEA:
            continue
        day, text = idea_text(row) if "summary" in row or "owner_words" in row else (None, "")
        line = dict(id=identity, date=day)
        if only:
            line["paragraphs"] = [dict(number=number, text=part)
                                  for number, part in enumerate(paragraphs(text), 1)]
        else:
            line["text"] = "\n\n".join(part if len(part) <= IDEA_CUT else part[:IDEA_CUT] + "…"
                                       for part in text.split("\n\n"))
        line.update(failures=row.get("failures", []),
                    investigation=next(iter(investigations.get(identity, [])), None), lane=lanes.get(identity))
        if only and row.get("status") != IDEA:
            line.update(status=row.get("status"), reason=row.get("reason"), spec=row.get("spec"))
            if records.ended_into(row):
                line["now"] = [dict(id=each, status=by_id.get(each, {}).get("status"),
                                    spec=by_id.get(each, {}).get("spec"))
                               for each in current_of(by_id, identity)]
        listed.append(line)
    return listed


def discard(root: Path, failures: list[str], reason: str) -> dict:
    """Write one discard record naming failures on main, in the order given,
    with the owner's words as its reason, and commit it
    (docs/specs/october-failures.md item 2). No row is written; every row
    that names a discarded failure keeps naming it."""
    if not failures:
        raise V3Error("discard needs at least one --failure")
    if not reason.strip():
        raise V3Error("discard requires a nonempty --reason: the owner's words")
    on_main = {r["id"] for r in main_failures(root)}
    absent = [f for f in failures if f not in on_main]
    if absent:
        raise V3Error(f"{', '.join(absent)}: not a failure record committed on main")
    record = dict(failures=list(failures), reason=reason, date=datetime.now().strftime("%Y-%m-%d"))
    path = records.write(root, records.FAILURE_DISCARDS, record)
    name = path.relative_to(root).as_posix()
    try:
        commit_paths(root, [name], f"Discard {len(failures)} failure{'s' if len(failures) != 1 else ''} "
                                   f"on the owner's word ({path.stem})")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return dict(record=name, **record)


@contextmanager
def record_checkout(root: Path):
    """The checkout an idea row, a discard, or a record `new_decision.py`
    writes is committed and landed from.

    In a repository configured by `.agent-harness.json` whose checkout `root`
    has main or a detached HEAD, a worktree of its own at that HEAD, where
    `land_row` puts the committed row on a new branch of its own and lands it
    as from a session branch while `root`'s HEAD stays where it was
    (docs/specs/discard-words.md item 1). Anywhere else, `root` itself."""
    import repo_policy
    branch = git(root, "symbolic-ref", "-q", "HEAD", check=False).stdout.decode().strip()
    if (not (records.main_checkout(root) / records.POLICY_FILE).is_file()
            or branch and branch != repo_policy.main_ref(root)):
        yield root
        return
    with own_worktree(root) as tree:
        yield tree


@contextmanager
def own_worktree(root: Path):
    """A temporary detached worktree at the HEAD of `root`."""
    head = git(root, "rev-parse", "HEAD").stdout.decode().strip()
    with tempfile.TemporaryDirectory(prefix="records-") as temporary:
        tree = Path(temporary) / "tree"
        git(root, "worktree", "add", "--quiet", "--detach", str(tree), head)
        try:
            yield tree
        finally:
            git(root, "worktree", "remove", "--force", str(tree))


def land_row(root: Path, tree: Path, kind: str = "idea") -> dict:
    """Land the record an `idea` or `discard` (or `new_decision.py`, naming its
    `kind`) committed in `tree`, the checkout `record_checkout(root)` gave. In
    a worktree of its own, the branch is made only once a record is committed
    there, so a duplicate idea row makes none."""
    import land_records
    if tree != root:
        if git(tree, "rev-parse", "HEAD").stdout == git(root, "rev-parse", "HEAD").stdout:
            return dict(landed=False, reason="nothing was committed; the idea row already exists")
        git(tree, "switch", "--quiet", "-c", f"records/{kind}-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}")
    return land_records.land_quietly(tree)


def require_completed_review(root: Path, name: str | None, content: str):
    """Refuse a new Spec unless the last completed review of its investigation
    read this text and found nothing (docs/specs/spec-form.md item 11)."""
    from investigate import adoption_refusal, run_path
    if not name:
        raise V3Error("a new Spec requires --investigation NAME")
    try:
        # An investigation runs in the main checkout, whichever checkout admits it.
        directory = run_path(records.main_checkout(root), name)
        status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
        if not isinstance(status, dict):
            raise ValueError("status.json holds no object")
        refusal = adoption_refusal(directory, status, name, content.encode("utf-8"))
    except (OSError, ValueError, RuntimeError) as exc:
        raise V3Error(f"investigation {name!r} is unavailable: {exc}") from exc
    if refusal:
        raise V3Error(refusal)


def started_in_a_worktree(root: Path, name: str | None) -> bool:
    """Whether the investigation has a worktree of its own from its start, so
    its Spec takes the older Constraints."""
    from investigate import run_path
    if not name:
        return False
    try:
        status = json.loads((run_path(records.main_checkout(root), name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        return False
    return isinstance(status, dict) and bool(status.get("worktree")) and not status.get("draft")


def investigated_spec(root: Path, name: str) -> str:
    """The Spec the investigation recorded, else docs/specs/NAME.md."""
    from investigate import run_path
    try:
        # An investigation runs in the main checkout, whichever checkout admits it.
        status = json.loads((run_path(records.main_checkout(root), name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        status = {}
    spec = status.get("spec") if isinstance(status, dict) else None
    return spec if isinstance(spec, str) and spec else f"docs/specs/{name}.md"


def spec_title(root: Path, path: str) -> str:
    title = re.search(r"(?m)^# (.+)$", file_text(root, path))
    return title[1].strip() if title else ""


def relativize_own_home(text: str, root: Path) -> str:
    """The leak-check commit gate's rewrite of own-home absolute paths."""
    source = Path(__file__).resolve().parents[1] / "harness/leak-check/relativize.py"
    spec = importlib.util.spec_from_file_location("leak_check_relativize", source)
    if spec is None or spec.loader is None:
        raise V3Error(f"cannot load {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    top = git(root, "rev-parse", "--show-toplevel", check=False)
    return module.relativize_text(text, top=top.stdout.decode().strip() if not top.returncode else str(root))


def scan_admission(root: Path, spec_text: str, *own: str):
    """In a hosted repository, refuse an admission whose Spec text, or whose
    own free text committed beside it, fails the leak scan or cannot be
    scanned (docs/specs/email-version.md)."""
    import repo_policy
    # A copied non-git rehearsal commits nothing, as in commit_paths.
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode:
        return
    try:
        config = repo_policy.settings(root)
    except repo_policy.PolicyError as error:
        raise V3Error(str(error)) from error
    if config is None or config["service"] == "local":
        return
    # The Spec comes first, so its line numbers hold in the scanner's report.
    parts = [spec_text]
    for text in own:
        # As given, which a commit message holds, and on one line, which a
        # decision unit holds.
        parts += dict.fromkeys([text, " ".join(text.splitlines())])
    try:
        repo_policy.scan_text(root, "\n".join(parts), "Spec and adoption text")
    except (repo_policy.PolicyError, OSError, UnicodeError) as error:
        raise V3Error(f"the leak scan of the Spec or of the adoption's text failed: {error}") from error


def review_basis(root: Path, investigation: str | None) -> str:
    """What an admission of a new Spec rests on (docs/specs/auto-adopt.md item
    3): the investigation, and the number its `bare-history.json` gives the last
    completed review, the one that found nothing."""
    from investigate import run_path
    try:
        history = json.loads((run_path(records.main_checkout(root), investigation)
                              / "bare-history.json").read_text(encoding="utf-8"))
        number = history[-1]["run"]
    except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError) as error:
        raise V3Error(f"investigation {investigation!r} has no completed review to rest on: {error}") from error
    return f"investigation {investigation}, review {number} found nothing"


def admit(root: Path, path: str, *, why: str, model="UNKNOWN", investigation=None, idea_row=None):
    """Register an adopted Spec or readmit its existing row.

    A new Spec is admitted only for an investigation whose last completed review
    read this text and found nothing; the decision unit rests on that review.

    With idea_row, the adopted Spec goes to that idea row, which becomes open
    in place, so adopting an idea makes no second row (section 3.7)."""
    if not why.strip():
        raise V3Error("admission requires a reason")
    normal_path(path, spec=True)
    # Refuse before even creating the queue lock. Recheck under the lock in
    # case another controller changed which Specs are registered meanwhile.
    registered = next((r for r in record_rows(root) if r.get("spec") == path), None)
    if idea_row is not None:
        if registered:
            raise V3Error(f"{path} is already {registered['id']}'s Spec; --row adopts a new Spec only")
        if not investigation:
            raise V3Error("an idea row becomes open only with --investigation NAME")
        target = next((r for r in joined_rows(root) if r["id"] == idea_row), None)
        if target is None or target.get("status") != IDEA:
            why_not = dropped_refusal(root, idea_row)
            raise V3Error(f"{idea_row} is not an idea row" + (f": {why_not}" if why_not else ""))
    original = file_text(root, path)
    # The default is prepared in memory; only the allocated id is published.
    if registered:
        prepared = original
    else:
        from investigate import render_spec
        prepared = render_spec(original, root, path, older=started_in_a_worktree(root, investigation))
        breaks = spec_form_breaks(prepared, Path(path).stem)
        if breaks:
            raise V3Error(f"{path} breaks the Spec form: " + "; ".join(breaks))
        require_completed_review(root, investigation, prepared)
    # A readmission whose Spec changed since its last admission is a corrected
    # hand-off: it closes the lane that holds the row (section 5.4).
    revised = False
    if registered:
        last = git(root, "log", "-1", "--format=%H", "-F", f"--grep=Admit {path} as ",
                   f"--grep=Readmit {registered['id']}: ", "HEAD", "--", path, check=False)
        commit = last.stdout.decode().strip() if not last.returncode else ""
        if commit:
            committed = git(root, "show", f"{commit}:{path}", check=False)
            revised = not committed.returncode and without_notes(committed.stdout.decode()) != without_notes(original)
    spec = read_spec(root, path, {path: prepared})
    # The adoption's commit holds the records its branch lacks of the idea row
    # and of the rows reached from it.
    brought, made = (bring_records(root, root, [target]) if idea_row is not None and configured(root)
                     else ([], []))
    try:
        return admit_rows(root, path, spec, original, prepared, revised, why=why, model=model,
                          investigation=investigation, idea_row=idea_row, brought=brought)
    except BaseException:
        for each in made:
            each.unlink(missing_ok=True)
        raise


def admit_rows(root: Path, path: str, spec: Spec, original: str, prepared: str, revised: bool, *,
               why: str, model: str, investigation, idea_row, brought: list[str]):
    """`admit` once its Spec is prepared, under the queue lock."""
    with locked_rows(root) as (rows, specs, before):
        existing = next((r for r in rows if r["spec"] == path), None)
        if existing:
            # An open lane's Spec/contract pair is not extended (section 5.4).
            # A done or dropped row is terminal (section 3.7); its Spec stays.
            if revised and existing["status"] in TERMINAL:
                raise V3Error(f"{existing['id']} is terminal; returning work needs another spec")
            # The owner's readmission is the word for closing the lane that holds
            # the row: the readmission closes it, then a fresh lane opens from
            # main on the readmitted Spec. The lane is closed, not extended.
            closing = [lane for lane in active_contracts(root)
                       if lane["row_id"] == existing["id"]] if revised else []
            for lane in closing:
                close_for_readmission(root, lane["lane"], check=True)
            reopened = False
            if closing and (existing["status"] != "open" or "hold" in existing):
                existing.update(status="open", reason="")
                existing.pop("hold", None)
                reopened = True
            text = original
            if revised:
                # Section 2.6: the reason for the readmission is recorded.
                text = add_note(original, "Readmitted: " + " ".join(why.split()))
            # Before any lane is closed or anything is written.
            scan_admission(root, text, why)
            if revised:
                validate_rows(root, rows, {path: text})
                paths = [path]
                closed = []
                try:
                    # The lane is closed, then the readmission written (the
                    # Spec's order): a close refused here writes nothing else.
                    for lane in closing:
                        close_for_readmission(root, lane["lane"], check=False)
                        closed.append(lane["lane"])
                    atomic_write(root / path, text)
                    if reopened:
                        paths += publish(root, before, rows)
                    # Committed on the branch this checkout names: the
                    # session's own, never main (local-main-pr-only item 7).
                    commit_paths(root, paths, f"Readmit {existing['id']}: {why}")
                except BaseException:
                    atomic_write(root / path, original)
                    for name in paths[1:]:
                        (root / name).unlink(missing_ok=True)
                    if closed:
                        print(f"todo_v3: lane {', '.join(closed)} is closed "
                              "but the readmission is not written; rerun the same admit to write the Spec",
                              file=sys.stderr)
                    raise
            return existing
        # Readmission writes no origin; a new row needs
        # its admitting session. The resident checks
        # the live peer's ancestry; inherited session variables cannot
        # attribute a new row to another conversation.
        try:
            from harness.supervisor.supervisor import caller_identity
            admitting = caller_identity()
        except (OSError, ValueError) as error:
            raise V3Error(f"cannot establish admitting session: {error}") from error
        require_completed_review(root, investigation, prepared)
        basis = review_basis(root, investigation)
        idea = None
        if idea_row is not None:
            idea = next((r for r in rows if r["id"] == idea_row), None)
            if idea is None or idea["status"] != IDEA:
                raise V3Error(f"{idea_row} is not an idea row")
        # Each follow-up row's text: its item behind the Spec it came from,
        # which says where to read what the text leans on.
        # An item that begins with the id of a row `investigate.py follow-up`
        # recorded has its row already (docs/specs/keep-investigate.md item 11).
        import investigation_states
        recorded = tuple(f"{i}:" for i in investigation_states.recorded_follow_ups(
            records.main_checkout(root), investigation))
        later_texts = [f"From {path}: {text}" for text in follow_ups(prepared)
                       if not text.startswith(recorded)]
        # Before an id is allocated or anything is written. The follow-up rows
        # below commit each Follow-ups item joined onto one line.
        scan_admission(root, prepared, why, basis, *later_texts)
        if idea is None:
            identity = new_row_id()
            row = new_row(identity, path)
        else:
            # The idea row itself becomes open.
            identity = idea["id"]
            row = dict(idea, spec=path, status="open", reason="")
        row["depends_on"] = []
        # The adopting session, as for a new row: the controller starts an
        # assigned row only in its own session (section 3.2).
        row.pop("session", None)
        row.update(session=admitting["session"], runtime=admitting["runtime"])
        rows = [r for r in rows if r is not idea]
        # One idea row per `## Follow-ups` item, written with the admission.
        later = []
        for text in later_texts:
            later.append(new_idea(new_row_id(), text, datetime.now().strftime("%Y-%m-%d"), []))
        validate_rows(root, [*rows, row, *later], {path: prepared})
        import new_decision
        directory = root / "docs/decisions/units"
        directory.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(spec.text.encode()).hexdigest()
        clean = lambda s: " ".join(s.splitlines())
        body = (f"- question: Which implementation specification was adopted?\n"
                f"- choice: Adopt {path} as the implementation authority; SHA-256 {digest}.\n"
                f"- rejected:\n  - UNKNOWN: no rejected alternative was supplied.\n"
                f"- unknown-then: UNKNOWN: no further uncertainty was supplied with the adoption.\n"
                f"- retrigger: The owner changes the adopted purpose or requirements.\n"
                f"- confirmation: `python3 scripts/todo_v3.py validate`\n"
                f"- provenance: date={datetime.now():%Y-%m-%d}; actor=agent-harness; model={clean(model)}; "
                f"basis={clean(basis)}; note={clean(why)}; kind=spec\n")
        # The ledger's own namespace, as new_decision reads it, never a fixed one.
        prefix = new_decision.infer_prefix(directory, "d")
        if prefix is None:
            raise V3Error("empty decision ledger: record its first unit with new_decision.py --prefix")
        unit = new_decision.allocate(directory, prefix, body, "unit", datetime.now())
        raw = (root / path).read_bytes()
        written = []
        try:
            # The commit reads the worktree, so write the verified snapshot
            # even when rendering did not change the draft we read.
            atomic_write(root / path, prepared)
            written = publish(root, before, [*rows, row, *later])
            # Committed on the branch this checkout names, the session's own:
            # the row is ready only after its records PR merges and local
            # main fast-forwards to it (local-main-pr-only item 7).
            commit_paths(root, [*brought, *written, path, unit.relative_to(root).as_posix()],
                         f"Admit {path} as {identity}" + (" (idea row adopted)" if idea else ""))
        except BaseException:
            # The unit and state record are append-only once committed;
            # uncommitted, they are this call's own files. A refused publish
            # leaves no record without its row, so a retry writes exactly one.
            unit.unlink(missing_ok=True)
            for name in written:
                (root / name).unlink(missing_ok=True)
            atomic_write(root / path, raw)
            raise
        return row


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    for name in ("validate", "migrate", "ready", "ideas", "contract", "brief", "admit", "drop", "idea", "merge",
                 "failures", "discard", "reconcile", "inputs", "acceptance", "reopen", "split"):
        sub = subs.add_parser(name, add_help=False)
        sub.add_argument("--root", type=Path, default=Path.cwd())
        if name == "validate":
            sub.add_argument("--lane")
            sub.add_argument("--spec")
        if name in {"contract", "brief", "reconcile", "acceptance", "drop", "reopen", "split"}:
            sub.add_argument("--row", required=True)
        if name in {"drop", "reopen"}:
            sub.add_argument("--reason", required=True)
        if name == "contract":
            sub.add_argument("--lane", required=True)
        if name == "admit":
            sub.add_argument("--spec")
            sub.add_argument("--investigation", metavar="NAME")
            sub.add_argument("--why", default="")
            sub.add_argument("--model", default="UNKNOWN")
            sub.add_argument("--row", dest="idea_row", metavar="ID")
        if name == "idea":
            sub.add_argument("--summary", required=True, metavar="TEXT")
        if name == "ideas":
            sub.add_argument("--row", action="append", default=[], metavar="ID")
        if name == "merge":
            sub.add_argument("--row", action="append", required=True, metavar="ID")
            sub.add_argument("--failure", action="append", default=[], metavar="ID")
            sub.add_argument("--summary", metavar="TEXT")
        if name == "split":
            sub.add_argument("--parts", metavar="FILE")
            for flag in ("--merged", "--rest", "--leave"):
                sub.add_argument(flag, action="store_true")
        if name == "discard":
            sub.add_argument("--failure", action="append", default=[], metavar="ID")
            sub.add_argument("--reason", required=True, metavar="TEXT")
        if name == "reconcile":
            sub.add_argument("--outcome", choices=("DONE", "CONTINUE"), required=True)
            sub.add_argument("--commit", required=True)
            sub.add_argument("--note", required=True)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.mode == "validate":
            if args.spec:
                read_spec(root, args.spec)
                print(f"SPEC-OK {args.spec}")
            else:
                rows, specs = load(root)
                if args.lane:
                    validate_lane(root, args.lane, rows, specs)
                print(f"TODO-V3-OK {len(rows)} rows (v3)")
        elif args.mode == "migrate":
            migrate(root)
            print("TODO-V3-MIGRATED")
        elif args.mode == "ready":
            print(dump_rows(ready_rows(root)), end="")
        elif args.mode == "contract":
            print(contract_for(root, args.row, args.lane), end="")
        elif args.mode == "brief":
            print(worker_brief(root, args.row))
        elif args.mode == "admit":
            if not args.spec and not args.investigation:
                raise V3Error("admit needs --spec or --investigation NAME")
            spec = args.spec or investigated_spec(root, args.investigation)
            if args.investigation and args.spec and args.spec != investigated_spec(root, args.investigation):
                raise V3Error(f"--spec {args.spec} is not investigation {args.investigation}'s Spec")
            why = args.why or spec_title(root, spec)
            print(json.dumps(admit(root, spec, why=why, model=args.model,
                                   investigation=args.investigation,
                                   idea_row=args.idea_row)))
        elif args.mode == "idea":
            # An idea row, the session's record of a topic, lands without the
            # owner's merge (land_records.py); `investigate.py start` reads it
            # from main.
            with record_checkout(root) as tree:
                print(json.dumps(idea(tree, args.summary), ensure_ascii=False))
                print(json.dumps(land_row(root, tree), ensure_ascii=False), file=sys.stderr)
        elif args.mode in ("merge", "split", "reopen"):
            # Each is one run that commits, stores and lands what it writes.
            if args.mode == "merge":
                result = merge(root, args.row, args.summary, failures=args.failure)
            elif args.mode == "reopen":
                result = reopen(root, args.row, args.reason)
            else:
                parts = None if args.parts is None else read_parts(args.parts)
                result = split(root, args.row, parts=parts, merged=args.merged, rest=args.rest,
                               leave=args.leave)
            print_run(root, *result)
        elif args.mode == "discard":
            # A discard, written only on the owner's word, lands as an idea
            # row does, without the owner's merge (land_records.py).
            with record_checkout(root) as tree:
                print(json.dumps(discard(tree, args.failure, args.reason), ensure_ascii=False))
                print(json.dumps(land_row(root, tree, "discard"), ensure_ascii=False), file=sys.stderr)
        elif args.mode == "ideas":
            for line in idea_listing(root, args.row):
                print(json.dumps(line, ensure_ascii=False))
        elif args.mode == "failures":
            for failure in unmerged_failures(root):
                print(json.dumps(failure, ensure_ascii=False))
        elif args.mode == "drop":
            print(json.dumps(drop(root, args.row, args.reason), ensure_ascii=False))
        elif args.mode == "reconcile":
            print(json.dumps(reconcile(root, args.row, args.outcome, args.commit, note=args.note)))
        elif args.mode == "inputs":
            print(json.dumps(owner_inputs(root), ensure_ascii=False))
        elif args.mode == "acceptance":
            rows, specs = load(root)
            row = row_named(rows, args.row)
            spec_of(row)
            issue = notes_only_issue(root, specs[row["spec"]])
            if issue:
                raise V3Error(f"{row['id']}: {issue}")
            code, detail = run_acceptance(root, row)
            if detail:
                print(detail)
            return code
        return 0
    except (V3Error, OSError, UnicodeError, re.error) as error:
        print(f"ERROR: {error}\nNEXT: correct the named data or execution condition and rerun; no Design is required.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
