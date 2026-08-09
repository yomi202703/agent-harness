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
import os
import subprocess
import sys

import catalog

MAX_INSPECT = 12
MAX_WRITE = 3
REFUTER_PANEL_SIZES = (1, 3)

# Panel exception is keyed on catalogue group "independence", not a seat id.
# The group exists so any seat whose job is independence (today: refuter;
# tomorrow: a rename or a second seat) inherits the 1-or-3 panel rule without
# plan.py hard-coding a spelling. catalog.GROUPS names the valid groups.
_INDEPENDENCE_GROUP = "independence"


class PlanError(ValueError):
    """A chosen seat set that breaks a run limit.

    The message always describes the broken rule. When a specific seat is
    involved (unknown id, illegal clone, illegal panel size, duplicate seat
    definition), that seat is named. Budget, worktree, and empty-picks errors
    name the rule, not a seat.
    """


def is_git_repo(path="."):
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def git_toplevel(path):
    """Return the realpath of ``git rev-parse --show-toplevel``, or None.

    Distinguishes a subdirectory of the tree under review (same toplevel as
    run_root) from a nested linked worktree (different toplevel). Used only
    after is_git_repo has already accepted the path.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    top = proc.stdout.strip()
    if not top:
        return None
    try:
        return os.path.realpath(top)
    except OSError:
        return top


def _panel_sizes_text(sizes):
    return " or ".join(str(n) for n in sizes)


def validate(picks, seats, in_git_worktree, cwds=None, run_root=None):
    """Return the picked seats in order, or raise PlanError.

    Unknown seat ids are fatal on their own and named in the message. Every
    other violation is collected and raised together so a caller sees the full
    illegal set. Budget, worktree, and empty-picks errors name the rule; seat-
    specific errors name the seat.

    cwds is a list the same length as picks, each entry a path or None.
    Passing None for the whole argument means no seat has a per-seat cwd.
    Writing seats require a distinct git-worktree cwd each; inspection seats
    must not carry one.

    run_root is the tree under review (dispatch --cwd). A writing seat whose
    cwd resolves to the same directory, or to a subdirectory of the same
    worktree (same ``git rev-parse --show-toplevel``), is refused: that is
    the tree under review, and the seat would write into the tree it is
    judging. A nested linked worktree (different toplevel) stays accepted.
    """
    if type(in_git_worktree) is not bool:
        raise TypeError(
            f"in_git_worktree must be bool, not {type(in_git_worktree).__name__}"
        )

    if not picks:
        raise PlanError("No seats chosen. Pick at least one seat")

    seen_ids = set()
    for s in seats:
        if s.id in seen_ids:
            raise PlanError(
                f"seats list has duplicate id {s.id!r}. "
                "Fix the catalogue definition"
            )
        seen_ids.add(s.id)

    by_id = {s.id: s for s in seats}

    unknowns = [pick for pick in picks if pick not in by_id]
    if unknowns:
        named = ", ".join(repr(u) for u in unknowns)
        raise PlanError(
            f"unknown seat {named}. Catalogue has: "
            f"{', '.join(sorted(by_id))}"
        )

    chosen = [by_id[pick] for pick in picks]
    writes = [s for s in chosen if s.permission == "write"]
    inspects = [s for s in chosen if s.permission != "write"]

    errors = []

    if cwds is None:
        resolved_cwds = [None] * len(picks)
    else:
        if len(cwds) != len(picks):
            errors.append(
                f"cwds length {len(cwds)} does not match picks length "
                f"{len(picks)}"
            )
            resolved_cwds = None
        else:
            resolved_cwds = list(cwds)

    if len(inspects) > MAX_INSPECT:
        errors.append(
            f"inspection seats: {len(inspects)}. Cap is {MAX_INSPECT}"
        )
    if len(writes) > MAX_WRITE:
        errors.append(
            f"writing seats: {len(writes)}. Cap is {MAX_WRITE}"
        )
    if writes and not in_git_worktree:
        errors.append(
            "Writing seats may only be chosen in a git repo. Without a "
            "worktree to cut, replace them with readonly seats"
        )

    counts = {}
    for seat in chosen:
        counts[seat.id] = counts.get(seat.id, 0) + 1

    for seat_id, count in counts.items():
        seat = by_id[seat_id]
        # Independence seats form a panel; every count consults REFUTER_PANEL_SIZES.
        if seat.group == _INDEPENDENCE_GROUP:
            if count not in REFUTER_PANEL_SIZES:
                allowed = _panel_sizes_text(REFUTER_PANEL_SIZES)
                errors.append(
                    f"{seat_id} must be {allowed} ({count} seats were chosen). "
                    "Panel size is limited to sizes where a majority can form "
                    "without a tie"
                )
            continue
        if count > 1 and seat.permission != "write":
            errors.append(
                f"cannot duplicate seat {seat_id!r} to {count} copies. A "
                "readonly seat only redraws the same probability distribution. "
                "Change the seat type"
            )

    if resolved_cwds is not None:
        write_cwd_owners = {}
        for index, (seat, cwd) in enumerate(zip(chosen, resolved_cwds)):
            if cwd is None:
                if seat.permission == "write":
                    errors.append(
                        f"seat {seat.id!r}: writing seat has no cwd and would "
                        f"run in the main tree; cut a worktree and pass it"
                    )
                continue
            if seat.permission != "write":
                errors.append(
                    f"seat {seat.id!r}: cwd is only for writing seats "
                    f"(inspection seats read the tree under review)"
                )
                continue
            if not is_git_repo(cwd):
                errors.append(
                    f"seat {seat.id!r}: cwd {cwd!r} is not a git worktree"
                )
                continue
            if run_root is not None:
                same_as_root = False
                try:
                    if os.path.realpath(cwd) == os.path.realpath(run_root):
                        same_as_root = True
                except OSError:
                    same_as_root = False
                if not same_as_root:
                    # Same worktree subdirectory moves the run root's rev;
                    # a nested linked worktree (different toplevel) does not.
                    cwd_top = git_toplevel(cwd)
                    root_top = git_toplevel(run_root)
                    if (cwd_top is not None and root_top is not None
                            and cwd_top == root_top):
                        same_as_root = True
                if same_as_root:
                    errors.append(
                        f"seat {seat.id!r}: cwd {cwd!r} is the tree under "
                        f"review; cut a worktree and pass that instead"
                    )
                    continue
            # Two writing seats sharing one cwd is not a bake-off.
            # Compare resolved paths so "./wt" and "wt" count as the same.
            try:
                cwd_key = os.path.realpath(cwd)
            except OSError:
                cwd_key = cwd
            owner = write_cwd_owners.get(cwd_key)
            if owner is not None:
                errors.append(
                    f"seat {seat.id!r} and {owner!r} share cwd {cwd!r}; "
                    f"each writing seat needs its own worktree"
                )
            else:
                write_cwd_owners[cwd_key] = seat.id

    if errors:
        raise PlanError("\n".join(errors))
    return chosen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("picks", nargs="*", help="seat ids, repeat for a bake-off")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    args = ap.parse_args(argv)
    try:
        seats = catalog.load()
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    try:
        chosen = validate(args.picks, seats, is_git_repo(args.cwd))
    except PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps([s.__dict__ for s in chosen], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
