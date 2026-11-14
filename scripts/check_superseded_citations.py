#!/usr/bin/env python3
"""A live file citing a superseded decision must name what superseded it.

A decision id in a comment, a README or a test is there so a reader can find out
why the code is the way it is. When the ledger has since superseded that unit,
the reader lands on the old answer and nothing on the page says so -- the
ledger is append-only, so the superseded record reads exactly as it did when it
was in force, and only the relation file knows otherwise.

This does not ask anyone to chase citations through history. It asks that a
citation in a file somebody is expected to act on carries the successor's id
beside it, so the reader's next step is one grep rather than a walk through
`docs/decisions/relations/`.

What is out of scope, and why each one is history rather than an oversight:

  - `docs/decisions/` -- the ledger. A unit records what was decided on its
    date, and editing an old record to name a later one is the rewrite the
    append-only rule exists to prevent.
  - `_dev/` -- drafts and frozen archives, written against the ledger as it
    stood. This includes `_dev/archive/decisions/`, the retired documents
    under `_dev/archive/`, and the dated plans in `_dev/archive/superpowers/`.
  - The former archive locations under `docs/archive/` and `docs/superpowers/`
    remain excluded when inspecting an older tree.
  - Contracts of lanes with a close record under `docs/lanes/closed/` record why a
    finished lane was shaped as it was. They are history, like decision units;
    contracts of open lanes and contracts absent from the registry stay live.
  The three entries below were added by d-ah-20261026-020535.
  - `docs/failures/` -- failure records are append-only like the ledger, and
    each one states a premise as it stood when it broke.
  - `tests/DELETED.jsonl`, the record of removed tests: each line names the
    decision its removal was made under.
  - The record files under `docs/human-input/` and `docs/lanes/`, and every
    state record under `docs/rows/` but the current one of a row whose status
    is not terminal: each is written once and never rewritten
    (docs/specs/local-main-pr-only.md item 2). The Spec a terminal row names
    is that row's history the way a closed lane's contract is; the Spec of an
    open row stays live.
  - A Spec under `docs/specs/` whose SHA-256 a decision unit records: an
    admitted Spec is immutable (d-ah-20261008-171106; d-ah-20261009-015116
    replaced only its validator clauses), and naming a successor in it would
    break the hash its admission names.

A unit may be superseded in part: two of this repository's relations supersede
one rejected alternative of their object and leave the rest standing. The
requirement is the same either way, and it is the weaker of the two readings --
name the successor, which lets a reader see what changed, rather than stop
citing the object, which would lose why the thing exists at all.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402
RELATIONS = Path("docs/decisions/relations")
TERMINAL = {"done", "dropped"}

SUBJECT_RE = re.compile(r"^- subject:\s*(\S+)\s*$", re.M)
OBJECT_RE = re.compile(r"^- object:\s*(\S+)\s*$", re.M)
TYPE_RE = re.compile(r"^- type:\s*(\S+)\s*$", re.M)
# d-ah-20260730-018 and d-ah-20261001-231348 are both live id shapes: the suffix
# is a counter on the early records and a clock time on the later ones. The
# second example used to be a unit this file had no other business citing, and
# a peer session superseded it hours after this check shipped, so the check
# fired on its own source. An illustrative id is still a citation; the one
# named here is this file's own decision, where firing would be correct.
DIGEST_RE = re.compile(r"\b[0-9a-f]{64}\b")
UNIT_ID_RE = re.compile(r"\b(d-[a-z]+-(\d{8})-(\d+))\b")

EXCLUDED_PREFIXES = (
    "docs/decisions/",
    # Former archive locations remain historical in older trees and fixtures.
    "docs/archive/",
    "docs/superpowers/",
    "_dev/",
    "docs/failures/",
    # One file per record, never rewritten (local-main-pr-only item 2): each
    # states what held when it was written, as a decision unit does. A row's
    # state records are judged in terminal_rows instead.
    "docs/human-input/",
    "docs/lanes/",
)
# The shared files the records replaced, while a tree still holds them, and
# the record of removed tests: each line states the decision a removal was
# made under, as a decision unit does.
EXCLUDED_FILES: tuple[str, ...] = ("docs/TODO.jsonl", "docs/TODO.done.jsonl", "docs/human-input.jsonl",
                                   "tests/DELETED.jsonl")


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def supersessions(relations_dir: Path) -> dict[str, list[str]]:
    """superseded id -> the ids that superseded it, in file order. A ledger
    holding `.json` relations is read in that form (decisions-json item 1)."""
    out: dict[str, list[str]] = {}
    paths = sorted(relations_dir.glob("r-*.json"))
    for path in paths:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("type") == "supersedes":
            subject, obj = record.get("subject"), record.get("object")
            if isinstance(subject, str) and isinstance(obj, str) and subject and obj:
                out.setdefault(obj, []).append(subject)
    if paths:
        return out
    for path in sorted(relations_dir.glob("r-*.md")):
        text = path.read_text(encoding="utf-8")
        kind = TYPE_RE.search(text)
        if not kind or kind.group(1) != "supersedes":
            continue
        subject, obj = SUBJECT_RE.search(text), OBJECT_RE.search(text)
        if subject and obj:
            out.setdefault(obj.group(1), []).append(subject.group(1))
    return out


def names(text: str, successor: str, superseded: str) -> bool:
    """Whether `text` names `successor`, in full or in the shorthand form.

    `README.md` writes a pair as ``d-ah-20260730-018.md`` and ``-037.md``, which
    is how this repository has always cited two records from one day. Reading
    only full ids would report that line as missing the successor it is holding
    two words away. The shorthand counts only when the two ids share a date, so
    a bare ``-037`` elsewhere in a file cannot stand in for a successor from
    some other day.
    """
    if successor in text:
        return True
    new = UNIT_ID_RE.fullmatch(successor)
    old = UNIT_ID_RE.fullmatch(superseded)
    if not new or not old or new.group(2) != old.group(2):
        return False
    return re.search(rf"-{re.escape(new.group(3))}\b", text) is not None


def tracked_files(root: Path) -> list[str]:
    result = subprocess.run(
        ("git", "-C", str(root), "ls-files"),
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {result.stderr.strip()}")
    return result.stdout.split()


def in_scope(relative: str) -> bool:
    return not (relative.startswith(EXCLUDED_PREFIXES) or relative in EXCLUDED_FILES)


def closed_lane_contracts(root: Path) -> set[str]:
    """Historical contracts, identified by the lanes' close records."""
    try:
        lanes = records.lanes(root)
    except records.RecordError as exc:
        raise RuntimeError(str(exc)) from exc
    closed: set[str] = set()
    for row in lanes:
        if row.get("closed_at"):
            contract = row.get("contract")
            if not isinstance(contract, str) or not contract.startswith("contracts/"):
                raise RuntimeError(f"{records.LANES_OPENED}: closed lane {row.get('lane')} "
                                   "needs a contract under contracts/")
            closed.add(contract)
    return closed


