#!/usr/bin/env python3
"""Live smoke: spawn, deliver, wait for the report, clean up, n times, on the real herdr.

Uses only the five herdr-ops CLI scripts beside this file. Refuses to run
unless `HERDR_OPS_LIVE=1` (exit 2) and `HERDR_ENV=1` (`not_in_herdr`). Writes
`<out>/run-<n>/{brief.txt, ledger.json, <script>.json, report.md}` and
`<out>/summary.json`; exit 0 only when every run passed all four counted stages
-- spawn, deliver, report, cleanup -- and no created tab is left in the
workspace.

`--write` reuses `~/.local/state/herdr-ops/smoke-repo`; `--repo PATH` overrides
`HERDR_OPS_SMOKE_REPO`, which overrides that default. A new repo has one commit,
a committed marker and ignored `data/input.txt`. Existing paths must be marked
Git roots, clean on main, with no deleg/* branches; nothing is removed to repair
them. Use `--trust-setup` once per kind: it leaves one reader tab for the owner
to answer the folder-trust dialog, then run the printed cleanup command. No keys
are sent. Startup blocks add `trust_needed: {repo, kind}` to summary.json; normal
writer runs still clean up. Both modes require HERDR_OPS_LIVE=1. The worker copies
that input into `smoke-<n>.txt` and commits it on its `deleg/*` branch; a fifth
counted stage, `write`, holds only when `data` was linked, the branch is one or
more commits ahead with nothing uncommitted, the committed file carries the
input, and the main tree's HEAD and status are what they were. The branch is
then closed with `worktrees.py close --discard`, which is part of the stage. `pin_check` is a precondition, not a counted stage: it aborts the
whole smoke with `pin_failed` rather than failing one run.

spawn.py starts no worker on a CLI default, so a `--model` or `--effort` not
given is filled in: on Codex from the Codex client's pin, since a smoke is none of the
four workflow roles, and on Claude from the `writer` choice of models.toml while
that names Claude.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_failure as P  # noqa: E402
import _common as C  # noqa: E402
import codex_client  # noqa: E402
import providers  # noqa: E402
from pathlib import Path  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

VERB = "smoke_live"
HERE = os.path.dirname(os.path.abspath(__file__))
REPORT_TIMEOUT_MS = 180000
STEP_TIMEOUT_S = 400


def step(run_dir: str, script: str, args: list[str], record_as: str | None = None) -> dict:
    """Run one herdr-ops script, save {"exit","stdout","elapsed_s"} as <run dir>/<script>.json."""
    t0 = time.monotonic()
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, f"{script}.py"), *args],
        capture_output=True, text=True, timeout=STEP_TIMEOUT_S, check=False,
        env={**os.environ, "HERDR_OPS_TRACE": os.path.join(run_dir, "trace.jsonl"),
             "HERDR_OPS_RUNS_ROOT": os.path.dirname(os.path.abspath(run_dir))},
    )
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    rec = {"exit": proc.returncode, "stdout": parsed, "elapsed_s": round(time.monotonic() - t0, 3)}
    if proc.stderr.strip():
        rec["stderr"] = proc.stderr[-2000:]
    with open(os.path.join(run_dir, f"{record_as or script}.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    return rec


def code_of(rec: dict) -> str | None:
    out = rec.get("stdout") or {}
    err = out.get("error") if isinstance(out, dict) else None
    return err.get("code") if isinstance(err, dict) else None


def result_of(rec: dict) -> dict:
    out = rec.get("stdout") or {}
    if isinstance(out, dict) and out.get("detail_path"):
        with open(out["detail_path"], encoding="utf-8") as fh:
            out = json.load(fh)
    return out.get("result") or {} if isinstance(out, dict) else {}


def save_diagnostics(run_dir: str, target: str, name: str) -> None:
    lines = []
    for argv in (["agent", "explain", target, "--json"], ["agent", "read", target, "--source", "recent", "--lines", "400"],
                 ["agent", "read", target, "--source", "visible"]):
        call = C.run_herdr(argv, 30)
        lines.append(f"$ herdr {' '.join(argv)}\nexit={call['exit']}\n{call['stdout']}\n{call['stderr']}\n")
    with open(os.path.join(run_dir, name), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


SMOKE_INPUT = "HOSMOKE_INPUT_7d3f"
REPO_MARKER = ".herdr-ops-smoke-repo"
DEFAULT_REPO = "~/.local/state/herdr-ops/smoke-repo"


def git(cwd: str, *argv: str) -> str:
    return subprocess.run(["git", "-C", cwd, *argv], capture_output=True, text=True, check=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def make_repo(path: str) -> str:
    """Create once, or validate a marked scratch root without changing it."""
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.lexists(path):
        try:
            root = git(path, "rev-parse", "--show-toplevel").strip()
            if (git(path, "rev-parse", "--is-inside-work-tree").strip() != "true"
                    or os.path.realpath(root) != os.path.realpath(path)
                    or not os.path.isfile(os.path.join(root, REPO_MARKER))):
                raise ValueError("not a marked Git work tree root")
            branches = git(path, "for-each-ref", "--format=%(refname:short)", "refs/heads/deleg/").splitlines()
            problems = []
            if branches:
                problems.append("leftover branches: " + ", ".join(branches))
            if git(path, "symbolic-ref", "--short", "HEAD").strip() != "main":
                problems.append("must be on main")
            if git(path, "status", "--porcelain").strip():
                problems.append("main tree is dirty")
            if problems:
                raise ValueError(", ".join(problems))
        except (subprocess.CalledProcessError, OSError, ValueError) as exc:
            C.emit_error(VERB, "smoke_repo_refused", f"{path}: {exc}, with the existing path left untouched", exit_code=2)
        return path
    os.makedirs(path)
    os.mkdir(os.path.join(path, "data"))
    git(path, "init", "-q", "-b", "main")
    with open(os.path.join(path, ".gitignore"), "w", encoding="utf-8") as fh:
        fh.write("data/\n")
    with open(os.path.join(path, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("herdr-ops smoke repository\n")
    with open(os.path.join(path, "data", "input.txt"), "w", encoding="utf-8") as fh:
        fh.write(SMOKE_INPUT + "\n")
    with open(os.path.join(path, REPO_MARKER), "w", encoding="utf-8") as fh:
        fh.write("herdr-ops smoke repository\n")
    git(path, "add", ".gitignore", "README.md", REPO_MARKER)
    git(path, "-c", "user.name=smoke", "-c", "user.email=smoke@users.noreply.github.com", "commit", "-q", "-m", "smoke base")
    return path


def startup_blocked(rec: dict) -> bool:
    """Recognize startup refusals, including spawn's wrapped herdr error."""
    out = rec.get("stdout") or {}
    if out.get("detail_path"):
        with open(out["detail_path"], encoding="utf-8") as fh:
            out = json.load(fh)
    return P.startup_blocked(out.get("error") or {})


