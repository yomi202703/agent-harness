#!/usr/bin/env python3
"""Land a session branch that carries only records, without the owner's merge.

An idea row is the session's record of a topic. The session opens and
merges records PRs through the configured route
(d-ah-20261115-025426). GitHub and Bitbucket merge on the remote, then local
main follows it. Local Git records the PR in the repository and merges it
into local main. Once a review finds nothing in an investigation's Spec, the
Supervisor admits the Spec and row on the adoption's branch. The lane PR carries that admission to main.
`todo_v3.py idea`, `new_decision.py` writing a decision or failure record, and
`todo_v3.py discard` writing a discard record, which it writes only on the
owner's word that the failures it names are not worth investigating
(docs/specs/october-failures.md item 2), run in a checkout whose HEAD is main
or detached, commit the record on a new branch of their own and land it from
there; `todo_v3.py merge`, `split` and `reopen` do so from whatever checkout
they are given (docs/specs/idea-flex.md item 7);
`records.py carry` lands the stored records it carries the same way
(docs/specs/hands-off.md items 5-7). An `investigate/` or `lane/` branch is
refused: it lands through the farm's lane PR. A branch whose diff against
that main touches any path outside the record directories is left for the
owner's merge, as every other PR is, except a finished lane's PR, which the farm
merges (`harness/farm/integrate.py`), the PR
`scripts/setup_repo.py` opens of the setup files it writes, which setup merges
itself through `merge_branch` here (docs/specs/setup.md item 3), and the PR of
an investigation's branch `narrow/NAME`, which `harness/farm/adopt.py check`
merges through `merge_branch` here, landing the narrow-path items of the Spec
it adopts (docs/specs/narrow-path.md item 2).

  scripts/land_records.py [--root WORKTREE]

Prints one JSON object: {"landed": true, "number": N, "url": ...} or
{"landed": false, "reason": ...}; a merge that was asked for and not seen to
finish also names the PR's "number" and "url", and no follow of main runs
(docs/specs/landing-guard.md item 10).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import records  # noqa: E402
import repo_policy  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402

# Record directories accepted by this route, including stored records that
# `records.py carry` brings in (docs/specs/hands-off.md item 7).
RECORD_PREFIXES = ("docs/rows/", "docs/decisions/", "docs/specs/", "docs/failures/", "docs/lanes/",
                   "docs/human-input/", "contracts/")
# An investigation's admission and a lane's work reach main only through the
# farm's reviewed lane PR, even when every path they change is a record.
LANDED_BY_LANE = ("investigate/", "lane/")


def _integrate():
    spec = importlib.util.spec_from_file_location("integrate", HERE.parent / "harness/farm/integrate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("integrate", module)
    spec.loader.exec_module(module)
    return sys.modules["integrate"]


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def records_body(subjects: str, local: bool) -> str:
    """A records PR's body under the three headings every PR carries (pr-format)."""
    check = ("Git trial-merged the records branch with local main." if local
             else "`repo_policy.publication_scan` ran the leak scan on what was pushed.")
    return (f"## What\n\nRecords only ({', '.join(RECORD_PREFIXES)}), landed by `scripts/land_records.py` "
            "without the owner's merge. An idea row is the session's record of a topic. "
            "Admission follows a review that finds nothing in the investigation's Spec. The script that writes or carries a record commits it. "
            "The owner's word authorizes each discard of failures.\n\n"
            f"{subjects}\n\n"
            f"## Check\n\n{check}\n\n"
            "## Left out\n\nNothing is left out.\n")


