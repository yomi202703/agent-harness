#!/usr/bin/env python3
"""Check that one grill generation landed every seat of its run file.

Usage:
    python3 scripts/check_generation.py RUN_DIR GEN

The generation was run by the seats skill's ``dispatch.py``, which writes into
a destination directory ``header.json``, ``gates.json`` and ``ledger.jsonl``
(one canonical JSON row per line).  The generation record
``RUN_DIR/GEN.record.json`` is one JSON object::

    {"generation": GEN,
     "object_id": "<40 hexadecimal characters, the commit the run read>",
     "run_file": {"path": "<relative to RUN_DIR>", "sha256": "<of its bytes>"},
     "runtime": "codex",
     "destinations": [{"path": "<relative to RUN_DIR>",
                       "sha256": "<of that directory's header.json bytes>"}, ...],
     "holes": ["<seat>", ...]}

Every failing rule is printed on stderr, prefixed by the offending path where
one exists.  The exit code is 2 when any rule of weight 2 failed (the record
or a file is malformed), else 1 when any rule of weight 1 failed (the run is
not complete, or a recorded digest is stale), else 0.  Nothing is printed when
the exit code is 0.

Before anything is read, GEN must be a simple name: not empty, containing no
``/`` and no NUL, and neither ``.`` nor ``..`` (2, ``generation name is not a
simple name: <GEN>``).  The record file, when a symlink, must resolve inside
RUN_DIR (2, ``path escapes the run directory``); one resolving inside is read.
Once symlinks are followed the record must be a regular file: a FIFO, a
directory, a socket or a device is refused before it is opened (2, ``not a
regular file``), since opening a FIFO with no writer would block forever.

Every JSON text the check reads (the record, the run file, header.json,
gates.json and every ledger line) is read strictly: text that is not RFC 8259
JSON, ``NaN``, ``Infinity`` and ``-Infinity`` included, is ``could not read
JSON`` (2); an object repeating a key is ``duplicate key: <key>`` (2), the first
repeated key, since a reader keeping the last value would let a contradictory
value pass silently.

Record shape (2 each): ``record is not a JSON object``; ``record is missing key
'<key>'`` for ``generation``, ``object_id``, ``run_file``, ``runtime``,
``destinations`` and ``holes``; ``key 'generation'`` must equal GEN; ``key
'object_id' must be a 40-character hexadecimal commit id``; ``key 'run_file'
must be an object with string 'path' and 'sha256'``; ``key 'runtime' must be a
string``; ``key 'destinations' must be a list of objects with string 'path' and
'sha256'``; ``key 'holes' must be a list of strings``.  A malformed record ends
the check.

Paths the record names (``run_file.path`` and every ``destinations[].path``),
and the three files under each destination (2 each): ``contains a NUL
character``; ``path escapes the run directory`` for an absolute path, one with
``..`` among its components, or one that does not resolve strictly inside
RUN_DIR; ``symlink in path: <recorded path>`` when any component under RUN_DIR
is a symlink, judged with ``lstat`` component by component (RUN_DIR itself is
not a component and may be reached through a link); ``not a regular file`` for
the run file or a destination file that exists and is not a regular file,
refused before it is opened; ``missing header.json: <dest>``, ``missing
gates.json: <dest>`` and ``missing ledger.jsonl: <dest>`` when absent; ``not a
JSON object: <recorded path>`` for a header.json, a gates.json or a ledger line
whose JSON is not an object.  A path that fails one of these is not read.

The run file: ``run file digest mismatch`` (1) when its sha256 is not the
recorded one, checked whatever else holds; ``run file refused: <first
reason>`` (2) when the seats skill's ``plan.validate`` returns reasons (the
rules are the skill's own, imported from ``skills/seats/scripts`` relative to
the repository root, never copied here).  The seats of the run are
``run["seats"][i]["seat"]``; when the run file cannot be read or is refused,
the rules that need the seat list (unlisted seats, completion, holes) are not
judged.

Header (2 each): ``unknown header version: <dest>`` when ``header`` is not
``header-v1``; ``header of another object id: <dest>`` when ``object_id`` is
not the record's.  ``header digest mismatch: <dest>`` (1) when the recorded
sha256 is not that of header.json's bytes, checked whatever else holds.

Ledger rows: a row whose ``arm`` is a string other than ``seat`` (a control
row) is not a seat row and is skipped entirely: it discharges no seat and holes
none.  A seat row needs string ``arm``, ``seat``, ``status``, ``object_id`` and
``header`` (2, ``ledger row lacks string '<key>': <dest>``, one line per key);
its ``header`` must be the digest of this destination's header object (sha256
of ``json.dumps(obj, sort_keys=True, separators=(",", ":"))``, the skill's
``gates.digest``) else ``ledger row under another header: <dest> <seat>`` (2);
its ``object_id`` the record's else ``ledger row of another object id: <dest>
<seat>`` (2); its seat one of the run file's else ``ledger row for an unlisted
seat: <dest> <seat>`` (2); and no earlier row of the same destination may name
the seat else ``ledger row twice: <dest> <seat>`` (2).  A row failing any of
these decides nothing.  Blank ledger lines are nothing.

Completion (1 each): destinations are read in record order and the last
destination holding a row for a seat decides it.  A seat with no row anywhere
is ``missing seat: <seat>``; one whose deciding row's status starts with
``hole`` or equals ``blocked:sandbox`` is ``hole: <seat> <status>``.  Only the
seats concerned are named.

Declared holes (2 each): a name not in the run file is ``unknown hole:
<name>``; the set of declared holes that are seats must equal the set of seats
whose deciding row is a hole, else ``holes contradict the ledger``.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import stat
import sys
from pathlib import Path


HEADER_VERSION = "header-v1"
DESTINATION_FILES = ("header.json", "gates.json", "ledger.jsonl")
RECORD_KEYS = ("generation", "object_id", "run_file", "runtime", "destinations", "holes")
SEATS_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "seats" / "scripts"
MALFORMED = 2
INCOMPLETE = 1


class RecordError(Exception):
    """The record cannot be read or is malformed; the check ends here (weight 2)."""


class DuplicateKeyError(ValueError):
    """A JSON object repeats a key; ``key`` is the first one repeated."""

    def __init__(self, key: str) -> None:
        super().__init__(f"duplicate key: {key}")
        self.key = key


class Report:
    """The failing rules, each with its weight; the exit code is the greatest weight."""

    def __init__(self) -> None:
        self.entries: list[tuple[int, str]] = []

    def add(self, weight: int, message: str) -> None:
        self.entries.append((weight, message))

    @property
    def messages(self) -> list[str]:
        return [message for _weight, message in self.entries]

    @property
    def exit_code(self) -> int:
        return max((weight for weight, _message in self.entries), default=0)


def _object_without_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object, refusing a repeated key (``json.loads`` would keep the last value)."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(key)
        result[key] = value
    return result


def _refuse_constant(name: str) -> object:
    """Refuse ``NaN``, ``Infinity`` and ``-Infinity``, which RFC 8259 JSON does not have."""
    raise ValueError(f"{name} is not JSON")


def _parse_json(text: str, path: Path, where: str = "") -> object:
    """Parse ``text`` strictly; a RecordError names ``path`` (and ``where``, a line, when given)."""
    prefix = f"{path}: {where}" if where else f"{path}: "
    try:
        return json.loads(
            text, object_pairs_hook=_object_without_duplicates, parse_constant=_refuse_constant
        )
    except DuplicateKeyError as error:
        raise RecordError(f"{prefix}duplicate key: {error.key}") from error
    except ValueError as error:
        raise RecordError(f"{prefix}could not read JSON: {error}") from error


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        raise RecordError(f"{path}: could not read JSON: {error}") from error


def _load_json(path: Path) -> object:
    return _parse_json(_read_text(path), path)


def canonical_digest(obj: object) -> str:
    """The seats skill's ``gates.digest``: sha256 over the canonical JSON text of ``obj``."""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def sha256_of(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except (OSError, ValueError):
        return None
    return hashlib.sha256(data).hexdigest()


