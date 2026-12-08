#!/usr/bin/env python3
"""The Supervisor's reads of a lane's PR and its main follow (docs/specs/farm-rebuild.md item 7),
and the check of what a landing left behind (docs/specs/landing-guard.md item 3).

  read-pr --lane LANE [--judged COMMIT]
      read the lane's PR on its hosting service; the line printed is
      {"state": ..., "number": N}. The farm asked for the merge of the PR in its
      landing step; this read only tells whether the service has finished it.
      --judged is accepted and ignored: a Supervisor started before
      docs/specs/automerge.md still passes it.
  follow-main [--lane LANE]
      `integrate.follow_remote`, under `integrate.py`'s integration lock: local
      main to the hosted main, the LANDED item of each lane whose close came
      in, the close of those lanes and of LANE when given, and the removal of
      the material of every row the commits brought in ended. A row whose
      material was not removed is a line `row-material: ROW: not removed` on
      standard output and exit 6. Without --lane it follows with no lane of
      its own (docs/specs/landing-guard.md item 6). After the follow, under the
      same lock, it runs `check` and prints its lines after its own; a finding
      does not change the exit status (item 4).
  check
      read what a landing on main left behind and print one line, starting
      `finding: `, for each of these that holds: local main is not the
      selected main (hosted); the followed commit is missing or is not local
      main; a lane whose close record local main holds still has its worktree,
      `lane/` branch, remote branch (hosted), PR journal or state file; a row
      has a leftover record; branches on the remote other than the main branch
      point at commits the selected main holds (hosted). It fetches the
      selected main as the follow does and changes nothing else. Exit 0 when
      it prints nothing, 1 when it prints a line, 8 when the selected main
      cannot be read.

Each call to the hosting service's API is made once, with the 60-second limit
`integrate.py` gives it. A failed call is a failed step.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

HERE = Path(__file__).resolve().parent
EXIT_BUSY = 4
EXIT_UNCLOSED = 6
EXIT_FINDINGS = 1
EXIT_FETCH = 8
# Every line `check` prints starts with this; the Supervisor reads them by it.
FINDING = "finding: "
LEFTOVER = Path("_dev/farm/controller/leftover")
CONTROLLER = Path("_dev/farm/controller")


def load_integrate():
    spec = importlib.util.spec_from_file_location("follow_integrate", HERE / "integrate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def read_pr(repo: Path, lane: str) -> dict:
    integrate = load_integrate()
    config = integrate.repo_policy().settings(repo, required=True)
    journal = json.loads(integrate.pr_journal(repo, lane).read_text())
    pr = integrate.hosting(repo, config).read_pr(journal["number"])
    return dict(state=pr["state"], number=journal["number"])


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(("git", "-C", str(repo), *args), capture_output=True, text=True)


def _records_in(repo: Path, rev: str, directory: str) -> list[dict]:
    """The JSON records under DIRECTORY in the tree of REV."""
    names = [n for n in _git(repo, "ls-tree", "-r", "--name-only", rev, "--", directory).stdout.splitlines()
             if n.endswith(".json")]
    if not names:
        return []
    done = subprocess.run(("git", "-C", str(repo), "cat-file", "--batch"),
                          input="".join(f"{rev}:{name}\n" for name in names).encode(), capture_output=True)
    out, offset, found = done.stdout, 0, []
    for _ in names:
        end = out.index(b"\n", offset)
        header = out[offset:end].split()
        if len(header) != 3:
            offset = end + 1
            continue
        size = int(header[2])
        try:
            record = json.loads(out[end + 1:end + 1 + size])
            if isinstance(record, dict):
                found.append(record)
        except ValueError:
            pass
        offset = end + size + 2
    return found


def findings(repo: Path, integrate) -> list[str]:
    """The lines of the check (docs/specs/landing-guard.md item 3). Raises
    `integrate.FetchFailed` when the selected main cannot be read."""
    config = integrate.repo_policy().settings(repo, required=True)
    home = integrate._records().main_checkout(Path(repo)).resolve()
    main = integrate.fetch_main(home, config)
    hosted = config["service"] != "local"
    heads = {}
    if hosted:
        try:
            heads = integrate.remote_heads(home, config["remote"])
        except ValueError as exc:
            raise integrate.FetchFailed(f"follow: cannot read the branches on {config['remote']}: {exc}") from exc
    lines = []
    local_ref = f"refs/heads/{config['main_branch']}"
    local = _git(home, "rev-parse", "--verify", "-q", f"{local_ref}^{{commit}}").stdout.strip()
    if hosted and local != main:
        if not local:
            lines.append(f"local main {config['main_branch']} is missing; the selected main is {main[:12]}")
        else:
            ahead = int(_git(home, "rev-list", "--count", f"{main}..{local}").stdout.strip() or 0)
            behind = int(_git(home, "rev-list", "--count", f"{local}..{main}").stdout.strip() or 0)
            how = " and ".join(part for part in (f"behind it by {behind}" if behind else "",
                                                  f"ahead of it by {ahead}" if ahead else "") if part)
            lines.append(f"local main {local[:12]} is not the selected main {main[:12]}: it is {how}")
    followed = integrate.followed_base(home)
    if not followed:
        lines.append(f"the followed commit is missing: {integrate.MAIN_FOLLOWED} names no commit")
    elif followed != local:
        lines.append(f"the followed commit {followed[:12]} is not local main {local[:12] or '(missing)'}")
    lines += left_lanes(integrate, home, config, local, heads)
    leftover = home / LEFTOVER
    if leftover.is_dir():
        for path in sorted(leftover.glob("*.json")):
            if path.name.startswith("."):
                continue
            try:
                row = json.loads(path.read_text(encoding="utf-8")).get("row") or path.stem
            except (OSError, ValueError, AttributeError):
                row = path.stem
            lines.append(f"row {row} has a leftover record: {path}")
    if hosted:
        others = {branch: commit for branch, commit in heads.items() if branch != config["main_branch"]}
        merged = integrate.held_by(home, main, others)
        if merged:
            counts = Counter(branch.split("/", 1)[0] for branch in merged)
            listed = ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))
            lines.append(f"{len(merged)} branches on {config['remote']} other than {config['main_branch']} "
                         f"point at commits the selected main holds: {listed}")
    return [FINDING + line for line in lines]


def left_lanes(integrate, home: Path, config: dict, local: str, heads: dict) -> list[str]:
    """One line per lane whose close record local main holds and that still has its material."""
    if not local:
        return []
    records = integrate._records()
    closed = {r.get("lane") for r in _records_in(home, local, records.LANES_CLOSED) if isinstance(r.get("lane"), str)}
    if not closed:
        return []
    worktrees = {}
    for record in _records_in(home, local, records.LANES_OPENED):
        if record.get("lane") in closed and record.get("worktree"):
            worktrees[record["lane"]] = Path(os.path.expanduser(str(record["worktree"])))
    branches = set(_git(home, "for-each-ref", "--format=%(refname)", "refs/heads/lane/").stdout.split())
    common = integrate.repo_policy().common_dir(home)
    hosted = config["service"] != "local"
    lines = []
    for lane in sorted(closed):
        if not integrate.re_lane(lane):
            continue
        left = []
        worktree = worktrees.get(lane)
        if worktree is not None and worktree.exists():
            left.append(f"its worktree {worktree}")
        if f"refs/heads/lane/{lane}" in branches:
            left.append(f"its branch lane/{lane}")
        if hosted and f"lane/{lane}" in heads:
            left.append(f"its branch lane/{lane} on {config['remote']}")
        journal = common / "agent-harness-pr" / f"{lane}.json"
        if journal.exists():
            left.append(f"its PR journal {journal}")
        state = home / CONTROLLER / f"{lane}.json"
        if state.exists():
            left.append(f"its state file {state}")
        if left:
            lines.append(f"lane {lane} is closed on local main and still has " + ", ".join(left))
    return lines


def check(repo: Path) -> int:
    integrate = load_integrate()
    try:
        lines = findings(repo, integrate)
    except integrate.FetchFailed as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_FETCH
    for line in lines:
        print(line)
    return EXIT_FINDINGS if lines else 0


def follow_main(repo: Path, lane: str | None) -> int:
    integrate = load_integrate()
    config = integrate.repo_policy().settings(repo, required=True)
    with integrate.integration_lock(repo) as holder:
        if holder is not None:
            return EXIT_BUSY
        problems = integrate.follow_remote(repo, config, also=[lane] if lane else [])
        report(lane, problems)
        # The check of item 3, after the follow under the same lock; its lines
        # come after the follow's own, whatever the follow met (item 4).
        try:
            lines = findings(repo, integrate)
        except (integrate.FetchFailed, ValueError, OSError) as exc:
            lines = []
            print(f"follow: the check did not run: {exc}", file=sys.stderr)
        for line in lines:
            print(line, flush=True)
    return EXIT_UNCLOSED if problems else 0


def report(lane: str | None, problems: list[str]) -> None:
    what = f"{lane}" if lane else "main"
    if problems:
        print(f"follow: {what} was not finished:", file=sys.stderr)
        for line in problems:
            print(f"  {line}", file=sys.stderr)
        return
    if lane:
        print(f"follow: {lane} merged; local main carries it and the lane is removed", flush=True)
    else:
        print("follow: local main follows the selected main", flush=True)


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("read-pr", "follow-main", "check"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--lane")
    parser.add_argument("--judged")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    if args.command == "read-pr":
        if not args.lane:
            parser.error("read-pr needs --lane")
        print(json.dumps(read_pr(repo, args.lane)))
        return 0
    if args.command == "check":
        return check(repo)
    return follow_main(repo, args.lane)


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
