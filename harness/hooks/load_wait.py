#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import load_gate


def main() -> int:
    sys.stdin.read()
    try:
        load_gate.wait()
    except (OSError, ValueError, KeyError) as error:
        print(f"load-wait: check_failed, as the wait for the machine's load could not be made ({error}), "
              "so the call is denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
