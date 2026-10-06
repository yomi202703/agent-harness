#!/usr/bin/env python3
"""Validate a bounded reviewer report without exposing malformed content."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from typing import NoReturn

import _common as C

VERB = "review_summary"
MAX_BYTES = 1500


EXPECT = {
    1: "expected `verdict: ok`, `verdict: changes-needed` or `verdict: blocking`",
    2: "expected `checks: ` then one or more `<name>=pass|fail` tokens, one space apart, nothing else; or `checks: none named`",
    3: "expected `diffstat: <files> files, +<added> -<deleted>`",
    "finding": "expected `- [blocking] <path>:<line> <sentence>` or `- [minor] ...`, square brackets literal",
}


class Malformed(ValueError):
    """A refusal that names the line and the expected shape, never the line's text."""

    def __init__(self, message: str, line: int | None = None):
        super().__init__(message)
        self.line = line


def _refuse(line: int, what: str, expect, why: str = "") -> NoReturn:
    raise Malformed(f"line {line}: {what}" + (f" ({why})" if why else "") + f"; {EXPECT[expect]}", line)


def _checks_reason(line: str) -> str:
    if not line.startswith("checks: "):
        return "line does not start with `checks: `"
    for index, token in enumerate(line[len("checks: "):].split(" "), 1):
        if not re.fullmatch(r"[^\s=]+=(?:pass|fail)", token):
            return f"token {index} is not <name>=pass or <name>=fail; put counts and reasons in a finding"
    return ""


def _finding_reason(line: str) -> str:
    if not line.startswith("- "):
        return "line does not start with `- `"
    rest = line[2:]
    severity = re.match(r"\[(blocking|minor)\] ", rest)
    if not severity:
        return "severity is not `[blocking]` or `[minor]` in square brackets followed by a space"
    rest = rest[severity.end():]
    location = re.match(r"\S+:[1-9][0-9]*(?= \S)", rest)
    if not location:
        if re.match(r"\S+:[1-9][0-9]*$", rest):
            return "sentence missing after the location"
        return "location is not <path>:<line> with line >= 1; a commit-message finding cites <sha>:1"
    return ""


def parse_report(body: bytes) -> dict:
    if len(body) > MAX_BYTES:
        raise Malformed("report exceeds 1500 bytes; a review report is at most 8 lines and 1500 bytes "
                        "(a writer's report is not a review: check --report)")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise Malformed("report is not UTF-8") from None
    for number, line in enumerate(text.split("\n"), 1):
        if any(ord(c) < 32 for c in line):
            raise Malformed(f"line {number}: control characters are forbidden (tab or carriage return)", number)
    lines = text.splitlines()
    if "```" in text:
        raise Malformed("code fences are forbidden")
    for number, line in enumerate(lines, 1):
        if re.match(r"^(?:\+|-\S)", line):
            raise Malformed(f"line {number}: diff markers are forbidden (line starts with `+` or `-` without a space)",
                            number)
    if not 3 <= len(lines) <= 8:
        raise Malformed(f"report has {len(lines)} lines; expected three headers and at most five findings, "
                        "no blank lines")
    verdict = re.fullmatch(r"verdict: (ok|changes-needed|blocking)", lines[0])
    if not verdict:
        _refuse(1, "invalid verdict header", 1)
    checks = re.fullmatch(r"checks: (none named|[^\s=]+=(?:pass|fail)(?: [^\s=]+=(?:pass|fail))*)", lines[1])
    if not checks:
        _refuse(2, "invalid checks header", 2, _checks_reason(lines[1]))
    diffstat = re.fullmatch(r"diffstat: ([0-9]+) files, \+([0-9]+) -([0-9]+)", lines[2])
    if not diffstat:
        _refuse(3, "invalid diffstat header", 3)
    findings = []
    for number, line in enumerate(lines[3:], 4):
        if not re.fullmatch(r"- \[(blocking|minor)\] \S+:[1-9][0-9]* \S[^\n]*", line):
            _refuse(number, "invalid finding shape", "finding", _finding_reason(line))
        findings.append(line)
    return {"verdict": verdict[1], "checks": checks[1],
            "diffstat": lines[2][len("diffstat: "):], "findings": findings}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    C.begin()
    C.require_herdr_env()
    try:
        with Path(args.report).open("rb") as fh:
            result = parse_report(fh.read(MAX_BYTES + 1))
    except OSError:
        C.emit_error(VERB, "review_malformed", "report cannot be read")
    except Malformed as exc:
        C.emit_error(VERB, "review_malformed", str(exc), extra=None if exc.line is None else {"line": exc.line})
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
