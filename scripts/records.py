#!/usr/bin/env python3
"""One file per record, never rewritten (docs/specs/local-main-pr-only.md item 2).

Every controller and session record is a new JSON file in a directory of its
own, in the form of `docs/decisions/units/`: its name is an id taken from the
clock, first claimed in the repository's common git directory (shared by
every worktree, as `scripts/new_decision.py` claims a unit id) and then
created with O_EXCL, stepping to the next free second when either is taken.
So two records written in different trees never share a name, and two
branches that each add records never conflict over them.

The row, human-input item, lane or failure (or, for a discard, the owner's
reason) a record belongs to is named by a
field inside the file, never by its name. No tool rewrites, moves or deletes
a record; `scripts/check_records.py` fails a change that does so to one
already on main. The record written last by the clock wins: a row's current
state is its state record with the greatest id.

    python3 scripts/records.py migrate [--root PATH]
    python3 scripts/records.py carry [--root PATH]

In the main checkout of a repository configured by `.agent-harness.json`, the
controller's records and contracts are written under `_dev/farm/records/`
(STORE), which git ignores, each at its repository path below it; readers
given the main checkout take the committed file when it exists and otherwise
the stored one (docs/specs/controller-no-main.md items 3 and 4). `carry`, run
in the main checkout, commits and lands the stored files the selected main does
not hold, except the input records of no lane, the records of a lane
still open, the `LANDED` items, the answers and withdrawals of one and those
that name no item (docs/specs/landed-path.md item 1): it copies them into a
worktree of its own at the main checkout's HEAD, commits them on a new branch
of its own there and lands them with
`scripts/land_records.py`, without the owner's merge. It prints each path
carried on stdout and the landing result on stderr
(docs/specs/hands-off.md item 6).

turns the old shared files (`docs/TODO.jsonl`, `docs/TODO.done.jsonl`,
`docs/human-input.jsonl`, `contracts/lanes.jsonl` and `failures.jsonl`) into
record files whose ids keep the order of the lines and sort before every
record written after the migration. It reads the old files and writes only
new files; removing the old files is the switch-over's, not this tool's.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402

# Where the main checkout of a repository configured by `.agent-harness.json`
# keeps the records and contracts the controller writes, uncommitted and
# ignored by git, each at its repository path below it
# (docs/specs/controller-no-main.md items 2 and 3).
STORE = "_dev/farm/records"
POLICY_FILE = ".agent-harness.json"

# Record kinds and the directory each lives in, relative to the repository.
ROWS = "docs/rows"
INPUT_ITEMS = "docs/human-input/items"
INPUT_ANSWERS = "docs/human-input/answers"
INPUT_WITHDRAWALS = "docs/human-input/withdrawals"
LANES_OPENED = "docs/lanes/opened"
LANES_CLOSED = "docs/lanes/closed"
FAILURE_RECORDS = "docs/failures/records"
# No tool writes or reads these two any more; they stay record directories,
# so their files are never rewritten or deleted, until they are removed
# together with their files (docs/specs/failure-merge.md, Non-goals).
FAILURE_STATUS = "docs/failures/status"
FAILURE_EVENTS = "docs/failures/events"
# One file per discard: the failure ids the owner said are not worth
# investigating, the owner's words as the reason, and the day it was written
# (docs/specs/october-failures.md item 1).
FAILURE_DISCARDS = "docs/failures/discarded"
# Directories whose files are named by a clock id. Failure records are named
# by their failure id, which new_decision.py takes from the clock itself.
CLOCK_DIRS = (ROWS, INPUT_ITEMS, INPUT_ANSWERS, INPUT_WITHDRAWALS, LANES_OPENED, LANES_CLOSED,
              FAILURE_STATUS, FAILURE_EVENTS, FAILURE_DISCARDS)
ALL_DIRS = (*CLOCK_DIRS, FAILURE_RECORDS)
# The kinds the controller and the tools it runs write in the main checkout,
# which go under STORE there (controller-no-main item 3).
STORED_DIRS = (ROWS, INPUT_ITEMS, INPUT_ANSWERS, INPUT_WITHDRAWALS, LANES_OPENED, LANES_CLOSED)
CONTRACTS = "contracts"
# A clock id, or a migrated one: the migration's second plus the line's place.
ID_RE = re.compile(r"\d{8}-\d{6}(?:-\d{5})?\Z")
FAILURE_ID_RE = re.compile(r"f-[a-z0-9]+-\d{8}-\d{3,}\Z")
# A row id: the clock id of a row made before docs/specs/idea-flex.md, or 32
# random hexadecimal digits.
ROW_ID = r"t-ah-(?:\d{8}-\d{6}|[0-9a-f]{32})"
# The reason of a row `merge` or `split` ended names the rows that took its place.
ENDED_RE = re.compile(rf"(?:(Merged) into ({ROW_ID})|(Split) into ({ROW_ID}(?:, {ROW_ID})*))\Z")
# The note of a run that is storing row records, in the common git directory.
ROW_NOTE = "agent-harness-row-note.json"
# Concurrent writers need one or two steps; the bound fails loudly instead of
# spinning on a directory full of future-dated ids (new_decision.MAX_STEPS).
MAX_STEPS = 120

# The old shared files this storage replaces. Nothing reads them but migrate.
OLD_QUEUE = "docs/TODO.jsonl"
OLD_DONE = "docs/TODO.done.jsonl"
OLD_INPUTS = "docs/human-input.jsonl"
OLD_LANES = "contracts/lanes.jsonl"
OLD_FAILURES = "docs/failures/failures.jsonl"
# Fields an answer or withdrawal of a human-input item set on its old line.
ANSWER_FIELDS = ("answer", "closed_at", "withdrawn", "owner_words", "answered_at")
WITHDRAWAL_FIELDS = ("withdrawn", "owner_words", "closed_at")
LANE_CLOSE_FIELDS = ("closed_at", "abandoned")
# A failure record is its six original fields and nothing else.
FAILURE_FIELDS = ("id", "premise", "source", "broke", "decision", "provenance")


class RecordError(ValueError):
    pass


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=env)


# The common git directory of each checkout this process asked git about.
_common_dirs: dict[tuple, Path] = {}


def common_dir(root: Path) -> Path | None:
    """The common git directory of `root`, or None outside git. One run asks
    for it many times, so git is asked once for each `.git` found at a root."""
    try:
        held = os.stat(Path(root) / ".git")
        key = (os.path.abspath(root), held.st_dev, held.st_ino)
    except OSError:
        key = None
    if key in _common_dirs:
        return _common_dirs[key]
    done = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if done.returncode or not done.stdout.strip():
        return None
    found = Path(done.stdout.strip())
    if key is not None:
        _common_dirs[key] = found
    return found


def main_checkout(root: Path) -> Path:
    """The repository's main working tree, where the controller writes.

    Outside git, or in a repository without one (bare), the tree given.
    """
    common = common_dir(root)
    if common is not None and common.name == ".git" and common.parent.is_dir():
        return common.parent
    return root


def is_main_checkout(root: Path) -> bool:
    """Whether `root` is a repository's main working tree
    (`main_checkout(root)` is that root): a linked worktree's `.git` is a file."""
    return (Path(root) / ".git").is_dir()


