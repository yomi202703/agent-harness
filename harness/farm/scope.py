#!/usr/bin/env python3
from __future__ import annotations

import re

_TOKEN = re.compile(r"\*\*/|\*\*|\*|\?|\[[^\]]*\]")


def _translate(pattern: str) -> re.Pattern[str]:
    out = []
    index = 0
    for match in _TOKEN.finditer(pattern):
        out.append(re.escape(pattern[index:match.start()]))
        token = match.group(0)
        if token == "**/":
            out.append(r"(?:[^/]+/)*")
        elif token == "**":
            out.append(r".*")
        elif token == "*":
            out.append(r"[^/]*")
        elif token == "?":
            out.append(r"[^/]")
        else:
            out.append(token)
        index = match.end()
    out.append(re.escape(pattern[index:]))
    return re.compile("".join(out) + r"\Z")


def matches(path: str, patterns: list[str]) -> bool:
    return any(_translate(p).match(path) for p in patterns)


def check_scope(changed: list[str], forbidden: list[str]) -> list[str]:
    issues = []
    for path in changed:
        if matches(path, forbidden):
            issues.append(f"{path}: touches forbidden_paths")
    return issues
