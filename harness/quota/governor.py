#!/usr/bin/env python3
"""Quota-budget governor for autonomous loops.

Before an autonomous loop starts a fresh unit of work (a superdeepresearch
cycle, a radar sweep, a review compile), it asks the governor whether the unit
fits inside the remaining plan quota. The governor reads the same Claude
rate-limit cache the statusline maintains (`quota_common.read_claude_cache`),
finds the binding (least-headroom) window, subtracts a reserve, and returns a
`go` / `park` verdict plus the reset deadline to resume past.

This is the proactive complement to post-hoc wall detection: without it, a loop
only learns it hit the wall when a subagent dies mid-run. Reading the cache lets
the loop park at a clean boundary and schedule resume for the reset instead.

Donor projection (grounded in ~/superdeepresearch/harness-ops):
- ax `computeBudgetEnvelope`: binding window minus a reserve -> spendable + deadline.
- entroly self-funded evolution: size autonomous work from remaining headroom.
Fail-open, like claude-pulse's approval gate: if the cache is unreadable the
governor returns `go` with a warning rather than blocking real work on missing
telemetry.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

# realpath (not abspath) so the sibling import resolves when this file is run
# through its installed symlink at ~/.claude/governor.py, matching statusline.py.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from quota_common import CLAUDE_PCT_FIELD, read_claude_cache, remaining_pct  # noqa: E402

WINDOWS = ("five_hour", "seven_day")


def window_states(rate_limits: dict, now: float) -> list[dict]:
    """Per-window headroom and seconds-to-reset, for windows that report usage."""
    states = []
    for name in WINDOWS:
        window = rate_limits.get(name) or {}
        remaining = remaining_pct(window, CLAUDE_PCT_FIELD)
        if remaining is None:
            continue
        resets_at = window.get("resets_at")
        states.append({
            "window": name,
            "remaining_pct": remaining,
            "resets_at": float(resets_at) if resets_at else None,
            "resets_in_s": (float(resets_at) - now) if resets_at else None,
        })
    return states


def decide(
    rate_limits: dict | None,
    reserve_pct: float,
    min_remaining_pct: float,
    now: float,
) -> dict:
    """Return a verdict dict: verdict in {go, park, unknown}, with the binding
    window, spendable headroom, and the reset deadline when parking."""
    states = window_states(rate_limits or {}, now)
    if not states:
        # Fail-open: never block real work because telemetry is missing.
        return {
            "verdict": "go",
            "reason": "no rate-limit cache; proceeding without a quota read",
            "binding": None,
            "spendable_pct": None,
            "deadline_s": None,
        }
    binding = min(states, key=lambda s: s["remaining_pct"])
    spendable = binding["remaining_pct"] - reserve_pct
    if binding["remaining_pct"] <= reserve_pct or spendable < min_remaining_pct:
        return {
            "verdict": "park",
            "reason": (
                f"{binding['window']} at {binding['remaining_pct']:.0f}% headroom "
                f"(reserve {reserve_pct:.0f}%, need {min_remaining_pct:.0f}% spendable)"
            ),
            "binding": binding["window"],
            "spendable_pct": spendable,
            "deadline_s": binding["resets_in_s"],
        }
    return {
        "verdict": "go",
        "reason": f"{binding['window']} has {binding['remaining_pct']:.0f}% headroom",
        "binding": binding["window"],
        "spendable_pct": spendable,
        "deadline_s": binding["resets_in_s"],
    }


def fmt_eta(seconds: float | None) -> str:
    if seconds is None:
        return "unknown"
    seconds = int(seconds)
    if seconds <= 0:
        return "now"
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    return f"{h}h{m:02d}m" if h else f"{m}m"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("check",))
    ap.add_argument("--reserve", type=float, default=15.0,
                    help="headroom %% held back as reserve (default 15)")
    ap.add_argument("--min-remaining", type=float, default=20.0,
                    help="spendable headroom %% a unit needs to start (default 20)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    cache = read_claude_cache()
    rate_limits = (cache or {}).get("rate_limits") if cache else None
    result = decide(rate_limits, a.reserve, a.min_remaining, time.time())
    result["model"] = (cache or {}).get("model") if cache else None
    result["deadline_eta"] = fmt_eta(result["deadline_s"])

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        verdict = result["verdict"].upper()
        line = f"{verdict}: {result['reason']}"
        if result["verdict"] == "park":
            line += f" -> resume in {result['deadline_eta']}"
        print(line)
    # Exit code lets a loop branch: `governor.py check && run_unit || park`.
    raise SystemExit(0 if result["verdict"] != "park" else 3)


if __name__ == "__main__":
    main()
