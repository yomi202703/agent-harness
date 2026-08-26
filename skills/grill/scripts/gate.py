#!/usr/bin/env python3
"""Handoff gate: exit 0 only when every grill slot holds an explicit value.

Imports slots.py for the slot list and state rules — the gate and the
recorder must never disagree about what "filled" means. Run from the
session's working tree, like slots.py.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slots  # noqa: E402


def main() -> int:
    path = slots.state_path(os.getcwd())
    state = slots.load(path)
    if state is None or slots.is_expired(state, slots.now_utc()):
        print("gate: no live slot table here. Run `slots.py open` first.",
              file=sys.stderr)
        return 1
    unfilled = [n for n in slots.SLOT_NAMES if not state["slots"].get(n)]
    if unfilled:
        print("gate: unfilled → " + ", ".join(unfilled), file=sys.stderr)
        return 1
    print("gate: pass — restate these in the owner's language and hand off "
          "only on their explicit agreement:")
    print(slots.render(state))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
