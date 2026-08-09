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
from verify import FIXED_ENV as FIXED_ENV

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
    """True if path is inside a work tree. False if not. None if git failed."""
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return False
    return proc.stdout.strip() == "true"


def git_toplevel(path):
    """Return the realpath of ``git rev-parse --show-toplevel``, or None.

    Used by the writing-seat run-root guard: a cwd is its own worktree root
    only when this equals realpath(cwd). None means git failed or the path
    is not in a work tree.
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
        return None


def _path_is_under(inner, outer):
    """True if realpath(inner) is outer or a descendant. None if unresolvable.

    Walks ancestors with os.path.samefile (device+inode), so case-insensitive
    filesystems do not report a real child as outside the run root.
    """
    try:
        a = os.path.realpath(inner)
        b = os.path.realpath(outer)
    except OSError:
        return None
    current = a
    while True:
        try:
            if os.path.samefile(current, b):
                return True
        except OSError:
            return None
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


def _paths_are_same(a, b):
    """True if both paths name the same file. None if unresolvable."""
    try:
        return os.path.samefile(os.path.realpath(a), os.path.realpath(b))
    except OSError:
        return None


def _is_own_worktree_root(cwd):
    """True when cwd is the toplevel of its worktree. None if git/path failed."""
    top = git_toplevel(cwd)
    if top is None:
        return None
    return _paths_are_same(top, cwd)


def _tracked_in_superproject(run_root, path):
    """True if run_root tracks path; False if not; None if git/path failed.

    ``ls-files --error-unmatch`` exits non-zero when the path is untracked
    (including a linked worktree directory). That intentional failure is
    False, not an error. Timeout/OSError is None.
    """
    try:
        root = os.path.realpath(run_root)
        target = os.path.realpath(path)
        rel = os.path.relpath(target, root)
    except OSError:
        return None
    if rel == "." or rel.startswith("..") or os.path.isabs(rel):
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", root, "ls-files", "--error-unmatch", "--", rel],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.returncode == 0


# Guard outcomes for a writing seat cwd against run_root.
_GUARD_ACCEPT = "accept"
_GUARD_UNDER_REVIEW = "under_review"
_GUARD_GIT_FAILED = "git_failed"


def _cwd_guard_verdict(cwd, run_root):
    """Classify cwd relative to the tree under review.

    Rule (does not inspect directory contents):

    1. Not under run_root -> accept (sibling worktree layout).
    2. Is run_root itself -> under_review.
    3. Under run_root -> accept only if cwd is its own worktree root AND
       the superproject does not track that path (linked worktree). A
       submodule is a tracked gitlink and is refused; a plain subdirectory
       is not its own toplevel and is refused.
    4. Unresolvable path or git failure -> git_failed (fail closed).
    """
    under = _path_is_under(cwd, run_root)
    if under is None:
        return _GUARD_GIT_FAILED
    if not under:
        return _GUARD_ACCEPT
    same = _paths_are_same(cwd, run_root)
    if same is None:
        return _GUARD_GIT_FAILED
    if same:
        return _GUARD_UNDER_REVIEW
    own = _is_own_worktree_root(cwd)
    if own is None:
        return _GUARD_GIT_FAILED
    tracked = _tracked_in_superproject(run_root, cwd)
    if tracked is None:
        return _GUARD_GIT_FAILED
    if own and not tracked:
        return _GUARD_ACCEPT
    return _GUARD_UNDER_REVIEW


def _cwd_is_tree_under_review(cwd, run_root):
    """True when the writing-seat cwd must be refused (compat helper)."""
    return _cwd_guard_verdict(cwd, run_root) != _GUARD_ACCEPT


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
    cwd is the run root, or a directory inside it that is not an untracked
    linked worktree root, is refused. A sibling worktree outside run_root
    stays accepted. Unresolvable paths and git failures are refused with an
    explicit git-failed message: the guard fails closed.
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
            inside = is_git_repo(cwd)
            if inside is None:
                errors.append(
                    f"seat {seat.id!r}: git failed while checking cwd "
                    f"{cwd!r}; refusing"
                )
                continue
            if not inside:
                errors.append(
                    f"seat {seat.id!r}: cwd {cwd!r} is not a git worktree"
                )
                continue
            if run_root is not None:
                verdict = _cwd_guard_verdict(cwd, run_root)
                if verdict == _GUARD_UNDER_REVIEW:
                    errors.append(
                        f"seat {seat.id!r}: cwd {cwd!r} is the tree under "
                        f"review; cut a worktree and pass that instead"
                    )
                    continue
                if verdict == _GUARD_GIT_FAILED:
                    errors.append(
                        f"seat {seat.id!r}: git failed while checking cwd "
                        f"{cwd!r} against the tree under review; refusing"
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
        chosen = validate(args.picks, seats, is_git_repo(args.cwd) is True)
    except PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps([s.__dict__ for s in chosen], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
