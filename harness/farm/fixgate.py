#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

FIX_SUBJECT = re.compile(r"^fix(\([^)]*\))?!?:")

_scope_path = Path(__file__).resolve().parent / "scope.py"
_spec = importlib.util.spec_from_file_location("farm_scope", _scope_path)
assert _spec and _spec.loader
_scope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scope)


def is_fix_subject(subject: str) -> bool:
    return bool(FIX_SUBJECT.match(subject.strip()))


def check_fix_commits(commits: list[tuple[str, str, list[str]]],
                      test_paths: list[str]) -> list[str]:
    issues = []
    for sha, subject, changed in commits:
        if not is_fix_subject(subject):
            continue
        if not any(_scope.matches(path, test_paths) for path in changed):
            issues.append(
                f"{sha[:7]} {subject!r}: a fix commit with no test file change; "
                "the reproduction goes in the same commit")
    return issues
