#!/usr/bin/env python3
"""The steps of an adoption the Supervisor runs (docs/specs/farm-rebuild.md item 3).

`scripts/investigate.py adopt` hands the Supervisor one adoption request; the
Supervisor then runs these commands, one step each, in the repository's main
checkout, and `open_lane.py` after them:

  check        read the selected main and refuse an adoption whose idea row
               depends on rows not done there, or whose idea row `investigate/NAME`
               already holds as admitted (exit 3, the reason on standard output;
               a main that cannot be read is a failed step, exit 1)
  merge        merge the selected main into `investigate/NAME`
  admit        admit the bare-checked Spec on that branch with `todo_v3.py admit`,
               giving the owner's `/adopt` arguments as typed; a refused admit
               (a failed leak scan among its refusals) admits nothing and is
               exit 3 with admit's whole output on standard output; an admit
               that crashes (an uncaught exception) or ends otherwise is a
               failed step, exit 1 with that output
  close-tab    close the investigation agent's tab (a tab already gone is
               `already_gone`, exit 0)
  contract     choose the lane's name and write its contract in the main checkout,
               which `open_lane.py` commits on the lane branch

Usage: adopt.py COMMAND --repo ROOT --investigation NAME [--args TEXT]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import investigate as I  # noqa: E402
import records  # noqa: E402
import todo_v3 as V  # noqa: E402

EXIT_REFUSED = 3


class AdoptionRefused(ValueError):
    """An adoption the request names is refused; it admits nothing."""


class StepFailed(RuntimeError):
    """A step that failed without refusing; the Supervisor escalates it (item 3)."""


def rows_at(root: Path, commit: str) -> list[dict]:
    """Every row as its latest state record at `commit` holds it, in order of id."""
    listing = V.git(root, "ls-tree", "-r", "-z", commit, "--", records.ROWS).stdout.decode()
    entries = [line.split("\t", 1) for line in listing.split("\0") if line]
    latest: dict[str, tuple[str, dict]] = {}
    for meta, path in sorted(entries, key=lambda e: Path(e[1]).stem):
        blob = meta.split()[2]
        record = json.loads(V.git(root, "cat-file", "blob", blob).stdout.decode())
        latest[record["id"]] = (Path(path).stem, record)
    return [record for _, record in latest.values()]


def check(root: Path, name: str) -> None:
    status = I.read_json(I.run_path(root, name) / "status.json")
    idea_row = status["idea_row"]
    main = I.selected_main(root)
    rows = {row["id"]: row for row in rows_at(root, main)}
    unfinished = [d for d in rows[idea_row]["depends_on"] if rows[d]["status"] != "done"]
    if unfinished:
        raise AdoptionRefused(f"{idea_row} depends on rows not done on main: {', '.join(unfinished)};"
                              f" /adopt {name} again once they are done")
    held = {row["id"]: row for row in records.current_rows(I.worktree_of(status))}
    if held.get(idea_row, {}).get("status") != "idea":
        raise AdoptionRefused(f"{idea_row} is already admitted on investigate/{name}: "
                              f"{held.get(idea_row, {}).get('status')}")


def merge(root: Path, name: str) -> None:
    status = I.read_json(I.run_path(root, name) / "status.json")
    I.git(I.worktree_of(status), "merge", "--quiet", "--no-edit", I.selected_main(root))


def admit(root: Path, name: str, text: str) -> dict:
    status = I.read_json(I.run_path(root, name) / "status.json")
    worktree = I.worktree_of(status)
    result = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "admit", "--root", str(worktree),
                             "--investigation", name, "--adopt-args", text, "--row", status["idea_row"]],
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


def close_tab(root: Path, name: str) -> dict:
    status = I.read_json(I.run_path(root, name) / "status.json")
    ledger = status.get("herdr", {}).get("ledger")
    closed = I.herdr_call("cleanup.py", ["--created-file", ledger], root)["closed"] if ledger else []
    return {"closed": closed}


def contract(root: Path, name: str) -> dict:
    status = I.read_json(I.run_path(root, name) / "status.json")
    worktree = I.worktree_of(status)
    row = next(r for r in V.record_rows(worktree) if r["id"] == status["idea_row"])
    used = {r["lane"] for r in V.lane_records(root)}
    stem, number = row["id"].rsplit("-", 1)[-1], 1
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
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "merge", "admit", "close-tab", "contract"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--investigation", required=True)
    parser.add_argument("--args", default="", help="the owner's /adopt arguments as typed")
    args = parser.parse_args(argv)
    root = records.main_checkout(args.repo.resolve()).resolve()
    try:
        if args.command == "check":
            check(root, args.investigation)
            return 0
        if args.command == "merge":
            merge(root, args.investigation)
            return 0
        result = (admit(root, args.investigation, args.args) if args.command == "admit"
                  else close_tab(root, args.investigation) if args.command == "close-tab"
                  else contract(root, args.investigation))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except AdoptionRefused as exc:
        print(str(exc))
        return EXIT_REFUSED
    except StepFailed as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
