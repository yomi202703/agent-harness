#!/usr/bin/env python3
"""Recover active attempts, questions, unacked events and waiter ownership from disk.

No git subprocesses; tab_alive remains unknown. The herdr calls are one
`agent get` on a pre-G7 worker whose published report is not yet sealed, and,
when that worker was launched by deliver.py and herdr shows it gone, one
`pane process-info` to see that its launch no longer holds the pane, so a
worker that has gone since counts as finished (G7); it writes no seal or run
file, which stays a waiter's to write. Saved writer identity
is copied from the ledger. Cleaned runs stay visible while durable work is open.
"""
from __future__ import annotations

import argparse
import glob
import os
from pathlib import Path

import _common as C
import _reports as P
import _run_state as R
import wait_any as A

VERB = "pending"


def sealed(entry):
    """Only a sealed, identity-bound report, or the exit that seals one, finishes a worker (G7), never a file."""
    if not entry.get("report"):
        return False
    if P.complete(entry):
        return True
    if not P.legacy(entry) or not P.prepared(entry):
        return False
    # No waiter seals a pre-G7 entry left unfinished; observe its worker once,
    # reading only: the exit that would seal its report finishes the row. For a
    # launched worker, exited() adds one process-info after a gone verdict.
    call = C.run_herdr(["agent", "get", entry.get("pane_id") or entry["name"]], A.GET_TIMEOUT_S)
    return P.exited(entry, call)


def worker_row(entry, state, cleaned=False):
    report = entry.get("report")
    worker = state["workers"].get(R.attempt(entry), {})
    row = {"name": entry.get("name"), "kind": entry.get("kind"), "tab_id": entry.get("tab_id"),
           "started": entry.get("started"), "tab_alive": None, "report": report,
           "attempt_id": R.attempt(entry), "terminal": worker.get("terminal"),
           "active": not cleaned and not worker.get("terminal") and not sealed(entry),
           "paused": worker.get("paused", False)}
    if report:
        row["report_exists"] = os.path.isfile(report)
        lines = C.read_status(report)
        row["status_lines"] = len(lines)
        wakes = [line for line in lines if C.status_kind(line) in C.WAKE_KINDS]
        row["last_wake"] = wakes[-1] if wakes else None
        row["last_status"] = lines[-1] if lines else None
    if entry.get("writer"):
        row["writer"] = entry["writer"]
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root")
    parser.add_argument("--created-file", action="append", default=[])
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root) if args.root else C.runs_root()
    paths = sorted(glob.glob(os.path.join(root, "*", "ledger.json")))
    paths += [os.path.abspath(p) for p in args.created_file if os.path.abspath(p) not in paths]
    runs = []
    for path in paths:
        try:
            ledger = C.load_ledger(path)
            if ledger is None:
                continue
            directory = R.run_dir(path)
            state, history = R.snapshot(directory, ledger["run_id"])
            unacked = [e for e in history if e["seq"] > state["ack_seq"]]
            observed, _ = A.scan(ledger, state, 0, observe_panes=False)
            questions = list(observed["open_questions"].values())
            if ledger.get("cleaned_at") and not (unacked or questions):
                continue
            workers = [worker_row(e, state, bool(ledger.get("cleaned_at"))) for e in ledger.get("created", [])]
            runs.append({"created_file": path, "run_id": ledger["run_id"], "started_at": ledger.get("started_at"),
                "workspace": ledger.get("workspace"), "workers": workers,
                "active_workers": [w["name"] for w in workers if w["active"]],
                "open_questions": questions, "unacked_events": unacked,
                "waiter": R.waiter_info(directory)})
        except (OSError, ValueError, KeyError) as exc:
            runs.append({"created_file": path, "unreadable": str(exc)})
    # The common overflow file retains the entire disk-derived view.
    C.emit_result(VERB, {"root": root, "runs": runs})


if __name__ == "__main__":
    main()
