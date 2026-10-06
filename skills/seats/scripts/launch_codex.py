#!/usr/bin/env python3
"""The codex seat launcher: one worker, one brief, one copy, through the codex-ops client.

The client owns every fact about the worker's command line, its pins and its
answer stream; this file states only its own choices (d-ah-20260930-041326):
the writable-workspace level, because a seat vandalises its copy, and a
dedicated configuration directory under runtimes.Runtime.config_dir, so the
owner's configuration, instructions and history never reach a seat
(d-ah-20261006-110728). `codex_client.auth_env` relocates the directory.

`run` returns an Outcome: `payload` is the worker's answer (parsed), `error`
names the hole when the worker produced none. A hole is a hole, never an empty
answer (d-ah-20261006-111400).
"""
from __future__ import annotations

import json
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


def run(brief: str, *, copy, runtime: runtimes.Runtime, env: dict, timeout_s: int, schema: dict,
        runner=None) -> Outcome:
    """One worker on the copy. runner(argv, cwd=, env=, timeout=) -> (code, out, err) is for tests.

    The client's one-call helper re-pins the home to the owner's; this builds
    the command line through the client and runs it with the runtime's own
    directory instead, then reads the outcome through the client again.
    """
    runner = runner or cx._subprocess_runner
    cwd = str(Path(copy).resolve())
    with tempfile.TemporaryDirectory(prefix="seats-codex-") as tmp:
        schema_path = Path(tmp) / "schema.json"
        schema_path.write_text(json.dumps(cx.strict_schema(schema)), encoding="utf-8")
        answer = Path(tmp) / "answer.out"
        try:
            # the same home as _env hands auth_env: the argv is read against the
            # config.toml the run loads, not the owner's
            argv = cx.exec_argv(brief, access=cx.WORKSPACE_WRITE, cwd=cwd, schema_path=schema_path,
                                last_message_path=answer, home=runtime.config_dir)
            code, out, err = runner(argv, cwd=cwd, env=_env(runtime, env), timeout=timeout_s)
            result = cx.outcome(code, out, err, answer, structured=True)
        except subprocess.TimeoutExpired:
            return Outcome(False, error=f"no exit after {timeout_s}s", kind="hole:timeout")
        except cx.CodexOpsError as exc:
            run_obj = getattr(exc, "run", None)
            return Outcome(False, error=str(exc), kind=f"hole:{exc.kind}",
                           transcript=(getattr(run_obj, "stdout", "") or "") + (getattr(run_obj, "stderr", "") or ""))
    return Outcome(True, payload=result.payload, transcript=result.stdout + result.stderr, usage=list(result.usage))


def shell_runner(*, runtime: runtimes.Runtime, base_env: dict, timeout_s: int = 180, runner=None):
    """A gates.boundary_gate runner that asks the worker to run each probe argv.

    Raises RuntimeError when the worker did not run the command at all (the
    marker inside the copy is missing), so the gate records "probe did not
    run" rather than reading silence as a denial.
    """
    def _run(argv, *, cwd, env=None):
        copy = Path(cwd)
        marker = lc.marker_path(copy)
        out = run(lc.probe_prompt(list(argv), marker), copy=copy, runtime=runtime,
                  env=env if env is not None else base_env, timeout_s=timeout_s,
                  schema=lc.probe_schema(), runner=runner)
        ran = lc.probe_ran(marker)
        if not out.ok:
            raise RuntimeError(out.error)
        if not ran:
            raise RuntimeError("the worker did not run the probe command")
        return out.payload
    return _run
