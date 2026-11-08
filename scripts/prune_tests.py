#!/usr/bin/env python3
"""Delete tests that have caught no bug for 14 days.

A test earns its place by failing: by catching a change that broke what it
guards. One that never fails in any lane round costs time on every run and
guards nothing anyone has broken (owner, 2026-11-08: 「0かい再現が一定期間続いて
いるなら削除する機能でも追加するか.」, period 「14日」; d-ah-20261108-062051).

A test is a candidate when all of these hold:
  - it is in a suite scripts/check.py runs (tests/ or skills/*/scripts/tests/);
  - no recorded lane round or herdr run shows it failing, counted from
    `FAILED <test>` lines under _dev/farm/rounds/ and
    ~/.local/state/herdr-ops/runs/;
  - its `def` first entered history at least 14 days ago;
  - tests/KEEP.jsonl does not name it. That file lists the tests kept although
    they seldom fail, because what they guard is rare and costly to lose.

  prune_tests.py list    print each candidate and why
  prune_tests.py prune   delete the candidates, drop their EVIDENCE.jsonl lines
                         and record each in tests/DELETED.jsonl, so
                         scripts/deleted_tests.py can still run it
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAYS = 14
DECISION = "d-ah-20261108-062051"
KEEP = ROOT / "tests/KEEP.jsonl"
DELETED = ROOT / "tests/DELETED.jsonl"
# Lane rounds live in the main checkout, which a linked worktree shares only
# through its common git directory.
MAIN = Path(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip() or ROOT / ".git").parent
RECORDS = (MAIN / "_dev/farm/rounds", Path.home() / ".local/state/herdr-ops/runs")
FAILED = re.compile(r"FAILED ((?:tests|skills/[\w-]+/scripts/tests)/[\w/.-]*\.py)::((?:\w+::)?test_\w+)")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def suites() -> list[Path]:
    return [ROOT / "tests", *sorted(ROOT.glob("skills/*/scripts/tests"))]


def tests() -> list[tuple[str, str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """(node id, file, node) of every test function and test method."""
    found = []
    for suite in suites():
        for path in sorted(suite.glob("test_*.py")):
            relative = path.relative_to(ROOT).as_posix()
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                    found.append((f"{relative}::{node.name}", relative, node))
                elif isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                            found.append((f"{relative}::{node.name}::{item.name}", relative, item))
    return found


def caught() -> dict[str, int]:
    """Rounds in which each test failed; one round counts once."""
    seen: dict[str, set[str]] = {}
    for root in RECORDS:
        if not root.is_dir():
            continue
        for directory, _, files in os.walk(root):
            for name in files:
                if not name.endswith((".txt", ".json", ".log", ".md")):
                    continue
                path = os.path.join(directory, name)
                try:
                    text = open(path, errors="replace").read()
                except OSError:
                    continue
                where = re.sub(r"(round-\d+).*", r"\1", os.path.relpath(path, root))
                for match in FAILED.finditer(text):
                    seen.setdefault(f"{match[1]}::{match[2]}", set()).add(f"{root}:{where}")
    return {test: len(rounds) for test, rounds in seen.items()}


def added(relative: str, name: str) -> date | None:
    first = git("log", "--format=%cs", "--reverse", "-S", f"def {name}(", "--", relative).split()
    return date.fromisoformat(first[0]) if first else None


def kept() -> set[str]:
    if not KEEP.is_file():
        return set()
    return {json.loads(line)["test"] for line in KEEP.read_text(encoding="utf-8").splitlines() if line.strip()}


def candidates(today: date) -> list[dict]:
    counts, keep, out = caught(), kept(), []
    for test, relative, node in tests():
        if test in keep or counts.get(test, 0):
            continue
        day = added(relative, node.name)
        if day is None or today - day < timedelta(days=DAYS):
            continue
        out.append({"test": test, "added": day.isoformat(), "caught": 0})
    return out


def delete(selected: list[dict]) -> None:
    rev = git("rev-parse", "HEAD").strip()
    ledgers = {}
    for suite in suites():
        ledger = suite / "EVIDENCE.jsonl"
        if ledger.is_file():
            for line in ledger.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                if "guard" in record:
                    ledgers[record["guard"]] = record
    by_file: dict[str, set[tuple[str, ...]]] = {}
    for item in selected:
        path, *names = item["test"].split("::")
        by_file.setdefault(path, set()).add(tuple(names))
    for relative, names in by_file.items():
        path = ROOT / relative
        lines = path.read_text(encoding="utf-8").split("\n")
        spans = []
        for node in ast.parse("\n".join(lines)).body:
            def span(item):
                return (min([item.lineno] + [d.lineno for d in item.decorator_list]), item.end_lineno)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (node.name,) in names:
                spans.append(span(node))
            elif isinstance(node, ast.ClassDef):
                methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
                drop = [m for m in methods if (node.name, m.name) in names]
                rest = [m for m in methods if m.name.startswith("test") and m not in drop]
                spans += [span(node)] if drop and not rest else [span(m) for m in drop]
        for start, end in sorted(spans, reverse=True):
            del lines[start - 1:end]
        text = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines)).rstrip("\n") + "\n"
        tree = ast.parse(text)
        left = any(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in tree.body) or any(
            isinstance(n, ast.ClassDef) and any(isinstance(m, ast.FunctionDef) and m.name.startswith("test")
                                                for m in n.body) for n in tree.body)
        if left:
            path.write_text(text, encoding="utf-8")
        else:
            path.unlink()
    gone = {item["test"] for item in selected}
    for suite in suites():
        ledger = suite / "EVIDENCE.jsonl"
        if ledger.is_file():
            lines = ledger.read_text(encoding="utf-8").splitlines()
            ledger.write_text("".join(line + "\n" for line in lines
                                      if json.loads(line).get("guard") not in gone), encoding="utf-8")
    with DELETED.open("a", encoding="utf-8") as out:
        for item in selected:
            record = ledgers.get(item["test"], {})
            ground = record.get("ground", "grandfathered")
            out.write(json.dumps({"test": item["test"], "rev": rev, "ground": ground,
                                  "basis": record.get(ground, ""), "decision": DECISION,
                                  "added": item["added"], "caught": 0}, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("list", "prune"))
    args = parser.parse_args(argv)
    selected = candidates(date.today())
    for item in selected:
        print(json.dumps(item, ensure_ascii=False))
    if args.action == "prune" and selected:
        delete(selected)
    print(f"prune-tests: {len(selected)} candidate(s){' deleted' if args.action == 'prune' and selected else ''}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
