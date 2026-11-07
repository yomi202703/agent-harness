#!/usr/bin/env python3
"""Run the repository's complete deterministic validation route."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def skill_test_suites() -> list[Path]:
    """Every `skills/<name>/scripts/tests` directory, in name order.

    Discovered and not enumerated, because the defect this closes was a suite
    nothing ran: a list would need a second check that the list is complete,
    and a skill added tomorrow with a red suite is exactly what a gate is for.
    """
    # A suite whose tests were all cut (d-ah-20261108-061439) keeps only its
    # ledger; pytest exits 5 on a directory with nothing to collect.
    return sorted(p for p in ROOT.glob("skills/*/scripts/tests")
                  if p.is_dir() and any(p.glob("test_*.py")))


def route_commands() -> list[list[str]]:
    return [
        [sys.executable, "scripts/render_harness.py", "--check"],
        [sys.executable, "scripts/skillctl.py", "validate", "--all"],
        [sys.executable, "scripts/check_skill_lifecycle.py"],
        # Added 2026-10-25 from f-ah-20261025-175120: the investigate skill
        # landed without its inventory record and nothing on the route read
        # the inventory, so every later script-owned landing failed on main.
        [sys.executable, "skills/herdr-ops/scripts/non_grill_inventory.py"],
        [sys.executable, "scripts/check_decision_records.py"],
        [sys.executable, "scripts/check_always_loaded.py", "harness/global/CLAUDE.md"],
        # Added 2026-10-05 with the fourth governance role (d-ah-20261005-013713):
        # one record per premise that reality contradicted, append-only like the
        # ledger, and the hub's collection log beside them.
        [sys.executable, "scripts/check_failure_records.py"],
        [sys.executable, "scripts/repo_policy.py", "check"],
        # Added 2026-10-05 from f-ah-20261005-111717: the machine-wide pre-push
        # dispatcher was found overwritten by a lefthook stub that exits 0, and
        # the doctor that reads that wiring was consulted only at the moment of
        # commit, so the overwrite stood for an hour. On the route it is read
        # at every check.
        [sys.executable, "scripts/check_leak_wiring.py"],
        [sys.executable, "scripts/check_todo.py", "docs/TODO.jsonl"],
        # Runs each row's `done` and prints the satisfied ones. It exits 0
        # whether or not any row is stale (no --exit-on-satisfied), because a
        # closable row is work to do and not a broken tree; it exits 2 only
        # when a needle could not be evaluated at all. Measured 2026-10-01,
        # the first run over n=26 rows found 2 satisfied, one of them a needle
        # that had gone true on an unrelated string.
        [sys.executable, "scripts/run_todo_done.py", "docs/TODO.jsonl"],
        [sys.executable, "scripts/check_doc_roles.py"],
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
        # plan of the since-retired exsource skill, and n=7 of the n=8
        # re-derivable ones named an unrelated paragraph. Three mechanisms for deciding whether a cited line
        # still carries its claim were measured against those n=7 and all three
        # failed, so what runs here decides existence, and the claim half is
        # decided only where a citation carries its own anchor.
        [sys.executable, "scripts/check_plan_citations.py"],
        # pytest, not unittest discover: discover ran only the TestCase classes,
        # so every pytest-style test under tests/ was on no route (2026-11-08).
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        # Added 2026-11-08: two misplaced ledger lines reached main because the
        # evidence checker was on no route.
        [sys.executable, "scripts/check_test_evidence.py", "--static"],
        # Added 2026-10-02: d-ah-20261002-123208 measured the gap and
        # d-ah-20261002-133327 decided the shape. The route ran this
        # repository's own `tests/` and no skill's suite, so a change
        # committed inside skills/chatgpt-app broke a dependent skill's test
        # and the route reported green. One process per
        # suite, not one pytest over all of them: codex-ops and chatgpt-app
        # both hold a `tests/test_client.py` importing `client`, and one
        # process would resolve the name once.
        *([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
           str(suite.relative_to(ROOT))] for suite in skill_test_suites()),
    ]


def run(command: list[str]) -> tuple[list[str], int, str, float]:
    start = time.monotonic()
    completed = subprocess.run(command, cwd=ROOT, check=False, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return command, completed.returncode, completed.stdout, time.monotonic() - start


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list registered commands without running them")
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1),
                        help="commands run at once; every command runs and every failure is shown")
    args = parser.parse_args(argv)
    commands = route_commands()
    if args.list:
        for command in commands:
            print("CHECK " + " ".join(command))
        return 0
    failed = 0
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for command, code, output, seconds in pool.map(run, commands):
            print(f"CHECK {'ok  ' if code == 0 else 'FAIL'} {seconds:6.1f}s " + " ".join(command), flush=True)
            if code:
                failed += 1
                print(output.rstrip(), flush=True)
    print(f"CHECK-SUMMARY {len(commands) - failed}/{len(commands)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
