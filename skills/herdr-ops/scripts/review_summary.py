#!/usr/bin/env python3
"""Validate a bounded reviewer report without exposing malformed content."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

import _common as C

VERB = "review_summary"
MAX_BYTES = 1500


def parse_report(body: bytes) -> dict:
    if len(body) > MAX_BYTES:
        raise ValueError("report exceeds 1500 bytes")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("report is not UTF-8") from None
    if any(ord(c) < 32 and c != "\n" for c in text):
        raise ValueError("control characters are forbidden")
    lines = text.splitlines()
    if "```" in text or any(re.match(r"^(?:\+|-\S)", line) for line in lines):
        raise ValueError("diff markers or code fences are forbidden")
    if not 3 <= len(lines) <= 8:
        raise ValueError("expected three headers and at most five findings")
    verdict = re.fullmatch(r"verdict: (ok|changes-needed|blocking)", lines[0])
    if not verdict:
        raise ValueError("invalid verdict header")
    checks = re.fullmatch(r"checks: (none named|[^\s=]+=(?:pass|fail)(?: [^\s=]+=(?:pass|fail))*)", lines[1])
    if not checks:
        raise ValueError("invalid checks header")
    diffstat = re.fullmatch(r"diffstat: ([0-9]+) files, \+([0-9]+) -([0-9]+)", lines[2])
    if not diffstat:
        raise ValueError("invalid diffstat header")
    findings = []
    for line in lines[3:]:
        if not re.fullmatch(r"- \[(blocking|minor)\] \S+:[1-9][0-9]* \S[^\n]*", line):
            raise ValueError("invalid finding shape")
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
    except ValueError as exc:
        C.emit_error(VERB, "review_malformed", str(exc))
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