def is_simple_name(generation: str) -> bool:
    """Whether GEN is non-empty, free of ``/`` and NUL, and neither ``.`` nor ``..``."""
    return generation not in ("", ".", "..") and "/" not in generation and "\0" not in generation


def is_commit_id(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 40
        and all(character in "0123456789abcdefABCDEF" for character in value)
    )


def is_path_entry(value: object) -> bool:
    """Whether ``value`` is an object with string ``path`` and ``sha256``."""
    return (
        isinstance(value, dict)
        and isinstance(value.get("path"), str)
        and isinstance(value.get("sha256"), str)
    )


def is_contained(run_dir: Path, name: str) -> bool:
    """Whether ``name`` is a relative path without ``..`` that resolves strictly inside RUN_DIR."""
    relative = Path(name)
    if name == "" or relative.is_absolute() or ".." in relative.parts:
        return False
    root = run_dir.resolve()
    target = (run_dir / relative).resolve()
    return target != root and target.is_relative_to(root)


def has_symlinked_component(run_dir: Path, name: str) -> bool:
    """Whether any component of ``RUN_DIR/<name>`` is a symlink, judged with ``lstat``.

    Every component of the recorded name is judged, the first first, so a
    symlinked parent cannot make the record describe one path while the checker
    reads another.  RUN_DIR itself is not a component.  A component that cannot
    be stat'ed (absent) ends the judging.
    """
    parts = Path(name).parts
    for depth in range(1, len(parts) + 1):
        try:
            mode = os.lstat(run_dir / Path(*parts[:depth])).st_mode
        except OSError:
            return False
        if stat.S_ISLNK(mode):
            return True
    return False


