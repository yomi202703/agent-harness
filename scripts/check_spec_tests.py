#!/usr/bin/env python3
"""Refuse a Spec that carries test cases.

A Spec says what is wanted; it does not say how to test it. Tests derived from
a Spec only check that the code says what the text says, which is formal
verification's job, and they filled the suites (owner, 2026-11-08:
「specでtestを作成すること自体が間違いだろう」, 「加えてspecにテストケースを書くこと
自体を禁止にする.スクリプトで。」; d-ah-20261108-054540). A lane is judged by the
repository's common check, `python3 scripts/check.py`, instead of a Spec's
Acceptance.

Refused: an `## Acceptance` heading, and any line naming pytest or unittest,
a test file (`test_*.py`, `*_test.py`) or a test node (`::test_`).

Usage: check_spec_tests.py SPEC...   exits 1 and names each refused line.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = (
    (re.compile(r"^#{1,6}\s*Acceptance\b", re.I), "an Acceptance section"),
    (re.compile(r"\bpytest\b|\bunittest\b", re.I), "a test runner"),
    (re.compile(r"\btest_\w+\.py\b|\b\w+_test\.py\b"), "a test file"),
    (re.compile(r"::test_\w+"), "a test node"),
)


def test_cases(text: str) -> list[str]:
    """Each line of text that names a test case, as `line N: what: text`."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for pattern, what in PATTERNS:
            if pattern.search(line):
                found.append(f"line {number}: {what}: {line.strip()[:160]}")
                break
    return found


def main(argv: list[str] | None = None) -> int:
    paths = sys.argv[1:] if argv is None else argv
    if not paths:
        print("usage: check_spec_tests.py SPEC...", file=sys.stderr)
        return 2
    bad = 0
    for path in paths:
        for problem in test_cases(Path(path).read_text(encoding="utf-8")):
            print(f"spec-tests: {path}: {problem}", file=sys.stderr)
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
