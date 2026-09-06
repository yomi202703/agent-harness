#!/usr/bin/env python3
"""Floor gate: exit 0 only when every grill slot holds an explicit value.

Imports slots.py for the slot list and state rules ── the gate and the
recorder must never disagree about what "filled" means. Run from the
session's working tree, like slots.py.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slots  # noqa: E402

# A slot that names only a category ("the workflow", "the schedule") reads the
# same under two incompatible readings; one concrete instance does not. The
# outcome and the done criterion must each carry one (例: ...).
INSTANCE_SLOTS = ("outcome", "done_criteria")
INSTANCE_MARKERS = ("例:", "例：", "例)", "例）", "例えば", "e.g.", "for example")


def missing_instance(state: dict) -> list[str]:
    out = []
    for name in INSTANCE_SLOTS:
        value = state["slots"].get(name) or ""
        if not any(m in value for m in INSTANCE_MARKERS):
            out.append(name)
    return out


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
    abstract = missing_instance(state)
    if abstract:
        print("gate: no concrete instance → " + ", ".join(abstract)
              + " (add 例: one real row, column, file or event, and ask the"
              " owner about that instance first)", file=sys.stderr)
        return 1
    live = [q for q in state.get("questions", [])
            if q.get("status") in slots.LIVE_STATUSES]
    # The gate reports the floor; it neither closes nor urges. Exit 0 means
    # the four slots hold values ── live questions never change the exit.
    print(f"gate: floor met ── live questions: {len(live)}."
          " The owner ends this stage, not the gate.")
    print(slots.render(state))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