def file_state(path: Path) -> str:
    """``"regular"``, ``"absent"`` or ``"special"`` for ``path`` once symlinks are followed."""
    try:
        mode = os.stat(path).st_mode
    except OSError:
        # absent, a dangling symlink, a symlink loop, or a file under a non-directory
        return "absent"
    return "regular" if stat.S_ISREG(mode) else "special"


def check_path(report: Report, run_dir: Path, record_path: Path, name: str) -> bool:
    """The NUL, containment and symlink rules on a recorded path; True when it may be read."""
    if "\0" in name:
        report.add(MALFORMED, f"{record_path}: contains a NUL character: {name!r}")
        return False
    relative = Path(name)
    if name == "" or relative.is_absolute() or ".." in relative.parts:
        # not a path under RUN_DIR at all; its components are not judged
        report.add(MALFORMED, f"{record_path}: path escapes the run directory: {name}")
        return False
    readable = True
    if not is_contained(run_dir, name):
        report.add(MALFORMED, f"{record_path}: path escapes the run directory: {name}")
        readable = False
    if has_symlinked_component(run_dir, name):
        report.add(MALFORMED, f"{record_path}: symlink in path: {name}")
        readable = False
    return readable


def load_record(run_dir: Path, generation: str) -> dict[str, object]:
    """Read and shape-check ``RUN_DIR/GEN.record.json``; RecordError when it is malformed."""
    path = run_dir / f"{generation}.record.json"
    if path.is_symlink():
        root = run_dir.resolve()
        target = path.resolve()
        if target == root or not target.is_relative_to(root):
            raise RecordError(f"{path}: path escapes the run directory: {path.name}")
    if file_state(path) == "special":
        raise RecordError(f"{path}: not a regular file")
    record = _load_json(path)
    if not isinstance(record, dict):
        raise RecordError(f"{path}: record is not a JSON object")
    for key in RECORD_KEYS:
        if key not in record:
            raise RecordError(f"{path}: record is missing key {key!r}")
    if record["generation"] != generation:
        raise RecordError(
            f"{path}: key 'generation' is {record['generation']!r}, not {generation!r}"
        )
    if not is_commit_id(record["object_id"]):
        raise RecordError(f"{path}: key 'object_id' must be a 40-character hexadecimal commit id")
    if not is_path_entry(record["run_file"]):
        raise RecordError(
            f"{path}: key 'run_file' must be an object with string 'path' and 'sha256'"
        )
    if not isinstance(record["runtime"], str):
        raise RecordError(f"{path}: key 'runtime' must be a string")
    if not (
        isinstance(record["destinations"], list)
        and all(is_path_entry(entry) for entry in record["destinations"])
    ):
        raise RecordError(
            f"{path}: key 'destinations' must be a list of objects with string 'path' and 'sha256'"
        )
    if not (
        isinstance(record["holes"], list)
        and all(isinstance(hole, str) for hole in record["holes"])
    ):
        raise RecordError(f"{path}: key 'holes' must be a list of strings")
    return record


