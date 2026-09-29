#!/usr/bin/env python3
"""Create a new tab and start one agent in it; record both in the run ledger.

Always `tab create --no-focus`, never a split of an existing pane: a split
shares a tab with its parent and `tab close` would take the parent down. The
tab id is written to the ledger before `agent start` runs, so a start that
times out still leaves a tab cleanup.py can close.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import flags  # noqa: E402

VERB = "spawn"
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
DEFAULT_TIMEOUT_MS = 120000
BUSY_ATTEMPTS = 8
BUSY_INTERVAL_S = 0.25
TAB_TIMEOUT_S = 30
PROCESS_INFO_TIMEOUT_S = 10
AGENT_ARGV0 = {"grok", "claude", "codex"}


def split_agent_args(argv: list[str]) -> tuple[list[str], list[str] | None]:
    if "--" in argv:
        idx = argv.index("--")
        return argv[:idx], argv[idx + 1 :]
    return argv, None


def pane_occupied(pane_id: str, kind: str) -> bool:
    call = C.run_herdr(["pane", "process-info", "--pane", pane_id], PROCESS_INFO_TIMEOUT_S)
    if call["exit"] != 0:
        return False
    info = (call["json"].get("result") or {}).get("process_info") or {}
    for proc in info.get("foreground_processes") or []:
        name = str(proc.get("name") or "")
        argv0 = str(proc.get("argv0") or "")
        if name.startswith(kind) or argv0 == kind or argv0 in AGENT_ARGV0:
            return True
    return False


def main(argv: list[str] | None = None) -> None:
    raw = list(sys.argv[1:] if argv is None else argv)
    own, agent_args = split_agent_args(raw)
    parser = argparse.ArgumentParser(prog="spawn.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--kind", required=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None)
    parser.add_argument("--name", required=True)
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--label", default=None)
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(own)
    C.require_herdr_env()

    if not NAME_RE.match(args.name):
        C.emit_error(VERB, "bad_name", f"--name must match {NAME_RE.pattern}", exit_code=2)
    cwd = args.cwd or os.getcwd()
    workspace = args.workspace or os.environ.get("HERDR_WORKSPACE_ID")
    if not workspace:
        C.emit_error(VERB, "no_workspace", "--workspace not given and HERDR_WORKSPACE_ID is unset", exit_code=2)
    label = args.label or args.name
    if agent_args is not None and (args.model or args.effort):
        C.emit_error(VERB, "model_and_argv", "pass --model/--effort or agent argv after --, not both", exit_code=2)
    if agent_args is None:
        try:
            agent_args = flags.args_for(args.kind, model=args.model, effort=args.effort)
        except flags.CodexOpsError as exc:
            # codex-ops refused the dispatch (depth-0 catalogue, model not in
            # it, empty pin). A refusal, not a crash: nothing is created yet.
            C.emit_error(VERB, "codex_refused", str(exc), exit_code=2)
        except ValueError as exc:
            reason = str(exc)
            if reason == "model":
                C.emit_error(VERB, "model_required", f"--model is required for --kind {args.kind}", exit_code=2)
            if reason == "effort":
                C.emit_error(VERB, "effort_unsupported", f"--effort is not passed for --kind {args.kind}", exit_code=2)
            C.emit_error(
                VERB,
                "model_unsupported",
                f"--kind {args.kind} has no model flag here; pass that agent's argv after --",
                exit_code=2,
            )

        if args.kind == "codex":
            # Record what the argv pinned, so the ledger and result name it.
            args.model = args.model or flags.codex_client.MODEL
            args.effort = args.effort or flags.codex_client.EFFORT

    ledger = C.load_ledger(args.created_file) or C.new_ledger(workspace)

    tab = C.run_herdr(
        ["tab", "create", "--workspace", workspace, "--cwd", cwd, "--label", label, "--no-focus"],
        TAB_TIMEOUT_S,
    )
    if tab["exit"] != 0:
        C.emit_error(VERB, "error", f"tab create failed: code={C.error_code(tab)} {tab['json']}")
    result = tab["json"].get("result") or {}
    pane_id = (result.get("root_pane") or {}).get("pane_id")
    tab_id = (result.get("tab") or {}).get("tab_id")
    if not pane_id or not tab_id:
        C.emit_error(VERB, "error", f"tab create returned no pane/tab id: {tab['json']}")

    entry = {
        "tab_id": tab_id,
        "pane_id": pane_id,
        "name": args.name,
        "kind": args.kind,
        "model": args.model,
        "effort": args.effort,
        "started": False,
        "created_at": C.now_iso(),
    }
    ledger.setdefault("created", []).append(entry)
    C.write_ledger(args.created_file, ledger)

    start_argv = ["agent", "start", args.name, "--kind", args.kind, "--pane", pane_id, "--timeout", str(args.timeout_ms)]
    if agent_args:
        start_argv += ["--", *agent_args]
    t0 = time.monotonic()
    attempts = 0
    while attempts < BUSY_ATTEMPTS:
        if attempts > 0:
            if pane_occupied(pane_id, args.kind):
                C.emit_error(VERB, "occupied", f"pane {pane_id} already runs an agent process after {attempts} attempt(s)")
            time.sleep(BUSY_INTERVAL_S)
        attempts += 1
        start = C.run_herdr(start_argv, args.timeout_ms / 1000 + 30)
        if start["exit"] == 0 and "result" in start["json"]:
            entry["started"] = True
            C.write_ledger(args.created_file, ledger)
            C.emit_result(
                VERB,
                {
                    "tab_id": tab_id,
                    "pane_id": pane_id,
                    "name": args.name,
                    "kind": args.kind,
                    "model": args.model,
                    "effort": args.effort,
                    "attempts": attempts,
                    "start_s": round(time.monotonic() - t0, 3),
                },
            )
        code = C.error_code(start)
        if code == "agent_pane_busy":
            continue
        if code == "timeout":
            C.emit_error(VERB, "timeout", f"agent start timed out after {attempts} attempt(s): {start['json']}")
        C.emit_error(VERB, "error", f"agent start failed: code={code} {start['json']}")
    C.emit_error(VERB, "timeout", f"agent_pane_busy on all {BUSY_ATTEMPTS} attempts for pane {pane_id}")


if __name__ == "__main__":
    main()