def stores(root: Path) -> bool:
    """Whether records written at `root` go under STORE: `root` is the main
    checkout of a repository configured by `.agent-harness.json`."""
    return is_main_checkout(root) and (Path(root) / POLICY_FILE).is_file()


def target(root: Path, rel: str) -> Path:
    """Where a record or contract at repository path `rel` is written at `root`."""
    root = Path(root)
    return root / STORE / rel if stores(root) else root / rel


def locate(root: Path, rel: str) -> Path:
    """Where a record or contract at repository path `rel` is read from at `root`.

    At the main checkout, the committed file when it exists, otherwise the
    same path under STORE (controller-no-main item 4); any other root is read
    from that tree alone. The path returned may not exist.
    """
    root = Path(root)
    here = root / rel
    if here.exists() or not is_main_checkout(root):
        return here
    stored = root / STORE / rel
    return stored if stored.exists() else here


def has_dir(root: Path, directory: str) -> bool:
    root = Path(root)
    return (root / directory).is_dir() or (is_main_checkout(root) and (root / STORE / directory).is_dir())


def files(root: Path, directory: str, pattern: str = "*.json") -> list[Path]:
    """The files of a record directory at `root`, in name order.

    At the main checkout, the union of the committed directory and the same
    directory under STORE; a name present in both is read once, from the
    committed file (item 4).
    """
    root = Path(root)
    found: dict[str, Path] = {}
    places = [root / directory]
    if is_main_checkout(root):
        places.append(root / STORE / directory)
    for place in places:
        if place.is_dir():
            for each in place.glob(pattern):
                found.setdefault(each.name, each)
    return [found[name] for name in sorted(found, key=lambda n: Path(n).stem)]


