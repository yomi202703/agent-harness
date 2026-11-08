#!/usr/bin/env python3
"""Run deleted tests against the current code, to see whether a bug came back.

The suites were cut on 2026-11-08: every Spec-derived test
(d-ah-20261108-054540) and every test that never caught a bug in a lane round
(d-ah-20261108-061439). The owner kept the means to look: 「それにより同じバグが
再現したらびっくりだな。その時は興味深いからちゃんと確認できる状態で記録しておこう」.
tests/DELETED.jsonl holds one line per deleted test: its node id, the
revision whose file still held it, its evidence ground and basis, and the
decision that deleted it.

  deleted_tests.py list [TEXT]          lines whose test or basis contains TEXT
  deleted_tests.py run [TEXT] [--all]   restore each matching test's file from
                                        its revision into a throwaway worktree of
                                        HEAD and run it there

`run` reports each test as passed (the old behaviour still holds), failed
(a deleted test would have caught a change: look at it) or error (it no longer
runs against this code, for example a helper it imported is gone). Nothing in
the repository is changed.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "tests/DELETED.jsonl"


def git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def entries(text: str | None) -> list[dict]:
    rows = [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if not text or text in r["test"] or text in r.get("basis", "")]


def run(selected: list[dict]) -> int:
    if not selected:
        print("deleted-tests: nothing matches", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="deleted-tests-") as temporary:
        tree = Path(temporary) / "tree"
        git("worktree", "add", "--quiet", "--detach", str(tree), "HEAD")
        try:
            nodes, origin = [], {}
            by_file = defaultdict(list)
            for row in selected:
                path, _, name = row["test"].partition("::")
                by_file[(row["rev"], path)].append((name, row))
            for (rev, path), tests in by_file.items():
                # Beside the original path, so the file's own ROOT arithmetic holds;
                # a new name, so it never collides with a kept file of that name.
                target = tree / path
                target = target.with_name(f"{target.stem}_deleted_{rev[:8]}.py")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(git("show", f"{rev}:{path}"), encoding="utf-8")
                for name, row in tests:
                    node = f"{target.relative_to(tree)}::{name}"
                    nodes.append(node)
                    origin[node] = row["test"]
            done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", *nodes],
                                  cwd=tree, capture_output=True, text=True)
            outcome = {}
            for line in done.stdout.splitlines():
                match = re.match(r"(PASSED|FAILED|ERROR) (\S+?)(?:\[[^\]]*\])?(?: - .*)?$", line)
                if match and match[2] in origin:
                    state = {"PASSED": "passed", "FAILED": "failed", "ERROR": "error"}[match[1]]
                    if outcome.get(match[2]) in (None, "passed"):
                        outcome[match[2]] = state
            for node in nodes:
                print(json.dumps({"test": origin[node], "result": outcome.get(node, "error")}, ensure_ascii=False))
            failed = [n for n in nodes if outcome.get(n) == "failed"]
            print(f"deleted-tests: {len(nodes)} run, {len(failed)} failed, "
                  f"{sum(outcome.get(n, 'error') == 'error' for n in nodes)} could not run", file=sys.stderr)
            return 1 if failed else 0
        finally:
            git("worktree", "remove", "--force", str(tree))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("list", "run"))
    parser.add_argument("text", nargs="?", help="select lines whose test or basis contains it")
    parser.add_argument("--all", action="store_true", help="run every deleted test")
    args = parser.parse_args(argv)
    if args.action == "run" and not args.text and not args.all:
        parser.error("run needs TEXT or --all")
    selected = entries(args.text)
    if args.action == "list":
        for row in selected:
            print(json.dumps(row, ensure_ascii=False))
        return 0
    return run(selected)


if __name__ == "__main__":
    raise SystemExit(main())
