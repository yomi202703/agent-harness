#!/usr/bin/env python3
"""Validate a bounded reviewer report without exposing malformed content.

--prior-findings supplies the JSON list of existing earlier ids (`id` and
`finding`). Findings in the envelope are objects with `finding`.
`closed: R:I <disposition>: <reason>` retires a verified handed item; the
disposition is fixed, already resolved, wrong or out of scope
(d-ah-20261016-190818). A wrong closure requires
`closed: R:I wrong: test <path> passed: <reason>`, with a path starting
`_dev/explore/`; the admitted item also carries that path in `test`. A failed
lane test returned as wrong takes no passing test: its reason alone is asked
(docs/specs/keep-investigate.md item 5).
Only the shape is checked, not the file or its execution.
Only the 1500-byte bound and a verdict (ok or changes-needed) are required.
A finding is a line `finding: path:line sentence` with no severity
(docs/specs/escalation.md item 4). Checks and diffstat are
retained when supplied; other prose is ignored and counted. Unlocated findings
are located at report:1, and invalid closures are listed by line number in
rejected_closures. This tolerance is the existing report contract.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

import _common as C

VERB = "review_summary"
MAX_BYTES = 1500
CLOSURE = re.compile(r"(?:- )?closed: ([1-9][0-9]*:[1-9][0-9]*) (fixed|already resolved|wrong|out of scope): (\S.*)")
WRONG_TEST = re.compile(r"test (_dev/explore/\S+) passed: (\S.*)")


class Malformed(ValueError):
    """A refusal that names the line and the expected shape, never the line's text."""

    def __init__(self, message: str, line: int | None = None):
        super().__init__(message)
        self.line = line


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
    required. A line starting `finding: ` is a finding; one with no
    <path>:<line> is located at report:1 rather than dropped. Explicit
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
    verdict = next((m for m in (re.fullmatch(r"verdict: (ok|changes-needed)", l.strip()) for l in lines) if m),
                   None)
    if not verdict:
        raise Malformed("no line reads `verdict: ok` or `verdict: changes-needed`")
    checks = next((m[1] for m in (re.fullmatch(r"checks: (.+)", l.strip()) for l in lines) if m), "none named")
    diffstat = next((m[1] for m in (re.fullmatch(r"diffstat: (.+)", l.strip()) for l in lines) if m), "")
    prior_ids = set(prior_ids) | {row["id"] for row in prior_findings}
    lane_tests = {row["id"] for row in prior_findings if row.get("source") == "lane-test"}
    findings, closed, rejected, ignored = [], {}, [], 0
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if re.match(r"(?:- )?closed:", line):
            closure = CLOSURE.fullmatch(line)
            test = None
            if closure and closure[2] == "wrong" and closure[1] not in lane_tests:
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
        head = re.match(r"finding: ", line)
        if not head:
            ignored += bool(line) and not re.fullmatch(r"(?:verdict|checks|diffstat): .*", line)
            continue
        if not re.fullmatch(r"finding: \S+:[1-9][0-9]* \S.*", line):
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
