#!/usr/bin/env python3
"""Run the repository's complete deterministic validation route."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    commands = [
        [sys.executable, "scripts/render_harness.py", "--check"],
        [sys.executable, "scripts/skillctl.py", "validate", "--all"],
        [sys.executable, "scripts/check_decision_records.py"],
        [sys.executable, "scripts/check_always_loaded.py", "harness/global/CLAUDE.md"],
        [sys.executable, "scripts/check_todo.py", "docs/TODO.jsonl"],
        [sys.executable, "scripts/check_doc_roles.py"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    ]
    for command in commands:
        print("CHECK " + " ".join(command), flush=True)
        completed = subprocess.run(command, cwd=ROOT, check=False)
        if completed.returncode:
            return completed.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
