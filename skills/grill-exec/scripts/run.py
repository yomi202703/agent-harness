#!/usr/bin/env python3
"""Drive an accepted grill-plan to the end, one herdr worker per phase.

This is the stage after grill-plan. The plan is the deliverable of that stage;
here it is the input, and it is read-only for everything this script touches.

Shape, and why:

- Serial. Phase N+1 consumes what phase N produced, which the plan states in
  each phase's Interfaces block. Running them at once would mean dispatching a
  worker against names that do not exist yet.
- One worker per phase, spawned into a tab of its own through herdr-ops. The
  worker sees its own phase and the frame, never the other phases.
- The worker's report is not the verdict. After a report lands, this script
  runs the phase's own Validation command itself, inside the worktree, through
  harness/verify/run.sh, and keeps the receipt. A worker saying it passed is
  not evidence; the receipt names the argv, the exit and the tree.
- Fail-closed at every unknown. A phase whose Validation could not be run is
  `unevaluated`, never `passed`. The run stops at the first phase that does not
  pass, because a later phase consumes an interface the failed one owed.

The verification stage is a substitution point, held open on purpose. `--verify`
names the skill that attacks the finished tree; until the real one exists, the
default is `none`, which records `verification: skipped` and exits 2. A run that
verified nothing must never exit 0.

CLI:

    run.py plan    --plan PLAN                       check the plan is executable
    run.py run     --plan PLAN --cwd WORKTREE [...]  drive it
    run.py status  --run-dir DIR                     what a previous run reached

Exit codes: 0 every phase passed and verification passed, 1 a phase failed,
2 something could not be evaluated (bad arguments, no herdr, verification not
wired yet).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import brief as brief_mod  # noqa: E402
import phases as phases_mod  # noqa: E402

HERDR_OPS = Path.home() / ".claude" / "skills" / "herdr-ops" / "scripts"
VERIFY_RUN = Path.home() / "harness" / "agent-harness" / "harness" / "verify" / "run.sh"

# The one place a global verdict may be written: a phase returns a local
# result, and only the run's end turns the results into one of these.
PASSED = "passed"
FAILED = "failed"
UNEVALUATED = "unevaluated"


class RunError(Exception):
    """Could not evaluate. Exit 2."""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _json_call(script: str, *args: str) -> dict[str, Any]:
    """Run one herdr-ops script and read its single JSON object from stdout.

    herdr-ops fixes the envelope and one exception to it: a usage error argparse
    itself rejects exits 2 with usage on stderr and an empty stdout. An
    orchestrator parsing stdout gets "", not an error object, so that case is
    turned into a RunError here rather than read as a result.
    """
    path = HERDR_OPS / script
    if not path.exists():
        raise RunError(f"herdr-ops script not found: {path}")
    proc = subprocess.run(
        [sys.executable, str(path), *args],
        capture_output=True,
        text=True,
    )
    out = proc.stdout.strip()
    if not out:
        raise RunError(
            f"{script} exited {proc.returncode} with empty stdout; stderr: "
            f"{proc.stderr.strip()[:400]}"
        )
    try:
        return json.loads(out)
    except json.JSONDecodeError as exc:
        raise RunError(f"{script} stdout is not JSON: {exc}; got {out[:200]!r}") from exc


def require_herdr() -> None:
    if os.environ.get("HERDR_ENV") != "1":
        raise RunError("not in a herdr pane (HERDR_ENV is not 1); nothing ran")
    for var in ("HERDR_PANE_ID", "HERDR_TAB_ID", "HERDR_WORKSPACE_ID"):
        if not os.environ.get(var):
            raise RunError(f"herdr pane is missing {var}; nothing ran")


def check_worktree(cwd: Path) -> None:
    if not cwd.is_dir():
        raise RunError(f"--cwd is not a directory: {cwd}")
    proc = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or proc.stdout.strip() != "true":
        raise RunError(f"--cwd is not inside a git work tree: {cwd}")


def run_validation(command: str, cwd: Path, receipt: Path) -> dict[str, Any]:
    """Run one Validation command in the worktree and keep its receipt.

    The command is a shell snippet copied from the plan, so it goes through
    `bash -c` rather than being split here: splitting it would silently change
    a pipeline or a test into something else. run.sh records the argv it was
    handed, which is that bash invocation, and the tree it certifies.

    Not a **login** shell. `-lc` was measured 2026-09-25 to certify a different
    machine than the one the plan was written against: on macOS `/etc/profile`
    runs `path_helper`, which rebuilds PATH from `/etc/paths` and hoists
    `/usr/bin` in front of everything the owner put there. Here that turned
    `python3` from 3.14.7 into 3.9.6, and `_dev/archive/plan/doc-ops-skill.md`'s Phase 0
    check stopped at its own `sys.version_info < (3, 11)` guard ── a red that
    says nothing about the tree. A login bash is also not this machine's shell
    at all: the owner's is zsh, so `bash -l` reads profile files nothing else
    here runs under. Inheriting the environment run.py was started in is the
    only one of the three that is the environment the plan measured.
    """
    receipt.parent.mkdir(parents=True, exist_ok=True)
    if not VERIFY_RUN.exists():
        return {
            "status": UNEVALUATED,
            "why": f"receipt writer not found: {VERIFY_RUN}",
            "command": command,
        }
    proc = subprocess.run(
        ["bash", str(VERIFY_RUN), "--out", str(receipt), "--", "bash", "-c", command],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    return {
        "status": PASSED if proc.returncode == 0 else FAILED,
        "exit": proc.returncode,
        "command": command,
        "receipt": str(receipt),
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }


def drive_phase(
    phase: dict[str, Any],
    doc: dict[str, Any],
    cwd: Path,
    run_dir: Path,
    kind: str,
    model: str | None,
    timeout_ms: int | None,
) -> dict[str, Any]:
    n = phase["n"]
    name = f"p{n}"
    report = run_dir / f"phase-{n}.report.md"
    brief_path = run_dir / f"phase-{n}.brief.txt"
    ledger = run_dir / f"phase-{n}.ledger.json"

    text = brief_mod.render(doc, n, str(report), str(cwd))
    brief_path.write_text(text, encoding="utf-8")

    record: dict[str, Any] = {
        "phase": n,
        "name": phase["name"],
        "started_at": _now(),
        "brief": str(brief_path),
        "report": str(report),
        "ledger": str(ledger),
    }

    try:
        spawn = _json_call(
            "spawn.py",
            "--kind", kind,
            *(("--model", model) if model else ()),
            "--name", name,
            "--created-file", str(ledger),
            # Without this the tab is created in whatever directory the
            # driving session happened to be standing in: spawn.py's own
            # default is `args.cwd or os.getcwd()`, and this call used to send
            # no --cwd at all. check_worktree validated the path and then
            # nothing used it, so worker isolation was advisory. Measured
            # 2026-09-30: all five doc-roles-3 phases landed in the intended
            # tree only because the driving session was already inside it
            # (d-ah-20261003-084931).
            "--cwd", str(cwd),
            "--label", f"phase-{n}",
        )
        if "error" in spawn:
            record.update(status=UNEVALUATED, stage="spawn", herdr=spawn["error"])
            return record

        deliver = _json_call("deliver.py", "--target", name, "--text-file", str(brief_path))
        if "error" in deliver:
            record.update(status=UNEVALUATED, stage="deliver", herdr=deliver["error"])
            return record

        wait_args = ["--target", name, "--report", str(report)]
        if timeout_ms is not None:
            wait_args += ["--timeout-ms", str(timeout_ms)]
        waited = _json_call("wait_report.py", *wait_args)
        if "error" in waited:
            record.update(status=UNEVALUATED, stage="wait_report", herdr=waited["error"])
            return record
    finally:
        if ledger.exists():
            try:
                record["cleanup"] = _json_call("cleanup.py", "--created-file", str(ledger))
            except RunError as exc:
                record["cleanup"] = {"error": {"code": "cleanup_unreadable", "message": str(exc)}}

    # The report landed. It is the worker's account, not the verdict.
    results = []
    for i, command in enumerate(phase["commands"], start=1):
        receipt = run_dir / "receipts" / f"phase-{n}" / f"validation-{i}.json"
        results.append(run_validation(command, cwd, receipt))
    record["validations"] = results
    if not results:
        record["status"] = UNEVALUATED
        record["why"] = "phase carries no runnable Validation command"
    elif all(r["status"] == PASSED for r in results):
        record["status"] = PASSED
    elif any(r["status"] == UNEVALUATED for r in results):
        record["status"] = UNEVALUATED
    else:
        record["status"] = FAILED
    record["finished_at"] = _now()
    return record


def write_state(run_dir: Path, state: dict[str, Any]) -> None:
    tmp = run_dir / "state.json.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(run_dir / "state.json")


def cmd_plan(args: argparse.Namespace) -> int:
    doc = phases_mod.load(Path(args.plan).expanduser())
    return phases_mod.cmd_check(doc)


def cmd_status(args: argparse.Namespace) -> int:
    state_path = Path(args.run_dir).expanduser() / "state.json"
    if not state_path.exists():
        raise RunError(f"no state.json under {args.run_dir}")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    for rec in state.get("phases", []):
        print(f"{rec['phase']}\t{rec.get('status', UNEVALUATED)}\t{rec.get('name', '')}")
    verdict = state.get("verdict", UNEVALUATED)
    print(f"verdict={verdict} verification={state.get('verification', 'skipped')}")
    # Three-valued, the same way the run itself is: a run nothing could judge
    # must not read as a run that failed, and neither may read as a pass.
    if verdict == PASSED:
        return 0
    return 1 if verdict == FAILED else 2


def select_phases(phases: list[dict[str, Any]], start: int, only: int | None) -> list[dict[str, Any]]:
    """The phases this invocation drives, in plan order.

    `--only N` names one phase and is therefore not filtered by `--start`. They
    were once ANDed, and since `--start` defaults to 1 while grill-plan numbers
    a plan's first phase from whatever the plan says, `--only 0` on a plan whose
    phases run 0..5 selected nothing and reported "check --start and --only" ──
    naming the flag the caller passed and the default they did not. Measured
    2026-09-25 against `_dev/archive/plan/doc-ops-skill.md`.
    """
    if only is not None:
        chosen = [p for p in phases if p["n"] == only]
        if not chosen:
            raise RunError(
                f"--only {only} names no phase in this plan; it has "
                + ", ".join(str(p["n"]) for p in phases)
            )
        return chosen
    chosen = [p for p in phases if p["n"] >= start]
    if not chosen:
        raise RunError(
            f"--start {start} is past every phase in this plan; it has "
            + ", ".join(str(p["n"]) for p in phases)
        )
    return chosen


def cmd_run(args: argparse.Namespace) -> int:
    if args.kind == "grok" and not args.model:
        raise RunError("--model is required for --kind grok; herdr-ops does not choose one")
    require_herdr()
    plan_path = Path(args.plan).expanduser().resolve()
    doc = phases_mod.load(plan_path)

    problems = phases_mod.cmd_check(doc)
    if problems:
        print("run: the plan is not executable as written; fix it in grill-plan first", file=sys.stderr)
        return 1

    cwd = Path(args.cwd).expanduser().resolve()
    check_worktree(cwd)

    run_dir = Path(args.run_dir).expanduser().resolve() if args.run_dir else (
        Path(os.environ.get("TMPDIR", "/tmp")) / f"grill-exec-{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}"
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    if not run_dir.is_relative_to(cwd):
        # A worker under a filesystem sandbox cannot write its report here,
        # and the wait reads the missing file as protocol_violation, not as
        # a refused path. herdr's codex workers run bypassed and are fine.
        print(f"run: --run-dir {run_dir} is outside --cwd {cwd}; a sandboxed "
              "worker cannot write its report there", file=sys.stderr)

    pin = _json_call("pin_check.py")
    if "error" in pin:
        raise RunError(f"pin_check: {json.dumps(pin['error'], ensure_ascii=False)}")

    state: dict[str, Any] = {
        "plan": str(plan_path),
        "cwd": str(cwd),
        "run_dir": str(run_dir),
        "kind": args.kind,
        "model": args.model,
        "started_at": _now(),
        "phases": [],
        "verdict": UNEVALUATED,
        "verification": "skipped",
    }
    write_state(run_dir, state)

    selected = select_phases(doc["phases"], args.start, args.only)

    for phase in selected:
        print(f"== phase {phase['n']}: {phase['name']}", flush=True)
        record = drive_phase(phase, doc, cwd, run_dir, args.kind, args.model, args.timeout_ms)
        state["phases"].append(record)
        write_state(run_dir, state)
        print(f"   {record['status']}", flush=True)
        if record["status"] != PASSED:
            state["verdict"] = record["status"]
            state["finished_at"] = _now()
            write_state(run_dir, state)
            print(f"run: stopped at phase {phase['n']} ({record['status']}); state in {run_dir}/state.json")
            return 1 if record["status"] == FAILED else 2

    # Every phase passed. Verification is the substitution point.
    if args.verify == "none":
        state["verdict"] = UNEVALUATED
        state["verification"] = "not wired"
        state["finished_at"] = _now()
        write_state(run_dir, state)
        print(
            "run: every phase passed, and nothing attacked the result. "
            "--verify none means unverified, which is not a pass.",
            file=sys.stderr,
        )
        return 2

    state["verification"] = args.verify
    state["verdict"] = UNEVALUATED
    state["finished_at"] = _now()
    write_state(run_dir, state)
    print(
        f"run: every phase passed. Verification skill '{args.verify}' is named but not "
        "wired in this provisional build; the run is unverified.",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Drive an accepted grill-plan, one herdr worker per phase.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("plan")
    s.add_argument("--plan", required=True)

    s = sub.add_parser("status")
    s.add_argument("--run-dir", required=True)

    s = sub.add_parser("run")
    s.add_argument("--plan", required=True)
    s.add_argument("--cwd", required=True, help="the worktree the workers change; never the tree under review")
    s.add_argument("--run-dir")
    s.add_argument("--kind", default="grok", choices=("grok", "codex"))
    s.add_argument(
        "--model",
        help="model id passed to the worker; required for grok. Omit it for codex: herdr-ops then pins codex-ops' model.",
    )
    s.add_argument("--start", type=int, default=1)
    s.add_argument("--only", type=int)
    s.add_argument("--timeout-ms", type=int, dest="timeout_ms")
    s.add_argument(
        "--verify",
        default="none",
        help="the skill that attacks the finished tree. 'none' records the run as unverified and exits 2.",
    )

    args = ap.parse_args(argv)
    try:
        if args.cmd == "plan":
            return cmd_plan(args)
        if args.cmd == "status":
            return cmd_status(args)
        return cmd_run(args)
    except (RunError, phases_mod.PlanError) as exc:
        print(f"run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
