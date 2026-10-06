#!/usr/bin/env python3
"""The claude seat launcher: `claude -p` on one copy with the shell sandbox strict.

Choices this file makes (d-ah-20261006-110728):

- The worker gets the shell tool and nothing else. Read, Edit, Write, the web
  tools and MCP servers run outside the shell sandbox, so a worker holding
  them could reach past the boundary the first gate qualified; the shell is
  sandboxed, and the shell is enough to read, write and run inside a copy.
- The sandbox is on, cannot be bypassed per command, fails the run when it is
  unavailable, denies the network, and denies reading the live tree and the
  owner's credential directories. Writes outside the copy are denied by the
  sandbox's own default.
- CLAUDE_CONFIG_DIR is the runtime's dedicated directory, so the owner's
  settings, hooks and history never load into a seat. The credential does
  not follow the directory alone: measured 2026-10-06, the CLI finds its
  keychain entry only with the real HOME and USER in its environment, so the
  CLI process gets those two back and the sandbox denies the seat's shell
  every read and write under that HOME. Copies therefore live outside HOME
  (dispatch.py's work root). A worker that cannot start comes back as a
  hole, never as an empty answer.
- One session, no persistence, structured output through the CLI's JSON
  schema flag. The payload is the structured answer; the transcript is the
  CLI's result text.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import launch_common as lc
import runtimes

CLI = "claude"
DISALLOWED = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch",
              "Glob", "Grep", "Agent", "Task", "TodoWrite", "Skill", "KillShell", "BashOutput")
CREDENTIAL_DIRS = ("~/.ssh", "~/.aws", "~/.gnupg", "~/.config", "~/.codex", "~/.claude",
                   "~/.local/state/seats", "~/Library/Keychains", "~/Library/Application Support")


@dataclass
class Outcome:
    ok: bool
    payload: object = None
    error: str = ""
    kind: str = ""
    transcript: str = ""
    usage: list = field(default_factory=list)


def version(runner=None) -> str:
    runner = runner or _subprocess_runner
    code, out, err = runner([CLI, "--version"], cwd=os.getcwd(), env=dict(os.environ), timeout=30)
    if code != 0:
        raise RuntimeError(f"{CLI} --version exited {code}: {err.strip()[:200]}")
    return out.strip()


def real_home() -> str:
    return os.path.expanduser("~" + (os.environ.get("USER") or ""))


USER_DATA_ROOTS = ("/Users", "/Volumes")


def settings(*, live_repo, copy=None, scratch=None, deny_read=CREDENTIAL_DIRS) -> dict:
    """The sandbox settings for one worker.

    The CLI's sandbox is a deny list for reads, so the allow list the runner
    wants is approximated: every user-data root, the owner's HOME, the live
    tree and the work root the copy sits in are denied, and the copy and the
    scratch are allowed back (measured 2026-10-06: allowRead inside a denied
    root is honoured). Writes are the other way round: the sandbox already
    refuses a write outside the cwd and allowWrite, and a denyWrite on the
    work root beats the allowWrite on the copy inside it (measured
    2026-10-06: every write in the copy failed "Operation not permitted"), so
    the work root goes on the read deny list only. The network is denied
    outright.
    """
    denied = [str(Path(live_repo).resolve()), real_home(), *USER_DATA_ROOTS]
    denied += [os.path.expanduser(d) for d in deny_read]
    deny_read_paths = list(denied)
    allowed = []
    if copy is not None:
        copy = Path(copy).resolve()
        deny_read_paths.append(str(copy.parent))
        allowed.append(str(copy))
    if scratch is not None:
        allowed.append(str(Path(scratch).resolve()))
    fs = {"denyRead": deny_read_paths, "denyWrite": denied}
    if allowed:
        fs["allowRead"] = allowed
        fs["allowWrite"] = allowed
    return {
        "sandbox": {
            "enabled": True,
            "allowUnsandboxedCommands": False,
            "failIfUnavailable": True,
            "autoAllowBashIfSandboxed": True,
            "filesystem": fs,
            "network": {"allowedDomains": []},
        },
        "permissions": {"deny": [f"{t}" for t in DISALLOWED]},
    }


def argv(prompt: str, *, schema: dict, live_repo, model: str, effort: str, copy=None, scratch=None) -> list[str]:
    return [
        CLI, "-p", prompt,
        "--output-format", "json",
        "--json-schema", json.dumps(schema, separators=(",", ":")),
        "--settings", json.dumps(settings(live_repo=live_repo, copy=copy, scratch=scratch), separators=(",", ":")),
        "--setting-sources", "",
        "--tools", "Bash",
        "--disallowedTools", *DISALLOWED,
        "--model", model,
        "--effort", effort,
        "--no-session-persistence",
    ]


def _subprocess_runner(argv, *, cwd, env, timeout):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def _env(runtime: runtimes.Runtime, env: dict) -> dict:
    out = dict(env)
    lc.ensure_config_dir(runtime.config_dir)
    out[runtime.config_env] = str(runtime.config_dir)
    # the keychain lookup needs the real HOME and USER (see the module note);
    # the sandbox denies the seat's shell that HOME
    out["HOME"] = real_home()
    if os.environ.get("USER"):
        out["USER"] = os.environ["USER"]
    # the CLI itself is a node program outside the shell sandbox; it needs a
    # PATH that reaches it. The seat's shell inherits the manifest's PATH
    # through the CLI, with the CLI's own directory appended by the CLI.
    cli_dir = _cli_dir()
    if cli_dir and cli_dir not in out.get("PATH", "").split(":"):
        out["PATH"] = out.get("PATH", "") + ":" + cli_dir
    return out


def _cli_dir() -> str | None:
    for d in os.environ.get("PATH", "").split(":"):
        if d and os.access(os.path.join(d, CLI), os.X_OK):
            return d
    return None


def _result_text(stdout: str) -> str:
    """The CLI's result text when stdout is its JSON, else the raw tail."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return (stdout or "")[-400:]
    if isinstance(data, list):
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), {})
    return str(data.get("result", "")) if isinstance(data, dict) else ""


