#!/usr/bin/env python3
"""One seats run, start to finish, owned by this script (d-ah-20261006-111400).

    python3 dispatch.py --repo R --rev REV --run RUN.json --runtime NAME --dest DIR

The caller chose four things and wrote them in the run file and on the command
line: the run kind, the seats (locus, mode, phase, class or break id, scope,
budget), the worker runtime and the destination. Everything else is this
script's, in this order, and the run's header records each step:

1. the run file is validated (plan.py) and the runtime looked up (runtimes.py);
2. copy A, a sacrificial git-v1 copy at REV, is cut, and the three gates run on
   it (gates.py): the runner's own boundary, the worker's shell boundary
   through the launcher probe, the oracles' self-test, and the baseline;
3. a check that fails its self-test is unqualified for this run: no seat gets
   it, the baseline reading for it is ignored, and the header names it;
4. a red baseline over the qualified checks stops a `normal` run; only a
   `diagnostic-on-red` run proceeds, and its admitted breaks are `witness_of`
   the red check (d-ah-20261006-111358);
5. per seat: copy B is cut, the brief is built from the run file alone, the
   worker runs once, its answer is read, the stimulus is validated and replayed
   by the runner with the seat gone (verify.admit), one ledger row is written,
   copy B is discarded;
6. in a paired trial the control arm runs the ordinary task on its own copy B
   under the same budget and its report is one ledger row with arm=control;
7. the coverage over (locus, mode, phase) triples is printed, and ERROR/NEXT
   lines when the run did not reach its end.

Nothing here edits the owner's tree: copies are cut from object ids and
discarded; the ledger and the header live under --dest.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import catalog
import envmanifest
import gates
import launch_common as lc
import materialise
import plan
import recipe
import runtimes
import sandbox
import verify

HEADER_VERSION = "header-v1"


class DispatchError(RuntimeError):
    def __init__(self, message, next_line):
        super().__init__(message)
        self.next = next_line


def _launcher(runtime: runtimes.Runtime):
    mod_name, _fn = runtime.launcher.split(":")
    return importlib.import_module(mod_name)


def header(*, repo, object_id, runtime, worker_version, run, env_digest, boundary, worker_boundary,
           oracle, baseline, copy_profile="git-v1") -> dict:
    return {
        "header": HEADER_VERSION,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo": str(Path(repo).resolve()),
        "object_id": object_id,
        "run_kind": run["kind"],
        "worker": {"runtime": runtime.name, "model": runtime.model, "effort": runtime.effort,
                   "version": worker_version, "launcher": runtime.launcher},
        "boundary": {"runner_profile": sandbox.PROFILE_VERSION, "probe_set": runtime.probe_set,
                     "runner": boundary["state"], "worker": worker_boundary["state"]},
        "copy_profile": copy_profile,
        "mtime_policy": materialise.MTIME_POLICY,
        "env": {"manifest": envmanifest.MANIFEST_VERSION, "digest": env_digest,
                "toolchain": list(envmanifest.TOOLCHAIN)},
        "manifest": {"version": oracle["manifest"],
                     "checks": {r["id"]: {"self_test": r["state"],
                                          "baseline": next((b["state"] for b in baseline["checks"] if b["id"] == r["id"]), None)}
                                for r in oracle["checks"]}},
        "qualified": gates.qualified_ids(oracle),
        "red": [cid for cid in gates.red_ids(baseline) if cid in gates.qualified_ids(oracle)],
    }


def run_gates(*, repo, object_id, runtime, launcher, work_root, hooks_dir, manifest, live_runner=None,
              worker_shell_runner=None) -> dict:
    """The three gates on copy A.

    live_runner(argv, cwd=, env=) replaces the runner's own sandboxed process in
    tests; worker_shell_runner(argv, cwd=, env=) replaces the launcher probe.
    """
    work_root = Path(work_root)
    copy_a = work_root / "copyA"
    scratch_a = work_root / "scratchA"
    canary = work_root / "canary"
    scratch_a.mkdir(parents=True, exist_ok=True)
    try:
        materialise.cut("git-v1", repo, object_id, copy_a, hooks_dir=hooks_dir)
        env = envmanifest.build(scratch_a, copy=copy_a)
        boundary = gates.boundary_gate(copy_a, scratch_a, env, live_repo=repo, canary_dir=canary,
                                       probe_set=runtime.probe_set, runner=live_runner)
        if worker_shell_runner is None:
            kwargs = {"runtime": runtime, "base_env": env}
            if runtime.name == "claude":
                kwargs["live_repo"] = repo
            worker_shell_runner = launcher.shell_runner(**kwargs)
        worker_boundary = gates.boundary_gate(copy_a, scratch_a, env, live_repo=repo, canary_dir=canary,
                                              probe_set=runtime.probe_set, runner=worker_shell_runner)
        oracle = gates.oracle_gate(copy_a, scratch_a, env, manifest)
        baseline = gates.baseline_gate(copy_a, scratch_a, env, manifest)
        return {"boundary": boundary, "worker_boundary": worker_boundary, "oracle": oracle,
                "baseline": baseline, "env_digest": envmanifest.digest(env)}
    finally:
        sandbox.discard(copy_a)
        sandbox.discard(scratch_a)
        sandbox.discard(canary)


def run_seat(seat: dict, *, repo, object_id, runtime, launcher, work_root, hooks_dir, run_kind, gate_result,
             manifest, worker_runner=None, replay=verify.replay_once) -> dict:
    work_root = Path(work_root)
    copy_b = work_root / f"copyB-{seat['seat']}"
    scratch_b = work_root / f"scratchB-{seat['seat']}"
    scratch_b.mkdir(parents=True, exist_ok=True)
    row = {"arm": "seat", "seat": seat["seat"], "locus": seat["locus"], "mode": seat["mode"],
           "phase": seat["phase"], "class": seat.get("class"), "break_id": seat.get("break_id"),
           "object_id": object_id, "runtime": runtime.name}
    try:
        materialise.cut("git-v1", repo, object_id, copy_b, hooks_dir=hooks_dir)
        env = envmanifest.build(scratch_b, copy=copy_b)
        brief = lc.seat_brief(seat, run_kind=run_kind, budget_s=seat["budget_s"])
        row["brief_digest"] = gates.digest(brief)
        kwargs = {"copy": copy_b, "runtime": runtime, "env": env, "timeout_s": seat["budget_s"],
                  "schema": lc.stimulus_schema(), "runner": worker_runner}
        if runtime.name == "claude":
            kwargs["live_repo"] = repo
        out = launcher.run(brief, **kwargs)
        row["transcript_digest"] = gates.digest(out.transcript)
        if not out.ok:
            row["status"] = out.kind or "hole"
            row["detail"] = out.error
            return row
        try:
            answer = lc.read_answer(out.payload)
        except (ValueError, TypeError) as exc:
            row["status"] = "hole:answer"
            row["detail"] = str(exc)
            return row
        if answer["none"]:
            row["status"] = "none"
            return row
        row["claim"] = answer["claim"]
        row["oracle_kind"] = answer["oracle_kind"]
        check_id, _ = verify.control_for(answer["stimulus"], manifest, gate_result["oracle"])
        if check_id is not None and check_id not in gates.qualified_ids(gate_result["oracle"]):
            row["status"] = "unverified:oracle_unqualified"
            row["detail"] = f"check {check_id} failed its self-test in this run"
            row["stimulus"] = answer["stimulus"]
            return row
        result = verify.admit(repo, object_id, answer["stimulus"], answer["oracle_kind"],
                              work_root=work_root / "replays", hooks_dir=hooks_dir,
                              baseline=gate_result["baseline"], manifest=manifest,
                              oracle_gate_result=gate_result["oracle"], copy_profile="git-v1",
                              env_digest=gate_result["env_digest"], timeout_s=min(seat["budget_s"], recipe.DEFAULT_TIMEOUT_S),
                              replay=replay)
        row.update({k: v for k, v in result.items() if k != "replays"})
        row["replays"] = [{k: v for k, v in r.items() if k not in ("stdout_b64", "stderr_b64")}
                          for r in result.get("replays", [])]
        return row
    finally:
        sandbox.discard(copy_b)
        sandbox.discard(scratch_b)


def run_control(control: dict, *, repo, object_id, runtime, launcher, work_root, hooks_dir, worker_runner=None) -> dict:
    work_root = Path(work_root)
    copy_b = work_root / "copyB-control"
    scratch_b = work_root / "scratchB-control"
    scratch_b.mkdir(parents=True, exist_ok=True)
    row = {"arm": "control", "seat": "control", "object_id": object_id, "runtime": runtime.name,
           "mode": "ordinary-task"}
    try:
        materialise.cut("git-v1", repo, object_id, copy_b, hooks_dir=hooks_dir)
        env = envmanifest.build(scratch_b, copy=copy_b)
        brief = lc.control_brief(control, budget_s=control["budget_s"])
        row["brief_digest"] = gates.digest(brief)
        kwargs = {"copy": copy_b, "runtime": runtime, "env": env, "timeout_s": control["budget_s"],
                  "schema": lc.control_schema(), "runner": worker_runner}
        if runtime.name == "claude":
            kwargs["live_repo"] = repo
        out = launcher.run(brief, **kwargs)
        row["transcript_digest"] = gates.digest(out.transcript)
        if not out.ok:
            row["status"], row["detail"] = (out.kind or "hole"), out.error
            return row
        payload = out.payload if isinstance(out.payload, dict) else {}
        row["status"] = "reported"
        row["report"] = str(payload.get("report", ""))[:4000]
        return row
    finally:
        sandbox.discard(copy_b)
        sandbox.discard(scratch_b)


def coverage(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        if r.get("arm") != "seat":
            continue
        key = f"{r['locus']}/{r['mode']}/{r['phase']}"
        out.setdefault(key, []).append(r.get("status"))
    return out


def dispatch(*, repo, rev, run_path, runtime_name, dest, manifest_path=gates.DEFAULT_MANIFEST,
             work_root=None, live_runner=None, worker_shell_runner=None, worker_runner=None,
             replay=verify.replay_once, out=sys.stdout) -> int:
    """The run. The three runner arguments are injection points for tests only:
    live_runner and worker_shell_runner take (argv, cwd=, env=) for the probes,
    worker_runner takes (argv, cwd=, env=, timeout=) -> (code, out, err) for the
    worker's own command line, and replay replaces verify.replay_once."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    run = plan.load(run_path)
    errors = plan.validate(run)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=out)
        print(f"NEXT: {plan.NEXT}", file=out)
        return 1
    try:
        runtime = runtimes.get(runtime_name or "")
    except ValueError as exc:
        print(f"ERROR: {exc}", file=out)
        print("NEXT: name a runtime with --runtime; the table is `python3 runtimes.py`", file=out)
        return 1
    if not sandbox.available():
        print("ERROR: blocked:sandbox; the runner's boundary cannot be built on this machine", file=out)
        print("NEXT: nothing runs unsandboxed; restore the OS sandbox tool before dispatching", file=out)
        return 1
    manifest = gates.load_manifest(manifest_path)
    merrors = gates.manifest_errors(manifest)
    if merrors:
        for e in merrors:
            print(f"ERROR: manifest: {e}", file=out)
        print("NEXT: fix skills/grill-run/seats/manifest.json; every check needs argv, baseline_argv and both fixtures", file=out)
        return 1
    launcher = _launcher(runtime)
    try:
        worker_version = launcher.version()
    except Exception as exc:  # noqa: BLE001 - the version call is the launcher's whole surface here
        print(f"ERROR: hole:worker_version: {exc}", file=out)
        print("NEXT: the worker's CLI must answer its version call before any seat is opened", file=out)
        return 1
    ids = materialise.resolve(repo, rev)
    object_id = ids["commit"]
    # copies live outside the owner's HOME, which the claude worker's sandbox
    # denies wholesale (launch_claude); the default is a fresh directory under
    # the system temp root, removed when the run ends
    own_work_root = work_root is None
    work_root = Path(work_root) if work_root else Path(tempfile.mkdtemp(prefix="seats-work-"))
    hooks_dir = work_root / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _dispatch(repo=repo, run=run, runtime=runtime, launcher=launcher, worker_version=worker_version,
                         object_id=object_id, dest=dest, work_root=work_root, hooks_dir=hooks_dir,
                         manifest=manifest, live_runner=live_runner, worker_shell_runner=worker_shell_runner,
                         worker_runner=worker_runner, replay=replay, out=out)
    finally:
        if own_work_root:
            shutil.rmtree(work_root, ignore_errors=True)


