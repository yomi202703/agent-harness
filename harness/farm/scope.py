#!/usr/bin/env python3
"""Is this diff inside the contract?

`fnmatch` alone is wrong here: its `*` crosses `/`, so `harness/*` would match
`harness/farm/deep/file.py` and a lane that owns one directory would silently
own the tree beneath it. Patterns are translated by hand so `**` crosses
separators and a single `*` does not, which is what everyone reading a glob in
a contract expects.

Only forbidden paths refuse a change (owner, 2026-10-29: 「本来触れるのを決めるのではなく
触っていけないファイル/フォルダだけを指定されているべきだ」 and 「GO」). Owned paths no
longer limit a lane; lanes that touch the same file meet at the PR and landing.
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
    return issues
