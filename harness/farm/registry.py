#!/usr/bin/env python3
"""Where a lane's contract hash is anchored.

The hash cannot live in the contract, because then it is compared against
itself: widen owned_paths, recompute, pass. It lives here, in a file that is
committed when the lane opens, so changing it after the fact is a commit that
`git log -p harness/farm/lanes.jsonl` shows. This detects a rewrite; it does
not prevent one. Prevention would need an identity the lane does not have,
which is a larger change than this stage.

Append-only on purpose: a lane name is registered once. Allowing a second
registration of the same name would let a new hash quietly replace the anchor.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")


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
            out.append(LaneEntry(**{f: str(row[f]) for f in FIELDS}))
    return out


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
        fh.write(json.dumps(asdict(entry), sort_keys=True) + "\n")
