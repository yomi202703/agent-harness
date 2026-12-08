#!/usr/bin/env python3
"""Send back to the round what a lane worker has for it: its report, a question
that needs a decision, or that it cannot go on (docs/specs/lane-review-text.md
item 2).

`report` publishes REPORT.tmp as REPORT with its identity receipt, as
publish_report.py does; for the round's fixing reviewer it first refuses, with
the reason, a report the round cannot read (review_summary.py). `question` and
`blocked` append a `needs-decision:` or `blocked:` line with its key to
REPORT.status, which the round reads. Nothing is written when a call is
refused (exit 2).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reports as P  # noqa: E402
import _run_state as R  # noqa: E402
import review_summary as V  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
STATUS_LABELS = {"question": "needs-decision", "blocked": "blocked"}


class Refused(Exception):
    pass


def round_files(report: str) -> tuple[Path, Path]:
    """The round's ledger and its registry of earlier items, beside the
    directory spawn.py allocates for the report."""
    directory = Path(report).absolute().parent.parent
    return directory / "ledger.json", directory / "prior-findings.json"


def role_of(report: str, attempt_id: str) -> str | None:
    """The role the round's ledger gives the attempt; None when it names none."""
    ledger, _ = round_files(report)
    try:
        created = json.loads(ledger.read_text(encoding="utf-8")).get("created", [])
    except (OSError, ValueError, AttributeError):
        return None
    for entry in created if isinstance(created, list) else []:
        if isinstance(entry, dict) and entry.get("attempt_id") == attempt_id:
            return entry.get("role")
    return None


def guide(report: str | None, attempt_id: str | None) -> str:
    """What --help says, with the worker's own paths when --report is given."""
    report = str(Path(report).absolute()) if report else "REPORT"
    scratch = os.path.join(os.path.dirname(report), "scratch") if report != "REPORT" else "the scratch directory beside REPORT"
    role = role_of(report, attempt_id) if report != "REPORT" and attempt_id else None
    text = (
        "Run every action with the --report and --attempt-id of your brief.\n\n"
        f"report: write your report to {report}.tmp, in the same directory, then run `report`. It publishes the "
        f"report as {report} with a receipt that records your attempt's identity outside the freeform body. "
        "The report is completed only after the controller observes your final response: after `report`, "
        "end your response.\n\n"
        "question --key KEY TEXT: when you need a decision from me, ask it. It appends "
        f"`needs-decision: [key=KEY] TEXT` to {report}.status. End your turn after it; I answer in your pane. "
        "Use distinct keys for distinct questions; asking again with a key revises that question. KEY starts "
        "with a letter or digit and holds letters, digits, `_`, `.` and `-`. TEXT is one line: its line breaks "
        "become spaces.\n\n"
        "blocked --key KEY TEXT: when you cannot continue, say why. It appends `blocked: [key=KEY] TEXT` there, "
        "in the same way. End your turn after it; I answer in your pane.\n\n"
        f"Put any scratch you make (logs, clones, builds) under {scratch}; when a tool must write under /tmp "
        f"instead, append each such path as one line to {report}.scratch. That scratch is removed when the run "
        "is cleaned up; the report and status file are kept.\n"
    )
    if role != "writer":
        text += (
            "\nThe fixing reviewer's report: at most "
            f"{V.MAX_BYTES} bytes of free text, with one line for each handed item you close, using the item's "
            f"id: {V.SHAPES}. It holds no `verdict:`, `checks:`, `diffstat:` or `finding:` line: what you find, "
            "fix; what you cannot fix within the Spec, or what needs the owner or an act that cannot be undone, "
            "ask about with `question`. `report` refuses a report the round cannot read and says why; nothing is "
            "published then.\n"
        )
    return text


def owned(report: str, attempt_id: str) -> None:
    """Refuse a report channel that is not this attempt's."""
    try:
        request = R.read_json(report + ".identity.json")
        if not isinstance(request, dict) or request.get("attempt_id") != attempt_id or P.identity(request) != request:
            raise ValueError
    except (OSError, ValueError, TypeError):
        raise Refused(f"{report} does not belong to attempt {attempt_id}, so give the --report and "
                      "--attempt-id your brief names") from None


def publish(report: str, attempt_id: str) -> str:
    owned(report, attempt_id)
    source = Path(report + ".tmp")
    if not source.is_file():
        raise Refused(f"{source} does not exist, so write the report there first")
    if role_of(report, attempt_id) == "reviewer":
        _, registry = round_files(report)
        try:
            prior = V.load_prior(registry) if registry.exists() else []
            V.parse_report(source.read_bytes()[:V.MAX_BYTES + 1], prior_findings=prior)
        except V.Malformed as exc:
            raise Refused(f"the round cannot read the report in {source}, so edit what this names and run "
                          f"`report` again: {exc}") from None
        except (OSError, ValueError, TypeError) as exc:
            raise Refused(f"the round's earlier items in {registry} cannot be read, so ask about it with "
                          f"`question`: {exc}") from None
    try:
        P.publish(report, attempt_id, str(source))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise Refused(f"the report in {source} cannot be published, so change what this names: {exc}") from None
    return (f"Published {report}. End your response now: the report is completed only after the controller "
            "observes your final response.")


def append_status(report: str, attempt_id: str, action: str, key: str, text: str) -> str:
    owned(report, attempt_id)
    if not KEY.fullmatch(key):
        raise Refused(f"--key {key!r} is not a key, so give one that starts with a letter or digit and holds "
                      "only letters, digits, `_`, `.` and `-`")
    text = " ".join(text.split())
    if not text:
        raise Refused(f"{action} has no TEXT, so give the text of the {action} after --key KEY")
    status = report + ".status"
    line = f"{STATUS_LABELS[action]}: [key={key}] {text}\n".encode("utf-8")
    fd = os.open(status, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        # The round reads only whole lines: one left without its newline
        # would take this one into it.
        size = os.fstat(fd).st_size
        if size:
            with open(status, "rb") as fh:
                fh.seek(size - 1)
                if fh.read(1) != b"\n":
                    line = b"\n" + line
        os.write(fd, line)
    finally:
        os.close(fd)
    what = "Asked" if action == "question" else "Said you cannot go on"
    return f"{what} with key {key}. End your turn now; I answer in your pane."


def parser(report: str | None, attempt_id: str | None) -> argparse.ArgumentParser:
    main = OneLineParser(prog="send_back.py", description=__doc__, epilog=guide(report, attempt_id),
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    main.add_argument("--report", required=True, help="the report path your brief names")
    main.add_argument("--attempt-id", required=True, help="the attempt id your brief names")
    actions = main.add_subparsers(dest="action", required=True, metavar="{report,question,blocked}")
    actions.add_parser("report", help="publish REPORT.tmp as REPORT")
    for name, about in (("question", "ask a question that needs a decision"), ("blocked", "say you cannot go on")):
        action = actions.add_parser(name, help=about)
        action.add_argument("--key", required=True, help="a distinct key for each distinct question")
        action.add_argument("text", nargs="+", help="one line")
    return main


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    given = OneLineParser(add_help=False)
    given.add_argument("--report")
    given.add_argument("--attempt-id")
    known, _ = given.parse_known_args(argv)
    args = parser(known.report, known.attempt_id).parse_args(argv)
    report = str(Path(args.report).absolute())
    try:
        if args.action == "report":
            print(publish(report, args.attempt_id))
        else:
            print(append_status(report, args.attempt_id, args.action, args.key, " ".join(args.text)))
    except Refused as exc:
        print(f"send_back refused: {exc}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