def repo_path(root: Path, found: Path) -> str:
    """The repository path of a file found at `root`, without the STORE prefix."""
    rel = Path(found).relative_to(Path(root)).as_posix()
    return rel[len(STORE) + 1:] if rel.startswith(STORE + "/") else rel


def claim_dir(root: Path, directory: str) -> Path | None:
    common = common_dir(root)
    if common is None:
        return None
    claims = common / "record-ids" / directory.replace("/", "-")
    claims.mkdir(parents=True, exist_ok=True)
    return claims


def _create(path: Path, text: str) -> bool:
    """Create `path` with its whole text: the text is written and synced in
    `<name>.tmp` beside it, which `os.link` then links to `path` (it fails on an
    existing name as an exclusive create does), and the temporary name is
    removed, so a reader never reads a record file before its text is written.
    An existing name of either kind returns False. A temporary name left by a
    writer killed in between stays; no reader takes it (`files` takes `*.json`)."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        handle = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except OSError as error:
        if error.errno != errno.EEXIST:
            raise
        return False
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.link(temporary, path)
    except OSError as error:
        os.unlink(temporary)
        if error.errno != errno.EEXIST:
            raise
        return False
    os.unlink(temporary)
    return True


def _claim(claims: Path | None, name: str) -> bool:
    if claims is None:
        return True
    # A name already taken is passed over without a write, so a run writes as
    # often whatever was recorded in the same second; the create decides a race.
    if (claims / name).exists():
        return False
    try:
        os.close(os.open(claims / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
    except OSError as error:
        if error.errno != errno.EEXIST:
            raise
        return False
    return True


def dump(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def write(root: Path, directory: str, record: dict, *, now: datetime | None = None) -> Path:
    """Write one record under the first free clock id from `now`; return its path."""
    if directory not in CLOCK_DIRS:
        raise RecordError(f"{directory} is not a clock-named record directory")
    # At a configured main checkout the controller's kinds go under STORE;
    # the claim stays in the common git directory, so ids never collide.
    folder = target(root, directory) if directory in STORED_DIRS else Path(root) / directory
    folder.mkdir(parents=True, exist_ok=True)
    claims = claim_dir(root, directory)
    start = now or datetime.now()
    text = dump(record)
    for step in range(MAX_STEPS):
        identity = f"{start + timedelta(seconds=step):%Y%m%d-%H%M%S}"
        if not _claim(claims, identity):
            continue
        path = folder / f"{identity}.json"
        if _create(path, text):
            return path
    raise RecordError(f"no free record id in {directory} within {MAX_STEPS}s of {start:%Y-%m-%d %H:%M:%S}")


def write_named(root: Path, directory: str, name: str, record: dict) -> Path:
    """Write a record whose name its writer already claimed (a failure id)."""
    target = root / directory
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{name}.json"
    if not _create(path, dump(record)):
        raise RecordError(f"{path} already exists, and a record is never rewritten")
    return path


def record_id(path: Path) -> str:
    return path.stem


def read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise RecordError(f"{path}: {error}") from error
    if not isinstance(value, dict):
        raise RecordError(f"{path}: a record is a JSON object")
    return value


def listing(root: Path, directory: str) -> list[tuple[str, dict]]:
    """Every record of a directory as (id, record), in id order."""
    return [(each.stem, read(each)) for each in files(root, directory)]


# --- rows -------------------------------------------------------------------

def row_files(root: Path, *others: Path) -> list[Path]:
    """The state record files of `root` and `others` together, oldest first; a
    file that several hold is taken once, from the first of them."""
    found: dict[str, Path] = {}
    for place in (root, *others):
        for each in files(place, ROWS):
            found.setdefault(each.name, each)
    return [found[name] for name in sorted(found, key=lambda n: Path(n).stem)]


def row_states(root: Path, *others: Path) -> dict[str, list[tuple[str, dict]]]:
    """Each row's state records, oldest first, keyed by row id, in the order of
    each row's first record."""
    states: dict[str, list[tuple[str, dict]]] = {}
    for path in row_files(root, *others):
        record = read(path)
        row = record.get("id")
        if not isinstance(row, str):
            raise RecordError(f"{ROWS}/{path.name} names no row")
        states.setdefault(row, []).append((path.stem, record))
    return states


