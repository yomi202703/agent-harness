#!/usr/bin/env python3
"""Validate a bounded reviewer report without exposing malformed content.

--prior-findings supplies the JSON list of existing earlier ids (`id` and
`finding`). Findings in the envelope are objects with `finding`.
`closed: R:I <disposition>: <reason>` retires a verified handed item; the
disposition is fixed, already resolved, wrong or out of scope
(d-ah-20261016-190818). A wrong closure requires
`closed: R:I wrong: test <path> passed: <reason>`, with a path starting
`_dev/explore/`; the admitted item also carries that path in `test`.
Only the shape is checked, not the file or its execution.
Only the 1500-byte bound and a verdict are required. Checks and diffstat are
retained when supplied; other prose is ignored and counted. Unlocated findings
are located at report:1, and invalid closures are listed by line number in
rejected_closures. This tolerance is the existing report contract.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import NoReturn

import _common as C

VERB = "review_summary"
MAX_BYTES = 1500
CLOSURE = re.compile(r"(?:- )?closed: ([1-9][0-9]*:[1-9][0-9]*) (fixed|already resolved|wrong|out of scope): (\S.*)")
WRONG_TEST = re.compile(r"test (_dev/explore/\S+) passed: (\S.*)")


EXPECT = {
    1: "expected `verdict: ok`, `verdict: changes-needed` or `verdict: blocking`",
    2: "expected `checks: ` then one or more `<name>=pass|fail` tokens, one space apart, nothing else; or `checks: none named`",
    3: "expected `diffstat: <files> files, +<added> -<deleted>`",
    "finding": "expected `- [<blocking or minor>] <path>:<line> <sentence>`, square brackets literal",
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


def load_prior(path):
    """Read the explicit id registry supplied to both brief and validator."""
    if path is None:
        return []
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise Malformed("prior findings must be a list")
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                or not re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*", row["id"])
                or row["id"] in ids or not isinstance(row.get("finding"), str)):
            raise Malformed("prior findings require unique round:index ids and finding text")
        ids.add(row["id"])
    return rows


def parse_report(body: bytes, prior_ids=(), prior_findings=()) -> dict:
    """Read the verdict and the finding lines; ignore every other line.

    The owner does not read reports, so their shape is not enforced
    (d-ah-20261016-170728): only the 1500-byte bound and a verdict line are
    required. A line starting `- [blocking]` or `- [minor]` is a finding; one
    with no <path>:<line> is located at report:1 rather than dropped. Explicit
    closure lines name a prior id, disposition and
    one-line reason. A wrong closure must name a passing test under
    `_dev/explore/`, returned in its `test` field; a `closed:` line that
    does not meet its shape is listed by line number
    in `rejected_closures`, so a lost closure is visible. Other lines (notes,
    a fixed list, wrapped text) are counted in `ignored` and never echoed.
    """
    if len(body) > MAX_BYTES:
        raise Malformed("report exceeds 1500 bytes")
    lines = body.decode("utf-8", errors="replace").replace("\t", " ").splitlines()
    verdict = next((m for m in (re.fullmatch(r"verdict: (ok|changes-needed|blocking)", l.strip()) for l in lines) if m),
                   None)
    if not verdict:
        raise Malformed("no line reads `verdict: ok`, `verdict: changes-needed` or `verdict: blocking`")
    checks = next((m[1] for m in (re.fullmatch(r"checks: (.+)", l.strip()) for l in lines) if m), "none named")
    diffstat = next((m[1] for m in (re.fullmatch(r"diffstat: (.+)", l.strip()) for l in lines) if m), "")
    prior_ids = set(prior_ids) | {row["id"] for row in prior_findings}
    findings, closed, rejected, ignored = [], {}, [], 0
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if re.match(r"(?:- )?closed:", line):
            closure = CLOSURE.fullmatch(line)
            test = None
            if closure and closure[2] == "wrong":
                test = WRONG_TEST.fullmatch(closure[3])
                if not test:
                    closure = None
            if closure and closure[1] in prior_ids:
                closed[closure[1]] = {"id": closure[1], "disposition": closure[2], "reason": closure[3]}
                if test:
                    closed[closure[1]]["test"] = test[1]
            else:
                rejected.append(number)
            continue
        head = re.match(r"- \[(blocking|minor)\] ", line)
        if not head:
            ignored += bool(line) and not re.fullmatch(r"(?:verdict|checks|diffstat): .*", line)
            continue
        if not re.fullmatch(r"- \[(blocking|minor)\] \S+:[1-9][0-9]* \S.*", line):
            line = line[:head.end()] + "report:1 " + (line[head.end():] or "(no sentence)")
        findings.append({"finding": line})
    return {"verdict": verdict[1], "checks": checks, "diffstat": diffstat, "findings": findings,
            "closed_items": list(closed.values()), "rejected_closures": rejected, "ignored": ignored}


def main(argv: list[str] | None = None) -> None:
    parser = C.ArgumentParser(prog="review_summary.py", description=__doc__,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", required=True)
    parser.add_argument("--prior-findings", help="JSON list of earlier findings with id and finding fields")
    args = parser.parse_args(argv)
    C.begin()
    C.require_herdr_env()
    try:
        prior = load_prior(args.prior_findings)
        with Path(args.report).open("rb") as fh:
            result = parse_report(fh.read(MAX_BYTES + 1), prior_findings=prior)
    except OSError:
        C.emit_error(VERB, "review_malformed", "report cannot be read")
    except Malformed as exc:
        C.emit_error(VERB, "review_malformed", str(exc), extra=None if exc.line is None else {"line": exc.line})
    except (ValueError, TypeError):
        C.emit_error(VERB, "review_malformed", "invalid prior findings registry")
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
