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
from dataclasses import asdict, dataclass
from pathlib import Path

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")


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
