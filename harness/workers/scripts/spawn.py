#!/usr/bin/env python3
"""Create a new tab and start one agent in it; record both in the run ledger.

Always `tab create --no-focus`, never a split of an existing pane: a split
shares a tab with its parent and `tab close` would take the parent down. The
tab id is written to the ledger before `agent start` runs, so a start that
times out still leaves a tab cleanup.py can close.

A run spawned into a farm lane (`--worktree`, or a `--cwd` inside one)
records the lane on its entry, and scratch.py removes its scratch when the
lane closes.

`--origin RUNTIME:SESSION` names the entry's origin, for a run started on behalf
of a session other than the caller (`investigate.py spin-off`).

`--write` makes the worker a writer: it runs in a worktree of its own
(`_worktree.py`), passed in with `--worktree` (a farm lane, which this script
never cuts), or cut here from HEAD on a `deleg/*` branch. The worktree
outlives the tab; cleanup.py never removes it, worktrees.py does. Without
`--write` the worker is a reader in `--cwd`, and the tree's status is recorded
so cleanup.py can tell whether it wrote.

A kind whose CLI takes a first prompt on its command line (claude, codex) is
not started here: the entry is left `spawn_state: deferred` with its argv, and
the first deliver.py launches it with one line naming the brief file as the
last argument, so no prompt is typed into the agent (see `_start.py`).
`--start-now` keeps the immediate start for those kinds.

`--report` overrides a fresh per-attempt report path allocated beside the ledger.
Report/status channels cannot overlap another live entry or an existing report.
The client, server and socket pin is checked before any tab or writer worktree.
A Claude or Codex worker is started on the provider, model and effort of its
role's choice (docs/specs/model-choice.md): `--kind`, `--model` and `--effort`
are required and passed to the provider by name, after the Supervisor's list
shows the provider offers them; no worker starts on a CLI default. Codex is not
updated here: the Supervisor updates the providers hourly. `--profile
investigate` starts the investigate agent, which keeps every tool, in place of
a lane worker. Other kinds take explicit argv after --.
For separate sign-ins pass --env KEY=VALUE (for example CLAUDE_CONFIG_DIR);
credentials and HERDR_* keys are refused. Sign in before dispatch.
"""
from __future__ import annotations

import hashlib
import json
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
import _worker_failure as F  # noqa: E402
import _worktree as W  # noqa: E402
import _start as S  # noqa: E402
import flags  # noqa: E402
import providers  # noqa: E402
import _reports as P
import scratch  # noqa: E402
import pin_check  # noqa: E402
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from harness.supervisor.supervisor import row_origin, rpc

VERB = "spawn"
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
DEFAULT_TIMEOUT_MS = 120000
BUSY_ATTEMPTS = 8
BUSY_INTERVAL_S = 0.25
TAB_TIMEOUT_S = 30
ENV_TIMEOUT_S = 30
PROCESS_INFO_TIMEOUT_S = 10
AGENT_ARGV0 = providers.agent_names()
# Refusals that leave nothing behind are usage errors, like bad_name.
WRITER_USAGE_CODES = {"not_git", "bad_worktree"}


def split_agent_args(argv: list[str]) -> tuple[list[str], list[str] | None]:
    if "--" in argv:
        idx = argv.index("--")
        return argv[:idx], argv[idx + 1 :]
    return argv, None


