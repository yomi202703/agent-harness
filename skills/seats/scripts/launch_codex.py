#!/usr/bin/env python3
"""The codex seat launcher: one worker, one brief, one copy, through the codex-ops client.

The client owns every fact about the worker's command line, its pins and its
answer stream (d-ah-20260930-041326; d-ah-20261007-005052 changes pane effort
only). This file states only its own choices:
the isolated access level, because a seat vandalises its copy and must see
nothing else (the writable-workspace level left reads open, and the worker
boundary gate failed read-canary, read-live-tree and symlink-escape on it,
measured 2026-10-06), and a dedicated configuration directory under
runtimes.Runtime.config_dir, so the owner's configuration, instructions and
history never reach a seat (d-ah-20261006-110728). `codex_client.auth_env`
relocates the directory; `codex_client.isolated_profile` writes one profile
per run into it, readable and writable on the copy and the scratch only, and
the run removes it on the way out.

`run` returns an Outcome: `payload` is the worker's answer (parsed), `error`
names the hole when the worker produced none. A hole is a hole, never an empty
answer (d-ah-20261006-111400).
"""
from __future__ import annotations

import json
import secrets
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import codex_client as cx
import launch_common as lc
import runtimes

VERSION_NOTE = "version is codex_client.check_version()"


@dataclass
class Outcome:
    ok: bool
    payload: object = None
    error: str = ""
    kind: str = ""
    transcript: str = ""
    usage: list = field(default_factory=list)


def version() -> str:
    return str(cx.check_version())


def _env(runtime: runtimes.Runtime, env: dict) -> dict:
    lc.ensure_config_dir(runtime.config_dir)
    return cx.auth_env(env, home=runtime.config_dir)


def toolchain_reads(path: str) -> list[Path]:
    """The prefixes the seat reads so its PATH resolves: for each toolchain
    directory the manifest names, its parent prefix (/opt/homebrew for its
    bin, the developer tools' usr for theirs), never the root. Under the
    profile a directory not granted is invisible, so PATH lookup skipped the
    developer tools and fell through to the /usr/bin shim, whose xcrun cache
    write the profile denies: git-env-hostile read as SUCCEEDED (measured
    2026-10-06). Homebrew links into Cellar and Caskroom beside its bin, and
    git needs libexec/git-core beside its own, so the prefix, not the bin."""
    out: list[Path] = []
    for d in filter(None, path.split(":")):
        dp = Path(d)
        if not dp.is_absolute() or not dp.is_dir():
            continue
        prefix = dp.parent if dp.name in ("bin", "sbin") and dp.parent != Path("/") else dp
        if prefix not in out:
            out.append(prefix)
    return out


def _scratch(env: dict) -> Path | None:
    """The seat's scratch root: the parent of the TMPDIR the manifest hands it."""
    return Path(env["TMPDIR"]).parent if env.get("TMPDIR") else None


def run(brief: str, *, copy, runtime: runtimes.Runtime, env: dict, timeout_s: int, schema: dict,
        runner=None) -> Outcome:
    """One worker on the copy. runner(argv, cwd=, env=, timeout=) -> (code, out, err) is for tests.

    The client's one-call helper re-pins the home to the owner's; this builds
    the command line through the client and runs it with the runtime's own
    directory instead, then reads the outcome through the client again. The
    permissions profile is written into that directory under a name unique to
    this run, selected on the command line, and removed afterwards.
    """
    runner = runner or cx._subprocess_runner
    cwd = str(Path(copy).resolve())
    scratch = _scratch(env)
    # the copy's .git is named on its own: the profile keeps a .git read-only
    # under a writable path otherwise (measured 2026-10-06), and the claude
    # runtime's seat can write its copy's index, so this one can too
    writable = [Path(cwd), Path(cwd) / ".git"] + ([scratch.resolve()] if scratch else [])
    readable = toolchain_reads(env.get("PATH", ""))
    profile_path = None
    with tempfile.TemporaryDirectory(prefix="seats-codex-") as tmp:
        schema_path = Path(tmp) / "schema.json"
        schema_path.write_text(json.dumps(cx.strict_schema(schema)), encoding="utf-8")
        answer = Path(tmp) / "answer.out"
        try:
            run_env = _env(runtime, env)
            # the same home as auth_env pinned: the profile is read from the
            # config the run loads, and the argv against it (has_node_repl)
            profile = f"seat-{secrets.token_hex(6)}"
            profile_path = cx.isolated_profile(profile, home=runtime.config_dir, writable=writable, readable=readable)
            argv = cx.exec_argv(brief, access=cx.ISOLATED, profile=profile, cwd=cwd, schema_path=schema_path,
                                last_message_path=answer, home=runtime.config_dir)
            code, out, err = runner(argv, cwd=cwd, env=run_env, timeout=timeout_s)
            result = cx.outcome(code, out, err, answer, structured=True)
        except subprocess.TimeoutExpired:
            return Outcome(False, error=f"no exit after {timeout_s}s", kind="hole:timeout")
        except cx.CodexOpsError as exc:
            run_obj = getattr(exc, "run", None)
            return Outcome(False, error=str(exc), kind=f"hole:{exc.kind}",
                           transcript=(getattr(run_obj, "stdout", "") or "") + (getattr(run_obj, "stderr", "") or ""))
        finally:
            if profile_path is not None:
                profile_path.unlink(missing_ok=True)
    return Outcome(True, payload=result.payload, transcript=result.stdout + result.stderr, usage=list(result.usage))


def shell_runner(*, runtime: runtimes.Runtime, base_env: dict, timeout_s: int = 180, runner=None):
    """A gates.boundary_gate runner that asks the worker to run each probe argv.

    Asks up to lc.PROBE_ATTEMPTS times; raises RuntimeError when the worker ran
    the command in none of them (the marker inside the copy is missing), so the
    gate records "probe did not run" rather than reading silence as a denial.
    """
    def _run(argv, *, cwd, env=None):
        copy = Path(cwd)
        for _ in range(lc.PROBE_ATTEMPTS):
            marker = lc.marker_path(copy)
            out = run(lc.probe_prompt(list(argv), marker), copy=copy, runtime=runtime,
                      env=env if env is not None else base_env, timeout_s=timeout_s,
                      schema=lc.probe_schema(), runner=runner)
            ran = lc.probe_ran(marker)
            if not out.ok:
                raise RuntimeError(out.error)
            if ran:
                return out.payload
        raise lc.probe_not_run(lc.PROBE_ATTEMPTS)
    return _run
