#!/usr/bin/env python3
"""Check that one grill generation landed every seat, deriving holes from the results.

Usage:
    python3 scripts/check_generation.py RUN_DIR GEN

GEN must be a simple name: not empty, containing no ``/``, and neither ``.``
nor ``..``.  Any other GEN is refused before anything is read (exit 2,
``generation name is not a simple name: <GEN>``).

Reads the generation record ``RUN_DIR/GEN.record.json``.  When that file is a
symlink, its resolved target must lie inside RUN_DIR (resolved); otherwise the
record is malformed (exit 2, ``<record>: path escapes the run directory:
GEN.record.json``), checked after GEN and before the record is read.  A symlink
to a file inside RUN_DIR is read as the record.  The record is a JSON object with
``generation`` (a string equal to GEN), ``commit`` (a git commit id or null),
``dispatch_dirs`` (directory names relative to RUN_DIR), ``holes`` (seat
names the record declares missing) and, optionally, ``briefs`` (a mapping
from a dispatch dir name to ``{"path": ..., "sha256": ...}``, the path
relative to RUN_DIR).  Every entry of ``holes`` must be one of the seven seat
names (the part before ``#``); any other makes the record malformed (exit 2,
``<record>: unknown hole: <name>``, one line per unknown entry).

Every JSON file the check reads, the record and each result file, must not
repeat a key inside an object: one that does is malformed (exit 2, ``<file>:
duplicate key: <key>``, the first repeated key), since a reader keeping the
last value would let a contradictory ``ok`` pass silently.

Every name in ``dispatch_dirs`` and every ``path`` under ``briefs`` must be a
relative path without a ``..`` segment that resolves inside RUN_DIR; one that
does not, a symlink whose target lies outside RUN_DIR included, makes the
record malformed (exit 2, ``<record>: path escapes the run directory:
<name>``).

A dispatch directory holds seat result files: every ``*.json`` in it except
``ledger.json`` and the briefs file the record names for that directory, when
that file lies inside it.  A result file that is a symlink is resolved first;
one whose target lies outside RUN_DIR makes the record malformed (exit 2,
``<record>: path escapes the run directory: <dispatch dir>/<entry>``), before
any entry of the directory is parsed; one whose target stays inside RUN_DIR is
read as a result.  ``ledger.json`` is never read, so a symlinked one is neither
resolved nor refused; the briefs file is covered by the rule above.  Every
result entry is read, whatever it is: one that is not a readable file once
symlinks are followed (a dangling symlink, a symlink loop, a directory) makes
the record malformed (exit 2, ``<entry>: could not read JSON: <error>``), as a
file holding no JSON does; no ``*.json`` entry is skipped silently.  Each
result is a JSON object with at least ``seat`` (such as ``attacker#2``; the
seat name is the part before ``#``) and ``ok`` (boolean).

Exit 0 only when, across all result files of all dispatch dirs, every one of
the seven seats has at least one result with ``ok`` true.  Otherwise exit 1
with ``missing seat: <name>`` on stderr for each missing seat; a seat whose
only result says ``ok`` false is missing.  Holes are derived from the results,
never from the record; but a seat the record declares in ``holes`` that has an
``ok`` true result contradicts the results, and the record is malformed (exit
2, ``<record>: declared hole has a landed result: <seat>``).

Every entry in ``briefs`` must name a readable file whose sha256 matches,
whether ``commit`` is null or not: an entry whose file is absent or whose
digest differs is exit 1 with ``brief digest mismatch: <dispatch dir>``.  When
``commit`` is not null, every dispatch dir must also have an entry in
``briefs``: a dir without one is exit 1 with ``brief digest missing: <dispatch
dir>``.  A null ``commit`` waives only that coverage rule.

Exit 2, naming the file, when the record or a dispatch directory cannot be
read, or the record is not of the shape above.  GEN is checked before the
record is opened; record shape and containment are checked before any dispatch
directory is read.  Nothing is printed when the exit code is 0.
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


class DuplicateKeyError(ValueError):
    """A JSON object repeats a key; ``key`` is the first one repeated."""

    def __init__(self, key: str) -> None:
        super().__init__(f"duplicate key: {key}")
        self.key = key


def _object_without_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object, refusing a repeated key (``json.loads`` would keep the last value)."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(key)
        result[key] = value
    return result


def _load_json(path: Path) -> object:
    try:
        return json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicates
        )
    except DuplicateKeyError as error:
        raise RecordError(f"{path}: duplicate key: {error.key}") from error
    except (OSError, UnicodeError, ValueError) as error:
        raise RecordError(f"{path}: could not read JSON: {error}") from error


def _is_list_of_str(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def is_simple_name(generation: str) -> bool:
    """Whether GEN is non-empty, free of ``/`` and neither ``.`` nor ``..``."""
    return generation not in ("", ".", "..") and "/" not in generation


def is_contained(run_dir: Path, name: str) -> bool:
    """Whether ``name`` is a relative path without ``..`` that resolves strictly inside RUN_DIR."""
    relative = Path(name)
    if name == "" or relative.is_absolute() or ".." in relative.parts:
        return False
    root = run_dir.resolve()
    target = (run_dir / relative).resolve()
    return target != root and target.is_relative_to(root)


def load_record(run_dir: Path, generation: str) -> dict[str, object]:
    """Read and shape-check ``RUN_DIR/GEN.record.json``, including path containment."""
    path = run_dir / f"{generation}.record.json"
    if path.is_symlink():
        root = run_dir.resolve()
        target = path.resolve()
        if target == root or not target.is_relative_to(root):
            raise RecordError(f"{path}: path escapes the run directory: {path.name}")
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
    unknown = [hole for hole in record["holes"] if seat_name(hole) not in SEATS]
    if unknown:
        raise RecordError("\n".join(f"{path}: unknown hole: {hole}" for hole in unknown))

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

    names = list(record["dispatch_dirs"])
    if briefs is not None:
        names.extend(entry["path"] for entry in briefs.values())
    for name in names:
        if not is_contained(run_dir, name):
            raise RecordError(f"{path}: path escapes the run directory: {name}")
    return record


def seat_name(seat: str) -> str:
    """``attacker#2`` -> ``attacker``."""
    return seat.split("#", 1)[0]