def _dispatch(*, repo, run, runtime, launcher, worker_version, object_id, dest, work_root, hooks_dir, manifest,
              live_runner, worker_shell_runner, worker_runner, replay, out) -> int:

    g = run_gates(repo=repo, object_id=object_id, runtime=runtime, launcher=launcher, work_root=work_root,
                  hooks_dir=hooks_dir, manifest=manifest, live_runner=live_runner,
                  worker_shell_runner=worker_shell_runner)
    hdr = header(repo=repo, object_id=object_id, runtime=runtime, worker_version=worker_version, run=run,
                 env_digest=g["env_digest"], boundary=g["boundary"], worker_boundary=g["worker_boundary"],
                 oracle=g["oracle"], baseline=g["baseline"])
    hdr["work_root"] = str(work_root)
    (dest / "header.json").write_text(json.dumps(hdr, indent=1, sort_keys=True), encoding="utf-8")
    (dest / "gates.json").write_text(json.dumps(g, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(f"HEADER: {dest / 'header.json'}", file=out)
    if g["boundary"]["state"] != gates.PASS or g["worker_boundary"]["state"] != gates.PASS:
        failed = [p["id"] for p in g["boundary"]["probes"] + g["worker_boundary"]["probes"] if not p["pass"]]
        print(f"ERROR: blocked:sandbox; the boundary is not qualified: {', '.join(failed)}", file=out)
        print("NEXT: read gates.json; no seat is opened on a boundary a probe got through", file=out)
        return 1
    unq = gates.unqualified(g["oracle"])
    for r in unq:
        print(f"UNQUALIFIED: check {r['id']} failed its self-test ({r.get('error') or r})", file=out)
    if not gates.qualified_ids(g["oracle"]):
        print("ERROR: no oracle passed its self-test; the run has nothing to measure with", file=out)
        print("NEXT: read gates.json and fix the checks or the fixtures the manifest names", file=out)
        return 1
    if hdr["red"]:
        print(f"RED: baseline red on {', '.join(hdr['red'])}", file=out)
        if run["kind"] == "normal":
            print("ERROR: a normal run does not start on a red baseline", file=out)
            print("NEXT: fix the tree, or run kind `diagnostic-on-red` to open seats on the red check", file=out)
            return 1
    elif run["kind"] == "diagnostic-on-red":
        print("ERROR: diagnostic-on-red with a green baseline; there is nothing to diagnose", file=out)
        print("NEXT: run kind `normal`", file=out)
        return 1

    ledger = dest / "ledger.jsonl"
    rows = []
    for seat in run["seats"]:
        row = run_seat(seat, repo=repo, object_id=object_id, runtime=runtime, launcher=launcher,
                       work_root=work_root, hooks_dir=hooks_dir, run_kind=run["kind"], gate_result=g,
                       manifest=manifest, worker_runner=worker_runner, replay=replay)
        row["header"] = gates.digest(hdr)
        verify.append(ledger, row)
        rows.append(row)
        print(f"SEAT: {seat['seat']} {row['status']}", file=out)
    if run["kind"] == "paired-trial" and run.get("control"):
        row = run_control(run["control"], repo=repo, object_id=object_id, runtime=runtime, launcher=launcher,
                          work_root=work_root, hooks_dir=hooks_dir, worker_runner=worker_runner)
        row["header"] = gates.digest(hdr)
        verify.append(ledger, row)
        rows.append(row)
        print(f"CONTROL: {row['status']}", file=out)
    cov = coverage(rows)
    for key in sorted(cov):
        print(f"COVERAGE: {key} {' '.join(cov[key])}", file=out)
    print(f"LEDGER: {ledger}", file=out)
    holes = [r["seat"] for r in rows if str(r.get("status", "")).startswith("hole")]
    if holes:
        print(f"HOLES: {', '.join(holes)}", file=out)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--rev", required=True)
    ap.add_argument("--run", required=True, help="the run file (plan.py validates it)")
    ap.add_argument("--runtime", default=os.environ.get("SEATS_DEFAULT_RUNTIME"))
    ap.add_argument("--dest", required=True)
    ap.add_argument("--manifest", default=str(gates.DEFAULT_MANIFEST))
    ap.add_argument("--work-root", default=None,
                    help="where copies are cut; default a fresh directory under the system temp root, outside HOME")
    a = ap.parse_args(argv)
    try:
        return dispatch(repo=a.repo, rev=a.rev, run_path=a.run, runtime_name=a.runtime, dest=a.dest,
                        manifest_path=a.manifest, work_root=a.work_root)
    except (materialise.MaterialiseError, gates.GateError, verify.VerifyError, OSError) as exc:
        print(f"ERROR: {exc}")
        print("NEXT: read the error; the run wrote nothing to the tree and can be repeated")
        return 1


if __name__ == "__main__":
    sys.exit(main())
