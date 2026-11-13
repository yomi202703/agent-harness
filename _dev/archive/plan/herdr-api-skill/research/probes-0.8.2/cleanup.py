#!/usr/bin/env python3
"""Close tabs this 0.8.2 probe run created. Never closes w8T:t1 or w8T:tA."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CREATED = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.8.2/created.json")
KEEP = {"w8T:t1", "w8T:tA"}
KEEP_PANES = {"w8T:p1", "w8T:pB"}


def main():
    if not CREATED.exists():
        print("no created.json")
        return 0
    data = json.loads(CREATED.read_text())
    closed = []
    for tab in data.get("tabs") or []:
        if tab in KEEP:
            print("skip keep", tab)
            continue
        p = subprocess.run(["herdr", "tab", "close", tab], capture_output=True, text=True)
        closed.append({"tab": tab, "exit": p.returncode, "stdout": p.stdout[:300], "stderr": p.stderr[:300]})
        print("close", tab, "exit", p.returncode)
    Path(str(CREATED) + ".closed.json").write_text(json.dumps(closed, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
