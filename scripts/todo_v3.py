#!/usr/bin/env python3
"""Spec-driven TODO operations (docs/specs/todo-v3.md).

The controller uses admit, drop, contract, ready and reconcile; workers only
read the spec and run acceptance. `ready` lists adopted rows and `ideas` the
rows not yet adopted. Every row change is one new state record
under docs/rows/ and every human-input item, answer and withdrawal one new file
under docs/human-input/ (scripts/records.py); nothing is rewritten.
--root makes copied rehearsals explicit.
"""
from __future__ import annotations

import sys as _supervisor_sys
from pathlib import Path as _SupervisorPath
_supervisor_sys.path.insert(0, str(_SupervisorPath(__file__).resolve().parents[1]))

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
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
                   "next_step_of", "landed", "yolo", "merged_from", "failures"}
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
ID_RE = re.compile(r"t-ah-(\d{8}-\d{6})\Z")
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


def scan_spec_headings(text: str):
    """Find level-two headings and track the open fence, stopping at opaque source."""
    headers, fence, offset = [], None, 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif (token[0] == fence[0] and len(token) >= len(fence)
                  and not line[marker.end():].strip(" \t")):
                fence = None
        heading = re.fullmatch(r"## ([^\r\n]+)", line) if fence is None else None
        if heading:
            name = heading.group(1)
            headers.append((name, offset, offset + len(raw)))
            if name == "Source text":
                break
        offset += len(raw)
    return headers, fence


def header_positions(text: str):
    """Exact level-two headings outside fences, stopping at opaque source."""
    return scan_spec_headings(text)[0]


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


# The level-two headings an authored Spec may hold; execution_header names the
# same ones, and `## Source text` is the opaque original it adds.
AUTHORED_HEADINGS = ("Scope", "Preconditions", "Constraints", "Non-goals", "Follow-ups", "Next step of")


def spec_form_breaks(text: str) -> list[str]:
    """Each way `text`, a Spec as `render_spec` prepares it, breaks the form:
    a heading outside AUTHORED_HEADINGS or repeated, a `## Follow-ups` that
    gives no item to `follow_ups`, a missing or empty `## Scope`. Each names its
    line in `text` where it has one; a repeated heading's first body is judged."""
    breaks, bodies = [], {}
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Source text":
            break
        line = text.count("\n", 0, start) + 1
        if name in bodies:
            breaks.append(f"## {name} is repeated (line {line})")
        else:
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            bodies[name] = (line, text[body:end])
        if name not in AUTHORED_HEADINGS:
            breaks.append(f"## {name} is not a heading a Spec holds (line {line})")
    if not bodies.get("Scope", (0, ""))[1].strip():
        breaks.append("## Scope is missing or empty")
    if "Follow-ups" in bodies and not follow_ups("## Follow-ups\n" + bodies["Follow-ups"][1]):
        breaks.append(f"## Follow-ups gives no item (line {bodies['Follow-ups'][0]})")
    return breaks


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


def next_step_of(text: str) -> str | None:
    body = sections(text).get("Next step of")
    if body is None:
        return None
    if not re.fullmatch(r"`t-ah-\d{8}-\d{6}`", body):
        raise V3Error("## Next step of needs exactly one row id in backticks")
    return body[1:-1]


def parent_of(row, specs) -> str | None:
    """The row whose next step `row` is. A reconciliation that relinks a
    next step records the new parent (or None) as the `next_step_of` field of
    the row's state record, which wins over the Spec's `## Next step of`, so
    a lane's record commit never edits another row's Spec (local-main-pr-only
    item 4)."""
    if "next_step_of" in row:
        return row["next_step_of"]
    return next_step_of(specs[row["spec"]].text)


def check_next_step(parent, rows, identity=None):
    if parent is None:
        return
    if not any(r["id"] == parent for r in rows):
        raise V3Error(f"unknown next-step row {parent}; an earlier TODO not yet admitted "
                      "takes the later work from the writer of its Spec")
    if parent == identity:
        raise V3Error(f"{identity}: a Spec cannot be its own next step")


def read_spec(root: Path, path: str, texts: dict[str, str] | None = None) -> Spec:
    normal_path(path, spec=True)
    if not (root / path).resolve().is_relative_to(root.resolve()):
        raise V3Error(f"spec path escapes repository: {path}")
    try:
        text = texts[path] if texts is not None and path in texts else file_text(root, path)
    except (OSError, UnicodeError) as error:
        raise V3Error(f"{path}: cannot read spec: {error}") from error
    parts = sections(text)
    next_step_of(text)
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
        if row["spec"] is not None:
            if not isinstance(row.get("next_step_of", ""), (str, type(None))):
                raise V3Error(f"{row['id']}: next_step_of must be a row id or null")
            check_next_step(parent_of(row, specs), rows, row["id"])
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
    rows, _ = load(root)
    held = {f for r in rows if r["status"] != "dropped" for f in r.get("failures", [])}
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
    return "".join(json.dumps(row, ensure_ascii=False) + "\n"
                   for row in sorted(rows, key=lambda r: r["id"]))


