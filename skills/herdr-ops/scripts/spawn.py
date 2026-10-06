#!/usr/bin/env python3
"""Create a new tab and start one agent in it; record both in the run ledger.

Always `tab create --no-focus`, never a split of an existing pane: a split
shares a tab with its parent and `tab close` would take the parent down. The
tab id is written to the ledger before `agent start` runs, so a start that
times out still leaves a tab cleanup.py can close.

`--write` makes the worker a writer: it runs in a worktree of its own
(`_worktree.py`), cut here from HEAD on a `deleg/*` branch, or passed in with
`--worktree` (a farm lane, which this script never cuts). The worktree
outlives the tab; cleanup.py never removes it, worktrees.py does. Without
`--write` the worker is a reader in `--cwd`, and the tree's status is recorded
so cleanup.py can tell whether it wrote.

`--report` overrides a fresh per-attempt report path allocated beside the ledger.
Report/status channels cannot overlap another live entry or an existing report.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
import re
import shlex
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _run_state as R  # noqa: E402
import _worktree as W  # noqa: E402
import flags  # noqa: E402
import cleanup  # noqa: E402

VERB = "spawn"
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
DEFAULT_TIMEOUT_MS = 120000
BUSY_ATTEMPTS = 8
BUSY_INTERVAL_S = 0.25
TAB_TIMEOUT_S = 30
ENV_TIMEOUT_S = 30
PROCESS_INFO_TIMEOUT_S = 10
AGENT_ARGV0 = {"claude", "codex"}
# Refusals that leave nothing behind are usage errors, like bad_name.
WRITER_USAGE_CODES = {"not_git", "farm_lane_required", "bad_worktree"}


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


def parse_environment(pairs):
    environment = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            C.emit_error(VERB, "bad_env", "--env requires KEY=VALUE with a valid shell variable name", exit_code=2)
        if (key.startswith("HERDR_") or key in {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"}
                or key.endswith(("_TOKEN", "_SECRET", "_PASSWORD"))):
            C.emit_error(VERB, "bad_env", f"--env key {key} is forbidden", exit_code=2)
        if "\0" in value:
            C.emit_error(VERB, "bad_env", f"--env key {key} has a value a shell cannot carry", exit_code=2)
        environment[key] = value
    return environment


def export_environment(pane_id, environment):
    if not environment:
        return
    marker = "HERDR_ENV_READY_" + uuid.uuid4().hex
    # Values never enter diagnostics, even when herdr echoes the input command.
    # Octal encoding also keeps PTY control characters out of the shell input.
    commands = []
    for key, value in environment.items():
        encoded = "".join(f"\\0{byte:03o}" for byte in value.encode("utf-8"))
        expression = f"$(printf '%b_' {shlex.quote(encoded)})"
        commands.extend([f"export {key}={expression}", f'export {key}="${{{key}%_}}"'])
        commands.append(f'[ "${{{key}}}_" = "{expression}" ]')
    # The contiguous marker does not occur in the echoed command itself.
    commands.append(f"printf '\\n%s%s\\n' {shlex.quote(marker[:16])} {shlex.quote(marker[16:])}")
    try:
        call = C.run_herdr(["pane", "run", pane_id, " && ".join(commands)], TAB_TIMEOUT_S)
        if call["exit"] != 0 or "result" not in call["json"]:
            return False
        deadline = time.monotonic() + ENV_TIMEOUT_S
        while time.monotonic() < deadline:
            call = C.run_herdr(["pane", "read", pane_id, "--source", "recent-unwrapped", "--lines", "200"], PROCESS_INFO_TIMEOUT_S)
            if call["exit"] != 0:
                return False
            snapshot = (call["json"].get("result") or {}).get("read") or {}
            if marker in [line.strip() for line in snapshot.get("text", "").splitlines()]:
                return True
            C.sleep(BUSY_INTERVAL_S)
    except (C.HerdrCallError, OSError, ValueError, TypeError):
        return False
    return False


@contextmanager
def spawn_lifecycle(lifecycle):
    try:
        yield
    finally:
        entry = lifecycle.get("entry")
        if entry is not None and entry.get("spawn_state") == "starting":
            entry["spawn_state"] = "failed"
            C.write_ledger(lifecycle["path"], lifecycle["ledger"])


def _main(argv: list[str] | None = None, resources: dict | None = None, lifecycle: dict | None = None) -> None:
    resources = resources if resources is not None else {}
    lifecycle = lifecycle if lifecycle is not None else {}
    raw = list(sys.argv[1:] if argv is None else argv)
    own, agent_args = split_agent_args(raw)
    parser = argparse.ArgumentParser(prog="spawn.py", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--kind", default="claude")
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None)
    parser.add_argument("--name", required=True)
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--worktree", default=None)
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--label", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(own)
    C.set_trace_path(args.created_file)
    C.begin()
    C.require_herdr_env()
    environment = parse_environment(args.env)
    C.trace("worker_environment", env_keys=list(environment))

    if not NAME_RE.match(args.name):
        C.emit_error(VERB, "bad_name", f"--name must match {NAME_RE.pattern}", exit_code=2)
    cwd = args.cwd or os.getcwd()
    workspace = args.workspace or os.environ.get("HERDR_WORKSPACE_ID")
    if not workspace:
        C.emit_error(VERB, "no_workspace", "--workspace not given and HERDR_WORKSPACE_ID is unset", exit_code=2)
    if args.report is not None and not os.path.isabs(args.report):
        C.emit_error(VERB, "report_not_absolute", f"--report must be an absolute path: {args.report!r}", exit_code=2)
    if args.worktree and not args.write:
        C.emit_error(VERB, "worktree_without_write", "--worktree is only for a --write worker", exit_code=2)
    label = args.label or args.name
    if agent_args is not None and (args.model or args.effort):
        C.emit_error(VERB, "model_and_argv", "pass --model/--effort or agent argv after --, not both", exit_code=2)
    # Refuse a conflicting run before client updates or worker creation.
    with R.lock(R.run_dir(args.created_file) / "ledger.lock"):
        R.admit_ledger(args.created_file, load_admission_ledger(args.created_file))
    codex_update = None
    if agent_args is None and args.kind == "codex":
        # Update before the pane starts, never from the TUI's own prompt
        # (codex-ops UPDATE_ARGS). An upgrade is admitted by codex-ops'
        # live suite or refused here; nothing is created yet either way.
        try:
            with C.stage("codex_update"):
                codex_update = flags.codex_client.update_codex()
        except flags.CodexOpsError as exc:
            C.emit_error(VERB, "codex_refused", str(exc), exit_code=2)
    if agent_args is None:
        try:
            agent_args = flags.args_for(args.kind, model=args.model, effort=args.effort)
        except flags.CodexOpsError as exc:
            # codex-ops refused the dispatch (untested binary, a model or effort
            # other than its pin).
            # A refusal, not a crash: nothing is created yet.
            C.emit_error(VERB, "codex_refused", str(exc), exit_code=2)
        except ValueError as exc:
            reason = str(exc)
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
            args.effort = args.effort or flags.codex_client.TUI_EFFORT

    # Serialize allocation through tab/start publication: concurrent spawns cannot
    # overwrite the ledger or allocate each other's report/status channels.
    with R.lock(R.run_dir(args.created_file) / "ledger.lock"), spawn_lifecycle(lifecycle):
        existing_ledger = load_admission_ledger(args.created_file)
        ledger = existing_ledger or C.new_ledger(workspace)
        R.admit_ledger(args.created_file, ledger)
        attempt_id = uuid.uuid4().hex
        allocate_report = args.report is None
        args.report = os.path.realpath(args.report or str(
            R.run_dir(args.created_file) / f"{args.name}-{attempt_id}" / "report.md"))
        channels = {args.report, os.path.realpath(args.report + ".status")}
        if os.path.exists(args.report):
            C.emit_error(VERB, "report_in_use", "final report already exists; allocate a fresh attempt", exit_code=2)
        if not ledger.get("cleaned_at"):
            for previous in ledger.get("created", []):
                prior_report = previous.get("report")
                if prior_report and channels & {os.path.realpath(prior_report), os.path.realpath(
                        previous.get("status_file") or prior_report + ".status")}:
                    C.emit_error(VERB, "report_in_use", "report/status channel belongs to another live ledger entry", exit_code=2)
        else:
            C.emit_error(VERB, "report_in_use", "ledger was cleaned; start a new run ledger", exit_code=2)
        if allocate_report:
            os.makedirs(os.path.dirname(args.report), exist_ok=True)
        writer: dict | None = None
        status_before: list[str] | None = None
        if args.write:
            with C.stage("worktree_link" if args.worktree else "worktree_cut"):
                writer = W.prepare_writer(cwd, args.name, args.worktree)
            resources["writer"] = writer
            cwd = writer["worktree"]
        elif W.repo_root(cwd) is not None:
            status_before = W.porcelain(cwd)

        # Persist the identity before reserving ownership so failed allocation
        # can retry with this same ledger rather than an orphan reservation.
        if existing_ledger is None:
            R.atomic_json(args.created_file, ledger)
        R.admit_ledger(args.created_file, ledger, claim=True)

        attempts = 0
        first_tab_id = None
        retired_entry = None
        for tab_attempt in range(2):
            with C.stage("tab_create"):
                tab = C.run_herdr(
                    ["tab", "create", "--workspace", workspace, "--cwd", cwd, "--label", label, "--no-focus"],
                    TAB_TIMEOUT_S,
                )
            if tab["exit"] != 0:
                kept = f"; worktree {writer['worktree']} on {writer['branch']} is kept (worktrees.py)" if writer else ""
                C.emit_error(VERB, "error", f"tab create failed: code={C.error_code(tab)} {tab['json']}{kept}")
            result = tab["json"].get("result") or {}
            pane_id = (result.get("root_pane") or {}).get("pane_id")
            tab_id = (result.get("tab") or {}).get("tab_id")
            resources.update(pane_id=pane_id, tab_id=tab_id)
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
                "spawn_state": "starting",
                "env_keys": list(environment),
                "created_at": C.now_iso(),
                "write": args.write,
                "cwd": cwd,
                "run_id": ledger["run_id"],
                "worker_id": args.name,
                "attempt_id": attempt_id,
                "report": args.report,
                "status_file": args.report + ".status",
            }
            if writer is not None:
                entry["writer"] = writer
            if status_before is not None:
                entry["status_before"] = status_before
            if retired_entry is not None:
                retired_entry["spawn_state"] = "failed"
                ledger["created"].remove(retired_entry)
                ledger.setdefault("closed", []).append(retired_entry)
            ledger.setdefault("created", []).append(entry)
            lifecycle.update(path=args.created_file, ledger=ledger, entry=entry)
            C.write_ledger(args.created_file, ledger)

            if environment and not export_environment(pane_id, environment):
                C.emit_error(VERB, "env_unconfirmed", "worker environment export was not confirmed; agent was not started",
                             extra={"env_keys": list(environment)})

            start_argv = ["agent", "start", args.name, "--kind", args.kind, "--pane", pane_id, "--timeout", str(args.timeout_ms)]
            if agent_args:
                start_argv += ["--", *agent_args]
            if tab_attempt == 0:
                t0 = time.monotonic()
            for busy_attempt in range(BUSY_ATTEMPTS):
                if busy_attempt > 0:
                    if pane_occupied(pane_id, args.kind):
                        C.emit_error(VERB, "occupied", f"pane {pane_id} already runs an agent process after {attempts} attempt(s)")
                    C.sleep(BUSY_INTERVAL_S)
                attempts += 1
                with C.stage("agent_start", attempt=attempts):
                    start = C.run_herdr(start_argv, args.timeout_ms / 1000 + 30)
                if start["exit"] == 0 and "result" in start["json"]:
                    entry["started"] = True
                    entry["spawn_state"] = "running"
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
                            **({"env_keys": list(environment)} if environment else {}),
                            "attempts": attempts,
                            "start_s": round(time.monotonic() - t0, 3),
                            "write": args.write,
                            "cwd": cwd,
                            "run_id": ledger["run_id"],
                            "worker_id": args.name,
                            "attempt_id": attempt_id,
                            "report": args.report,
                            "status_file": args.report + ".status",
                            **({"writer": writer} if writer is not None else {}),
                            **({"codex_update": codex_update} if codex_update is not None else {}),
                        },
                    )
                code = C.error_code(start)
                if code == "agent_name_not_found":
                    C.trace("retry" if tab_attempt == 0 else "start_error",
                            error_code=code, attempt=attempts, tab_id=tab_id)
                    if tab_attempt == 1:
                        C.emit_error(VERB, "agent_name_not_found",
                                     f"agent start failed in both tabs {first_tab_id} and {tab_id}: {start['json']}")
                    first_tab_id = tab_id
                    # 0.9.0: target closed during start reproduced 3/10; fresh retry
                    # always succeeded. 0/140 other spawns; two older sightings unexplained.
                    try:
                        live, failure = cleanup.list_tabs(workspace)
                        if failure is None and tab_id == os.environ.get("HERDR_TAB_ID"):
                            failure = {"json": "refused to close the caller tab"}
                        if failure is None and tab_id in live:
                            failure = cleanup.close_tab(tab_id)
                            if failure["exit"] == 0 and (failure["json"].get("result") or {}).get("type") == "ok":
                                remaining, failure = cleanup.list_tabs(workspace)
                                if failure is None and tab_id in remaining:
                                    failure = {"json": f"tab {tab_id} is still listed after close"}
                    except C.HerdrCallError as exc:
                        failure = {"json": str(exc)}
                    if failure is not None:
                        C.emit_error(VERB, "agent_name_not_found",
                                     f"failed tab {tab_id}; retry tab not created: close failed: {failure['json']}")
                    entry["closed_at"] = C.now_iso()
                    # Keep the attempt visible as starting until its replacement
                    # is published atomically, so a concurrent waiter cannot finish
                    # the run in the gap between the two tab allocations.
                    retired_entry = entry
                    C.write_ledger(args.created_file, ledger)
                    break
                if code == "agent_pane_busy":
                    C.trace("retry" if busy_attempt + 1 < BUSY_ATTEMPTS else "start_error",
                            error_code=code, attempt=attempts)
                    continue
                if code == "timeout":
                    C.emit_error(VERB, "timeout", f"agent start timed out after {attempts} attempt(s): {start['json']}")
                C.emit_error(VERB, "error", f"agent start failed: code={code} {start['json']}")
            else:
                C.emit_error(VERB, "timeout", f"agent_pane_busy on all {BUSY_ATTEMPTS} attempts for pane {pane_id}")


def load_admission_ledger(path):
    with R.admission_source(path):
        ledger = C.load_ledger(path)
        if ledger is not None and not R.is_ledger(ledger):
            raise ValueError("expected ledger object with run_id and created list")
        return ledger


def main(argv: list[str] | None = None) -> None:
    resources = {}
    lifecycle = {}
    try:
        _main(argv, resources, lifecycle)
    except R.RunIdentityMismatch as exc:
        C.emit_error(VERB, "run_identity_mismatch", str(exc), exit_code=2)
    except W.WorktreeError as exc:
        if getattr(exc, "writer", None):
            resources["writer"] = exc.writer
        allocation_error(exc.code, str(exc), resources,
                         exit_code=2 if exc.code in WRITER_USAGE_CODES else 1)
    except C.HerdrCallError as exc:
        allocation_error("error", str(exc), resources)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        allocation_error("local_state_failed", f"local allocation/ledger failed: {exc}", resources)


def allocation_error(code: str, message: str, resources: dict, exit_code: int = 1) -> None:
    kept = []
    if resources.get("tab_id") or resources.get("pane_id"):
        kept.append(f"tab {resources.get('tab_id')}, pane {resources.get('pane_id')}")
    if resources.get("writer"):
        writer = resources["writer"]
        kept.append(f"worktree {writer['worktree']} on {writer['branch']}")
    recovery = f" Kept {'; '.join(kept)}; inspect before retrying." if kept else ""
    C.emit_error(VERB, code, message + recovery, exit_code=exit_code,
                 extra={**resources, "next": C.NEXT[code] + recovery})


if __name__ == "__main__":
    main()