def current_rows(root: Path, *others: Path) -> list[dict]:
    """Every row as its latest state record holds it, in the order of each
    row's first record, read as `as_read` reads a record written before
    docs/specs/row-queue.md. With `others`, their records count as `root`'s."""
    latest = {row: states[-1][1] for row, states in row_states(root, *others).items()}
    return [as_read(record, latest) for record in latest.values()]


def ended_into(record: dict) -> tuple[str, list[str]] | None:
    """("Merged" or "Split", the rows that took its place) of a row `merge` or
    `split` ended, or None."""
    reason = record.get("reason")
    if record.get("status") != "dropped" or not isinstance(reason, str):
        return None
    found = ENDED_RE.match(reason)
    if found is None:
        return None
    return found.group(1) or found.group(3), (found.group(2) or found.group(4)).split(", ")


def as_read(record: dict, latest: dict[str, dict]) -> dict:
    """A row's latest record as it is read; no record is rewritten.

    Its priority `p` is ignored and status `after` is `idea`. An idea row
    depends on no row: the paths of the Specs of the rows its `depends_on`
    names are put before its text instead, on a first paragraph of their own
    for a merged row, whose paragraphs no record pairs with the paths."""
    row = {key: value for key, value in record.items() if key != "p"}
    if row.get("status") == "after":
        row["status"] = "idea"
    depends = row.get("depends_on")
    if row.get("status") != "idea" or not isinstance(depends, list) or not depends:
        return row
    row["depends_on"] = []
    specs = [latest.get(each, {}).get("spec") for each in depends if isinstance(each, str)]
    paths = ", ".join(spec for spec in specs if spec)
    field = "summary" if "summary" in row else "owner_words"
    if paths and isinstance(row.get(field), str):
        row[field] = (f"From {paths}.\n\n" if "merged_from" in row else f"From {paths}: ") + row[field]
    return row


# --- the note of a run that stores row records --------------------------------


def row_note(root: Path) -> Path | None:
    common = common_dir(root)
    return None if common is None else common / ROW_NOTE


