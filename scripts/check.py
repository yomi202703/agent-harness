#!/usr/bin/env python3
"""Run the repository's complete deterministic validation route."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def route_commands() -> list[list[str]]:
    return [
        [sys.executable, "scripts/render_harness.py", "--check"],
        [sys.executable, "scripts/skillctl.py", "validate", "--all"],
        [sys.executable, "scripts/check_decision_records.py"],
        [sys.executable, "scripts/check_always_loaded.py", "harness/global/CLAUDE.md"],
        [sys.executable, "scripts/check_todo.py", "docs/TODO.jsonl"],
        # Runs each row's `done` and prints the satisfied ones. It exits 0
        # whether or not any row is stale (no --exit-on-satisfied), because a
        # closable row is work to do and not a broken tree; it exits 2 only
        # when a needle could not be evaluated at all. Measured 2026-10-01,
        # the first run over n=26 rows found 2 satisfied, one of them a needle
        # that had gone true on an unrelated string.
        [sys.executable, "scripts/run_todo_done.py", "docs/TODO.jsonl"],
        [sys.executable, "scripts/check_doc_roles.py"],
        [sys.executable, "scripts/check_doc_script_gate.py"],
        # Added 2026-10-01 with the role split: the layer became an index plus
        # four conditional-read documents, and nothing checked that a pointer
        # could be followed. The one pointer that existed before resolved from
        # the repository root and from nowhere else, though the document holding
        # it is read by every session whatever its working directory.
        [sys.executable, "scripts/check_doc_pointers.py"],
        # Added 2026-10-01 (d-ah-20261001-231348). The ledger is append-only, so
        # a superseded unit reads exactly as it did when it was in force and
        # only the relation file knows otherwise. Measured that day: n=33
        # citations across n=24 live files sent a reader to an answer that had
        # been replaced, and the oldest had been standing since 2026-07-30.
        [sys.executable, "scripts/check_superseded_citations.py"],
        # Added 2026-10-01 (d-ah-20261001-231846). Ten trees on this machine held the
        # pair and all ten were right, by habit: no document stated the rule and
        # no command observed it. This repository's own root AGENTS.md said so.
        [sys.executable, "scripts/check_repo_doc_pair.py"],
        # Added 2026-10-01 (d-ah-20261001-234802, superseded in part by
        # d-ah-20261002-001045). Seven rules out of the shape the
        # always-loaded layer draws, each one git command, each measured across
        # the nine repositories on this machine before it was written. The queue
        # row that asked for this said the rules belong to a checker aimed at a
        # target repository rather than to this tree's route; it runs here too
        # because this tree is one of the nine and passes, and a checker in no
        # route is a checker nobody runs.
        [sys.executable, "scripts/check_repo_shape.py"],
        # Added 2026-10-02 (d-ah-20261002-003347 named the file; the measurement
        # that shaped it is its own unit). A plan citing a companion by line was
        # checked only by a session remembering to re-derive it, and the memory
        # failed: a record claimed round 57 audited all twelve citations in the
        # exsource-jev plan, and n=7 of the n=8 re-derivable ones named an
        # unrelated paragraph. Three mechanisms for deciding whether a cited line
        # still carries its claim were measured against those n=7 and all three
        # failed, so what runs here decides existence, and the claim half is
        # decided only where a citation carries its own anchor.
        [sys.executable, "scripts/check_plan_citations.py"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list registered commands without running them")
    args = parser.parse_args(argv)
    for command in route_commands():
        print("CHECK " + " ".join(command), flush=True)
        if args.list:
            continue
        completed = subprocess.run(command, cwd=ROOT, check=False)
        if completed.returncode:
            return completed.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
