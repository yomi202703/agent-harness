#!/usr/bin/env python3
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
import investigate as I
import narrow_path
import investigation_states as S
import records
import todo_v3 as V
from one_line_parser import OneLineParser

EXIT_REFUSED = 3


class AdoptionRefused(ValueError):
    pass


class StepFailed(RuntimeError):
    pass


def status_of(root: Path, name: str) -> dict:
    return I.read_json(I.run_path(root, name) / "status.json")


def record(root: Path, name: str, **changes) -> None:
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
    target.write_bytes(S.prepared_text(root, name, status))
    record(root, name, copied_sha256=hashlib.sha256(draft).hexdigest())


def admit(root: Path, name: str) -> dict:
    status = status_of(root, name)
    worktree = I.worktree_of(status)
    result = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "admit", "--root", str(worktree),
                             "--investigation", name, "--row", status["idea_row"]],
                            cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        output = f"todo_v3.py admit exited {result.returncode}: {(result.stdout + result.stderr).strip()}"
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
    stem, number = last[:8] if len(last) == 32 else last, 1
    while f"{stem}-{number}" in used:
        number += 1
    lane = f"{stem}-{number}"
    written = V.records.target(root, f"contracts/{lane}.toml")
    with V.queue_lock(root):
        V.atomic_write(written, V.contract_for(worktree, row["id"], lane))
    return {"lane": lane, "contract": f"contracts/{lane}.toml", "row": row["id"], "worktree": str(worktree)}


def main(argv=None) -> int:
    parser = OneLineParser()
    parser.add_argument("command", choices=("check", "worktree", "merge", "admit", "contract"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--investigation", required=True)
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