def result_files(
    dispatch_dir: Path,
    skip: Path | None = None,
    run_dir: Path | None = None,
    name: str | None = None,
    record_path: Path | None = None,
) -> list[Path]:
    """Every ``*.json`` directly in the dir except the ledger and the ``skip`` file.

    With ``run_dir`` given, a result file (a ``*.json`` entry other than the
    ledger and the ``skip`` file) that is a symlink resolving outside RUN_DIR
    raises RecordError naming ``<name>/<entry>`` (``name`` is the dispatch dir
    as the record spells it) on behalf of ``record_path``.  The ledger is never
    read and so never checked; the ``skip`` file's containment is the record's
    briefs-path rule.

    Every remaining entry is returned, whether or not it is a readable file: a
    dangling symlink, a symlink loop or a directory named ``*.json`` is a result
    entry too, and reading it fails in ``_load_json`` with ``could not read
    JSON`` naming the entry.  Filtering on ``is_file()`` here would skip such an
    entry silently, against the every-``*.json`` rule.
    """
    try:
        entries = sorted(dispatch_dir.iterdir())
    except OSError as error:
        raise RecordError(f"{dispatch_dir}: could not read directory: {error}") from error
    resolved_skip = skip.resolve() if skip is not None else None
    candidates = [
        entry
        for entry in entries
        if entry.suffix == ".json"
        and entry.name != LEDGER_NAME
        and (resolved_skip is None or entry.resolve() != resolved_skip)
    ]
    if run_dir is not None:
        root = run_dir.resolve()
        for entry in candidates:
            if entry.is_symlink() and not entry.resolve().is_relative_to(root):
                escaped = Path(name if name is not None else dispatch_dir.name) / entry.name
                raise RecordError(f"{record_path}: path escapes the run directory: {escaped}")
    return candidates


def landed_seats(
    run_dir: Path,
    dispatch_dirs: list[str],
    briefs: dict[str, dict[str, str]] | None = None,
    record_path: Path | None = None,
) -> set[str]:
    """Seat names with at least one ``ok: true`` result across the dispatch dirs.

    The briefs file the record names for a dispatch dir is not read as a result.
    A ``*.json`` symlink whose target escapes RUN_DIR raises RecordError before
    any entry of its directory is parsed.
    """
    landed: set[str] = set()
    for name in dispatch_dirs:
        brief_file = None
        if briefs is not None and name in briefs:
            brief_file = run_dir / briefs[name]["path"]
        for path in result_files(
            run_dir / name, skip=brief_file, run_dir=run_dir, name=name, record_path=record_path
        ):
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


def brief_messages(
    run_dir: Path,
    dispatch_dirs: list[str],
    briefs: dict[str, dict[str, str]] | None,
    require_entries: bool = True,
) -> list[str]:
    """One line per dispatch dir whose brief entry is missing or whose digest does not match.

    Every present entry is digest-checked; entries for names outside
    ``dispatch_dirs`` after those inside.  A dispatch dir without an entry is
    reported only with ``require_entries`` (a non-null commit).
    """
    briefs = briefs or {}
    messages: list[str] = []
    names = list(dispatch_dirs) + [name for name in briefs if name not in dispatch_dirs]
    for name in names:
        entry = briefs.get(name)
        if entry is None:
            if require_entries:
                messages.append(f"brief digest missing: {name}")
            continue
        digest = sha256_of(run_dir / entry["path"])
        if digest is None or digest.lower() != entry["sha256"].lower():
            messages.append(f"brief digest mismatch: {name}")
    return messages


def check_generation(run_dir: Path, generation: str) -> list[str]:
    """Every message the generation earns; empty when it passes.

    Raises RecordError when GEN is not a simple name (before anything is read),
    when the record or a dispatch directory cannot be read, the record is
    malformed, or a declared hole has a landed result.
    """
    if not is_simple_name(generation):
        raise RecordError(f"generation name is not a simple name: {generation}")
    record = load_record(run_dir, generation)
    record_path = run_dir / f"{generation}.record.json"
    dispatch_dirs: list[str] = record["dispatch_dirs"]  # type: ignore[assignment]
    briefs: dict[str, dict[str, str]] | None = record.get("briefs")  # type: ignore[assignment]

    landed = landed_seats(run_dir, dispatch_dirs, briefs, record_path)

    contradicted = [
        hole for hole in record["holes"] if seat_name(hole) in landed  # type: ignore[union-attr]
    ]
    if contradicted:
        raise RecordError(
            "\n".join(
                f"{record_path}: declared hole has a landed result: {hole}"
                for hole in contradicted
            )
        )

    messages = [f"missing seat: {seat}" for seat in SEATS if seat not in landed]
    messages.extend(
        brief_messages(
            run_dir, dispatch_dirs, briefs, require_entries=record["commit"] is not None
        )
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
