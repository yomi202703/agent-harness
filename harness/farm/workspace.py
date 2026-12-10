#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser

LANE_WORKSPACE = "farm-lane-workspace"
LANE_WORKSPACE_LABEL = "farm lanes"


def herdr_json(*argv):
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
    parser = OneLineParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    workspace = lane_workspace(args.repo.resolve())
    os.execvpe(command[0], command, dict(os.environ, HERDR_WORKSPACE_ID=workspace))


if __name__ == "__main__":
    raise SystemExit(main())
