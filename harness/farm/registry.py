#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import records

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")
OPTIONAL_FIELDS = ("closed_at", "row_id", "spec", "admitted")


def store_path(path) -> str:
    text = str(path)
    home = os.path.expanduser("~")
    if text == home:
        return "~"
    if text.startswith(home + os.sep):
        return "~" + text[len(home):]
    return text


def registry_path(repo: Path) -> Path:
    return records.main_checkout(Path(repo))


def worktree_path(entry) -> Path:
    return Path(os.path.expanduser(entry.worktree))


class RegistryError(ValueError):
    pass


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
    admitted: str = ""

    @property
    def is_open(self) -> bool:
        return not self.closed_at


def read(path: Path) -> list[LaneEntry]:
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


def find(path: Path, lane: str) -> LaneEntry:
    for entry in read(path):
        if entry.lane == lane:
            return entry
    raise RegistryError(f"lane {lane!r} is not in {path}, so open it before integrating")


def append(path: Path, entry: LaneEntry) -> Path:
    path = Path(path)
    existing = read(path) if records.has_dir(path, records.LANES_OPENED) else []
    if any(e.lane == entry.lane for e in existing):
        raise RegistryError(
            f"lane {entry.lane!r} is already registered")
    row = {k: v for k, v in asdict(entry).items() if (v or k in FIELDS) and k != "closed_at"}
    return records.write(path, records.LANES_OPENED, row)


def close(path: Path, lane: str, when: str, **extra) -> Path:
    for entry in read(path):
        if entry.lane != lane:
            continue
        if entry.closed_at:
            raise RegistryError(
                f"lane {lane!r} was already closed at {entry.closed_at}")
        return records.write(Path(path), records.LANES_CLOSED, {"lane": lane, "closed_at": when, **extra})
    raise RegistryError(f"lane {lane!r} is not in {path}")
