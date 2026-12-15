#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

HANDBOOK = Path(__file__).resolve().parents[1] / "global" / "main-handbook.md"
SOURCES = {"startup", "clear", "compact"}


def main_checkout(directory: str | None) -> Path | None:
    if not directory or not os.path.isdir(directory):
        return None
    try:
        result = subprocess.run(
            ["git", "-C", directory, "rev-parse", "--path-format=absolute",
             "--absolute-git-dir", "--git-common-dir", "--show-toplevel"],
            capture_output=True, text=True, timeout=3,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    except (OSError, subprocess.SubprocessError):
        return None
    lines = result.stdout.split("\n")
    if (result.returncode or len(lines) < 3
            or os.path.realpath(lines[0]) != os.path.realpath(lines[1])):
        return None
    return Path(lines[2])


def investigate_agent(checkout: Path, session) -> bool:
    if not isinstance(session, str) or not session:
        return False
    sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
    import investigation_tools
    for path in sorted((checkout / "_dev/explore").glob("*/status.json")):
        try:
            named = investigation_tools.agent_session(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if named and named.split(":", 1)[1] == session:
            return True
    return False


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict) or payload.get("source") not in SOURCES:
        return 0
    checkout = main_checkout(payload.get("cwd"))
    if checkout is None or investigate_agent(checkout, payload.get("session_id")):
        return 0
    try:
        text = HANDBOOK.read_text(encoding="utf-8")
    except OSError:
        return 0
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