def replace_whole(path: Path, content: str | bytes) -> None:
    """Write a file so that it appears complete or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content.encode("utf-8") if isinstance(content, str) else content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        # Only the temporary file this call created is its own to remove.
        if temporary.exists():
            temporary.unlink()


def write_row_note(root: Path, entries: list[tuple[str, str]]) -> None:
    """Note the (name, content) of each row record about to be stored, in the
    order they are stored (docs/specs/idea-flex.md item 7, row T16)."""
    path = row_note(root)
    if path.exists():
        raise RecordError(f"{path} already exists")
    replace_whole(path, dump({"records": [dict(name=n, content=c) for n, c in entries]}))


def complete_row_note(root: Path) -> None:
    """Store what a note names and the main checkout lacks, then remove the
    note (rows T19 and T20); nothing without a note. The caller holds the main
    checkout's queue lock."""
    main = main_checkout(Path(root))
    path = row_note(main)
    if path is None:
        return
    try:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        for entry in json.loads(text)["records"]:
            name = entry["name"]
            if Path(name).name != name:
                raise ValueError(f"{name!r} is not a record name")
            rel = f"{ROWS}/{name}"
            if not locate(main, rel).exists():
                replace_whole(target(main, rel), entry["content"])
        path.unlink()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RecordError(f"row records are not all stored, with nothing else done until the next completing run "
                          f"tries again: note {path}: {error}") from error


# --- human input --------------------------------------------------------------

def input_items(root: Path) -> list[dict]:
    """Every human-input item with its status derived from which records exist.

    An item is answered when an answer record names it, withdrawn when a
    withdrawal does, and pending otherwise; an item that kept another status
    from its migrated line keeps it. The answer's or withdrawal's fields are
    merged in, so a reader sees the item as the old line held it.
    """
    answers = {r.get("input"): r for _, r in listing(root, INPUT_ANSWERS)}
    withdrawals = {r.get("input"): r for _, r in listing(root, INPUT_WITHDRAWALS)}
    items = []
    for _, record in listing(root, INPUT_ITEMS):
        item = dict(record)
        identity = item.get("id")
        if identity in answers:
            item.update({k: v for k, v in answers[identity].items() if k != "input"}, status="answered")
        elif identity in withdrawals:
            item.update({k: v for k, v in withdrawals[identity].items() if k != "input"}, status="withdrawn")
        else:
            item.setdefault("status", "pending")
        items.append(item)
    return items


# --- lanes ----------------------------------------------------------------------

def lanes(root: Path) -> list[dict]:
    """Every lane's open record, with its close record's fields when closed."""
    closed: dict[str, dict] = {}
    for _, record in listing(root, LANES_CLOSED):
        closed.setdefault(record.get("lane"), record)
    out = []
    for _, record in listing(root, LANES_OPENED):
        lane = dict(record)
        if lane.get("lane") in closed:
            lane.update({k: v for k, v in closed[lane["lane"]].items() if k != "lane"})
        out.append(lane)
    return out


def lane_open_record(root: Path, lane: str) -> Path | None:
    """The newest open record of a lane, or None."""
    found = None
    for each in files(root, LANES_OPENED):
        if read(each).get("lane") == lane:
            found = each
    return found


# --- carry ----------------------------------------------------------------------

INPUT_DIRS = (INPUT_ITEMS, INPUT_ANSWERS, INPUT_WITHDRAWALS)


def _carried_lane(rel: str, record: dict | None, item_lanes: dict) -> str | None:
    """The lane a stored file belongs to, or None for one of no lane."""
    if rel.startswith(CONTRACTS + "/"):
        return Path(rel).stem
    directory = rel.rsplit("/", 1)[0]
    if directory in (LANES_OPENED, LANES_CLOSED, INPUT_ITEMS):
        return (record or {}).get("lane")
    if directory in (INPUT_ANSWERS, INPUT_WITHDRAWALS):
        return item_lanes.get((record or {}).get("input"))
    return None


