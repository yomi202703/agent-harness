#!/usr/bin/env python3
"""List the workers a delegating agent left running, after it lost its context.

Reads every `<runs root>/*/ledger.json` (`_common.runs_root()`, or
`HERDR_OPS_RUNS_ROOT`) that has no `cleaned_at`, plus any `--created-file`
named. For each worker it reports what can be read without asking anyone:
whether its tab is still in `tab list`, whether its report exists, the status
file's line count and its last wake line (`needs-decision:` / `blocked:`), and a
writer's branch and commit count. Which wake lines were already answered is
not recorded anywhere; a wait resumed from here passes `--status-from` equal to
`status_lines` once the question is answered.

Read-only: it closes, prompts and deletes nothing. Outside a herdr pane the
tab check is skipped and `tab_alive` is null.
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import cleanup  # noqa: E402

VERB = "pending"


def worker_row(entry: dict, live: set[str] | None) -> dict:
    row = {
        "name": entry.get("name"),
        "kind": entry.get("kind"),
        "tab_id": entry.get("tab_id"),
        "started": entry.get("started"),
        "tab_alive": None if live is None else str(entry.get("tab_id")) in live,
        "report": entry.get("report"),
    }
    report = entry.get("report")
    if report:
        row["report_exists"] = os.path.isfile(report)
        lines = C.read_status(report)
        row["status_lines"] = len(lines)
        wakes = [line for line in lines if C.status_kind(line) in C.WAKE_KINDS]
        row["last_wake"] = wakes[-1] if wakes else None
        row["last_status"] = lines[-1] if lines else None
    if entry.get("writer"):
        row["writer"] = cleanup.writer_state(entry)
    return row


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pending.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", default=None)
    parser.add_argument("--created-file", action="append", default=[])
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root) if args.root else C.runs_root()
    paths = sorted(glob.glob(os.path.join(root, "*", "ledger.json")))
    paths += [os.path.abspath(p) for p in args.created_file if os.path.abspath(p) not in paths]
    in_herdr = os.environ.get("HERDR_ENV") == "1"
    tabs: dict[str | None, set[str] | None] = {}

    runs = []
    for path in paths:
        ledger = C.load_ledger(path)
        if ledger is None or ledger.get("cleaned_at"):
            continue
        workspace = ledger.get("workspace")
        if in_herdr and workspace not in tabs:
            live, failure = cleanup.list_tabs(workspace)
            tabs[workspace] = None if failure is not None else live
        live = tabs.get(workspace) if in_herdr else None
        runs.append({
            "created_file": path,
            "run_id": ledger.get("run_id"),
            "started_at": ledger.get("started_at"),
            "workspace": workspace,
            "workers": [worker_row(e, live) for e in ledger.get("created", [])],
        })
    C.emit_result(VERB, {"root": root, "runs": runs})


if __name__ == "__main__":
    main()