def _plan_module():
    """The seats skill's ``plan`` module, imported from its own directory (it imports ``catalog``)."""
    directory = str(SEATS_SCRIPTS)
    if directory not in sys.path:
        sys.path.insert(0, directory)
    return importlib.import_module("plan")


def read_run_file(
    report: Report, run_dir: Path, record_path: Path, entry: dict[str, str]
) -> list[str] | None:
    """The seat names of the run file, or None when it cannot be read or is refused.

    The digest is compared whatever else holds; the run file is then read
    strictly and handed to the seats skill's ``plan.validate``.
    """
    name = entry["path"]
    if not check_path(report, run_dir, record_path, name):
        return None
    path = run_dir / name
    state = file_state(path)
    if state == "special":
        report.add(MALFORMED, f"{path}: not a regular file")
        return None
    digest = sha256_of(path)
    if digest is None or digest.lower() != entry["sha256"].lower():
        report.add(INCOMPLETE, f"{path}: run file digest mismatch")
    try:
        run = _load_json(path)
    except RecordError as error:
        report.add(MALFORMED, str(error))
        return None
    reasons = _plan_module().validate(run)
    if reasons:
        report.add(MALFORMED, f"{path}: run file refused: {reasons[0]}")
        return None
    return [seat["seat"] for seat in run["seats"]]


def read_header(
    report: Report, run_dir: Path, record_path: Path, dest: str, entry: dict[str, str], object_id: str
) -> str | None:
    """Check ``<dest>/header.json`` and return the digest of its object, or None when it has none."""
    rel = str(Path(dest) / "header.json")
    path = run_dir / rel
    if not check_path(report, run_dir, record_path, rel):
        return None
    state = file_state(path)
    if state == "absent":
        report.add(MALFORMED, f"{record_path}: missing header.json: {dest}")
        return None
    if state == "special":
        report.add(MALFORMED, f"{path}: not a regular file")
        return None
    digest = sha256_of(path)
    if digest is None or digest.lower() != entry["sha256"].lower():
        report.add(INCOMPLETE, f"{record_path}: header digest mismatch: {dest}")
    try:
        header = _load_json(path)
    except RecordError as error:
        report.add(MALFORMED, str(error))
        return None
    if not isinstance(header, dict):
        report.add(MALFORMED, f"{path}: not a JSON object: {rel}")
        return None
    if header.get("header") != HEADER_VERSION:
        report.add(MALFORMED, f"{path}: unknown header version: {dest}")
    if header.get("object_id") != object_id:
        report.add(MALFORMED, f"{path}: header of another object id: {dest}")
    return canonical_digest(header)


def read_gates(report: Report, run_dir: Path, record_path: Path, dest: str) -> None:
    """``<dest>/gates.json`` must be present, regular and a JSON object."""
    rel = str(Path(dest) / "gates.json")
    path = run_dir / rel
    if not check_path(report, run_dir, record_path, rel):
        return
    state = file_state(path)
    if state == "absent":
        report.add(MALFORMED, f"{record_path}: missing gates.json: {dest}")
        return
    if state == "special":
        report.add(MALFORMED, f"{path}: not a regular file")
        return
    try:
        gates = _load_json(path)
    except RecordError as error:
        report.add(MALFORMED, str(error))
        return
    if not isinstance(gates, dict):
        report.add(MALFORMED, f"{path}: not a JSON object: {rel}")