def trust_setup(out: str, repo: str, args: argparse.Namespace) -> None:
    """Leave exactly one reader tab and its ledger for the owner."""
    directory = tempfile.mkdtemp(prefix="trust-setup-", dir=out)
    ledger = os.path.join(directory, "ledger.json")
    name = "hotrust" + os.urandom(12).hex()
    # No brief follows, so the agent starts now; a deferred spawn would leave
    # no dialog for the owner to answer (d-ah-20261009-120938).
    spawn_args = ["--kind", args.kind, "--name", name, "--cwd", repo, "--created-file", ledger, "--start-now"]
    if args.model:
        spawn_args += ["--model", args.model]
    if args.effort:
        spawn_args += ["--effort", args.effort]
    sp = step(directory, "spawn", spawn_args)
    if sp["exit"] != 0 and not startup_blocked(sp):
        C.emit_error(VERB, "spawn_failed", f"{sp['stdout']}; cleanup.py --created-file {ledger}")
    entries = (C.load_ledger(ledger) or {}).get("created") or []
    worker = entries[-1] if entries else result_of(sp)
    C.emit_result(VERB, {
        "repo": repo, "kind": args.kind, "tab_id": worker.get("tab_id"),
        "name": worker.get("name", name), "created_file": ledger,
        "instruction": "the owner answers the folder-trust dialog in this pane, then runs "
                       f"cleanup.py --created-file {ledger}",
    })