def carry_plan(main: Path, base: str, held: set[str]) -> list[str]:
    """The repository paths under STORE `carry` commits and lands
    (controller-no-main item 6), given the paths the selected main holds."""
    store = main / STORE
    if not store.is_dir():
        return []
    candidates = sorted(p for p in (store / CONTRACTS).glob("*.toml")) if (store / CONTRACTS).is_dir() else []
    for directory in ALL_DIRS:
        if (store / directory).is_dir():
            candidates += sorted((store / directory).glob("*.json"))
    def selected_records(directory):
        """(held by the selected main, record) for each record of `directory`."""
        paths = {rel for rel in held if rel.rsplit("/", 1)[0] == directory and rel.endswith(".json")}
        for rel in sorted(paths):
            shown = _git(main, "show", f"{base}:{rel}")
            if shown.returncode:
                raise RecordError(shown.stderr.strip())
            yield True, json.loads(shown.stdout)
        for path in sorted((store / directory).glob("*.json")):
            if repo_path(main, path) not in paths:
                yield False, read(path)

    items = list(selected_records(INPUT_ITEMS))
    item_lanes = {r.get("id"): r.get("lane") for _, r in items}
    # The `LANDED` items only the store holds. Such an item is never carried
    # (docs/specs/landed-path.md item 1); neither is a record that answers or
    # withdraws one of them, or one that names no item.
    stored_landed = ({r.get("id") for on_main, r in items if not on_main and r.get("type") == "LANDED"}
                     - {r.get("id") for on_main, r in items if on_main})
    # Open: an open record and no close record.
    closed = {r.get("lane") for _, r in selected_records(LANES_CLOSED)}
    open_lanes = {r.get("lane") for _, r in selected_records(LANES_OPENED)} - closed
    out = []
    for found in candidates:
        rel = repo_path(main, found)
        if rel in held:
            continue
        record = None if rel.endswith(".toml") else read(found)
        lane = _carried_lane(rel, record, item_lanes)
        directory = rel.rsplit("/", 1)[0]
        if directory == INPUT_ITEMS and record.get("type") == "LANDED":
            continue  # stays in the store (landed-path item 1)
        if directory in (INPUT_ANSWERS, INPUT_WITHDRAWALS):
            named = record.get("input")
            if not isinstance(named, str) or named not in item_lanes or named in stored_landed:
                continue  # names no item, or a `LANDED` one only the store holds (landed-path item 1)
        if directory in INPUT_DIRS and not lane:
            continue  # of no lane: left uncommitted (item 5)
        if lane and lane in open_lanes:
            continue  # the open lane's PR carries it
        out.append(rel)
    return out


def carry(root: Path) -> tuple[list[str], dict]:
    """Commit and land the stored records `carry_plan` names: copied into a
    worktree of its own at the main checkout's HEAD (`record_checkout` of
    `scripts/todo_v3.py`), committed on a new branch of its own there and
    landed with `scripts/land_records.py` (docs/specs/hands-off.md item 6).
    Returns the paths carried and the landing result."""
    import repo_policy
    import todo_v3
    main = main_checkout(Path(root))
    config = repo_policy.settings(main, required=True)
    try:
        base = repo_policy.selected_main(main, config)
    except repo_policy.PolicyError as exc:
        raise RecordError(str(exc)) from exc
    listed = _git(main, "ls-tree", "-r", "-z", "--name-only", base, "--", CONTRACTS, *ALL_DIRS)
    if listed.returncode:
        raise RecordError(listed.stderr.strip())
    held = {p for p in listed.stdout.split("\0") if p}
    plan = carry_plan(main, base, held)
    if not plan:
        return [], dict(landed=False, reason="selected main holds every stored record carry names")
    with todo_v3.record_checkout(main) as tree:
        for rel in plan:
            dest = tree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((main / STORE / rel).read_bytes())
        todo_v3.commit_paths(tree, plan, f"Carry {len(plan)} stored records")
        landing = todo_v3.land_row(main, tree, "carry")
    return plan, landing


# --- migration ------------------------------------------------------------------

