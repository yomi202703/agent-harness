#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import fullauto

STATE = "fullauto-stop.json"


def running(tasks) -> bool:
    return any(isinstance(task, dict) and task.get("status", "running") == "running" for task in tasks)


def git_directory(root: Path) -> Path | None:
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    return Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None


def decide(payload: dict) -> dict | None:
    tasks = payload.get("background_tasks")
    if not isinstance(tasks, list) or running(tasks):
        return None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str):
        return None
    top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL)
    if top.returncode:
        return None
    root = Path(top.stdout.strip())
    try:
        fields, folder = fullauto.context(root)
        target, direction = fullauto.target_of(fields)
    except (fullauto.Refused, ValueError, OSError):
        return None
    records = fullauto.records_of(root, folder)
    value = fullauto.latest_value(records)
    if value is not None and fullauto.met(value, target, direction):
        return None
    state_file = (git_directory(root) or root) / STATE
    try:
        last = json.loads(state_file.read_text(encoding="utf-8")).get("records")
    except (OSError, ValueError, AttributeError):
        last = None
    if last == len(records):
        return None
    state_file.write_text(json.dumps({"records": len(records)}), encoding="utf-8")
    seen = "no reward value is recorded yet" if value is None else f"the latest recorded reward value is {value}"
    return {"decision": "block",
            "reason": (f"The goal is open: {seen} and the target is {target} ({direction} is better). Run the next "
                       "open candidate of the round's Spec in the background and record each experiment as it ends "
                       f"with `python3 {fullauto.SCRIPT} --root . measure` (or `cut`). When no candidate is left open, end the "
                       "turn again: a stop with no new record is let through.")}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    answer = decide(payload if isinstance(payload, dict) else {})
    if answer:
        print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
