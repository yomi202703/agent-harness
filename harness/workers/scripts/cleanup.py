#!/usr/bin/env python3
"""Close the tabs this run created, and nothing else.

Takes no ids on the command line: the only closable set is `created[].tab_id`
in the ledger spawn.py wrote. The tab that carries `$HERDR_TAB_ID` is refused
even if it is in the ledger. A tab already absent from `tab list` is reported,
not treated as an error.

A run that closed cleanly gets `cleaned_at` in its ledger, which takes it off
pending.py's list. A `close_failed` run keeps no mark and stays listed.
`--attempt-id` closes only that attempt's tab and leaves the ledger open for
the next spawn: round.py closes a finished writer's pane this way before its
fixing reviewer starts.

Closing a run under the runs root, or a run tied to a farm lane, also runs
scratch.py's age sweep, which removes the scratch of runs tied to no lane a week
after their cleanup, and retries the runs of closed lanes whose scratch
close_lane.py kept, in the runs root and in the lane indexes of the closed run's
repositories; the result counts it under `sweep`.

A worker that is still alive and has published no report is not closed: its
unfinished state would be lost before anyone read it (f-ah-20261021-151831,
f-ah-20261024-225024). `--discard-unfinished` closes it anyway after saving
its last screen under the run's `screens/`.

Worktrees are never touched: a writer's branch has to outlive its tab until it
is merged, a lane's by the farm with the lane's PR, any other by the owner. The result lists each writer's branch so the delegating agent
can review it, and `reader_wrote` lists status lines that appeared in a
reader's tree since it was spawned. That is a warning, not a failure: another
session writing the same tree in the meantime looks identical. An investigate
agent works in the main checkout, which every session writes, so its run reports
none.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _worktree as W  # noqa: E402
import _worker_failure as F  # noqa: E402
import _run_state as R  # noqa: E402
import _reports as P
import _start as S  # noqa: E402
import scratch  # noqa: E402
from pathlib import Path  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

VERB = "cleanup"
LIST_TIMEOUT_S = 15
CLOSE_TIMEOUT_S = 30


def list_tabs(workspace: str | None) -> tuple[dict[str, dict], dict | None]:
    argv = ["tab", "list"]
    if workspace:
        argv += ["--workspace", workspace]
    call = C.run_herdr(argv, LIST_TIMEOUT_S)
    if call["exit"] != 0 and C.error_code(call) == "workspace_not_found":
        # A closed workspace took its tabs with it: they are already gone.
        return {}, None
    if call["exit"] != 0:
        return {}, call
    tabs = (call["json"].get("result") or {}).get("tabs") or []
    return {str(t.get("tab_id")): t for t in tabs}, None


def owned_tab(entry, tab):
    """G6: an id alone is insufficient after another agent reuses the pane.

    None means a herdr observation failed transiently, so ownership is
    unknown rather than refused.
    """
    if P.predates_reboot(entry):
        return False
    if not isinstance(tab, dict) or tab.get("pane_count") != 1:
        return False
    pane = entry.get("pane_id")
    if not pane:
        return False
    observed = C.run_herdr(["agent", "get", pane], LIST_TIMEOUT_S)
    agent = (observed.get("json", {}).get("result") or {}).get("agent") or {}
    if entry.get("restored_session") and observed.get("exit") == 0 and agent:
        # A restored pane may now hold another agent, dead or not: only its session binds it.
        return P.binding(entry, agent)
    if observed.get("exit") == 0 and agent:
        bound = P.binding(entry, agent)
        if bound is not False:
            return bound
        if agent.get("agent_status") not in F.DEAD_STATUSES:
            return False
    elif observed.get("exit") != 0:
        event = F.observation(observed)
        if event == F.TERMINAL_REFUSAL:
            return False
        if event != F.WORKER_GONE:
            return None
    # No live agent: an unstarted, unregistered or died worker. Only its own
    # launched process, or its own shell idle, is ours.
    observed = C.run_herdr(["pane", "process-info", "--pane", pane], LIST_TIMEOUT_S)
    if observed.get("exit") != 0 and F.observation(observed) == F.TRANSIENT_FAILURE:
        return None
    info = (observed.get("json", {}).get("result") or {}).get("process_info") or {}
    if observed.get("exit") == 0 and info.get("pane_id") == pane and entry.get("launch_line"):
        # A launch herdr never registered is still this worker while its process holds the line.
        proc = S.launch_in(info, entry.get("kind"), entry["launch_line"])
        if proc and (not entry.get("start_pid") or proc["pid"] == entry["start_pid"]):
            return True
    # A ledger written before spawn recorded shell_pid binds the pane's own shell instead.
    shell = entry["shell_pid"] if entry.get("shell_pid") is not None else info.get("shell_pid")
    return (observed.get("exit") == 0 and info.get("pane_id") == pane and shell is not None
            and info.get("shell_pid") == shell
            and info.get("foreground_process_group_id") == shell)


def unfinished(entry) -> bool:
    """A live worker of this entry with no published report."""
    if not entry.get("report") or not entry.get("pane_id") or P.prepared(entry):
        return False
    observed = C.run_herdr(["agent", "get", entry["pane_id"]], LIST_TIMEOUT_S)
    agent = (observed.get("json", {}).get("result") or {}).get("agent") or {}
    return observed.get("exit") == 0 and agent.get("agent_status") not in F.DEAD_STATUSES


def close_tab(tab_id: str) -> dict:
    return C.run_herdr(["tab", "close", tab_id], CLOSE_TIMEOUT_S)


def writer_state(entry: dict) -> dict:
    info = entry["writer"]
    state = {"name": entry.get("name"), "branch": info.get("branch"), "worktree": info.get("worktree"),
             "base_commit": info.get("base_commit")}
    try:
        wt = info["worktree"]
        state["commits"] = int(W.git(wt, "rev-list", "--count", f"{info['base_commit']}..HEAD").stdout.strip())
        state["uncommitted"] = W.porcelain(wt)
    except (W.WorktreeError, OSError, KeyError, ValueError) as exc:
        state["unreadable"] = str(exc)
    return state


def reader_wrote(entry: dict) -> dict | None:
    cwd = entry.get("cwd")
    if not cwd:
        return None
    try:
        after = W.porcelain(cwd)
    except (W.WorktreeError, OSError):
        return None
    new = sorted(set(after) - set(entry.get("status_before") or []))
    return {"name": entry.get("name"), "cwd": cwd, "new": new} if new else None


def investigate_agent(entry: dict, ledger_path: str) -> bool:
    """Whether the run's ledger is an investigation's own, under the checkout
    the agent works in (docs/specs/keep-investigate.md item 14)."""
    explore = os.path.join(os.path.realpath(entry.get("cwd") or os.sep), "_dev", "explore")
    run = os.path.dirname(os.path.realpath(ledger_path))
    return os.path.basename(run) == "herdr" and os.path.dirname(os.path.dirname(run)) == explore


def review(ledger: dict, ledger_path: str) -> dict:
    writers: list[dict] = []
    wrote: list[dict] = []
    for entry in ledger.get("created", []):
        if entry.get("writer"):
            writers.append(writer_state(entry))
        elif "status_before" in entry and not investigate_agent(entry, ledger_path):
            found = reader_wrote(entry)
            if found:
                wrote.append(found)
    return {"writers": writers, "reader_wrote": wrote}


def main(argv: list[str] | None = None) -> None:
    parser = OneLineParser(prog="cleanup.py", add_help=False)
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--attempt-id")
    parser.add_argument("--discard-unfinished", action="store_true")
    args = parser.parse_args(argv)
    C.set_trace_path(args.created_file)
    C.require_herdr_env()

    ledger = C.load_ledger(args.created_file)
    if ledger is None:
        C.emit_result(VERB, {"closed": [], "already_gone": [], "refused_self": [], "leftover": [],
                             "writers": [], "reader_wrote": []})
    workspace = ledger.get("workspace") or os.environ.get("HERDR_WORKSPACE_ID")
    live, failure = list_tabs(workspace)
    if failure is not None:
        C.emit_error(VERB, "error", f"tab list failed: code={C.error_code(failure)} {failure['json']}",
                     extra=F.fields(F.observation(failure)))

    self_tab = os.environ.get("HERDR_TAB_ID")
    closed: list[str] = []
    already_gone: list[str] = []
    refused_self: list[str] = []
    close_errors: list[str] = []
    failures = []
    kept_unfinished: list[str] = []
    kept_reboot: list[str] = []
    seen: set[str] = set()
    entries = [e for e in ledger.get("created", []) if not args.attempt_id or R.attempt(e) == args.attempt_id]
    if args.attempt_id and len(entries) != 1:
        C.emit_error(VERB, "attempt_not_found", "--attempt-id must name one ledger attempt", exit_code=2)
    for entry in entries:
        tab_id = str(entry.get("tab_id"))
        if tab_id in seen:
            continue
        seen.add(tab_id)
        if self_tab and tab_id == self_tab:
            refused_self.append(tab_id)
            continue
        if tab_id not in live:
            already_gone.append(tab_id)
            continue
        if P.predates_reboot(entry):
            # Its pane evidence belongs to an earlier boot: left open, as the
            # next round after a reboot leaves it (docs/specs/escalation.md item 5).
            kept_reboot.append(tab_id)
            continue
        owned = owned_tab(entry, live[tab_id])
        if not owned:
            close_errors.append(f"{tab_id}: ownership unconfirmed")
            failures.append(F.TRANSIENT_FAILURE if owned is None else F.TERMINAL_REFUSAL)
            continue
        if owned is True and unfinished(entry):
            if not args.discard_unfinished:
                kept_unfinished.append(tab_id)
                continue
            C.save_screen(entry["pane_id"], os.path.join(os.path.dirname(os.path.abspath(args.created_file)),
                                                         "screens", f"discarded-{R.attempt(entry)}.txt"))
        if args.dry_run:
            closed.append(tab_id)
            continue
        call = close_tab(tab_id)
        if call["exit"] == 0 and (call["json"].get("result") or {}).get("type") == "ok":
            closed.append(tab_id)
        else:
            close_errors.append(f"{tab_id}: code={C.error_code(call)}")
            failures.append(F.observation(call) or F.TRANSIENT_FAILURE)

    leftover: list[str] = []
    if not args.dry_run and closed + close_errors:
        after, failure = list_tabs(workspace)
        if failure is not None:
            C.emit_error(VERB, "error", f"tab list after close failed: {failure['json']}",
                         extra=F.fields(F.observation(failure)))
        attempted = [t for t in seen if t not in refused_self and t not in already_gone and t not in kept_reboot]
        leftover = sorted(t for t in attempted if t in after)

    result = {"closed": closed, "already_gone": already_gone, "refused_self": refused_self, "leftover": leftover,
              "predates_reboot": kept_reboot, **review(ledger, args.created_file)}
    if kept_unfinished:
        C.emit_error(VERB, "unfinished_worker",
                     f"live workers with no published report were left open: {kept_unfinished} result={result}",
                     extra=F.fields(F.TERMINAL_REFUSAL),
                     exit_code=2)
    if close_errors or leftover:
        C.emit_error(VERB, "close_failed", f"errors={close_errors} leftover={leftover} result={result}",
                     extra=F.fields(F.combine(failures)))
    if not args.dry_run and not args.attempt_id:
        ledger["cleaned_at"] = C.now_iso()
        C.write_ledger(args.created_file, ledger)
        swept = sweep_runs(args.created_file)
        if swept is not None:
            result["sweep"] = swept
    C.emit_result(VERB, result)


def sweep_runs(ledger_path: str) -> dict | None:
    """Run the age sweep after closing a run under the runs root or in a lane; never fails the close."""
    root = os.path.realpath(C.runs_root())
    try:
        ledger = C.load_ledger(ledger_path)
    except (OSError, ValueError):
        ledger = None
    repos = [lane["repo"] for lane in scratch.lanes_of(ledger if isinstance(ledger, dict) else {}) if lane.get("repo")]
    if not os.path.realpath(ledger_path).startswith(root + os.sep) and not repos:
        return None
    try:
        found = scratch.sweep(root, repos=repos)
    except (OSError, ValueError) as exc:
        return {"error": str(exc)}
    return {"swept": len(found["swept"]), "kept": len(found["kept"])}


if __name__ == "__main__":
    main()