def read_ledger(
    report: Report,
    run_dir: Path,
    record_path: Path,
    dest: str,
    object_id: str,
    header_digest: str | None,
    seats: list[str] | None,
) -> dict[str, str]:
    """The status of every seat decided by ``<dest>/ledger.jsonl``.

    A row whose ``arm`` is a string other than ``seat`` is skipped entirely.  A
    seat row failing a rule is reported and decides nothing.  When the
    destination's header object has no digest (``header_digest`` None) the
    header rule is not judged and no row of the ledger decides anything.
    """
    decided: dict[str, str] = {}
    rel = str(Path(dest) / "ledger.jsonl")
    path = run_dir / rel
    if not check_path(report, run_dir, record_path, rel):
        return decided
    state = file_state(path)
    if state == "absent":
        report.add(MALFORMED, f"{record_path}: missing ledger.jsonl: {dest}")
        return decided
    if state == "special":
        report.add(MALFORMED, f"{path}: not a regular file")
        return decided
    try:
        text = _read_text(path)
    except RecordError as error:
        report.add(MALFORMED, str(error))
        return decided
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = _parse_json(line, path, where=f"line {number}: ")
        except RecordError as error:
            report.add(MALFORMED, str(error))
            continue
        if not isinstance(row, dict):
            report.add(MALFORMED, f"{path}: not a JSON object: {rel}")
            continue
        arm = row.get("arm")
        if isinstance(arm, str) and arm != "seat":
            continue
        lacking = [
            key
            for key in ("arm", "seat", "status", "object_id", "header")
            if not isinstance(row.get(key), str)
        ]
        if lacking:
            for key in lacking:
                report.add(MALFORMED, f"{path}: ledger row lacks string {key!r}: {dest}")
            continue
        seat = row["seat"]
        # a row under a header that has no digest (absent, unreadable, not an
        # object) cannot be shown to be this destination's and decides nothing;
        # the header's own message already stands
        sound = header_digest is not None
        if header_digest is not None and row["header"] != header_digest:
            report.add(MALFORMED, f"{path}: ledger row under another header: {dest} {seat}")
            sound = False
        if row["object_id"] != object_id:
            report.add(MALFORMED, f"{path}: ledger row of another object id: {dest} {seat}")
            sound = False
        if seats is not None and seat not in seats:
            report.add(MALFORMED, f"{path}: ledger row for an unlisted seat: {dest} {seat}")
            sound = False
        if seat in decided:
            report.add(MALFORMED, f"{path}: ledger row twice: {dest} {seat}")
            sound = False
        if sound:
            decided[seat] = row["status"]
    return decided


def is_hole(status: str) -> bool:
    return status.startswith("hole") or status == "blocked:sandbox"


def check_generation(run_dir: Path, generation: str) -> Report:
    """Every failing rule of the generation, with its weight; empty when it passes."""
    report = Report()
    if not is_simple_name(generation):
        report.add(MALFORMED, f"generation name is not a simple name: {generation}")
        return report
    record_path = run_dir / f"{generation}.record.json"
    try:
        record = load_record(run_dir, generation)
    except RecordError as error:
        report.add(MALFORMED, str(error))
        return report
    object_id: str = record["object_id"]  # type: ignore[assignment]
    run_file: dict[str, str] = record["run_file"]  # type: ignore[assignment]
    destinations: list[dict[str, str]] = record["destinations"]  # type: ignore[assignment]
    declared: list[str] = record["holes"]  # type: ignore[assignment]

    seats = read_run_file(report, run_dir, record_path, run_file)

    decided: dict[str, str] = {}
    for entry in destinations:
        dest = entry["path"]
        if not check_path(report, run_dir, record_path, dest):
            continue
        header_digest = read_header(report, run_dir, record_path, dest, entry, object_id)
        read_gates(report, run_dir, record_path, dest)
        decided.update(
            read_ledger(report, run_dir, record_path, dest, object_id, header_digest, seats)
        )

    if seats is None:
        return report
    holes: set[str] = set()
    for seat in seats:
        if seat not in decided:
            report.add(INCOMPLETE, f"missing seat: {seat}")
        elif is_hole(decided[seat]):
            holes.add(seat)
            report.add(INCOMPLETE, f"hole: {seat} {decided[seat]}")
    known: set[str] = set()
    for name in declared:
        if name in seats:
            known.add(name)
        else:
            report.add(MALFORMED, f"{record_path}: unknown hole: {name}")
    if known != holes:
        report.add(MALFORMED, f"{record_path}: holes contradict the ledger")
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, metavar="RUN_DIR")
    parser.add_argument("generation", metavar="GEN")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = check_generation(args.run_dir, args.generation)
    for message in report.messages:
        print(message, file=sys.stderr)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
