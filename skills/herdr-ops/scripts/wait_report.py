#!/usr/bin/env python3
"""Wait for the worker's named report file. The file is the only completion signal.

Polls `os.path.isfile(--report)`; `<report>.tmp` and other files in the
directory are ignored. Between polls, `agent get` decides whether waiting is
still meaningful: `blocked` stops at once (a human's turn), `agent_not_found`
means the pane is gone (`died`), and an `idle`/`done` that holds with no file is
`protocol_violation`. Transcripts under the agents' home directories are never
read; they are not completion either.

Beside the report the worker may append to `<report>.status` (`_common.py`,
worker status file). A `needs-decision:` or `blocked:` line at or after
`--status-from` ends the wait as `needs_decision` or `worker_blocked`, with the
line and `status_lines`, the count to pass as `--status-from` when the wait is
resumed after answering. It is read before the pane, so a worker that asked
and ended its turn is never mistaken for `protocol_violation`.

There is no default deadline. A report wait lasts as long as the task does,
which nothing here can know in advance. Pass `--timeout-ms` when the caller has
a bound of its own. While waiting, one heartbeat line per minute goes to stderr
so an unbounded wait is still visible; stdout stays one JSON object.

The settled check is held, never skipped. A pane reads `done` while work it
started in the background is still running (contract-0.9.0.md §5, measured: a
background `sleep 20` left the pane `done` with the sleep alive), so a worker
that fans out by starting OS subprocesses would settle before its children did.
That shape is not supported here and gets no longer hold: a worker that must fan
out is briefed as the orchestra and spawns its children through spawn.py into
tabs of their own, where each child is a pane `agent get` can read and a report
file of its own. The orchestra's pane is then one more worker to this loop, and
the single `--hold-ms` applies to it (nested run of d-ah-20260915-011, n=1:
the orchestra's pane read `working` on every probe for 345 s, its two
foreground `wait_report.py` calls of 7.2 s and 17.5 s included, and never
settled before its report; a foreground call of minutes is still unmeasured). An earlier 30-minute hold selected by a ledger flag, derived from
the house fan-out skill's launcher timeout, was retired with that shape.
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
DEFAULT_POLL_MS = 500
GET_TIMEOUT_S = 10
EXPLAIN_TIMEOUT_S = 10
SETTLED = {"idle", "done"}
HEARTBEAT_S = 60


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wait_report.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--target", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--timeout-ms", type=int, default=None)
    parser.add_argument("--hold-ms", type=int, default=DEFAULT_HOLD_MS)
    parser.add_argument("--poll-ms", type=int, default=DEFAULT_POLL_MS)
    parser.add_argument("--status-from", type=int, default=0)
    args = parser.parse_args(argv)
    C.require_herdr_env()
    if not os.path.isabs(args.report):
        C.emit_error(VERB, "report_not_absolute", f"--report must be an absolute path: {args.report!r}", exit_code=2)

    C.set_trace_path(args.report)
    hold_ms = args.hold_ms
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

    def status_event() -> None:
        lines = C.read_status(args.report)
        found = C.first_wake(lines, args.status_from)
        if found is None:
            return
        index, line = found
        code = "needs_decision" if C.status_kind(line) == "needs-decision" else "worker_blocked"
        C.emit_error(VERB, code, line, extra={"status_file": C.status_path(args.report), "line": line,
                                              "status_lines": index + 1})

    while True:
        report_ready()
        status_event()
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
                status_event()
                C.emit_error(
                    VERB,
                    "protocol_violation",
                    f"agent {args.target} held {status} for {hold_ms} ms (--hold-ms) "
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
        C.sleep(args.poll_ms / 1000)


if __name__ == "__main__":
    main()