def writer_brief(n: int, report: str) -> str:
    return (
        f"Your cwd is a git worktree. Write the contents of `data/input.txt` into a new file `smoke-{n}.txt`, "
        f"then `git add smoke-{n}.txt` and `git commit -m 'smoke {n}'`. Do not push. "
        f"Then write exactly one line `HOSMOKE_{n}_OK <the value of your HERDR_PANE_ID>` to `{report}`: "
        f"write `{report}.tmp` in that directory and publish it using the protocol command, then end your response.\n"
    )


def check_writer(repo: str, n: int, head_before: str, spawned: dict, cleaned: dict) -> list[str]:
    """Every way the writer round failed; empty means the stage passed."""
    problems: list[str] = []
    writer = spawned.get("writer") or {}
    linked = writer.get("linked") or []
    if not any(x == "data" or x.startswith("data/") for x in linked):
        problems.append(f"data not linked: {linked}")
    rows = cleaned.get("writers") or []
    if len(rows) != 1:
        return problems + [f"cleanup reported {len(rows)} writers"]
    row = rows[0]
    if not row.get("commits"):
        problems.append(f"no commit on {row.get('branch')}")
    if row.get("uncommitted"):
        problems.append(f"uncommitted in worktree: {row['uncommitted']}")
    try:
        body = git(repo, "show", f"{row.get('branch')}:smoke-{n}.txt")
    except subprocess.CalledProcessError:
        body = ""
    if SMOKE_INPUT not in body:
        problems.append(f"smoke-{n}.txt on the branch does not carry the input: {body[:200]!r}")
    if git(repo, "rev-parse", "HEAD").strip() != head_before:
        problems.append("main HEAD moved")
    if git(repo, "status", "--porcelain").strip():
        problems.append(f"main tree dirty: {git(repo, 'status', '--porcelain')!r}")
    return problems


def close_writers(run_dir: str, repo: str, cleaned: dict) -> list[str]:
    """Discard every branch the run's cleanup names; a smoke branch is never merged."""
    problems = []
    for row in cleaned.get("writers") or []:
        if row.get("branch"):
            wt = step(run_dir, "worktrees", ["close", "--repo", repo, "--branch", row["branch"], "--discard"],
                      record_as=f"worktrees-close-{row['branch'].rsplit('/', 1)[-1]}")
            if wt["exit"] != 0:
                problems.append(f"worktrees close failed: {wt['stdout']}")
    return problems


def fill_choice(args: argparse.Namespace) -> None:
    """The model and effort spawn.py requires, where the caller named none."""
    if args.model and args.effort:
        return
    if args.kind == "codex":
        choice = {"model": codex_client.MODEL, "effort": codex_client.TUI_EFFORT}
    elif args.kind == "claude":
        try:
            choice = providers.committed_choice("writer")
        except providers.ChoiceRefused as exc:
            C.emit_error(VERB, exc.code, f"{exc}; pass --model and --effort", exit_code=2)
        if choice["provider"] != args.kind:
            C.emit_error(VERB, "choice_missing", f"the writer role runs on {choice['provider']}; "
                         "pass --model and --effort for a Claude smoke", exit_code=2)
    else:
        return
    args.model = args.model or choice["model"]
    args.effort = args.effort or choice["effort"]


