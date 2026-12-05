#!/usr/bin/env python3
"""The Supervisor's reads of a lane's PR and its main follow (docs/specs/farm-rebuild.md item 7).

  read-pr --lane LANE [--judged COMMIT]
      read the lane's PR on its hosting service; the line printed is
      {"state": ..., "number": N}. The farm asked for the merge of the PR in its
      landing step; this read only tells whether the service has finished it.
      --judged is accepted and ignored: a Supervisor started before
      docs/specs/automerge.md still passes it.
  follow-main --lane LANE
      `integrate.follow_remote` for the lane, under `integrate.py`'s integration
      lock: local main to the hosted main, the lane's LANDED item, the lane's
      close and the removal of the material of every row the commits brought in
      ended. A row whose material was not removed is a line
      `row-material: ROW: not removed` on standard output and exit 6.

Each call to the hosting service's API is made once, with the 60-second limit
`integrate.py` gives it. A failed call is a failed step.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXIT_BUSY = 4
EXIT_UNCLOSED = 6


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


def follow_main(repo: Path, lane: str) -> int:
    integrate = load_integrate()
    config = integrate.repo_policy().settings(repo, required=True)
    with integrate.integration_lock(repo) as holder:
        if holder is not None:
            return EXIT_BUSY
        problems = integrate.follow_remote(repo, config, also=[lane])
    if problems:
        print(f"follow: {lane} was not finished:", file=sys.stderr)
        for line in problems:
            print(f"  {line}", file=sys.stderr)
        return EXIT_UNCLOSED
    print(f"follow: {lane} merged; local main carries it and the lane is removed")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("read-pr", "follow-main"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--judged")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    if args.command == "read-pr":
        print(json.dumps(read_pr(repo, args.lane)))
        return 0
    return follow_main(repo, args.lane)


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