def land(root: Path) -> dict:
    config = repo_policy.settings(root, required=True)
    local = config["service"] == "local"
    if not local:
        url = git(root, "remote", "get-url", config["remote"])
        if not repo_policy.names_repository(config, url):
            return dict(landed=False, reason=f"{config['remote']} is not {config['repository']} on {config['service']}")
    branch = git(root, "symbolic-ref", "-q", "--short", "HEAD")
    if "refs/heads/" + branch == repo_policy.main_ref(root):
        return dict(landed=False, reason="the checkout is on main; records land from a session branch")
    if branch.startswith(LANDED_BY_LANE):
        return dict(landed=False, reason=f"{branch} reaches main through its reviewed lane PR")
    integrate = _integrate()
    base = integrate.fetch_main(root, config)
    paths = [p for p in git(root, "diff", "--name-only", f"{base}...HEAD").splitlines() if p]
    if not paths:
        return dict(landed=False, reason="selected main already holds this branch")
    others = [p for p in paths if not p.startswith(RECORD_PREFIXES)]
    if others:
        return dict(landed=False, reason="the branch touches paths other than records; the owner merges its PR",
                    paths=others)
    head = git(root, "rev-parse", "HEAD")
    try:
        pr = merge_branch(root, config, branch, head, f"Land records from {branch}",
                          records_body(git(root, "log", "--format=- %s", f"{base}..{head}"), local))
    except NotMerged as exc:
        # No follow: main may not hold the records yet (docs/specs/landing-guard.md item 10).
        return dict(landed=False, reason=f"landing failed: {exc}", number=exc.number, url=exc.url)
    main = records.main_checkout(root)
    problems = integrate.follow_remote(main, config)
    return dict(landed=True, number=pr["number"], url=pr["url"],
                **({"main_not_followed": problems} if problems else {}))


def merge_branch(root: Path, config: dict, branch: str, head: str, title: str, body: str, *,
                 before_leaving=None, left=None) -> dict:
    """Open or reuse the branch's PR and merge it through the configured route,
    returning only once the PR has merged; otherwise it raises `NotMerged`,
    naming the PR's number and URL and why (docs/specs/landing-guard.md
    item 10).

    `before_leaving`, when given, is called just before the branch leaves the
    caller: before the push, or on the local service before its PR is opened;
    what it raises stops the landing there. `left` is called once it has left
    (docs/specs/narrow-path.md item 2)."""
    integrate = _integrate()
    host = integrate.hosting(root, config)
    if config["service"] == "local":
        if before_leaving:
            before_leaving()
        pr = host.open_pr(branch, title, body, head=head)
        if left:
            left()
        host.merge_pr(pr["number"], head)
        merged(integrate, host, pr, None)
        return host.read_pr(pr["number"])
    # The scan reads what is pushed and the title and body sent to the host;
    # a hit stops the script before the push and before any host call.
    repo_policy.publication_scan(root, [head])
    repo_policy.scan_text(root, f"{title}\n\n{body}")
    if before_leaving:
        before_leaving()
    # The remote's `pushurl` is cleared for this one command: a plain push of
    # a repository `setup_repo.py` set up fails (docs/specs/git-hooks.md item 4).
    subprocess.run(["git", "-C", str(root), "-c", f"remote.{config['remote']}.pushurl=", "push", "-q",
                    config["remote"], f"{head}:refs/heads/{branch}"], check=True)
    if left:
        left()
    prs = host.open_prs(branch)
    pr = prs[0] if prs else host.open_pr(branch, title, body)
    # GitHub may still be computing mergeability right after the push.
    link = integrate.merge_retrying(config["service"], lambda: host.merge_pr(pr["number"], head))
    merged(integrate, host, pr, link)
    return pr


class NotMerged(ValueError):
    """The merge asked for was not seen to finish."""

    def __init__(self, message, pr):
        super().__init__(message)
        self.number, self.url = pr["number"], pr["url"]


def merged(integrate, host, pr, link) -> None:
    """Wait for the merge of PR as `integrate.await_merge` reads it; raise
    `NotMerged` naming the PR unless it merged."""
    named = f"PR #{pr['number']} ({pr['url']})"
    try:
        state = integrate.await_merge(host, pr["number"], link)
    except integrate.MergeRefused as exc:
        raise NotMerged(f"{named} was not merged: {exc}", pr) from exc
    except (ValueError, OSError) as exc:
        raise NotMerged(f"{named}: the merge was not seen to finish, as the PR could not be read: {exc}", pr) from exc
    if state == "open":
        raise NotMerged(f"{named} was not merged: the merge has not finished", pr)
    if state != "merged":
        raise NotMerged(f"{named} was not merged: it is {state}", pr)


def land_quietly(root: Path) -> dict:
    """land(), with a failure reported in the result instead of raised: the
    records are committed either way, and the owner can merge the PR."""
    try:
        return land(root)
    except (subprocess.CalledProcessError, ValueError, OSError, SystemExit) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        return dict(landed=False, reason=f"landing failed: {str(detail).strip()[-400:]}")


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    result = land_quietly(args.root.resolve())
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["landed"] or "landing failed" not in result["reason"] else 1


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    sys.exit(main())
