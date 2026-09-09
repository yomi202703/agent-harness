#!/usr/bin/env python3
"""Close the tabs this run created, and nothing else.

Takes no ids on the command line: the only closable set is `created[].tab_id`
in the ledger spawn.py wrote. The tab that carries `$HERDR_TAB_ID` is refused
even if it is in the ledger. A tab already absent from `tab list` is reported,
not treated as an error.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

VERB = "cleanup"
LIST_TIMEOUT_S = 15
CLOSE_TIMEOUT_S = 30


def list_tabs(workspace: str | None) -> tuple[set[str], dict | None]:
    argv = ["tab", "list"]
    if workspace:
        argv += ["--workspace", workspace]
    call = C.run_herdr(argv, LIST_TIMEOUT_S)
    if call["exit"] != 0:
        return set(), call
    tabs = (call["json"].get("result") or {}).get("tabs") or []
    return {str(t.get("tab_id")) for t in tabs}, None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="cleanup.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    C.require_herdr_env()

    ledger = C.load_ledger(args.created_file)
    if ledger is None:
        C.emit_result(VERB, {"closed": [], "already_gone": [], "refused_self": [], "leftover": []})
    workspace = ledger.get("workspace") or os.environ.get("HERDR_WORKSPACE_ID")
    live, failure = list_tabs(workspace)
    if failure is not None:
        C.emit_error(VERB, "error", f"tab list failed: code={C.error_code(failure)} {failure['json']}")

    self_tab = os.environ.get("HERDR_TAB_ID")
    closed: list[str] = []
    already_gone: list[str] = []
    refused_self: list[str] = []
    close_errors: list[str] = []
    seen: set[str] = set()
    for entry in ledger.get("created", []):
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
        if args.dry_run:
            closed.append(tab_id)
            continue
        call = C.run_herdr(["tab", "close", tab_id], CLOSE_TIMEOUT_S)
        if call["exit"] == 0 and (call["json"].get("result") or {}).get("type") == "ok":
            closed.append(tab_id)
        else:
            close_errors.append(f"{tab_id}: code={C.error_code(call)}")

    leftover: list[str] = []
    if not args.dry_run and closed + close_errors:
        after, failure = list_tabs(workspace)
        if failure is not None:
            C.emit_error(VERB, "error", f"tab list after close failed: {failure['json']}")
        attempted = [t for t in seen if t not in refused_self and t not in already_gone]
        leftover = sorted(t for t in attempted if t in after)

    result = {"closed": closed, "already_gone": already_gone, "refused_self": refused_self, "leftover": leftover}
    if close_errors or leftover:
        C.emit_error(VERB, "close_failed", f"errors={close_errors} leftover={leftover} result={result}")
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
