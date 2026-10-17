#!/usr/bin/env python3
"""Where a lane's contract hash is anchored.

The hash cannot live in the contract, because then it is compared against
itself: widen owned_paths, recompute, pass. It lives in the target
repository's `contracts/lanes.jsonl` (REGISTRY), beside the contracts it
anchors, in a file open_lane.py commits when the lane opens, so changing it
after the fact is a commit that `git log -p contracts/lanes.jsonl` shows. This
detects a rewrite; it does not prevent one. Prevention would need an identity the lane does not have,
which is a larger change than this stage.

Append-only on purpose: a lane name is registered once. Allowing a second
registration of the same name would let a new hash quietly replace the anchor.

Closing is the one write that is not an append, and it adds a key rather than
replacing one. A lane closes by gaining `closed_at`; `contract_sha256` and
`base_commit` are untouched, so the anchor this file exists to hold is exactly
as unchanged as it is by any other commit, and `git log -p` shows the edit the
same way it shows an append. The alternative, appending a second row for the
same lane, is the thing `append` refuses: `find` returns the first match, so a
close row would either be invisible or would shadow the anchor, which is worse
than editing a key the anchor does not depend on.

Until 2026-10-01 there was no close at all. Every lane ever opened read as open,
so a worktree left behind after its work had landed was indistinguishable from
one still being written in, and the only way to tell was to run `git log
main..HEAD` inside it (d-ah-20261001-225937).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

# Relative to the repository the farm acts on (`--repo`), never to the farm's
# own code: the code is installed once and every repository holds its own data
# (d-ah-20261015-132529).
REGISTRY = Path("contracts") / "lanes.jsonl"

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")
# Absent on every row written before 2026-10-01, and absent on an open lane, so
# it cannot join FIELDS: `read` refuses a row missing any of those.
OPTIONAL_FIELDS = ("closed_at", "row_id", "spec")


def store_path(path) -> str:
    """A worktree path as the registry stores it: under `~` when it is under home.

    The registry is committed when a lane opens, so an absolute home path in it
    is a home path in the repository's history. leak-check refuses that, and it
    is right to: the file is shared, the home directory is not. Every entry
    written before this function existed is already in the `~` form; one row
    (lane grok-ops-1) was written with an absolute path after open_lane started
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
    """The lane registry of the repository at `repo`."""
    return repo / REGISTRY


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

    @property
    def is_open(self) -> bool:
        return not self.closed_at


def read(path: Path) -> list[LaneEntry]:
    if not path.is_file():
        raise RegistryError(f"no registry at {path}")
    out: list[LaneEntry] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RegistryError(f"{path}:{lineno}: not json: {exc}") from exc
            missing = [f for f in FIELDS if f not in row]
            if missing:
                raise RegistryError(f"{path}:{lineno}: missing {', '.join(missing)}")
            values = {f: str(row[f]) for f in FIELDS}
            values.update({f: str(row[f]) for f in OPTIONAL_FIELDS if f in row})
            out.append(LaneEntry(**values))
    return out


def _row(entry: LaneEntry) -> str:
    """One registry line. An empty optional field is omitted rather than written.

    Writing `"closed_at": ""` on every open lane would put the key in 29 rows
    to say nothing about any of them, and would make the absence of the key --
    which is what every row written before 2026-10-01 has -- read as a third
    state.
    """
    row = {k: v for k, v in asdict(entry).items() if v or k in FIELDS}
    return json.dumps(row, sort_keys=True) + "\n"


def open_lanes(path: Path) -> list[LaneEntry]:
    return [entry for entry in read(path) if entry.is_open]


def find(path: Path, lane: str) -> LaneEntry:
    for entry in read(path):
        if entry.lane == lane:
            return entry
    raise RegistryError(f"lane {lane!r} is not in {path}; open it before integrating")


def append(path: Path, entry: LaneEntry) -> None:
    existing = read(path) if path.is_file() else []
    if any(e.lane == entry.lane for e in existing):
        raise RegistryError(
            f"lane {entry.lane!r} is already registered; a second registration "
            "would replace the anchor its contract is checked against")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(_row(entry))


def close(path: Path, lane: str, when: str) -> LaneEntry:
    """Mark one lane closed, in place. Returns the closed entry.

    Refuses a lane that is not registered and one that is already closed. The
    second is not pedantry: a second close would overwrite the first timestamp,
    which is the only record of when the worktree stopped being live.
    """
    entries = read(path)
    for entry in entries:
        if entry.lane != lane:
            continue
        if entry.closed_at:
            raise RegistryError(
                f"lane {lane!r} was already closed at {entry.closed_at}")
        closed = LaneEntry(**{**asdict(entry), "closed_at": when})
        path.write_text(
            "".join(_row(closed if e.lane == lane else e) for e in entries),
            encoding="utf-8")
        return closed
    raise RegistryError(f"lane {lane!r} is not in {path}")
