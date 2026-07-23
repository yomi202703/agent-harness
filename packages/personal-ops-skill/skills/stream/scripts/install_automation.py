#!/usr/bin/env python3
"""Install or inspect the stream daily-review LaunchAgent."""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path


LABEL = "com.ivymee.personal-ops-stream.daily"


def locations(args: argparse.Namespace) -> tuple[Path, Path]:
    home = Path(args.user_home).expanduser().resolve() if args.user_home else Path.home()
    return home / "Library" / "LaunchAgents" / f"{LABEL}.plist", Path(args.local_root).expanduser().resolve() / "logs"


def plist_value(args: argparse.Namespace, logs: Path) -> dict:
    script = Path(__file__).resolve().parent / "daily_review.py"
    return {
        "Label": LABEL,
        "ProgramArguments": [
            str(Path(sys.executable).resolve()), str(script), "run", "--home", str(Path(args.ops_home).expanduser()),
            "--model-cli", args.model_cli, "--model", args.model,
        ],
        "EnvironmentVariables": {
            "PATH": f"{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "PYTHONUNBUFFERED": "1",
            # Without this the regenerated plist would drop the budget the
            # installed one carried and fall back to the script default.
            "PERSONAL_OPS_REVIEW_BUDGET": os.environ.get("PERSONAL_OPS_REVIEW_BUDGET", "5.00"),
        },
        "RunAtLoad": True,
        "StartCalendarInterval": {"Hour": 3, "Minute": 0},
        "StandardOutPath": str(logs / "daily.out.log"),
        "StandardErrorPath": str(logs / "daily.err.log"),
        "ProcessType": "Background",
    }


def install(args: argparse.Namespace) -> dict:
    agent, logs = locations(args)
    logs.mkdir(parents=True, exist_ok=True)
    agent.parent.mkdir(parents=True, exist_ok=True)
    with agent.open("wb") as handle:
        plistlib.dump(plist_value(args, logs), handle, sort_keys=False)
    if not args.no_load:
        domain = f"gui/{os.getuid()}"
        subprocess.run(["launchctl", "bootout", domain, str(agent)], capture_output=True, text=True, check=False)
        result = subprocess.run(["launchctl", "bootstrap", domain, str(agent)], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"failed to start {LABEL}: {result.stderr.strip()}")
    return {"label": LABEL, "plist": str(agent), "logs": str(logs), "loaded": not args.no_load}


def status(args: argparse.Namespace) -> dict:
    agent, logs = locations(args)
    loaded = False
    if not args.no_load:
        check = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True, check=False)
        loaded = check.returncode == 0
    return {"label": LABEL, "plist": str(agent), "installed": agent.exists(), "loaded": loaded, "logs": str(logs)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install", "status"))
    parser.add_argument("--ops-home", default="~/personal-ops")
    parser.add_argument("--local-root", default="~/.local/share/personal-ops-stream")
    parser.add_argument("--model-cli", default="claude")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--user-home", help=argparse.SUPPRESS)
    parser.add_argument("--no-load", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    print(json.dumps(install(args) if args.command == "install" else status(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
