#!/usr/bin/env python3
"""The steps of an adoption the Supervisor runs (docs/specs/farm-rebuild.md item 3,
docs/specs/keep-investigate.md items 1, 8 and 14).

A review that found nothing in the investigation's Spec, or `checking` for a Spec
the last completed review found nothing in, hands the Supervisor one adoption
request (docs/specs/auto-adopt.md item 3); the Supervisor then runs these
commands, one step each, in the repository's main checkout, and `open_lane.py`
after them:

  check        refuse an adoption whose idea row is already admitted (exit 3,
               the reason on standard output); otherwise land the Spec's
               narrow-path items on main (`narrow_path.py`,
               docs/specs/narrow-path.md item 2): each item's script run on a
               copy of the selected main's files, one commit per item on the
               branch `narrow/NAME`, the common check run on them in a
               detached worktree, and the branch merged through
               `merge_branch` of `scripts/land_records.py`, so that the
               steps after it go on from a main that holds the items; a
               landing refused, before or after its branch left the step,
               is exit 3 naming why
  worktree     make the branch `investigate/NAME` and the worktree
               `investigate-NAME` beside the main checkout from the selected
               main, and write the investigation's draft there as
               `docs/specs/NAME.md`; for an investigation that has a worktree
               from its start, merge the selected main into its branch
               (`merge` is its earlier name, which a step already held uses)
  admit        admit on that branch with `todo_v3.py admit` the investigation's
               Spec, which rests on the review that found nothing in it; a refused admit (a failed leak
               scan among its refusals) admits nothing and is exit 3 with
               admit's whole output on standard output; an admit that crashes
               (an uncaught exception) or ends otherwise is a failed step,
               exit 1 with that output
  contract     choose the lane's name and write its contract in the main checkout,
               which `open_lane.py` commits on the lane branch

A refusal removes the worktree and branch this adoption made; a failed step
keeps them for its retry. The investigation agent's tab stays open: it is the
lane's kept agent.

Usage: adopt.py COMMAND --repo ROOT --investigation NAME

`--words TEXT` is still taken, from a Supervisor that runs from before
docs/specs/auto-adopt.md or a step held from before, and does nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))
import investigate as I  # noqa: E402
import narrow_path  # noqa: E402
import investigation_states as S  # noqa: E402
import records  # noqa: E402
import todo_v3 as V  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402

EXIT_REFUSED = 3


class AdoptionRefused(ValueError):
    """An adoption the request names is refused; it admits nothing."""


class StepFailed(RuntimeError):
    """A step that failed without refusing; the Supervisor escalates it (item 3)."""


def status_of(root: Path, name: str) -> dict:
    return I.read_json(I.run_path(root, name) / "status.json")


def record(root: Path, name: str, **changes) -> None:
    """Change the investigation's status.json; a value of None removes the key."""
    directory = I.run_path(root, name)
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        for key, value in changes.items():
            if value is None:
                status.pop(key, None)
            else:
                status[key] = value
        I.write_json(directory / "status.json", status)


def branch_exists(root: Path, branch: str) -> bool:
    return not subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=root,
                              stdin=subprocess.DEVNULL).returncode


def remove_made(root: Path, name: str) -> None:
    """Remove the worktree and branch this adoption made; an investigation that
    had a worktree from its start keeps it."""
    status = status_of(root, name)
    if not status.get("draft") or not status.get("worktree"):
        return
    worktree = I.worktree_of(status)
    if worktree.exists():
        I.git(root, "worktree", "remove", "--force", str(worktree))
    if branch_exists(root, status["branch"]):
        I.git(root, "branch", "--quiet", "-D", status["branch"])
    record(root, name, worktree=None, branch=None, copied_sha256=None)


def check(root: Path, name: str) -> None:
    status = status_of(root, name)
    idea_row = status["idea_row"]
    tree = I.worktree_of(status) if status.get("worktree") else None
    # The idea row's newest state in the main checkout and the adoption's
    # worktree together (docs/specs/idea-flex.md item 7).
    rows = records.current_rows(root, *([tree] if tree and tree.is_dir() else []))
    held = {row["id"]: row for row in rows}
    row = held.get(idea_row, {})
    if row.get("status") == "dropped" and row.get("spec") is None:
        raise AdoptionRefused(V.not_idea(rows, idea_row))
    if row.get("status") != "idea":
        raise AdoptionRefused(f"{idea_row} is already admitted on investigate/{name}: "
                              f"{held.get(idea_row, {}).get('status')}")
    try:
        landed = narrow_path.land(root, name, status)
    except narrow_path.Refused as exc:
        raise AdoptionRefused(f"the narrow-path items of {name} did not land: {exc}") from exc
    if landed:
        print(json.dumps({"narrow_path": landed}, ensure_ascii=False))


