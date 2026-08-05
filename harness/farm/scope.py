#!/usr/bin/env python3
"""Is this diff inside the contract?

`fnmatch` alone is wrong here: its `*` crosses `/`, so `harness/*` would match
`harness/farm/deep/file.py` and a lane that owns one directory would silently
own the tree beneath it. Patterns are translated by hand so `**` crosses
separators and a single `*` does not, which is what everyone reading a glob in
a contract expects.

Forbidden beats owned. An overlap is a contract someone wrote carelessly, and
resolving it in favour of passing is how a gate becomes decoration.
"""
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


def check_scope(changed: list[str], owned: list[str],
                forbidden: list[str]) -> list[str]:
    issues = []
    for path in changed:
        if matches(path, forbidden):
            issues.append(f"{path}: touches forbidden_paths")
        elif not matches(path, owned):
            issues.append(f"{path}: outside owned_paths")
    return issues
