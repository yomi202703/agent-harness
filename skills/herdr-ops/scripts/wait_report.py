#!/usr/bin/env python3
"""Wait for the worker's named report file. The file is the only completion signal.

Polls `os.path.isfile(--report)`; `<report>.tmp` and other files in the
directory are ignored. Between polls, `agent get` decides whether waiting is
still meaningful: `blocked` stops at once (a human's turn), `agent_not_found`
means the pane is gone (`died`), and an `idle`/`done` that holds with no file is
`protocol_violation`. Transcripts under the agents' home directories are never
read; they are not completion either.

There is no default deadline. A report wait lasts as long as the task does,
which nothing here can know in advance. Pass `--timeout-ms` when the caller has
a bound of its own. While waiting, one heartbeat line per minute goes to stderr
so an unbounded wait is still visible; stdout stays one JSON object.

The settled check is held, never skipped. A pane reads `done` while work it
started in the background is still running (contract-0.9.0.md §5, measured: a
background `sleep 20` left the pane `done` with the sleep alive), so a worker
that fans out is not finished merely because its pane settled. Earlier versions
answered that by dropping the check entirely for a worker the ledger marks
`subagents: true`; that left `protocol_violation` unreachable in exactly the
mode the upgrade recipe prescribes, and with no deadline the loop then had no
exit at all for the commonest failure -- a worker that ends its turn and writes
nothing. The check now runs for every worker and only the hold changes:
`--hold-ms` (3 s) normally, `--subagent-hold-ms` for a fan-out worker. Waiting
longer costs a slower verdict on a dead run; skipping costs the verdict.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

VERB = "wait_report"
DEFAULT_HOLD_MS = 3000
# The longest one dispatched child can live before its own launcher cuts it:
# skills/seats/scripts/{grok,opus,codex}.py all set TIMEOUT = 1800. A pane that
# has read settled continuously for longer than that is not waiting on a single
# child of the house fan-out skill. It is a house number for the house's own
# fan-out, not a property of herdr, and a worker that runs several waves back to
# back can exceed it honestly -- raise it per call when that is the shape.
DEFAULT_SUBAGENT_HOLD_MS = 1800000
DEFAULT_POLL_MS = 500
GET_TIMEOUT_S = 10
EXPLAIN_TIMEOUT_S = 10
SETTLED = {"idle", "done"}
HEARTBEAT_S = 60


def worker_has_subagents(created_file: str | None, target: str) -> bool:
    if not created_file:
        return False
    ledger = C.load_ledger(created_file)
    if not ledger:
        return False
    for entry in ledger.get("created", []):
        if entry.get("name") == target or entry.get("pane_id") == target:
            return bool(entry.get("subagents"))
    return False


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wait_report.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--target", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--timeout-ms", type=int, default=None)
    parser.add_argument("--hold-ms", type=int, default=DEFAULT_HOLD_MS)
    parser.add_argument("--subagent-hold-ms", type=int, default=DEFAULT_SUBAGENT_HOLD_MS)
    parser.add_argument("--poll-ms", type=int, default=DEFAULT_POLL_MS)
    parser.add_argument("--created-file", default=None)
    args = parser.parse_args(argv)
    C.require_herdr_env()
    if not os.path.isabs(args.report):
        C.emit_error(VERB, "report_not_absolute", f"--report must be an absolute path: {args.report!r}", exit_code=2)

    fans_out = worker_has_subagents(args.created_file, args.target)
    hold_ms = args.subagent_hold_ms if fans_out else args.hold_ms
    which_hold = "--subagent-hold-ms" if fans_out else "--hold-ms"
    t0 = time.monotonic()
    deadline = None if args.timeout_ms is None else t0 + args.timeout_ms / 1000
    last_beat = t0
    settled_since: float | None = None

    def report_ready() -> None:
        if os.path.isfile(args.report):
            C.emit_result(
                VERB,
                {
                    "report": args.report,
                    "bytes": os.path.getsize(args.report),
                    "waited_ms": int((time.monotonic() - t0) * 1000),
                },
            )

    while True:
        report_ready()
        call = C.run_herdr(["agent", "get", args.target], GET_TIMEOUT_S)
        if call["exit"] != 0:
            code = C.error_code(call)
            if code == "agent_not_found":
                report_ready()
                C.emit_error(VERB, "died", f"agent {args.target} not found (pane gone) and no report: {call['json']}")
            C.emit_error(VERB, "error", f"agent get failed: code={code} exit={call['exit']} stderr={call['stderr'][:300]!r}")
        status = ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status")
        if status == "blocked":
            explain = C.run_herdr(["agent", "explain", args.target, "--json"], EXPLAIN_TIMEOUT_S)
            C.emit_error(VERB, "blocked", f"agent {args.target} is blocked; explain={explain['json']}")
        if status in SETTLED:
            now = time.monotonic()
            settled_since = settled_since if settled_since is not None else now
            if (now - settled_since) * 1000 >= hold_ms:
                report_ready()
                C.emit_error(
                    VERB,
                    "protocol_violation",
                    f"agent {args.target} held {status} for {hold_ms} ms ({which_hold}) "
                    f"and wrote no report at {args.report}",
                )
        else:
            settled_since = None
        now = time.monotonic()
        if deadline is not None and now >= deadline:
            report_ready()
            C.emit_error(VERB, "timeout", f"no report at {args.report} within {args.timeout_ms} ms (last status {status})")
        if now - last_beat >= HEARTBEAT_S:
            last_beat = now
            settled_s = 0 if settled_since is None else int(now - settled_since)
            print(
                f"[{VERB}] {int(now - t0)}s waiting for {args.report} "
                f"(status {status}, settled {settled_s}s of {hold_ms // 1000}s)",
                file=sys.stderr,
                flush=True,
            )
        time.sleep(args.poll_ms / 1000)


if __name__ == "__main__":
    main()