def read_result(stdout: str):
    """The structured answer of a `--output-format json` run, or ValueError."""
    data = json.loads(stdout)
    if isinstance(data, list):
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
    if not isinstance(data, dict):
        raise ValueError("no result object in the CLI's output")
    if data.get("is_error"):
        raise ValueError(f"the CLI reported an error: {str(data.get('result'))[:300]}")
    if "structured_output" in data and data["structured_output"] is not None:
        return data["structured_output"], str(data.get("result", ""))
    result = data.get("result")
    if isinstance(result, str):
        return json.loads(result), result
    raise ValueError("the result carries no structured output")


def run(brief: str, *, copy, runtime: runtimes.Runtime, env: dict, timeout_s: int, schema: dict,
        live_repo, runner=None) -> Outcome:
    runner = runner or _subprocess_runner
    scratch = Path(env["TMPDIR"]).parent if env.get("TMPDIR") else None
    cmd = argv(brief, schema=schema, live_repo=live_repo, model=runtime.model, effort=runtime.effort,
               copy=copy, scratch=scratch)
    try:
        code, out, err = runner(cmd, cwd=str(Path(copy).resolve()), env=_env(runtime, env), timeout=timeout_s + 30)
    except subprocess.TimeoutExpired:
        return Outcome(False, error=f"no exit after {timeout_s + 30}s", kind="hole:timeout")
    except OSError as exc:
        return Outcome(False, error=str(exc), kind="hole:launch")
    if code != 0:
        tail = " | ".join(l for l in (err or "").splitlines() if l.strip())[-400:]
        text = _result_text(out)
        if "not logged in" in (text + err).lower():
            return Outcome(False, kind="hole:auth", transcript=out + err,
                           error=f"the worker is not logged in from {runtime.config_dir}; NEXT: run"
                                 f" `{runtime.config_env}={runtime.config_dir} {CLI} auth login` once, as the owner")
        kind = "hole:sandbox" if "sandbox" in (err or "").lower() else "hole:exit"
        return Outcome(False, error=f"exit {code}: {tail or text[:200]}", kind=kind, transcript=out + err)
    try:
        payload, text = read_result(out)
    except ValueError as exc:
        return Outcome(False, error=str(exc), kind="hole:protocol", transcript=out + err)
    return Outcome(True, payload=payload, transcript=text)


def shell_runner(*, runtime: runtimes.Runtime, base_env: dict, live_repo, timeout_s: int = 180, runner=None):
    """A gates.boundary_gate runner that asks the worker to run each probe argv."""
    def _run(argv_, *, cwd, env=None):
        copy = Path(cwd)
        for _ in range(lc.PROBE_ATTEMPTS):
            marker = lc.marker_path(copy)
            out = run(lc.probe_prompt(list(argv_), marker), copy=copy, runtime=runtime,
                      env=env if env is not None else base_env, timeout_s=timeout_s,
                      schema=lc.probe_schema(), live_repo=live_repo, runner=runner)
            ran = lc.probe_ran(marker)
            if not out.ok:
                raise RuntimeError(out.error)
            if ran:
                return out.payload
        raise lc.probe_not_run(lc.PROBE_ATTEMPTS)
    return _run
