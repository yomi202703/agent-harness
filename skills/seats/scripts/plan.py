#!/usr/bin/env python3
"""Check a chosen set of seats against the run's limits.

Every rule the design fixes lives here and nowhere else, so dispatch stays a
dispatcher. The two that are easy to get backwards:

Duplication flips with permission. Copying a readonly seat only redraws the
same distribution, so it is refused. Copying a writing seat gives each copy
its own worktree and the owner picks a winner, so it is allowed. A single
"no duplicates" rule would have banned the bake-off the owner actually asked
for; a single "duplicates fine" rule would have sold correlated seats as
independent ones.

Budgets are separate, not one total. Twelve inspection seats cost reading;
three writing seats cost merging, which is a different currency and a much
steeper one.
"""

import argparse
import json
import subprocess
import sys

import catalog

MAX_INSPECT = 12
MAX_WRITE = 3
REFUTER_PANEL_SIZES = (1, 3)


class PlanError(ValueError):
    """A chosen seat set that breaks a run limit. Message names the seat."""


def is_git_repo(path="."):
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def validate(picks, seats, is_git_repo):
    """Return the picked seats in order, or raise PlanError naming the seat."""
    if not picks:
        raise PlanError("席が空です。最低1席を選んでください")
    by_id = {s.id: s for s in seats}
    chosen = []
    for pick in picks:
        if pick not in by_id:
            raise PlanError(
                f"未知の席 {pick!r}。カタログにあるのは: "
                f"{', '.join(sorted(by_id))}"
            )
        chosen.append(by_id[pick])

    writes = [s for s in chosen if s.permission == "write"]
    inspects = [s for s in chosen if s.permission != "write"]

    if len(inspects) > MAX_INSPECT:
        raise PlanError(
            f"検査席が {len(inspects)} 席。上限は {MAX_INSPECT} です"
        )
    if len(writes) > MAX_WRITE:
        raise PlanError(
            f"書く席が {len(writes)} 席。上限は {MAX_WRITE} です"
        )
    if writes and not is_git_repo:
        raise PlanError(
            "書く席は git repo でのみ選べます。worktree を切れないため、"
            "readonly の席に置き換えてください"
        )

    counts = {}
    for seat in chosen:
        counts[seat.id] = counts.get(seat.id, 0) + 1
    for seat_id, count in counts.items():
        if count == 1:
            continue
        seat = by_id[seat_id]
        if seat.id == "refuter":
            if count not in REFUTER_PANEL_SIZES:
                raise PlanError(
                    f"refuter は 1 か 3 です({count} 席が選ばれました)。"
                    "偶数だと多数決が割れます"
                )
            continue
        if seat.permission != "write":
            raise PlanError(
                f"席 {seat_id!r} を {count} 席複製できません。readonly の席は"
                "複製しても同じ確率分布を引き直すだけです。席の種類を変えてください"
            )
    return chosen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("picks", nargs="+", help="seat ids, repeat for a bake-off")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    args = ap.parse_args(argv)
    try:
        chosen = validate(args.picks, catalog.load(), is_git_repo(args.cwd))
    except (OSError, ValueError) as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps([s.__dict__ for s in chosen], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
