#!/usr/bin/env python3
"""Run a command with HERDR_WORKSPACE_ID set to the lane workspace.

Worker tabs open in the herdr workspace kept for lane workers, apart from every
owner session's (docs/specs/supervisor-owns.md item 2). The workspace id file and
the lock of its check-and-create live in the Git common directory, so the main
checkout's `git status` never shows them. The Supervisor starts a round through
this command, since no step runs in its event loop.

Usage: workspace.py --repo ROOT -- COMMAND [ARG ...]
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
from pathlib import Path
import sys  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

LANE_WORKSPACE = "farm-lane-workspace"
LANE_WORKSPACE_LABEL = "farm lanes"


def herdr_json(*argv):
    """One herdr CLI call: (exit code, parsed answer). Its error can come on stderr."""
    result = subprocess.run([os.environ.get("HERDR_BIN_PATH", "herdr"), *argv],
                            capture_output=True, text=True, timeout=30)
    for stream in (result.stdout, result.stderr):
        try:
            data = json.loads(stream)
        except ValueError:
            continue
        if isinstance(data, dict):
            return result.returncode, data
    raise ValueError(f"herdr {' '.join(argv[:2])} exit {result.returncode}: unparseable answer {result.stderr[:300]!r}")


def workspace_exists(identity: str) -> bool:
    code, data = herdr_json("workspace", "get", identity)
    if code == 0 and not data.get("error"):
        return ((data.get("result") or {}).get("workspace") or {}).get("workspace_id") == identity
    if (data.get("error") or {}).get("code") == "workspace_not_found":
        return False
    raise ValueError(f"herdr workspace get {identity}: {data.get('error') or data}")


def lane_workspace(root: Path) -> str:
    """The recorded lane workspace, or a new one recorded when herdr no longer has it.

    The tab herdr makes with the workspace is left open, so the workspace
    does not close with the last lane tab."""
    common = Path(subprocess.run(["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                 capture_output=True, text=True, check=True).stdout.strip())
    path = common / LANE_WORKSPACE
    with (common / f"{LANE_WORKSPACE}.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        recorded = path.read_text().strip() if path.is_file() else ""
        if recorded and workspace_exists(recorded):
            return recorded
        code, data = herdr_json("workspace", "create", "--cwd", str(root), "--label", LANE_WORKSPACE_LABEL,
                                "--no-focus")
        result = data.get("result") or {}
        identity = (result.get("workspace") or {}).get("workspace_id") or result.get("workspace_id")
        if code or data.get("error") or not identity:
            raise ValueError(f"herdr workspace create: {data.get('error') or data}")
        path.write_text(identity + "\n")
        return identity


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    workspace = lane_workspace(args.repo.resolve())
    os.execvpe(command[0], command, dict(os.environ, HERDR_WORKSPACE_ID=workspace))


if __name__ == "__main__":
    raise SystemExit(main())