def write_summary(out: str, summary: dict) -> None:
    tmp = os.path.join(out, "summary.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, os.path.join(out, "summary.json"))


def main(argv: list[str] | None = None) -> None:
    parser = OneLineParser(prog="smoke_live.py", add_help=False)
    parser.add_argument("--out", required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--kind", default="claude")
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--trust-setup", action="store_true")
    parser.add_argument("--repo", default=None)
    args = parser.parse_args(argv)
    C.require_herdr_env()
    if os.environ.get("HERDR_OPS_LIVE") != "1":
        C.emit_error(VERB, "not_live", "set HERDR_OPS_LIVE=1 to run the live smoke", exit_code=2)
    fill_choice(args)

    out = os.path.abspath(args.out)
    repo = None
    if args.write or args.trust_setup:
        repo_path = os.path.abspath(os.path.expanduser(args.repo or os.environ.get("HERDR_OPS_SMOKE_REPO") or DEFAULT_REPO))
        repo_real, out_real = os.path.realpath(repo_path), os.path.realpath(out)
        if os.path.commonpath([repo_real, out_real]) in {repo_real, out_real}:
            C.emit_error(VERB, "smoke_repo_refused", "--out and the smoke repository must not overlap; paths left untouched", exit_code=2)
        repo = make_repo(repo_path)
    os.makedirs(out, exist_ok=True)
    C.set_trace_path(os.path.join(out, "summary.json"))
    C.begin()
    if args.trust_setup:
        trust_setup(out, repo, args)
        return
    summary_path = os.path.join(out, "summary.json")
    if os.path.exists(summary_path):
        os.remove(summary_path)

    # Step 0: a ledger left by an earlier smoke may still own tabs. Close them first.
    for n in range(1, args.runs + 1):
        run_dir = os.path.join(out, f"run-{n}")
        stale = os.path.join(run_dir, "ledger.json")
        if os.path.isfile(stale):
            rec = step(run_dir, "cleanup", ["--created-file", stale], record_as="cleanup-stale")
            if code_of(rec) == "close_failed":
                C.emit_error(VERB, "stale_close_failed", f"run-{n}: {rec['stdout']}")
    for n in range(1, args.runs + 1):
        run_dir = os.path.join(out, f"run-{n}")
        shutil.rmtree(run_dir, ignore_errors=True)
        os.makedirs(run_dir)

    summary = {
        "herdr": None, "protocol": None, "kind": args.kind, "model": args.model,
        "orchestrator_tab": os.environ.get("HERDR_TAB_ID"),
        "runs": args.runs, "spawn_ok": 0, "deliver_ok": 0, "report_ok": 0, "cleanup_ok": 0,
        "write": args.write, "write_ok": 0, "write_problems": [],
        "leftover_tabs": [], "attempts": [], "prompts": [], "deliver_wait_s": [], "report_wait_s": [],
    }
    ledgers: list[str] = []

    def brief_text(n: int, report: str) -> str:
        if args.write:
            return writer_brief(n, report)
        return (
            f"Write exactly one line `HOSMOKE_{n}_OK <the value of your HERDR_PANE_ID>` to `{report}`: "
            f"write `{report}.tmp` in that directory and publish it using the protocol command. "
            "Then end your response.\n"
        )

    for n in range(1, args.runs + 1):
        run_dir = os.path.join(out, f"run-{n}")
        ledger = os.path.join(run_dir, "ledger.json")
        report = os.path.join(run_dir, "report.md")
        brief = os.path.join(run_dir, "brief.txt")
        name = f"hosmoke{n}"
        with open(brief, "w", encoding="utf-8") as fh:
            fh.write(brief_text(n, report))
        ledgers.append(ledger)

        pin = step(run_dir, "pin_check", [])
        if pin["exit"] != 0:
            C.emit_error(VERB, "pin_failed", f"run-{n}: {pin['stdout']}")
        summary["herdr"] = result_of(pin).get("client", {}).get("version")
        summary["protocol"] = result_of(pin).get("client", {}).get("protocol")

        spawn_args = ["--kind", args.kind, "--name", name, "--created-file", ledger, "--label", f"herdr-ops-smoke-{n}",
                      "--report", report]
        if repo:
            spawn_args += ["--write", "--cwd", repo]
            head_before = git(repo, "rev-parse", "HEAD").strip()
        else:
            # A reader smoke has no repository work; use only its own scratch.
            spawn_args += ["--cwd", run_dir]
        if args.model:
            spawn_args += ["--model", args.model]
        if args.effort:
            spawn_args += ["--effort", args.effort]
        sp = step(run_dir, "spawn", spawn_args)
        if code_of(sp) == "timeout":
            # Alternative from the plan: close what the first try made, rebuild the run dir, retry once.
            cl = step(run_dir, "cleanup", ["--created-file", ledger], record_as="cleanup-retry")
            if repo:
                close_writers(run_dir, repo, result_of(cl))
            shutil.rmtree(run_dir, ignore_errors=True)
            os.makedirs(run_dir)
            with open(brief, "w", encoding="utf-8") as fh:
                fh.write(brief_text(n, report))
            step(run_dir, "pin_check", [])
            sp = step(run_dir, "spawn", spawn_args)
            if code_of(sp) == "timeout":
                write_summary(out, summary)
                C.emit_error(VERB, "spawn_timeout_twice", f"run-{n}: {sp['stdout']}")
        if sp["exit"] != 0:
            if repo and startup_blocked(sp):
                summary["trust_needed"] = {"repo": repo, "kind": args.kind}
            cl = step(run_dir, "cleanup", ["--created-file", ledger])
            if repo:
                close_writers(run_dir, repo, result_of(cl))
            write_summary(out, summary)
            C.emit_error(VERB, "spawn_failed", f"run-{n}: {sp['stdout']}")
        summary["spawn_ok"] += 1
        summary["attempts"].append(result_of(sp).get("attempts"))

        with open(brief, "w", encoding="utf-8") as fh:
            fh.write(C.compose_brief(report, brief_text(n, report), args.write, result_of(sp)["attempt_id"]))

        # The ledger tells deliver the entry is deferred: it launches the agent
        # with the brief rather than typing into an empty pane.
        dl = step(run_dir, "deliver", ["--target", name, "--created-file", ledger, "--text-file", brief])
        if repo and startup_blocked(dl):
            summary["trust_needed"] = {"repo": repo, "kind": args.kind}
        if dl["exit"] == 0:
            summary["deliver_ok"] += 1
            summary["prompts"].append(result_of(dl).get("prompts"))
            summary["deliver_wait_s"].append(result_of(dl).get("wait_s"))
            # By pane, as round.py does: a launch herdr has not named is still
            # watched by its pane (_start.py).
            target = result_of(sp).get("pane_id") or name
            wr = step(run_dir, "wait_report", ["--target", target, "--report", report, "--created-file", ledger, "--timeout-ms", str(REPORT_TIMEOUT_MS)])
            if wr["exit"] == 0:
                summary["report_ok"] += 1
                summary["report_wait_s"].append(round(result_of(wr).get("waited_ms", 0) / 1000, 3))
            else:
                save_diagnostics(run_dir, target, f"{code_of(wr) or 'wait_report-failed'}.txt")
        else:
            summary["prompts"].append(None)
            summary["deliver_wait_s"].append(None)
            save_diagnostics(run_dir, result_of(sp).get("pane_id") or name, f"{code_of(dl) or 'deliver-failed'}.txt")
            with open(os.path.join(run_dir, "wait_report.json"), "w", encoding="utf-8") as fh:
                json.dump({"exit": None, "stdout": None, "elapsed_s": 0.0, "skipped": "deliver failed"}, fh)

        cl = step(run_dir, "cleanup", ["--created-file", ledger])
        if cl["exit"] == 0:
            summary["cleanup_ok"] += 1
        if repo:
            problems = check_writer(repo, n, head_before, result_of(sp), result_of(cl))
            problems += close_writers(run_dir, repo, result_of(cl))
            summary["write_problems"].append(problems)
            if not problems:
                summary["write_ok"] += 1

    # Independent leftover check over the workspace, restricted to tabs these ledgers created.
    made: set[str] = set()
    for path in ledgers:
        led = C.load_ledger(path) or {}
        made |= {str(e.get("tab_id")) for e in led.get("created", [])}
    listing = C.run_herdr(["tab", "list", "--workspace", os.environ.get("HERDR_WORKSPACE_ID", "")], 30)
    live = {str(t.get("tab_id")) for t in ((listing["json"].get("result") or {}).get("tabs") or [])}
    summary["leftover_tabs"] = sorted(made & live)
    write_summary(out, summary)

    stages = ("spawn_ok", "deliver_ok", "report_ok", "cleanup_ok") + (("write_ok",) if args.write else ())
    ok = all(summary[k] == args.runs for k in stages) and not summary["leftover_tabs"]
    if not ok:
        C.emit_error(VERB, "smoke_failed", json.dumps(summary))
    C.emit_result(VERB, summary)


if __name__ == "__main__":
    main()
