#!/usr/bin/env python3
"""Read a fixing reviewer's report: the handed items it closes.

--prior-findings supplies the JSON list of existing earlier ids (`id` and
`finding`). `closed: R:I <disposition>: <reason>` retires a verified handed
item; the disposition is fixed, already resolved, wrong or out of scope
(d-ah-20261016-190818). A wrong closure requires
`closed: R:I wrong: test <path> passed: <reason>`, with a path starting
`_dev/explore/`; the admitted item also carries that path in `test`. A failed
lane test returned as wrong takes no passing test: its reason alone is asked
(docs/specs/keep-investigate.md item 5).
Only the shape is checked, not the file or its execution. Every other line is
free text. The report holds no `verdict:`, `checks:`, `diffstat:` or `finding:`
line, and makes no open item (docs/specs/lane-review-text.md item 3).
A report over 1500 bytes, one that holds such a line, and a `closed:` line not
in its shape or naming no earlier id are refused as review_malformed, naming
the line; send_back.py refuses them in the same words before it publishes.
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


SHAPES = ("`closed: <id> fixed: <reason>`, `closed: <id> already resolved: <reason>`, "
          "`closed: <id> out of scope: <reason>`, `closed: <id> wrong: test <path> passed: <reason>` "
          "with <path> under _dev/explore/, or, for a returned lane test, `closed: <id> wrong: <reason>`")
NO_LINE = re.compile(r"(?:- )?(verdict|checks|diffstat|finding):")


def parse_report(body: bytes, prior_findings=()) -> dict:
    """The closures of a fixing reviewer's report; Malformed for a report the
    round cannot read, naming the first line that makes it so."""
    if len(body) > MAX_BYTES:
        raise Malformed(f"the report holds more than {MAX_BYTES} bytes")
    lines = body.decode("utf-8", errors="replace").replace("\t", " ").splitlines()
    prior_ids = {row["id"] for row in prior_findings}
    lane_tests = {row["id"] for row in prior_findings if row.get("source") == "lane-test"}
    closed = {}
    for number, line in enumerate(lines, 1):
        line = line.strip()
        label = NO_LINE.match(line)
        if label:
            raise Malformed(f"line {number}: the report holds no `{label[1]}:` line; fix what you find, "
                            "and ask about what you cannot fix", number)
        if not re.match(r"(?:- )?closed:", line):
            continue
        closure = CLOSURE.fullmatch(line)
        test = None
        if closure and closure[2] == "wrong" and closure[1] not in lane_tests:
            test = WRONG_TEST.fullmatch(closure[3])
            if not test:
                closure = None
        if not closure:
            raise Malformed(f"line {number}: a `closed:` line reads {SHAPES}", number)
        if closure[1] not in prior_ids:
            raise Malformed(f"line {number}: {closure[1]} is no open item of an earlier round", number)
        closed[closure[1]] = {"id": closure[1], "disposition": closure[2], "reason": closure[3]}
        if test:
            closed[closure[1]]["test"] = test[1]
    return {"closed_items": list(closed.values())}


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
