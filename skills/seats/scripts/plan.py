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


# Pin the environment on every git subprocess the way verify.FIXED_ENV does.
# GIT_DIR / GIT_WORK_TREE in the operator's shell would otherwise make
# rev-parse and status resolve different trees than the paths we pass, and
# the run-root guard would fail open.
FIXED_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", "/"),
    "LANG": "C",
    "NO_COLOR": "1",
}


def is_git_repo(path="."):
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def git_toplevel(path):
    """Return the realpath of ``git rev-parse --show-toplevel``, or None.

    Kept for callers and tests. The run-root guard no longer keys on toplevel
    equality alone: a submodule has its own toplevel but still dirties the
    superproject.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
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


def _path_is_under(inner, outer):
    """True if realpath(inner) is outer or a descendant. None if unresolvable."""
    try:
        a = os.path.realpath(inner)
        b = os.path.realpath(outer)
    except OSError:
        return None
    if a == b:
        return True
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:
        # Different drives (Windows) or empty paths.
        return False


def _untracked_or_ignored_in_root(run_root, path):
    """True if run_root's git reports path as untracked (??) or ignored (!!).

    A nested ``git worktree add ./wt`` shows as ``?? wt/`` in the
    superproject; a submodule is a tracked gitlink; a plain subdirectory is
    tracked. Fail closed: any error returns False so the caller refuses.
    """
    try:
        root = os.path.realpath(run_root)
        target = os.path.realpath(path)
        rel = os.path.relpath(target, root)
    except OSError:
        return False
    if rel == "." or rel.startswith("..") or os.path.isabs(rel):
        return False
    try:
        proc = subprocess.run(
            ["git", "-C", root, "status", "--porcelain", "--ignored", "--", rel],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if proc.returncode != 0:
        return False
    for line in proc.stdout.splitlines():
        if len(line) < 3:
            continue
        if line[:2] in ("??", "!!"):
            return True
    return False


def _cwd_is_tree_under_review(cwd, run_root):
    """True when a write in cwd would dirty run_root's measured rev.

    Containment plus visibility, not toplevel equality:

    - Outside run_root (sibling worktree ``../seat-implement-1``): accept.
    - Inside run_root: refuse unless run_root's git treats the path as
      untracked or ignored (nested linked worktree). Submodules and plain
      subdirectories stay refused.

    Fail closed when resolution fails. The guard protects the product's only
    kill (panel ``refuted``); an unknown state must not silently proceed as
    if the check had passed.
    """
    under = _path_is_under(cwd, run_root)
    if under is None:
        return True
    if not under:
        return False
    if _untracked_or_ignored_in_root(run_root, cwd):
        return False
    return True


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
    cwd is inside that tree is refused unless run_root's git treats the path
    as untracked or ignored (a nested linked worktree). A sibling worktree
    outside run_root stays accepted. Unresolvable paths are refused: the
    guard fails closed.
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
            if run_root is not None and _cwd_is_tree_under_review(cwd, run_root):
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
