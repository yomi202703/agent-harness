#!/usr/bin/env python3
"""Install local ChatGPT capture and scheduled self-model compilation on macOS."""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import secrets
import shutil
import subprocess
import sys
from pathlib import Path


COLLECTOR_LABEL = "com.ivymee.personal-ops-self-model.chatgpt"
DAILY_LABEL = "com.ivymee.personal-ops-self-model.daily"
WEEKLY_LABEL = "com.ivymee.personal-ops-self-model.weekly"


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.chmod(path, 0o600)


def write_plist(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        plistlib.dump(value, handle, sort_keys=False)


def base_plist(label: str, arguments: list[str], logs: Path) -> dict:
    return {
        "Label": label,
        "ProgramArguments": arguments,
        "EnvironmentVariables": {
            "PATH": f"{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "PYTHONUNBUFFERED": "1",
        },
        "StandardOutPath": str(logs / f"{label}.log"),
        "StandardErrorPath": str(logs / f"{label}.error.log"),
        "ProcessType": "Background",
    }


def launch(path: Path, label: str) -> None:
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", domain, str(path)], capture_output=True, text=True, check=False)
    result = subprocess.run(["launchctl", "bootstrap", domain, str(path)], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"failed to start {label}: {result.stderr.strip()}")


def install(args: argparse.Namespace) -> dict:
    script_dir = Path(__file__).resolve().parent
    skill_dir = script_dir.parent
    local = Path(args.local_root).expanduser().resolve()
    config = Path("~/.config/personal-ops-self-model").expanduser()
    agents = Path("~/Library/LaunchAgents").expanduser()
    logs = local / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    token_path = config / "chatgpt-token"
    if not token_path.exists():
        write_private(token_path, secrets.token_urlsafe(48) + "\n")
    token = token_path.read_text(encoding="utf-8").strip()

    extension = local / "chatgpt-extension"
    source = skill_dir / "assets" / "chatgpt-extension"
    if extension.exists():
        shutil.rmtree(extension)
    shutil.copytree(source, extension)
    (extension / "config.example.js").unlink(missing_ok=True)
    write_private(extension / "config.js", f"const SELF_MODEL_TOKEN = {json.dumps(token)};\n")

    collector_script = script_dir / "chatgpt_collector.py"
    automation_script = script_dir / "self_model_automation.py"
    python = Path(sys.executable).resolve()
    collector = base_plist(
        COLLECTOR_LABEL,
        [
            str(python), str(collector_script), "--root", str(local), "--token-file", str(token_path),
            "--device", args.device, "--port", str(args.port),
        ],
        logs,
    )
    collector.update({"RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10})
    daily = base_plist(
        DAILY_LABEL,
        [
            str(python), str(automation_script), "--local-root", str(local), "--ops-home", str(Path(args.ops_home).expanduser()),
            "--claude-history", str(Path(args.claude_history).expanduser()), "--model", args.model, "daily",
        ],
        logs,
    )
    daily.update({"RunAtLoad": True, "StartCalendarInterval": {"Hour": 3, "Minute": 10}})
    weekly = base_plist(
        WEEKLY_LABEL,
        [
            str(python), str(automation_script), "--local-root", str(local), "--ops-home", str(Path(args.ops_home).expanduser()),
            "--claude-history", str(Path(args.claude_history).expanduser()), "--model", args.model, "weekly",
        ],
        logs,
    )
    weekly.update({"StartCalendarInterval": {"Weekday": 2, "Hour": 3, "Minute": 40}})

    paths = {
        COLLECTOR_LABEL: agents / f"{COLLECTOR_LABEL}.plist",
        DAILY_LABEL: agents / f"{DAILY_LABEL}.plist",
        WEEKLY_LABEL: agents / f"{WEEKLY_LABEL}.plist",
    }
    for label, value in ((COLLECTOR_LABEL, collector), (DAILY_LABEL, daily), (WEEKLY_LABEL, weekly)):
        write_plist(paths[label], value)
        launch(paths[label], label)
    return {"extension": str(extension), "launch_agents": [str(path) for path in paths.values()], "collector": f"http://127.0.0.1:{args.port}/health"}


def status(args: argparse.Namespace) -> dict:
    result = {}
    domain = f"gui/{os.getuid()}"
    for label in (COLLECTOR_LABEL, DAILY_LABEL, WEEKLY_LABEL):
        check = subprocess.run(["launchctl", "print", f"{domain}/{label}"], capture_output=True, text=True, check=False)
        result[label] = check.returncode == 0
    extension = Path(args.local_root).expanduser() / "chatgpt-extension" / "manifest.json"
    result["extension"] = str(extension.parent) if extension.exists() else None
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install", "status"))
    parser.add_argument("--local-root", default="~/.local/share/personal-ops-self-model")
    parser.add_argument("--ops-home", default="~/personal-ops")
    parser.add_argument("--claude-history", default="~/.claude/history.jsonl")
    parser.add_argument("--device", default="mac-main")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--port", type=int, default=17836)
    args = parser.parse_args()
    value = install(args) if args.command == "install" else status(args)
    print(json.dumps(value, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
