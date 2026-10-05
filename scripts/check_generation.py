#!/usr/bin/env python3
"""Check that one grill generation landed every seat, deriving holes from the results.

Usage:
    python3 scripts/check_generation.py RUN_DIR GEN

Reads the generation record ``RUN_DIR/GEN.record.json``, a JSON object with
``generation`` (a string equal to GEN), ``commit`` (a git commit id or null),
``dispatch_dirs`` (directory names relative to RUN_DIR), ``holes`` (seat
names, informational only and never trusted here) and, optionally, ``briefs``
(a mapping from a dispatch dir name to ``{"path": ..., "sha256": ...}``).

A dispatch directory holds seat result files: every ``*.json`` in it except
``ledger.json``.  Each result is a JSON object with at least ``seat`` (such as
``attacker#2``; the seat name is the part before ``#``) and ``ok`` (boolean).

Exit 0 only when, across all result files of all dispatch dirs, every one of
the seven seats has at least one result with ``ok`` true.  Otherwise exit 1
with ``missing seat: <name>`` on stderr for each missing seat.  When ``commit``
is not null and ``briefs`` is present, each named brief's sha256 is recomputed
and compared; a mismatch or a missing file is exit 1 with
``brief digest mismatch: <dispatch dir>``.  With ``commit`` null the digests
are not checked.

Exit 2, naming the file, when the record or a dispatch directory cannot be
read, or the record is not of the shape above.  Nothing is printed when the
exit code is 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


SEATS = (
    "coldread",
    "assumption",
    "attacker",
    "citation",
    "refuter",
    "outside",
    "external",
)
LEDGER_NAME = "ledger.json"


class RecordError(Exception):
    """The record or a dispatch directory could not be read, or the record is malformed."""


def _load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise RecordError(f"{path}: could not read JSON: {error}") from error


def _is_list_of_str(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def load_record(run_dir: Path, generation: str) -> dict[str, object]:
    """Read and shape-check ``RUN_DIR/GEN.record.json``."""
    path = run_dir / f"{generation}.record.json"
    record = _load_json(path)
    if not isinstance(record, dict):
        raise RecordError(f"{path}: record is not a JSON object")

    for key in ("generation", "commit", "dispatch_dirs", "holes"):
        if key not in record:
            raise RecordError(f"{path}: record is missing key {key!r}")
    if record["generation"] != generation:
        raise RecordError(
            f"{path}: key 'generation' is {record['generation']!r}, not {generation!r}"
        )
    if not (record["commit"] is None or isinstance(record["commit"], str)):
        raise RecordError(f"{path}: key 'commit' must be a string or null")
    if not _is_list_of_str(record["dispatch_dirs"]):
        raise RecordError(f"{path}: key 'dispatch_dirs' must be a list of strings")
    if not _is_list_of_str(record["holes"]):
        raise RecordError(f"{path}: key 'holes' must be a list of strings")

    briefs = record.get("briefs")
    if briefs is not None:
        if not isinstance(briefs, dict):
            raise RecordError(f"{path}: key 'briefs' must be an object")
        for name, entry in briefs.items():
            if not (
                isinstance(entry, dict)
                and isinstance(entry.get("path"), str)
                and isinstance(entry.get("sha256"), str)
            ):
                raise RecordError(
                    f"{path}: briefs[{name!r}] must be an object with string "
                    "'path' and 'sha256'"
                )
    return record


def seat_name(seat: str) -> str:
    """``attacker#2`` -> ``attacker``."""
    return seat.split("#", 1)[0]


def result_files(dispatch_dir: Path) -> list[Path]:
    try:
        entries = sorted(dispatch_dir.iterdir())
    except OSError as error:
        raise RecordError(f"{dispatch_dir}: could not read directory: {error}") from error
    return [
        entry
        for entry in entries
        if entry.is_file() and entry.suffix == ".json" and entry.name != LEDGER_NAME
    ]


def landed_seats(run_dir: Path, dispatch_dirs: list[str]) -> set[str]:
    """Seat names with at least one ``ok: true`` result across the dispatch dirs."""
    landed: set[str] = set()
    for name in dispatch_dirs:
        for path in result_files(run_dir / name):
            result = _load_json(path)
            if not (
                isinstance(result, dict)
                and isinstance(result.get("seat"), str)
                and isinstance(result.get("ok"), bool)
            ):
                raise RecordError(
                    f"{path}: result must be a JSON object with string 'seat' and boolean 'ok'"
                )
            if result["ok"]:
                landed.add(seat_name(result["seat"]))
    return landed


def sha256_of(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return hashlib.sha256(data).hexdigest()


def brief_mismatches(run_dir: Path, briefs: dict[str, dict[str, str]]) -> list[str]:
    """Dispatch dir names whose recorded brief digest does not match the file."""
    mismatched: list[str] = []
    for name, entry in briefs.items():
        digest = sha256_of(run_dir / entry["path"])
        if digest is None or digest.lower() != entry["sha256"].lower():
            mismatched.append(name)
    return mismatched


def check_generation(run_dir: Path, generation: str) -> list[str]:
    """Every message the generation earns; empty when it passes.

    Raises RecordError when the record or a dispatch directory cannot be read.
    """
    record = load_record(run_dir, generation)
    landed = landed_seats(run_dir, record["dispatch_dirs"])  # type: ignore[arg-type]
    messages = [f"missing seat: {seat}" for seat in SEATS if seat not in landed]

    briefs = record.get("briefs")
    if record["commit"] is not None and briefs is not None:
        messages.extend(
            f"brief digest mismatch: {name}"
            for name in brief_mismatches(run_dir, briefs)  # type: ignore[arg-type]
        )
    return messages


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, metavar="RUN_DIR")
    parser.add_argument("generation", metavar="GEN")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        messages = check_generation(args.run_dir, args.generation)
    except RecordError as error:
        print(error, file=sys.stderr)
        return 2
    for message in messages:
        print(message, file=sys.stderr)
    return 1 if messages else 0


if __name__ == "__main__":
    raise SystemExit(main())