def terminal_rows(root: Path) -> tuple[set[str], set[str]]:
    """The Specs that terminal rows name, and the state records that are
    history: every one but the current record of a row that is not terminal."""
    try:
        states = records.row_states(root)
    except records.RecordError as exc:
        raise RuntimeError(str(exc)) from exc
    specs: set[str] = set()
    history: set[str] = set()
    for row_states in states.values():
        current = row_states[-1][1]
        terminal = current.get("status") in TERMINAL
        if terminal and isinstance(current.get("spec"), str):
            specs.add(current["spec"])
        kept = row_states if terminal else row_states[:-1]
        history.update(f"{records.ROWS}/{identity}.json" for identity, _ in kept)
    return specs, history


def pinned_digests(units_dir: Path) -> set[str]:
    """Every SHA-256 a decision unit records, such as an admitted Spec's."""
    paths = sorted(units_dir.glob("*.json")) or sorted(units_dir.glob("*.md"))
    return {digest for path in paths
            for digest in DIGEST_RE.findall(path.read_text(encoding="utf-8"))}


def check_tree(root: Path, relations_dir: Path) -> Result:
    if not relations_dir.is_dir():
        return Result(errors=(f"no relations directory at {relations_dir}",))
    superseded_by = supersessions(relations_dir)
    if not superseded_by:
        return Result(errors=(
            f"no supersedes relation found in {relations_dir}; a check that "
            "can report nothing cannot report a pass",))
    violations: list[str] = []
    closed_specs, row_history = terminal_rows(root)
    history = closed_lane_contracts(root) | closed_specs | row_history
    pinned = pinned_digests(relations_dir.parent / "units")
    for relative in tracked_files(root):
        if not in_scope(relative) or relative in history:
            continue
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if (relative.startswith("docs/specs/")
                and hashlib.sha256(path.read_bytes()).hexdigest() in pinned):
            continue
        unnamed = [
            (old, new) for old, successors in superseded_by.items()
            if old in text
            for new in [successors]
            if not any(names(text, s, old) for s in successors)
        ]
        if not unnamed:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for old, successors in unnamed:
                if old in line:
                    violations.append(
                        f"{relative}:{number}: {old} was superseded by "
                        f"{', '.join(successors)}; name the successor here, or "
                        "drop the citation if it is no longer why this exists")
    return Result(violations=tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A live file citing a superseded decision must name what "
                    "superseded it.")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        result = check_tree(root, root / RELATIONS)
    except RuntimeError as exc:
        print(f"superseded-citations: {exc}", file=sys.stderr)
        return 2
    for error in result.errors:
        print(f"superseded-citations: {error}", file=sys.stderr)
    for violation in result.violations:
        print(violation, file=sys.stderr)
    if result.returncode == 0:
        print("SUPERSEDED-CITATIONS-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