def new_row(identity, path) -> dict:
    return dict(id=identity, spec=path, status="open", depends_on=[], reason="")


ROW_PREFIX = "t-ah-"
ROW_CLAIMS = "todo-ids"
# A queue somehow full of future-dated ids fails loudly rather than spinning;
# concurrent sessions need one or two steps.
ROW_ID_STEPS = 120


def claim_dir(directory: Path) -> Path | None:
    """Where row ids are claimed across worktrees: `<git common dir>/todo-ids`.

    Mirrors `new_decision.claim_dir`, which names its own directory. None
    outside git.
    """
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "rev-parse", "--git-common-dir"),
            capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    claims = Path(directory, done.stdout.strip()).resolve() / ROW_CLAIMS
    claims.mkdir(exist_ok=True)
    return claims


def claim(claims: Path | None, taken: set[str], start: datetime) -> str:
    """The first id from `start` that is neither in `taken` nor claimed."""
    for step in range(ROW_ID_STEPS):
        candidate = f"{ROW_PREFIX}{start + timedelta(seconds=step):%Y%m%d-%H%M%S}"
        if candidate in taken:
            continue
        if claims is not None:
            try:
                os.close(os.open(claims / candidate,
                                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                continue
        return candidate
    raise V3Error(f"no free id within {ROW_ID_STEPS}s of {start:%Y-%m-%d %H:%M:%S}")


def archive_ids(text: str) -> set[str]:
    """The string `id` of every parseable line of the v2 archive."""
    ids = set()
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            ids.add(row["id"])
    return ids


def allocate_id(rows: list[dict], root: Path) -> str:
    """A row id free in `rows` and in every row of the state records (swept
    v2 rows included), the v2 archive and the cross-worktree claims, so a
    live id is never reused."""
    taken = {r["id"] for r in rows}
    stamp = datetime.now()
    taken |= {r["id"] for r in record_rows(root)}
    if (root / ARCHIVE).exists():
        taken |= archive_ids(read_utf8(root / ARCHIVE))
    return claim(claim_dir(root), taken, stamp)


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


def record_rows(root: Path) -> list[dict]:
    """Every row, swept v2 rows included, as its latest state record holds it."""
    try:
        return [{k: v for k, v in row.items() if k not in RECORD_ONLY}
                for row in records.current_rows(root)]
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def load(root: Path, queue: Path | None = None):
    """The v3 rows of this tree's state records, validated.

    A swept v2 row (migrated from TODO.done.jsonl) has no `spec` and is kept
    only so its id is never reused.
    """
    rows = [row for row in record_rows(root) if "spec" in row]
    return rows, validate_rows(root, rows, {})


def atomic_write(path: Path, text: str | bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(text.encode("utf-8") if isinstance(text, str) else text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        # Only the temporary file this invocation created is ours to remove.
        if temporary.exists():
            temporary.unlink()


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
            paths = carried_specs(data)
            if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                raise V3Error("invalid carried_specs")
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
    busy = held_rows(rows, specs, lanes) | readmitted_rows(root)
    # Only open rows are ready: an idea row has no Spec and never is.
    return [r for r in sorted(rows, key=lambda r: r["id"])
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
    carried = [specs[r["spec"]] for r in next_steps(rows, specs, identity)]
    if committed:
        for item in [spec, *carried]:
            result = git(root, "show", f"HEAD:{item.path}", check=False)
            if result.returncode or result.stdout != item.text.encode():
                raise V3Error(f"dispatch requires the committed Markdown spec: {item.path}")
    # The Specs this lane implements: its own and the next steps it carries.
    carried_specs = list(dict.fromkeys(item.path for item in [spec, *carried]))
    forbidden = ["contracts/**"]
    # registry.toml stays forbidden unless a carried Spec's Scope names it.
    if not any(re.search(r"(?<![\w./-])registry\.toml\b", sections(item.text).get("Scope", ""))
               for item in [spec, *carried]):
        forbidden.append("registry.toml")
    quote = lambda x: json.dumps(x, ensure_ascii=False)
    return (f"lane = {quote(lane)}\nrow_id = {quote(identity)}\nspec = {quote(spec.path)}\n"
            f"carried_specs = {quote(carried_specs)}\n"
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


def record_filing_rule() -> str:
    """Where the lane's writer files a premise it saw contradicted
    (docs/specs/worktree-records.md item 5)."""
    command = Path(__file__).resolve().parent / "new_decision.py"
    governance = Path(__file__).resolve().parents[1] / "harness/global/reference/governance-failures.md"
    return (f"File each premise you saw contradicted with `python3 {command} failure` run in your own "
            f"worktree, without a --root outside it, following {governance}, and commit the record with "
            "your work, a premise about "
            "agent-harness itself included. Commit a record written in the lane, never remove it, when a "
            "later round reports the worktree not clean; a committed record is never edited or deleted. "
            "Write a record only with the command, never by hand: it validates the body before it "
            "claims an id or writes, with the form checks and the rules for a record not yet on main, so a "
            "record it wrote passes the record checks the lane's common check runs.")


def worker_brief(root: Path, identity: str) -> str:
    rows, specs = load(root)
    spec = specs[spec_of(row_named(rows, identity))]
    brief = (f"Implement row {identity}. Its implementation instruction is {spec.path}, reproduced below.\n"
            "Read relevant code, decide unspecified technical details, implement, and report "
            "results with concise Execution notes. Do not create Design, Phase, review-plan or questionnaire "
            "deliverables. " + FOLLOW_UPS_NOT_LANE_WORK
            + " Only the owner decides landing. "
            + record_filing_rule() + " "
            "The controller writes TODO; record no decision of your own; acceptance success does not authorize "
            "landing.\n\n"
            + spec.text)
    for child in next_steps(rows, specs, identity):
        brief += (f"\n\nImplement next-step row {child['id']} in this same lane after its earlier row. "
                  f"Its Spec is {child['spec']}, reproduced below.\n\n" + specs[child["spec"]].text)
    return brief


def direct_next_steps(rows, specs, identity):
    # A held row, or one another session admitted, is not carried: it waits
    # for its parent to finish and then starts on its own once nothing
    # withholds it.
    session = next((r.get("session") for r in rows if r["id"] == identity), None)
    return sorted((r for r in rows if r["status"] == "open" and not r.get("hold")
                   and r.get("session", session) == session
                   and identity in r["depends_on"]
                   and parent_of(r, specs) == identity), key=lambda r: r["id"])


def next_steps(rows, specs, identity):
    """Breadth first, with each parent's direct steps ordered by row id."""
    result, pending, seen = [], [identity], {identity}
    for parent in pending:
        for row in direct_next_steps(rows, specs, parent):
            if row["id"] not in seen:
                seen.add(row["id"])
                result.append(row)
                pending.append(row["id"])
    return result


def carried_specs(contract: dict) -> list:
    """The Spec paths a lane implements. A contract written before
    `carried_specs` existed lists them among its `owned_paths`."""
    return contract.get("carried_specs", contract.get("owned_paths", []))


def carried_rows(rows, specs, identity, spec_paths):
    return [r for r in next_steps(rows, specs, identity) if r["spec"] in spec_paths]


def held_rows(rows, specs, lanes):
    """Rows an open lane implements: its own row and the next steps it carries."""
    held = {c["row_id"] for c in lanes if c["row_id"] is not None}
    for lane in lanes:
        held.update(r["id"] for r in carried_rows(rows, specs, lane["row_id"],
                                                  carried_specs(lane.get("contract", {}))))
    return held


def holding_lanes(rows, specs, lanes, identity):
    """The open lanes that hold a row, as held_rows counts them."""
    return [lane for lane in lanes
            if lane["row_id"] == identity
            or identity in {r["id"] for r in carried_rows(
                rows, specs, lane["row_id"], carried_specs(lane.get("contract", {})))}]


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


def lane_next_steps(root: Path, rows, specs, identity):
    """The next steps the row's open lane carries, or the whole chain without one.

    A late next step on main is not the running lane's work, so its
    Acceptance is not that lane's either (section 3.8)."""
    lane = next((c for c in active_contracts(root) if c["row_id"] == identity), None)
    if lane is None:
        return next_steps(rows, specs, identity)
    return carried_rows(rows, specs, identity, carried_specs(lane["contract"]))


def unfinished_dependencies(rows, chain):
    by_id = {r["id"]: r for r in rows}
    inside = {r["id"] for r in chain}
    return [(r["id"], dep) for r in chain for dep in r["depends_on"]
            if dep not in inside and by_id[dep]["status"] != "done"]


def next_step_issues(root: Path, identity: str, spec_paths):
    rows, specs = load(root)
    chain = next_steps(rows, specs, identity)
    blocked = {r for r, dep in unfinished_dependencies(rows, [
        next(r for r in rows if r["id"] == identity), *chain])}
    return [r for r in sorted(chain, key=lambda r: r["id"])
            if r["spec"] not in spec_paths or r["id"] in blocked]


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
    carried = [specs[r["spec"]] for r in carried_rows(rows, specs, row["id"],
                                                     carried_specs(current["contract"]))]
    lane_specs = [spec, *carried]
    if any(c["lane"] != lane and c["row_id"] == row["id"] for c in active):
        raise V3Error(f"row {row['id']} has more than one active lane")
    base, head = entry.get("base_commit"), f"refs/heads/lane/{lane}"
    if not isinstance(base, str) or not base:
        raise V3Error(f"lane {lane} records no base_commit")
    # Main merged into the lane is main's change, not the lane's: judge from
    # where the lane last joined main, when that is at or after its base.
    joined = git(root, "merge-base", head, main_ref(root), check=False)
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
        if name in {item.path for item in lane_specs}:
            old = git(root, "show", f"{judged_at if judged_at and name == spec.path else base}:{name}",
                      check=False)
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
        base = git(root, "merge-base", "HEAD", main_ref(root), check=False)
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
    rows, specs = load(root)
    # run_in_group owns the process group and child cleanup; acceptance has
    # no time limit (docs/specs/escalation.md item 9).
    details, ran = [], set()
    for item in [row, *lane_next_steps(root, rows, specs, row["id"])]:
        if (command := acceptance_command(root, item)) in ran:
            continue
        ran.add(command)
        completed = run_in_group(command, cwd=root)
        detail = (completed.stdout + completed.stderr).strip()
        if completed.returncode:
            return completed.returncode, f"{item['id']}: acceptance failed\n{detail}"
        if detail:
            details.append(f"{item['id']}: {detail}")
    return 0, "\n".join(details)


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
        chain = next_steps(rows, specs, identity)
        notes: dict[str, str] = {}
        if outcome == "DONE":
            unmet = unfinished_dependencies(rows, [row, *chain])
            if unmet:
                raise V3Error(f"unfinished dependencies: {unmet}")
            # Only rows whose Acceptance runs below become done (section 3.8).
            carried = lane_next_steps(root, rows, specs, identity)
            late = [r["id"] for r in chain if r not in carried]
            if late:
                raise V3Error(f"DONE cannot finish next steps {late} its lane does not carry; land CONTINUE")
            code, detail = run_acceptance(root, row)
            if code != 0:
                raise V3Error(f"acceptance failed: {detail}")
            row.update(status="done", reason=f"{marker} {note}")
            for child in chain:
                child.update(status="done", reason=(f"Reconciliation {revision} {child['id']} DONE: "
                             f"Next step of {identity}; {note}"))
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


def reply_scope(text: str) -> str:
    """Demote a reply's headings so they cannot collide with execution headings."""
    text = text.strip()
    headers, fence = scan_spec_headings(text)
    while headers:
        for _, start, _ in reversed(headers):
            text = text[:start] + "#" + text[start:]
        # Demoting Source text exposes the headings that follow.
        headers, fence = scan_spec_headings(text)
    # The copy in Scope ends before the opaque original reply.
    return text + "\n" + fence if fence else text


def execution_header(text: str) -> str:
    """Supply a Scope to a headerless reply while preserving the entire original reply."""
    # Leave authored execution headings visible to review. Admission validates
    # that these Specs have a nonempty Scope.
    if any(name in AUTHORED_HEADINGS for name, _, _ in header_positions(text)):
        return text
    return "## Scope\n\n" + reply_scope(text) + "\n\n## Source text\n\n" + text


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
    with locked_rows(root) as (rows, _, before):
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


def reopen(root: Path, identity: str, reason: str):
    """Make a dropped row that never held a Spec an idea row again, by one new
    state record written where a drop's is (docs/specs/keep-investigate.md
    item 12)."""
    main = records.main_checkout(Path(root))
    if Path(root).resolve() != main.resolve() and (Path(main) / records.POLICY_FILE).is_file():
        raise V3Error(f"{root} is not the main checkout {main}; reopen is written there, as a drop is")
    if not reason.strip():
        raise V3Error("reopening a row requires a reason")
    with locked_rows(root) as (rows, _, before):
        row = row_named(rows, identity)
        if row["status"] != "dropped":
            raise V3Error(f"{identity} is not dropped; it is {row['status']}")
        into = next((r["id"] for r in rows if identity in r.get("merged_from", [])), None)
        if into:
            raise V3Error(f"{identity} was merged into {into}")
        if row["spec"] is not None:
            raise V3Error(f"{identity} held a Spec; returning work needs another spec")
        if left := material_left(Path(main), identity):
            raise V3Error(f"the material of {identity} is still being removed: {left}")
        row.update(status=IDEA, reason="")
        row.pop("hold", None)
        publish(root, before, rows, notes={identity: f"Reopened: {' '.join(reason.split())}"})
        return row


def add_to_idea(root: Path, identity: str, summary: str) -> dict:
    """Add to an idea row what is to be kept of an investigation given up, as
    `merge` adds a summary: one more dated piece after the row's own text
    (docs/specs/keep-investigate.md item 12). The row keeps its id."""
    with locked_rows(root) as (rows, _, before):
        row = row_named(rows, identity)
        if row["status"] != IDEA:
            raise V3Error(f"{identity} is not an idea row; it is {row['status']}")
        day, text = idea_text(row)
        if summary in text:
            return row  # Added by an earlier run of the same removal.
        pieces = [text if DATE_PREFIX.match(text) else f"{day}: {text}",
                  summary if DATE_PREFIX.match(summary) else f"{datetime.now():%Y-%m-%d}: {summary}"]
        row.pop("owner_words", None)
        row.pop("owner_date", None)
        row.update(summary="\n\n".join(pieces), summary_date=day)
        written = publish(root, before, rows)
        try:
            commit_paths(root, written, f"Add to idea row {identity} what its investigation learned")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


def idea_text(row: dict) -> tuple[str, str]:
    """An idea row's (date, text): its summary, or, recorded before
    docs/specs/discard-words.md, its owner words."""
    return ((row["summary_date"], row["summary"]) if "summary" in row
            else (row["owner_date"], row["owner_words"]))


def dropped_in_main(root: Path) -> set[str]:
    """The rows the repository's main checkout reads as dropped. `drop` stores
    its record there, and a worktree at main's HEAD, where `idea` and `merge`
    run, still reads such a row as an idea row until the record is carried."""
    return {r["id"] for r in record_rows(records.main_checkout(root)) if r.get("status") == "dropped"}


def idea(root: Path, summary: str):
    """Record an idea row holding the session's summary of a topic; no Spec,
    never ready. Its admission follows the owner's go-ahead.

    Like an admission, it is committed on the branch the checkout names (the
    session's own branch, or the one `record_checkout` makes)."""
    if not summary.strip():
        raise V3Error("an idea row requires a nonempty --summary")
    with locked_rows(root) as (rows, _, before):
        dropped = dropped_in_main(root)
        same = next((r for r in rows if r["status"] == IDEA and r["id"] not in dropped
                     and idea_text(r)[1] == summary), None)
        if same is not None:
            return same
        identity = allocate_id(rows, root=root)
        row = dict(id=identity, spec=None, status=IDEA, depends_on=[], reason="",
                   summary=summary, summary_date=datetime.now().strftime("%Y-%m-%d"))
        written = publish(root, before, [*rows, row])
        try:
            commit_paths(root, written, f"Record idea row {identity}")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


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
    issues: list[str] = []
    found: dict[str, str] = {}
    for record in lane_records(root, issues):
        if not record.get("closed_at") and isinstance(record.get("row_id"), str):
            found.setdefault(record["row_id"], record["lane"])
    if issues:
        raise V3Error("; ".join(issues))
    return found


# A paragraph is cut to this many characters in the `ideas` listing.
IDEA_CUT = 150


def idea_listing(root: Path, only: list[str] = ()) -> list[dict]:
    """The idea rows, oldest first, as `ideas` prints them; writes nothing.

    Each paragraph of a text is cut to its first IDEA_CUT characters, unless
    `only` names the rows wanted, which are given whole."""
    rows, _ = load(root)
    ideas = {r["id"]: r for r in rows if r["status"] == IDEA}
    for identity in only:
        if identity not in ideas:
            raise V3Error(f"{identity} is not an idea row")
    investigations, lanes = investigations_by_row(root), lanes_by_row(root)
    listed = []
    for identity in sorted(set(only) or ideas):
        day, text = idea_text(ideas[identity])
        if not only:
            text = "\n\n".join(part if len(part) <= IDEA_CUT else part[:IDEA_CUT] + "…"
                               for part in text.split("\n\n"))
        listed.append(dict(id=identity, date=day, text=text, failures=ideas[identity].get("failures", []),
                           investigation=next(iter(investigations.get(identity, [])), None),
                           lane=lanes.get(identity)))
    return listed


# The date a merged piece, and a follow-up's path, put before a row's text.
DATE_PREFIX = re.compile(r"\d{4}-\d{2}-\d{2}: ")
FROM_PREFIX = re.compile(r"From docs/specs/[^\s,]+\.md(?:, docs/specs/[^\s,]+\.md)*(?:: |\.\n\n)")


def without_prefixes(text: str) -> str:
    """A row's text without the dates and `From` paths it begins with."""
    text = text.strip()
    while found := DATE_PREFIX.match(text) or FROM_PREFIX.match(text):
        text = text[found.end():].strip()
    return text


def refuse_taken_up(root: Path, identities: list[str]):
    """Refuse a merge of a row an investigation was started from, or an
    unclosed lane holds (docs/specs/row-queue.md item 3)."""
    investigations, lanes = investigations_by_row(root), lanes_by_row(root)
    found, ends = [], []
    for identity in identities:
        for name in investigations.get(identity, []):
            found.append(f"{identity} has investigation {name}")
        if identity in lanes:
            found.append(f"{identity} is held by unclosed lane {lanes[identity]}")
    if not found:
        return
    if any(i in investigations for i in identities):
        ends.append("Words for a running investigation go to its agent with `investigate.py tell`; "
                    "dropping the row ends the investigation when it is to be given up.")
    if any(i in lanes for i in identities):
        ends.append("Dropping the row ends the lane.")
    raise V3Error(f"not merged: {'; '.join(found)}. {' '.join(ends)} To keep the matter of a dropped row, "
                  "record its text again with `todo_v3.py idea` and merge its failures, which "
                  "`todo_v3.py failures` lists again, into that new row.")


def merge(root: Path, identities: list[str], summary: str | None = None, *, failures: list[str] = ()):
    """Gather idea rows, optionally failure records on main and the session's
    further summary, into one new idea row; each merged row becomes dropped
    (docs/specs/idea-merge.md, docs/specs/failure-merge.md).

    Each merged row gives one piece, the new summary one more, each placed by
    one date; a failure gives no piece. The summary is only what is added, and
    a row already taken up is not merged (docs/specs/row-queue.md item 3)."""
    order = list(dict.fromkeys(identities))
    given = list(dict.fromkeys(failures))
    if not order:
        raise V3Error("merge needs at least one --row; failures are gathered into idea rows")
    if summary is not None and not summary.strip():
        raise V3Error("--summary must be nonempty")
    if len(order) == 1 and summary is None and not given:
        raise V3Error("merging one row needs --summary or a --failure")
    if given:
        on_main = {r["id"] for r in main_failures(root)}
        absent = [f for f in given if f not in on_main]
        if absent:
            raise V3Error(f"{', '.join(absent)}: not a failure record committed on main")
    with locked_rows(root) as (rows, _, before):
        by_id = {r["id"]: r for r in rows}
        dropped = dropped_in_main(root)
        for identity in order:
            if identity not in by_id:
                raise V3Error(f"no row {identity}")
            if identity in dropped:
                raise V3Error(f"{identity} is dropped; a dropped row is not merged")
            if by_id[identity]["status"] != IDEA:
                raise V3Error(f"{identity} is not an idea row; a row holding a Spec is not merged")
        merged = [by_id[i] for i in order]
        refuse_taken_up(root, order)
        if summary is not None:
            for r in merged:
                held = without_prefixes(idea_text(r)[1])
                if held and held in summary:
                    raise V3Error(f"--summary holds the whole text of {r['id']}, which the merged row "
                                  "takes by itself; give only the addition")
        pieces = []
        for r in merged:
            day, text = idea_text(r)
            pieces.append((day, text if "merged_from" in r else f"{day}: {text}"))
        if summary is not None:
            today = datetime.now().strftime("%Y-%m-%d")
            pieces.append((today, summary if DATE_PREFIX.match(summary) else f"{today}: {summary}"))
        # sorted() is stable: equal dates keep --row order, the new summary last.
        pieces = sorted(pieces, key=lambda piece: piece[0])
        identity = allocate_id(rows, root=root)
        row = dict(id=identity, spec=None, status=IDEA, depends_on=[],
                   reason="", summary="\n\n".join(text for _, text in pieces),
                   summary_date=pieces[0][0], merged_from=order)
        named = list(dict.fromkeys([*given, *(f for r in merged for f in r.get("failures", []))]))
        if named:
            row["failures"] = named
        for old in merged:
            old.update(status="dropped", reason=f"Merged into {identity}")
        for other in rows:
            if other["status"] not in TERMINAL and any(d in order for d in other["depends_on"]):
                other["depends_on"] = list(dict.fromkeys(
                    identity if d in order else d for d in other["depends_on"]))
        written = publish(root, before, [*rows, row])
        try:
            commit_paths(root, written, f"Merge idea rows {', '.join(order)}"
                                        + (f" and failures {', '.join(given)}" if given else "")
                                        + f" into {identity}")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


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
    """The checkout an idea row, a merge, a discard, or a record
    `new_decision.py` writes is committed and landed from.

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
    head = git(root, "rev-parse", "HEAD").stdout.decode().strip()
    with tempfile.TemporaryDirectory(prefix="records-") as temporary:
        tree = Path(temporary) / "tree"
        git(root, "worktree", "add", "--quiet", "--detach", str(tree), head)
        try:
            yield tree
        finally:
            git(root, "worktree", "remove", "--force", str(tree))


def land_row(root: Path, tree: Path, kind: str = "idea") -> dict:
    """Land the record an `idea`, `merge` or `discard` (or `new_decision.py`,
    naming its `kind`) committed in `tree`, the checkout `record_checkout(root)` gave. In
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
    read this text and found nothing (docs/specs/keep-investigate.md item 8)."""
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


def admit(root: Path, path: str, *, basis: str, why: str, model="UNKNOWN",
          investigation=None, idea_row=None):
    """Register an owner-adopted Spec or readmit its existing row.

    `basis` is what the admission decision rests on: the owner's words that
    gave the go-ahead.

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
        target = next((r for r in record_rows(root) if r["id"] == idea_row), None)
        if target is None or target.get("status") != IDEA:
            raise V3Error(f"{idea_row} is not an idea row")
    original = file_text(root, path)
    # The default is prepared in memory; only the allocated id is published.
    if registered:
        prepared = execution_header(original)
    else:
        from investigate import render_spec
        prepared = render_spec(original, root, path, older=started_in_a_worktree(root, investigation))
        breaks = spec_form_breaks(prepared)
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
    with locked_rows(root) as (rows, specs, before):
        existing = next((r for r in rows if r["spec"] == path), None)
        parent = next_step_of(prepared)
        check_next_step(parent, rows, existing["id"] if existing else None)
        if parent and next(r for r in rows if r["id"] == parent)["status"] in TERMINAL:
            raise V3Error(f"next-step row {parent} is done or dropped")
        if existing:
            # An open lane's Spec/contract pair is not extended (section 5.4).
            # A done or dropped row is terminal (section 3.7); its Spec stays.
            if (parent or prepared != original or revised) and existing["status"] in TERMINAL:
                raise V3Error(f"{existing['id']} is terminal; returning work needs another spec")
            # The owner's readmission is the word for closing the lane that holds
            # the row: the readmission closes it, then a fresh lane opens from
            # main on the readmitted Spec. The lane is closed, not extended.
            holding = holding_lanes(rows, specs, active_contracts(root), existing["id"])
            closing = holding if parent or prepared != original or revised else []
            for lane in closing:
                close_for_readmission(root, lane["lane"], check=True)
            reopened = False
            if closing and (existing["status"] != "open" or "hold" in existing):
                existing.update(status="open", reason="")
                existing.pop("hold", None)
                reopened = True
            committed = git(root, "show", f"HEAD:{path}", check=False)
            previous_parent = (existing["next_step_of"] if "next_step_of" in existing
                               else next_step_of(committed.stdout.decode())
                               if not committed.returncode else None)
            linking = parent is not None and (parent not in existing["depends_on"]
                                              or parent != previous_parent)
            text = original
            if prepared != original or revised or linking:
                # Section 2.6: the reason for the readmission is recorded.
                note = (f"Linked as Next step of {parent} on readmission: " if linking
                        else "Readmitted: ") + " ".join(why.split())
                text = add_note(prepared, note)
            # Before any lane is closed or anything is written.
            scan_admission(root, text, why)
            if prepared != original or revised or linking or reopened or closing:
                if linking and parent not in existing["depends_on"]:
                    existing["depends_on"].append(parent)
                if linking:
                    # The readmitted Spec names the parent again.
                    existing.pop("next_step_of", None)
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
                    if linking or reopened:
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
        # the owner's words and its admitting session. The resident checks
        # the live peer's ancestry; inherited session variables cannot
        # attribute a new row to another conversation.
        try:
            from harness.supervisor.supervisor import caller_identity
            admitting = caller_identity()
        except (OSError, ValueError) as error:
            raise V3Error(f"cannot establish admitting session: {error}") from error
        require_completed_review(root, investigation, prepared)
        if not basis.strip():
            raise V3Error("a new row requires --investigation NAME with --words TEXT")
        idea = None
        if idea_row is not None:
            idea = next((r for r in rows if r["id"] == idea_row), None)
            if idea is None or idea["status"] != IDEA:
                raise V3Error(f"{idea_row} is not an idea row")
        # The row waits for the row `## Next step of` names, and no other.
        dependencies = [parent] if parent else []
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
            # The dependency already exists in the validated graph, so it
            # cannot reach this new row. Check before claiming an id or writing files.
            identity = allocate_id(rows, root=root)
            row = new_row(identity, path)
        else:
            # The idea row itself becomes open; validate_rows below refuses a
            # dependency that would now reach it.
            identity = idea["id"]
            row = dict(idea, spec=path, status="open", reason="")
        row["depends_on"] = dependencies
        # The adopting session, as for a new row: the controller starts an
        # assigned row only in its own session (section 3.2).
        row.pop("session", None)
        row.update(session=admitting["session"], runtime=admitting["runtime"])
        rows = [r for r in rows if r is not idea]
        # One idea row per `## Follow-ups` item, written with the admission.
        later = []
        for text in later_texts:
            later.append(dict(id=allocate_id([*rows, row, *later], root=root), spec=None, status=IDEA,
                              depends_on=[], reason="",
                              summary=text, summary_date=datetime.now().strftime("%Y-%m-%d")))
        validate_rows(root, [*rows, row, *later], {path: prepared})
        import new_decision
        directory = root / "docs/decisions/units"
        directory.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(spec.text.encode()).hexdigest()
        clean = lambda s: " ".join(s.splitlines())
        body = (f"- question: Which implementation specification did the owner adopt?\n"
                f"- choice: Adopt {path} as the implementation authority; SHA-256 {digest}.\n"
                f"- rejected:\n  - UNKNOWN: no rejected alternative was supplied.\n"
                f"- unknown-then: UNKNOWN: no further uncertainty was supplied with the owner's adoption.\n"
                f"- retrigger: The owner changes the adopted purpose or requirements.\n"
                f"- confirmation: `python3 scripts/todo_v3.py validate`\n"
                f"- provenance: date={datetime.now():%Y-%m-%d}; actor=owner; model={clean(model)}; "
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
            commit_paths(root, [*written, path, unit.relative_to(root).as_posix()],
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
                 "failures", "discard", "reconcile", "inputs", "acceptance", "reopen"):
        sub = subs.add_parser(name, add_help=False)
        sub.add_argument("--root", type=Path, default=Path.cwd())
        if name == "validate":
            sub.add_argument("--lane")
            sub.add_argument("--spec")
        if name in {"contract", "brief", "reconcile", "acceptance", "drop", "reopen"}:
            sub.add_argument("--row", required=True)
        if name in {"drop", "reopen"}:
            sub.add_argument("--reason", required=True)
        if name == "contract":
            sub.add_argument("--lane", required=True)
        if name == "admit":
            sub.add_argument("--spec")
            sub.add_argument("--investigation", metavar="NAME")
            # The owner's words that gave the go-ahead; required for a new
            # row, readmission needs none.
            sub.add_argument("--words", metavar="TEXT")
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
                spec = read_spec(root, args.spec)
                parent = next_step_of(spec.text)
                if parent:
                    rows, _ = load(root)
                    row = next((r for r in rows if r["spec"] == args.spec), None)
                    check_next_step(parent, rows, row["id"] if row else None)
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
            basis = ""
            if args.words is not None:
                if not args.investigation or not args.words.strip():
                    raise V3Error("--words needs --investigation NAME and the owner's words")
                basis = args.words
            why = args.why or spec_title(root, spec)
            print(json.dumps(admit(root, spec, basis=basis, why=why, model=args.model,
                                   investigation=args.investigation,
                                   idea_row=args.idea_row)))
        elif args.mode in ("idea", "merge"):
            # An idea row, the session's record of a topic, lands without the
            # owner's merge (land_records.py); `investigate.py start` reads it
            # from main.
            with record_checkout(root) as tree:
                row = (idea(tree, args.summary) if args.mode == "idea"
                       else merge(tree, args.row, args.summary, failures=args.failure))
                print(json.dumps(row, ensure_ascii=False))
                print(json.dumps(land_row(root, tree), ensure_ascii=False), file=sys.stderr)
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
        elif args.mode == "reopen":
            print(json.dumps(reopen(root, args.row, args.reason), ensure_ascii=False))
        elif args.mode == "reconcile":
            print(json.dumps(reconcile(root, args.row, args.outcome, args.commit, note=args.note)))
        elif args.mode == "inputs":
            print(json.dumps(owner_inputs(root), ensure_ascii=False))
        elif args.mode == "acceptance":
            rows, specs = load(root)
            row = row_named(rows, args.row)
            spec_of(row)
            for item in [row, *lane_next_steps(root, rows, specs, row["id"])]:
                issue = notes_only_issue(root, specs[item["spec"]])
                if issue:
                    raise V3Error(f"{item['id']}: {issue}")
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
