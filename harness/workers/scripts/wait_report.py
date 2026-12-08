#!/usr/bin/env python3
"""Wait for a ledger-bound, atomically published and finalized report (G7).

A body or .tmp file alone is never completion. send_back.py or publish_report.py records the
worker identity and body hash; this observer seals it only after the matching
agent is done or holds an idle prompt after publication. A persisted seal permits recovery after the pane disappears.
--created-file names the ledger; when absent it is discovered beside the
report or in its parent directory. Unbound or ambiguous reports are refused.

Status questions still interrupt waiting, using --status-from on resume.
An idle/done pane without a valid report is a protocol violation after the
settle bound; pane state alone does not complete work. There is no default
deadline. A died result requires the agent to be gone and its launch line no
longer running; agent_not_found alone does not prove death. For run-level events and background work use wait_any.py.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _reports as P
import _worker_failure as F  # noqa: E402
from pathlib import Path  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

VERB = "wait_report"
DEFAULT_HOLD_MS = 3000
DEFAULT_POLL_MS = 500
GET_TIMEOUT_S = 10
EXPLAIN_TIMEOUT_S = 10
SETTLED = {"idle", "done"}
HEARTBEAT_S = 60


def main(argv: list[str] | None = None) -> None:
    parser = OneLineParser(prog="wait_report.py", add_help=False)
    parser.add_argument("--target", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--created-file")
    parser.add_argument("--timeout-ms", type=int, default=None)
    parser.add_argument("--hold-ms", type=int, default=DEFAULT_HOLD_MS)
    parser.add_argument("--poll-ms", type=int, default=DEFAULT_POLL_MS)
    parser.add_argument("--status-from", type=int, default=0)
    args = parser.parse_args(argv)
    C.require_herdr_env()
    if not os.path.isabs(args.report):
        C.emit_error(VERB, "report_not_absolute", f"--report must be an absolute path: {args.report!r}", exit_code=2)

    from pathlib import Path
    candidates = [Path(args.created_file)] if args.created_file else [
        Path(args.report).parent / "ledger.json", Path(args.report).parent.parent / "ledger.json"]
    entries = []
    for path in candidates:
        try:
            ledger = C.load_ledger(str(path))
        except (OSError, ValueError) as exc:
            C.emit_error(VERB, "local_state_failed", f"ledger {path} could not be read: {exc}",
                         extra={"path": str(path)}, exit_code=2)
        if ledger:
            entries.extend(e for e in ledger.get("created", [])
                           if os.path.realpath(e.get("report") or "") == os.path.realpath(args.report)
                           and args.target in (e.get("name"), e.get("pane_id")))
    if len(entries) != 1:
        C.emit_error(VERB, "report_identity_missing", "report must bind one ledger entry; pass --created-file", exit_code=2)
    entry = entries[0]
    C.set_trace_path(args.report)
    hold_ms = args.hold_ms
    t0 = time.monotonic()
    deadline = None if args.timeout_ms is None else t0 + args.timeout_ms / 1000
    last_beat = t0
    settled_since: float | None = None

    def report_ready(observed=None) -> None:
        if P.complete(entry, observed):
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
        call = C.run_herdr(["agent", "get", entry["pane_id"]], GET_TIMEOUT_S)
        report_ready(call)
        status_event()
        failure = F.observation(call)
        held = P.launch_held(entry) if failure == F.WORKER_GONE else None
        if failure == F.WORKER_GONE and held:
            # herdr has not registered it, but its launched process still runs (as wait_any.scan).
            failure, status = None, "launched"
        elif failure == F.WORKER_GONE and held is None and entry.get("launch_line") and entry.get("pane_id"):
            # process-info did not answer, so whether the launch ended is unknown; poll again.
            failure, status = None, "unobserved"
        elif failure is None:
            status = ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status")
        if failure is not None:
            detail = call["json"]
            if failure == F.WORKER_BLOCKED:
                detail = C.run_herdr(["agent", "explain", args.target, "--json"], EXPLAIN_TIMEOUT_S)["json"]
            C.emit_error(VERB, F.diagnostic_code(failure),
                         f"agent {args.target} observation failed and no report: {detail}",
                         extra=F.fields(failure))
        # A launch herdr never registered gives no idle prompt to read; once its
        # report is published it is waited on as settled, so the wait still ends.
        if status in SETTLED or (status == "launched" and P.prepared(entry)):
            now = time.monotonic()
            settled_since = settled_since if settled_since is not None else now
            # A published report is sealed only after its idle prompt holds
            # for P.FINAL_SETTLE_S; give that seal its own bound past the hold.
            published = P.prepared(entry)
            bound_ms = hold_ms + (int(P.FINAL_SETTLE_S * 1000) + args.poll_ms if published else 0)
            if (now - settled_since) * 1000 >= bound_ms:
                report_ready(C.run_herdr(["agent", "get", entry["pane_id"]], GET_TIMEOUT_S))
                status_event()
                C.emit_error(
                    VERB,
                    "protocol_violation",
                    f"agent {args.target} held {status} for {bound_ms} ms (--hold-ms) "
                    + (f"and its published report at {args.report} was never sealed" if published
                       else f"and wrote no report at {args.report}")
                    + ("; herdr never registered it, so close its tab with cleanup.py --attempt-id, whose exit seals it"
                       if status == "launched" else ""),
                    extra=F.fields(F.TRANSIENT_FAILURE),
                )
        else:
            settled_since = None
        now = time.monotonic()
        if deadline is not None and now >= deadline:
            report_ready()
            C.emit_error(VERB, "timeout", f"no report at {args.report} within {args.timeout_ms} ms (last status {status})",
                         extra=F.fields(F.TRANSIENT_FAILURE))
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