def make_worktree(root: Path, name: str) -> None:
    status = status_of(root, name)
    main = I.selected_main(root)
    if not status.get("draft"):
        I.git(I.worktree_of(status), "merge", "--quiet", "--no-edit", main)
        return
    branch, worktree = f"investigate/{name}", root.parent / f"investigate-{name}"
    if not status.get("worktree"):
        if branch_exists(root, branch):
            raise AdoptionRefused(f"branch {branch} already exists")
        if worktree.exists() or worktree.is_symlink():
            raise AdoptionRefused(f"{worktree} already exists")
        # Recorded first, so a step run again knows them as its own.
        record(root, name, branch=branch, worktree=str(worktree))
    if not worktree.exists():
        if branch_exists(root, branch):
            I.git(root, "worktree", "add", "--quiet", str(worktree), branch)
        else:
            I.git(root, "worktree", "add", "--quiet", "--no-track", "-b", branch, str(worktree), main)
    status = status_of(root, name)
    draft = S.spec_file(root, name, status).read_bytes()
    target = I.spec_path(worktree, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(S.review_text(root, name, status))
    record(root, name, copied_sha256=hashlib.sha256(draft).hexdigest())


def admit(root: Path, name: str) -> dict:
    status = status_of(root, name)
    worktree = I.worktree_of(status)
    result = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "admit", "--root", str(worktree),
                             "--investigation", name, "--row", status["idea_row"]],
                            cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        # Whole, not a tail: a refused leak scan's hits head the scanner's
        # report, which admit leaves on its output (docs/specs/email-version.md).
        output = f"todo_v3.py admit exited {result.returncode}: {(result.stdout + result.stderr).strip()}"
        # A refusal is an error admit reports itself (exit 1, no traceback), after
        # which it has taken back what it wrote, so the adoption admits nothing;
        # a crash may leave its records, so it stays a failed step (item 3).
        if result.returncode != 1 or "Traceback (most recent call last):" in result.stderr:
            raise StepFailed(output)
        raise AdoptionRefused(output)
    return json.loads(result.stdout.strip().splitlines()[-1])


def contract(root: Path, name: str) -> dict:
    status = status_of(root, name)
    worktree = I.worktree_of(status)
    row = next(r for r in V.record_rows(worktree) if r["id"] == status["idea_row"])
    used = {r["lane"] for r in V.lane_records(root)}
    last = row["id"].rsplit("-", 1)[-1]
    # A random id gives its first 8 digits; one made from the clock, its time.
    stem, number = last[:8] if len(last) == 32 else last, 1
    while f"{stem}-{number}" in used:
        number += 1
    lane = f"{stem}-{number}"
    # Written in the main checkout and left uncommitted there, under
    # `_dev/farm/records/` in a configured repository, which git ignores;
    # open_lane.py commits it on the lane branch.
    written = V.records.target(root, f"contracts/{lane}.toml")
    with V.queue_lock(root):
        V.atomic_write(written, V.contract_for(worktree, row["id"], lane))
    return {"lane": lane, "contract": f"contracts/{lane}.toml", "row": row["id"], "worktree": str(worktree)}


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "worktree", "merge", "admit", "contract"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--investigation", required=True)
    # What a Supervisor from before docs/specs/auto-adopt.md, or a step held
    # from before, still gives; neither is used.
    parser.add_argument("--words", help=argparse.SUPPRESS)
    parser.add_argument("--args", default="", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = records.main_checkout(args.repo.resolve()).resolve()
    name = args.investigation
    try:
        if args.command == "check":
            check(root, name)
            return 0
        if args.command in ("worktree", "merge"):
            make_worktree(root, name)
            return 0
        if args.command == "admit":
            result = admit(root, name)
        else:
            result = contract(root, name)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except AdoptionRefused as exc:
        remove_made(root, name)
        print(str(exc))
        return EXIT_REFUSED
    except StepFailed as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
