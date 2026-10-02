#!/usr/bin/env python3
"""Stop hook: while a seats-rounds loop has work, refuse to let the session stop.

Wired globally (settings.json → hooks.Stop). Reads the hook payload on stdin
(cwd, session_id, stop_hook_active), finds the loop registered for that cwd,
and answers with `{"decision":"block","reason":...}` when the loop needs the
session's hands:

  - a round landed with findings that carry no disposition  → "N open, do not stop"
  - every finding has a disposition but the last count is not zero
                                                          → "not zero, dispatch next round"
  - a round was dispatched and its process died before landing
                                                          → "land it or re-run"
  - the loop is open and no round has run yet             → "run round 1"

It stays silent (exit 0, no JSON) when: no loop is registered for this cwd,
the loop was opened by a different session than the one stopping -- by pane
where both sides have one, otherwise by session id -- the loop is paused /
closed / converged, or a round is in flight (waiting on a background dispatch
is legitimate).

Stall guard: a block is only useful if the session can act on it. The gate
fingerprints the state it blocked on; after RELEASE_AFTER consecutive blocks
with an unchanged fingerprint it lets the stop through once, says so on
stderr, and re-arms the moment the state changes. This is the loop-prevention
the hook contract asks for (`stop_hook_active`), without turning the gate off.
The owner can silence the gate deliberately with `rounds.py pause`.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rounds  # noqa: E402

RELEASE_AFTER = int(os.environ.get("SEATS_ROUNDS_RELEASE_AFTER", "3"))


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def decide(st: dict) -> tuple[str | None, str]:
    """Return (reason or None, fingerprint). None = allow the stop."""
    status = st.get("status")
    if status in ("paused", "closed", "converged"):
        return None, f"{status}"
    fl = st.get("in_flight")
    if fl:
        if pid_alive(fl.get("pid")):
            return None, f"inflight-{fl.get('round')}"
        return (f"seats-rounds {st['slug']}: round {fl.get('round')} was dispatched but its process is gone before landing. "
                f"Do not stop. Land it (`rounds.py land --dest {fl.get('dest')} --round {fl.get('round')}`) or re-run `rounds.py run`.",
                f"dead-{fl.get('round')}")
    line, converged = rounds.count_line(st)
    if converged:
        return None, "converged"
    if not st["rounds"]:
        return line + " (loop opened, round 1 not run)", "noround"
    rnd = st["rounds"][-1]
    s = rounds.summarize(rnd)
    fp = f"r{rnd['n']}-open{s['open']}-total{s['total']}-holes{len(s['holes'])}"
    if s["open"]:
        return (line + f" Next: fold or refute each of {s['open']} findings against primary sources, record each with "
                "`rounds.py disposition --ids <id,..> --as folded|refuted|owner --note ...`, then `rounds.py run`.", fp)
    return (line + " Every finding has a disposition; the count is still not zero. Dispatch the next round to the same seats: `rounds.py run`.", fp)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}
    cwd = str(payload.get("cwd") or os.getcwd())
    # Which loop did THIS session open -- not which loop is registered for
    # this tree. A tree holds as many loops as it has audited plans and a loop
    # belongs to whoever opened it, so the tree question is how a session gets
    # held by somebody else's audit. The hook payload's `session_id` is the
    # key only this file is handed; `rounds.state_dir_for_session` holds the
    # order it is trusted in and the ownerless fallback.
    state_dir = rounds.state_dir_for_session(payload.get("session_id"), cwd)
    if state_dir is None:
        return 0  # no loop of this session's here: the gate is inert
    try:
        st = rounds.load_state(state_dir)
    except SystemExit:
        return 0
    # Belt and braces: the registry says who owns the loop and the state says
    # it too, both written at `open`. A row that disagrees with its own state
    # is not this session's to be held by.
    if rounds.owner_mismatch(st, payload.get("session_id")):
        return 0
    reason, fp = decide(st)
    gate = st.setdefault("gate", {"blocks": 0, "fingerprint": None, "released": 0})
    if reason is None:
        gate["blocks"] = 0
        gate["fingerprint"] = fp
        rounds.save_state(state_dir, st)
        return 0
    if gate.get("fingerprint") == fp:
        gate["blocks"] = int(gate.get("blocks", 0)) + 1
    else:
        gate["blocks"] = 1
        gate["fingerprint"] = fp
    if gate["blocks"] > RELEASE_AFTER:
        gate["released"] = int(gate.get("released", 0)) + 1
        gate["blocks"] = 0
        rounds.save_state(state_dir, st)
        print(f"seats-rounds gate released after {RELEASE_AFTER} blocks with no state change; still: {reason}", file=sys.stderr)
        return 0
    rounds.save_state(state_dir, st)
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