def pane_occupied(pane_id: str, kind: str) -> bool:
    call = C.run_herdr(["pane", "process-info", "--pane", pane_id], PROCESS_INFO_TIMEOUT_S)
    F.require_call(call, context="checking occupied pane")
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
        F.require_call(call, context="worker environment export failed", code="env_unconfirmed", details=False)
        if "result" not in call["json"]:
            return False
        deadline = time.monotonic() + ENV_TIMEOUT_S
        while time.monotonic() < deadline:
            text = C.read_screen(pane_id, 200)
            if marker in [line.strip() for line in (text or "").splitlines()]:
                return True
            C.sleep(BUSY_INTERVAL_S)
    except C.HerdrCallError:
        raise
    except (OSError, ValueError, TypeError):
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
    parser = C.ArgumentParser(prog="spawn.py", add_help=False)
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--kind", default="claude")
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None)
    parser.add_argument("--profile", choices=("lane", "investigate"), default="lane")
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", choices=("writer", "reviewer"))
    parser.add_argument("--round", type=int)
    parser.add_argument("--loop-round", type=int)
    parser.add_argument("--task-id")
    parser.add_argument("--attempt-number", type=int, default=1)
    parser.add_argument("--created-file", required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--worktree", default=None)
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--label", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    parser.add_argument("--start-now", action="store_true")
    parser.add_argument("--origin", default=None, metavar="RUNTIME:SESSION")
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
    if args.attempt_number < 1:
        parser.error("attempt-number must be positive")
    label = args.label or args.name
    if agent_args is not None and (args.model or args.effort):
        C.emit_error(VERB, "model_and_argv", "pass --model/--effort or agent argv after --, not both", exit_code=2)
    # Refuse a conflicting run before client updates or worker creation.
    with R.lock(R.run_dir(args.created_file) / "ledger.lock"):
        R.admit_ledger(args.created_file, load_admission_ledger(args.created_file))
    with C.stage("pin_check"):
        pin_check.check(verb=VERB)
    if agent_args is None:
        provider = providers.PROVIDERS.get(args.kind)
        if provider is None:
            C.emit_error(
                VERB,
                "model_unsupported",
                f"--kind {args.kind} has no model flag here; pass that agent's argv after --",
                exit_code=2,
            )
        if not args.model or not args.effort:
            C.emit_error(VERB, "choice_missing",
                         f"--model and --effort are required: no {args.kind} worker starts on a CLI default",
                         exit_code=2)
        role = "investigate" if args.profile == "investigate" else args.role or "worker"
        choice = {"provider": args.kind, "model": args.model, "effort": args.effort}
        try:
            # Nothing is created before the provider is known to offer the choice.
            providers.require_offered(role, choice)
            # The investigate agent's name is its investigation's, and its
            # working directory the main checkout it is started in.
            own = ({"investigation": args.name, "checkout": os.path.realpath(cwd)}
                   if args.profile == "investigate" else {})
            agent_args = provider.worker_args(args.model, args.effort, profile=args.profile, **own)
        except providers.ChoiceRefused as exc:
            C.emit_error(VERB, exc.code, str(exc), exit_code=2)
        except flags.CodexOpsError as exc:
            # the Codex client refused the dispatch (an untested binary or no binary).
            # A refusal, not a crash: nothing is created yet.
            C.emit_error(VERB, "codex_refused", str(exc), exit_code=2)
    elif args.kind in providers.PROVIDERS:
        C.emit_error(VERB, "choice_missing",
                     f"a {args.kind} worker takes --model and --effort of its role's choice, not agent argv",
                     exit_code=2)

    # Serialize allocation through tab/start publication: concurrent spawns cannot
    # overwrite the ledger or allocate each other's report/status channels.
    with R.lock(R.run_dir(args.created_file) / "ledger.lock"), spawn_lifecycle(lifecycle):
        existing_ledger = load_admission_ledger(args.created_file)
        ledger = existing_ledger or C.new_ledger(workspace)
        R.admit_ledger(args.created_file, ledger)
        dispatch_key = [ledger["run_id"], args.task_id or args.name, args.name, args.attempt_number]
        dispatch_id = hashlib.sha256(json.dumps(dispatch_key).encode()).hexdigest()
        # Hash the requested configuration: values never enter a diagnostic or ledger.
        configuration = hashlib.sha256(json.dumps([cwd, args.kind, agent_args, args.write,
            args.worktree, args.report, environment], sort_keys=True).encode()).hexdigest()
        if ledger.get("cleaned_at"):
            C.emit_error(VERB, "report_in_use", "ledger was cleaned; start a new run ledger", exit_code=2)
        intent = ledger.setdefault("dispatches", {}).get(dispatch_id)
        if intent:
            if intent["configuration"] != configuration:
                C.emit_error(VERB, "dispatch_conflict", "dispatch identity reused with different settings", exit_code=2)
            prior = next((e for e in ledger["created"] if e.get("dispatch_id") == dispatch_id), None)
            if prior and P.predates_reboot(prior):
                C.emit_error(VERB, "reboot_recovery", "dispatch predates a reboot; recover its round; nothing started",
                             exit_code=2, extra=F.fields(F.INFRASTRUCTURE_HELD))
            if prior and prior.get("spawn_state") in ("deferred", "running"):
                C.emit_result(VERB, {**prior, "deferred": prior["spawn_state"] == "deferred", "reused": True})
            C.emit_error(VERB, "dispatch_unknown", "dispatch may have started; do not reissue it automatically; "
                         "identify the existing worker or obtain the owner's decision", exit_code=2,
                         extra=F.fields(F.TERMINAL_REFUSAL))
        attempt_id = uuid.uuid4().hex
        allocate_report = args.report is None
        args.report = os.path.realpath(args.report or str(
            R.run_dir(args.created_file) / f"{args.name}-{attempt_id}" / "report.md"))
        channels = {args.report, os.path.realpath(args.report + ".status")}
        if any(os.path.lexists(args.report + suffix) for suffix in
               ("", ".tmp", ".status", ".identity.json", ".ready.json", ".final.json", ".settled.json")):
            C.emit_error(VERB, "report_in_use", "report channel already has attempt evidence; allocate a fresh channel", exit_code=2)
        for previous in ledger.get("created", []):
            prior_report = previous.get("report")
            if prior_report and channels & {os.path.realpath(prior_report), os.path.realpath(
                    previous.get("status_file") or prior_report + ".status")}:
                C.emit_error(VERB, "report_in_use", "report/status channel belongs to another live ledger entry", exit_code=2)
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
        # A run in a farm lane keeps its scratch until the lane closes; listed
        # before any tab exists, so close_lane.py finds every tab it created.
        lane = W.farm_lane(cwd) if args.write or args.cwd else None
        if lane is not None:
            scratch.record_lane_run(lane, args.created_file)

        # Persist the identity before reserving ownership so failed allocation
        # can retry with this same ledger rather than an orphan reservation.
        if existing_ledger is None:
            R.atomic_json(args.created_file, ledger)
        R.admit_ledger(args.created_file, ledger, claim=True)

        # G2: an uncertain allocation is never silently issued again.
        ledger["dispatches"][dispatch_id] = {"identity": dispatch_key, "configuration": configuration}
        C.write_ledger(args.created_file, ledger)
        attempts = 0
        with C.stage("tab_create"):
            try:
                tab = C.run_herdr(
                    ["tab", "create", "--workspace", workspace, "--cwd", cwd, "--label", label, "--no-focus"],
                    TAB_TIMEOUT_S,
                )
            except C.HerdrCallError:
                # The herdr process never started, so it made no tab: withdraw
                # the intent as for a definite refusal.
                del ledger["dispatches"][dispatch_id]
                C.write_ledger(args.created_file, ledger)
                raise
        if F.observation(tab) is not None:
            if definite_refusal(tab):
                # herdr answered and created no tab: withdraw the intent so the
                # same dispatch can be issued again cleanly.
                del ledger["dispatches"][dispatch_id]
                C.write_ledger(args.created_file, ledger)
            kept = f"; worktree {writer['worktree']} on {writer['branch']} is kept (worktrees.py)" if writer else ""
            C.emit_error(VERB, "error", f"tab create failed: code={C.error_code(tab)} {tab['json']}{kept}",
                         extra=F.fields(F.observation(tab)))
        result = tab["json"].get("result") or {}
        pane_id = (result.get("root_pane") or {}).get("pane_id")
        tab_id = (result.get("tab") or {}).get("tab_id")
        resources.update(pane_id=pane_id, tab_id=tab_id)
        if not pane_id or not tab_id:
            C.emit_error(VERB, "error", f"tab create returned no pane/tab id: {tab['json']}",
                         extra=F.fields(F.TRANSIENT_FAILURE))

        try:
            started_by = rpc(dict(op='identity'))['identity']['key']
        except (OSError, ValueError):
            started_by = None
        row = None
        try:
            # Each row as its latest state record holds it (local-main-pr-only item 2).
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
            import records
            rows = records.current_rows(Path(cwd))
            row = next((row for row in rows if row.get('id') == args.task_id), None)
        except (OSError, ValueError):
            pass
        # Work outside a row has the session that started the run as origin; a
        # row's origin is the row's own, and a legacy row without one has none
        # (an unknown origin is never guessed, item 12).
        origin = row_origin(row) if row is not None else started_by
        if args.origin is not None:
            origin = args.origin
        entry = {
            "provider": args.kind,
            "tab_id": tab_id,
            "pane_id": pane_id,
            "name": args.name,
            "started_by": started_by,
            "origin": origin,
            "kind": args.kind,
            "model": args.model,
            "effort": args.effort,
            "started": False,
            "spawn_state": "starting",
            "env_keys": list(environment),
            "created_at": C.now_iso(),
            "boot_id": P.current_boot_id(),
            "write": args.write,
            "cwd": cwd,
            "run_id": ledger["run_id"],
            "worker_id": args.name,
            "task_id": args.task_id or args.name,
            "dispatch_id": dispatch_id,
            "attempt_number": args.attempt_number,
            "attempt_id": attempt_id,
            "report": args.report,
            "status_file": args.report + ".status",
        }
        for field in ('role', 'round', 'loop_round'):
            value = getattr(args, field)
            if value is not None:
                entry[field] = value
        if writer is not None:
            entry["writer"] = writer
        if status_before is not None:
            entry["status_before"] = status_before
        if lane is not None:
            entry["lane"] = lane
        R.atomic_json(args.report + ".identity.json", P.identity(entry))
        ledger.setdefault("created", []).append(entry)
        lifecycle.update(path=args.created_file, ledger=ledger, entry=entry)
        C.write_ledger(args.created_file, ledger)

        info = S.process_info(pane_id)
        process = (info.get("json", {}).get("result") or {}).get("process_info") or {}
        if info.get("exit") == 0 and process.get("shell_pid") is not None:
            entry["shell_pid"] = process["shell_pid"]
            C.write_ledger(args.created_file, ledger)

        C.register_worker(args.created_file, entry)

        if environment and not export_environment(pane_id, environment):
            C.emit_error(VERB, "env_unconfirmed", "worker environment export was not confirmed; agent was not started",
                         extra={"env_keys": list(environment), **F.fields(F.TRANSIENT_FAILURE)})

        if args.kind in S.ARGV_PROMPT_KINDS and not args.start_now:
            # The first deliver.py starts it with a line naming the brief on its command line
            # (d-ah-20261009-120938); nothing is typed into the pane.
            entry.update(spawn_state="deferred", agent_argv=list(agent_args or []),
                         start_timeout_ms=args.timeout_ms)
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
                    "attempts": 0,
                    "start_s": 0.0,
                    "deferred": True,
                    "write": args.write,
                    "cwd": cwd,
                    "run_id": ledger["run_id"],
                    "worker_id": args.name,
                    "task_id": args.task_id or args.name,
                    "dispatch_id": dispatch_id,
                    "attempt_number": args.attempt_number,
                    "attempt_id": attempt_id,
                    "report": args.report,
                    "status_file": args.report + ".status",
                    **({"writer": writer} if writer is not None else {}),
                },
            )

        start_argv = ["agent", "start", args.name, "--kind", args.kind, "--pane", pane_id, "--timeout", str(args.timeout_ms)]
        if agent_args:
            start_argv += ["--", *agent_args]
        t0 = time.monotonic()
        for busy_attempt in range(BUSY_ATTEMPTS):
            if busy_attempt > 0:
                if pane_occupied(pane_id, args.kind):
                    C.emit_error(VERB, "occupied", f"pane {pane_id} already runs an agent process after {attempts} attempt(s)",
                                 extra={"attempt_id": attempt_id, **F.fields(F.TRANSIENT_FAILURE)})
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
                        "task_id": args.task_id or args.name,
                        "dispatch_id": dispatch_id,
                        "attempt_number": args.attempt_number,
                        "attempt_id": attempt_id,
                        "report": args.report,
                        "status_file": args.report + ".status",
                        **({"writer": writer} if writer is not None else {}),
                    },
                )
            code = C.error_code(start)
            if code == "agent_pane_busy":
                C.trace("retry" if busy_attempt + 1 < BUSY_ATTEMPTS else "start_error",
                        error_code=code, attempt=attempts)
                continue
            if code == "timeout":
                C.emit_error(VERB, "timeout", f"agent start timed out after {attempts} attempt(s): {start['json']}",
                             extra={"attempt_id": attempt_id, **F.fields(F.observation(start))})
            F.require_call(start, context="agent start failed")
            C.emit_error(VERB, "error", f"agent start returned no result: {start['json']}",
                         extra=F.fields(F.TRANSIENT_FAILURE))
        else:
            C.emit_error(VERB, "timeout", f"agent_pane_busy on all {BUSY_ATTEMPTS} attempts for pane {pane_id}",
                         extra={"attempt_id": attempt_id, **F.fields(F.TRANSIENT_FAILURE)})