def _lines(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise RecordError(f"{path} line {number} is not an object")
        out.append(value)
    return out


def migration_plan(root: Path) -> list[tuple[str, str | None, dict]]:
    """(directory, name or None for a clock id, record) for every old line, in order."""
    plan: list[tuple[str, str | None, dict]] = []
    for name in (OLD_DONE, OLD_QUEUE):
        for row in _lines(root / name):
            plan.append((ROWS, None, row))
    for line in _lines(root / OLD_INPUTS):
        status = line.get("status")
        item = {k: v for k, v in line.items() if k != "status"}
        if status == "answered":
            moved = {k: item.pop(k) for k in ANSWER_FIELDS if k in item}
            plan.append((INPUT_ITEMS, None, item))
            plan.append((INPUT_ANSWERS, None, {"input": line["id"], **moved}))
        elif status == "withdrawn":
            moved = {k: item.pop(k) for k in WITHDRAWAL_FIELDS if k in item}
            plan.append((INPUT_ITEMS, None, item))
            plan.append((INPUT_WITHDRAWALS, None, {"input": line["id"], **moved}))
        else:
            if status not in (None, "pending"):
                item["status"] = status
            plan.append((INPUT_ITEMS, None, item))
    for line in _lines(root / OLD_LANES):
        opened = {k: v for k, v in line.items() if k not in LANE_CLOSE_FIELDS}
        plan.append((LANES_OPENED, None, opened))
        if "closed_at" in line:
            plan.append((LANES_CLOSED, None, {"lane": line["lane"],
                                              **{k: line[k] for k in LANE_CLOSE_FIELDS if k in line}}))
    # Failure records only: no status, link or event is written.
    for line in _lines(root / OLD_FAILURES):
        plan.append((FAILURE_RECORDS, line["id"], {k: line[k] for k in FAILURE_FIELDS if k in line}))
    return plan


def migrate(root: Path, *, now: datetime | None = None) -> dict[str, int]:
    """Write every old line as record files; refuse when records already exist.

    One clock second is claimed for the whole migration and each file takes
    it plus its place in the plan, so the files keep the lines' order, never
    share a name, and sort before every record written after it.
    """
    for directory in ALL_DIRS:
        if (root / directory).is_dir() and any((root / directory).glob("*.json")):
            raise RecordError(f"{directory} already holds records, and the migration writes into empty directories only")
    plan = migration_plan(root)
    start = now or datetime.now()
    claims = [claim_dir(root, d) for d in CLOCK_DIRS]
    for step in range(MAX_STEPS):
        stamp = f"{start + timedelta(seconds=step):%Y%m%d-%H%M%S}"
        if all(_claim(c, stamp) for c in claims):
            break
    else:
        raise RecordError("no free migration second")
    counts: dict[str, int] = {}
    for number, (directory, name, record) in enumerate(plan, 1):
        if name is None:
            target = root / directory
            target.mkdir(parents=True, exist_ok=True)
            path = target / f"{stamp}-{number:05d}.json"
            if not _create(path, dump(record)):
                raise RecordError(f"{path} already exists")
        else:
            write_named(root, directory, name, record)
        counts[directory] = counts.get(directory, 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    migration = sub.add_parser("migrate")
    migration.add_argument("--root", type=Path, default=Path.cwd())
    carrying = sub.add_parser("carry", help="commit and land the stored records main does not hold")
    carrying.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if args.mode == "carry":
        try:
            copied, landing = carry(args.root.resolve())
        except (RecordError, OSError, ValueError) as error:
            print(f"records: {error}", file=sys.stderr)
            return 1
        for rel in copied:
            print(rel, flush=True)
        print(json.dumps(landing, ensure_ascii=False), file=sys.stderr)
        return 0
    try:
        counts = migrate(args.root.resolve())
    except (RecordError, OSError, ValueError) as error:
        print(f"records: {error}", file=sys.stderr)
        return 1
    for directory, count in counts.items():
        print(f"MIGRATED {count} {directory}")
    return 0


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
