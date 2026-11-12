#!/usr/bin/env python3
"""Where a lane's contract hash is anchored, and whether the lane is closed.

The hash cannot live in the contract, because then it is compared against
itself: narrow forbidden_paths, recompute, pass. It lives in the lane's open record,
one file under `docs/lanes/opened/` (scripts/records.py), which open_lane.py
writes in the main checkout and commits on the lane branch, so the lane's PR
carries it (docs/specs/local-main-pr-only.md item 4). In a repository
configured by `.agent-harness.json` the main checkout keeps it under
`_dev/farm/records/`, which git ignores (docs/specs/controller-no-main.md). This
detects a rewrite; it does not prevent one.

A lane name is registered once: a second open record for the same name would
let a new hash quietly replace the anchor. A lane is closed when its close
record exists, one more file under `docs/lanes/closed/`; nothing is rewritten,
so two lanes never conflict over the registry.

Readers take the records from the main checkout, committed or kept under
`_dev/farm/records/` (`records.files`), so an open lane is seen before its PR
merges (item 5).
"""
from __future__ import annotations

import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import records  # noqa: E402

# Relative to the repository the farm acts on (`--repo`), never to the farm's
# own code: the code is installed once and every repository holds its own data
# (d-ah-20261015-132529).
REGISTRY = Path(records.LANES_OPENED)

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")
# Absent on every row written before 2026-10-01, and absent on an open lane, so
# it cannot join FIELDS: `read` refuses a row missing any of those.
OPTIONAL_FIELDS = ("closed_at", "row_id", "spec", "admitted")


def store_path(path) -> str:
    """A worktree path as the registry stores it: under `~` when it is under home.

    The registry is committed when a lane opens, so an absolute home path in it
    is a home path in the repository's history. leak-check refuses that, and it
    is right to: the file is shared, the home directory is not. Every entry
    written before this function existed is already in the `~` form; one row
    was written with an absolute path after open_lane started
    calling Path.resolve(), which is what made the inconsistency visible.

    Resolution still happens at the call site. Only the spelling is contracted,
    and only when the path really is under home -- a worktree elsewhere is
    stored as it is.
    """
    text = str(path)
    home = os.path.expanduser("~")
    if text == home:
        return "~"
    if text.startswith(home + os.sep):
        return "~" + text[len(home):]
    return text


def registry_path(repo: Path) -> Path:
    """The tree whose lane records answer for the repository at `repo`: its
    main checkout, where the records are written."""
    return records.main_checkout(Path(repo))


def worktree_path(entry) -> Path:
    """The entry's worktree as a path that can be opened.

    Readers must go through this. `Path(entry.worktree)` on a stored `~/...`
    is a relative path whose first component is literally `~`, so the checks
    built on it (is this a git worktree, is a live process inside it) silently
    answer no for every entry in the file.
    """
    return Path(os.path.expanduser(entry.worktree))


class RegistryError(ValueError):
    """The registry cannot answer for this lane."""


@dataclass(frozen=True)
class LaneEntry:
    lane: str
    worktree: str
    contract: str
    contract_sha256: str
    base_commit: str
    opened_at: str
    closed_at: str = ""
    row_id: str = ""
    spec: str = ""
    # A branch lane's admission commit: the lane opened from its
    # investigation's branch (docs/specs/branch-lanes.md item 4).
    admitted: str = ""

    @property
    def is_open(self) -> bool:
        return not self.closed_at


def read(path: Path) -> list[LaneEntry]:
    """Every lane of the records under `path`, a tree (see registry_path)."""
    path = Path(path)
    if not records.has_dir(path, records.LANES_OPENED):
        raise RegistryError(f"no lane records at {path / records.LANES_OPENED}")
    out: list[LaneEntry] = []
    try:
        found = records.lanes(path)
    except records.RecordError as exc:
        raise RegistryError(str(exc)) from exc
    for row in found:
        missing = [f for f in FIELDS if f not in row]
        if missing:
            raise RegistryError(f"lane record {row.get('lane')!r}: missing {', '.join(missing)}")
        values = {f: str(row[f]) for f in FIELDS}
        values.update({f: str(row[f]) for f in OPTIONAL_FIELDS if f in row})
        out.append(LaneEntry(**values))
    return out


def open_lanes(path: Path) -> list[LaneEntry]:
    return [entry for entry in read(path) if entry.is_open]


def find(path: Path, lane: str) -> LaneEntry:
    for entry in read(path):
        if entry.lane == lane:
            return entry
    raise RegistryError(f"lane {lane!r} is not in {path}; open it before integrating")


def append(path: Path, entry: LaneEntry) -> Path:
    """Write the lane's open record under `path`; returns the record file."""
    path = Path(path)
    existing = read(path) if records.has_dir(path, records.LANES_OPENED) else []
    if any(e.lane == entry.lane for e in existing):
        raise RegistryError(
            f"lane {entry.lane!r} is already registered; a second registration "
            "would replace the anchor its contract is checked against")
    row = {k: v for k, v in asdict(entry).items() if (v or k in FIELDS) and k != "closed_at"}
    return records.write(path, records.LANES_OPENED, row)


def close(path: Path, lane: str, when: str, **extra) -> Path:
    """Write the lane's close record under `path`; returns the record file.

    Refuses a lane that is not registered and one that is already closed: a
    second close would hide when the worktree stopped being live.
    """
    for entry in read(path):
        if entry.lane != lane:
            continue
        if entry.closed_at:
            raise RegistryError(
                f"lane {lane!r} was already closed at {entry.closed_at}")
        return records.write(Path(path), records.LANES_CLOSED, {"lane": lane, "closed_at": when, **extra})
    raise RegistryError(f"lane {lane!r} is not in {path}")