def definite_refusal(call):
    """A tab create that certainly made no tab: herdr never ran, or answered with
    a named error. A timeout or an unparseable answer leaves the tab unknown."""
    code = C.error_code(call)
    if code == "herdr_missing":
        return True
    return call["exit"] not in (None, 0) and code not in (None, "timeout", "unparseable")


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
    except F.WorkerFailure as exc:
        allocation_error(exc.error["code"], str(exc), resources, event=exc.failure_event)
    except C.HerdrCallError as exc:
        allocation_error("error", str(exc), resources, event=F.exception_event(exc))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        allocation_error("local_state_failed", f"local allocation/ledger failed: {exc}", resources,
                         event=F.exception_event(exc))


def allocation_error(code: str, message: str, resources: dict, exit_code: int = 1, event=F.TERMINAL_REFUSAL) -> None:
    kept = []
    if resources.get("tab_id") or resources.get("pane_id"):
        kept.append(f"tab {resources.get('tab_id')}, pane {resources.get('pane_id')}")
    if resources.get("writer"):
        writer = resources["writer"]
        kept.append(f"worktree {writer['worktree']} on {writer['branch']}")
    recovery = f" Kept {'; '.join(kept)}; inspect before retrying." if kept else ""
    C.emit_error(VERB, code, message + recovery, exit_code=exit_code,
                 extra={**resources, **F.fields(event)})


if __name__ == "__main__":
    main()
