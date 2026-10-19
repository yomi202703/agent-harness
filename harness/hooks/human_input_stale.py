#!/usr/bin/env python3
"""Give the main session stale Human Input Queue records without a manual query."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def main() -> int:
    event = "UserPromptSubmit"
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "UserPromptSubmit")
        if event not in {"SessionStart", "UserPromptSubmit"}:
            return 0
        # Imported here so a broken todo_v3 is reported, not a bare traceback.
        sys.path.insert(0, str(SCRIPTS))
        import todo_v3 as V3
        directory = Path(payload.get("cwd") or Path.cwd()).resolve()
        result = V3.git(directory, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD", check=False)
        if result.returncode:
            return 0
        root_name, branch = result.stdout.decode().strip().splitlines()
        root = Path(root_name)
        # Only a v3 queue has the done/dropped rows this check reads.
        if (branch != "main" or not (root / V3.INPUTS).is_file() or not (root / V3.QUEUE).is_file()
                or not V3.v3_queue(root / V3.QUEUE)):
            return 0
        stale = V3.stale_inputs(root)
        if not stale:
            return 0
        message = (f"Human Input Queue: {len(stale)} stale pending input(s) in {root / V3.INPUTS}. "
                   "Close a stale LANDING request with `todo_v3.py withdraw-input`; any other type "
                   "is closed only by the owner through resolve-input, so ask the owner about it.\n" +
                   "\n".join(f"- {item['id']} ({item['type']}; {', '.join(item['rows'])}): {item['reason']}"
                             for item in stale))
    except Exception as error:
        # A notification never blocks the session or silently claims a clean queue.
        message = f"Human Input Queue stale check could not run: {error}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
