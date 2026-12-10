#!/usr/bin/env python3
"""Land a lane through the PR route configured by `.agent-harness.json`.

Five checks, in order, and every failing one is printed rather than the first:
a report that stops at the first problem makes the caller run the gate once per
defect, which is how a gate becomes something people work around.

  a  the lane worktree is clean          nothing uncommitted is being claimed
  b  the contract still hashes to the    the anchor is the registry, written
     value recorded when the lane opened when the lane opened, not the file
  c  the diff touches no forbidden path
  e  the integration target is a commit  branch names move; commit ids do not
     object id
  f  every fix commit carries a test     the reproduction ships with the fix

Every judgement uses local main for local Git and freshly fetched main for
GitHub or Bitbucket. --check-only also trial-merges with that main the lane,
or, at the judged head, its PR's one commit (or the record commit whose merge
with main conflicted). A conflict sends the lane back:
the script takes main into the lane at the start of its next round, whose first
worker resolves it. A lane whose head main already
carries, or whose PR has merged at the judged head, has nothing left to land,
and --check-only says so and exits 0.

The lane's PR is one commit on the main it was judged against: its tree is
the lane's record commit merged with that main, its message the PR's title and
body (docs/specs/git-hooks.md item 2). The lane's own commits are neither
pushed nor merged. Run without --check-only, the farm merges the ready PR, local
or hosted (docs/specs/automerge.md item 2): a hosted one is trial-merged with a
freshly fetched main, and the service is asked to merge its one commit while the
repository's queue lock shows the row open and the lane not closed. After a
merge, hosted main
is synced and all routes clean up the lane from local main. With --outcome or
--note, rebuild the PR's record commit with the specified outcome.

Exit codes:
  0  ready (--check-only; also a lane that has already landed), or finished
  1  refused by the five checks, or the lane could not be finished or its
     outcome published, or the service refused the merge (a Bitbucket merge
     task read answered 400 or 409 while the PR stayed open)
  4  another landing holds the integration lock
  5  the lane conflicts with main; main is unchanged
  6  the PR is merged, but local main could not fast-forward or the lane's
     removal did not finish
  8  selected main could not be refreshed or read;
     no verdict was reached and nothing changed
  9  the lane's PR is not merged: the service took the merge and does not show
     it yet, or the PR is closed without a merge
 10  readiness checks for a local PR on a stale base could not finish
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

HERE = Path(__file__).resolve().parent


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"integrate: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    # Registered before exec: on 3.14 a dataclass whose annotations are lazy
    # (`from __future__ import annotations`) resolves them through sys.modules,
    # and a module loaded by path alone is not there yet.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(("git", "-C", str(repo)) + args,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(
            f"integrate: git {' '.join(args)} failed in {repo}: "
            f"{result.stderr.strip()}")
    return result.stdout


RECEIPT_ROOT = "_dev/farm/"


def _is_receipt_path(status_line: str) -> bool:
    """A `git status --porcelain` line pointing inside the receipt tree."""
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def commits_with_paths(repo: Path, base: str, head: str
                       ) -> list[tuple[str, str, list[str]]]:
    """(sha, subject, changed paths) for each commit in base..head."""
    out = []
    revs = git(repo, "rev-list", "--no-merges", f"{base}..{head}").split()
    for sha in revs:
        subject = git(repo, "log", "-1", "--format=%s", sha).strip()
        changed = git(repo, "show", "--name-only", "--format=", sha).split("\n")
        out.append((sha, subject, [p for p in changed if p]))
    return out


def lane_own_files(repo: Path, lane: str, entry) -> list[str]:
    """The lane's contract and open record file, as repository paths."""
    records = _records()
    home = records.main_checkout(repo)
    own = [entry.contract]
    found = records.lane_open_record(home, lane)
    if found is not None:
        own.append(records.repo_path(home, found))
    return own


def _blob(repo: Path, rev: str, path: str) -> str:
    """The object id of `path` at `rev`, or "" when it holds none."""
    return subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{rev}:{path}"),
                          capture_output=True, text=True).stdout.strip()


def own_file_issues(repo: Path, entry, head: str, own: list[str]) -> tuple[list[str], list[str]]:
    """(files left out of (c) and (f), issues): the lane's own files when the
    open commit on the lane branch added them, each one that differs at head
    from that commit an issue; nothing left out when no open commit exists."""
    added = git(repo, "log", "--format=%H", "--diff-filter=A",
                f"{entry.base_commit}..{head}", "--", own[-1]).split()
    if len(own) < 2 or not added:
        return [], []  # a lane opened before its files were committed on its branch
    opened = added[-1]
    issues = []
    for path in own:
        if _blob(repo, opened, path) != _blob(repo, head, path):
            issues.append(f"{path}: the lane's own file differs at {head[:12]} from what its open "
                          f"commit {opened[:12]} wrote")
    return own, issues


def admission_file_issues(repo: Path, entry, contract, head: str) -> tuple[list[str], list[str]]:
    """(files left out of (c) and (f), issues) for a branch lane: the row
    state record and decision unit its admission commit added are the
    admission's, judged as the open record is against that commit; its Spec
    is the Spec check's (docs/specs/branch-lanes.md item 4). The decision unit
    each amendment of the Spec added is judged the same way against its commit
    (docs/specs/keep-investigate.md item 7)."""
    files, issues = [], []
    admitted = getattr(entry, "admitted", "")
    for commit in _todo_v3().amendments(_records().main_checkout(Path(repo)), getattr(entry, "lane", "")):
        for path in _todo_v3().admission_files(repo, commit):
            if path == contract.spec:
                continue
            files.append(path)
            if _blob(repo, commit, path) != _blob(repo, head, path):
                issues.append(f"{path}: the amendment's file differs at {head[:12]} from what its commit "
                              f"{commit[:12]} wrote")
    if not admitted:
        return files, issues
    admission = [p for p in _todo_v3().admission_files(repo, admitted) if p != contract.spec]
    files += admission
    for path in admission:
        # A `.md` unit `migrate` turned into its `.json` file is unchanged
        # (docs/specs/decisions-json.md item 3).
        if migrated_unit(repo, admitted, head, path):
            continue
        if _blob(repo, admitted, path) != _blob(repo, head, path):
            issues.append(f"{path}: the admission's file differs at {head[:12]} from what its admission "
                          f"commit {admitted[:12]} wrote")
    return files, issues


def migrated_unit(repo: Path, admitted: str, head: str, path: str) -> bool:
    """Whether `path`, a `.md` decision unit the admission commit added, is
    held at `head` by the `.json` file of the same id that
    `new_decision.py migrate` makes of it (docs/specs/decisions-json.md
    item 3)."""
    pure = Path(path)
    if pure.suffix != ".md" or pure.parent.name != "units":
        return False
    def read(commit: str, name: str) -> str | None:
        done = subprocess.run(("git", "-C", str(repo), "show", f"{commit}:{name}"),
                              capture_output=True)
        return done.stdout.decode("utf-8") if not done.returncode else None
    then = read(admitted, path)
    now = read(head, pure.with_suffix(".json").as_posix())
    if then is None or now is None or _blob(repo, head, path):
        return False
    _records()
    import new_decision
    return now == new_decision.markdown_to_json_text(then, pure.stem)


def _records():
    scripts = str(HERE.parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import records
    return records


def _todo_v3():
    _records()
    import todo_v3
    return todo_v3


def gather_issues(repo: Path, lane: str, main: str
                  ) -> tuple[list[str], str | None]:
    """Return (issues, head commit). Head is None when it could not be resolved.

    `main` is the selected commit the caller judges against.
    """
    contract_mod = _load("contract")
    registry_mod = _load("registry")
    scope_mod = _load("scope")
    fixgate_mod = _load("fixgate")

    issues: list[str] = []
    registry_path = registry_mod.registry_path(repo)
    try:
        entry = registry_mod.find(registry_path, lane)
    except registry_mod.RegistryError as exc:
        return [f"registry: {exc}"], None

    # A closed lane is finished, and saying so first is the point. Check (b)
    # anchors the contract hash taken when the lane opened, and a closed lane's
    # contract may legitimately be edited afterwards -- d-ah-20261001-230202
    # did exactly that to doc-script-gate-1 while closing it. So without this,
    # an integration attempt against a closed lane is refused by the hash check
    # with the wrong reason: it reports a rewritten contract when the real
    # answer is that there is nothing left to integrate (d-ah-20261002-002654).
    if not entry.is_open:
        return [f"lane {lane} was closed at {entry.closed_at}; a closed lane "
                "has already landed and its contract may have been edited "
                "since, so there is nothing here to integrate"], None

    worktree = registry_mod.worktree_path(entry)
    if not (worktree / ".git").exists():
        return [f"worktree: {worktree} is not a git worktree"], None

    # (a) clean tree. Untracked files count: a file the lane never added is
    # work it is claiming without committing. The one exception is the receipt
    # directory this gate reads from ── it is written by running the acceptance
    # commands, so counting it would make the gate refuse its own evidence in
    # any repository that does not happen to ignore that path.
    # --untracked-files=all so an untracked directory is listed as its files:
    # collapsed to `?? _dev/`, the receipt tree cannot be told from a stray
    # source file sitting beside it.
    dirty = git(worktree, "status", "--porcelain", "--untracked-files=all").strip()
    for line in dirty.splitlines():
        if line.strip() and not _is_receipt_path(line):
            issues.append(f"(a) uncommitted: {line.strip()}")

    # (b) the contract still hashes to the anchored value
    contract_path = _records().locate(repo, entry.contract)
    try:
        actual = contract_mod.sha256_of(contract_path)
        contract = contract_mod.load(contract_path)
    except contract_mod.ContractError as exc:
        return issues + [f"(b) contract: {exc}"], None
    if actual != entry.contract_sha256:
        issues.append(
            f"(b) contract {entry.contract} hashes to {actual[:12]} but the "
            f"registry anchored {entry.contract_sha256[:12]} when the lane opened")

    # (e) the target is a commit object id, resolved once and used everywhere
    head = git(worktree, "rev-parse", "HEAD").strip()
    if len(head) != 40:
        return issues + [f"(e) head {head!r} is not a commit object id"], None

    # Main merged into the lane is main's change, not the lane's: judge (c)
    # and (f) from where the lane last joined main, when that is at or after
    # the anchored base.
    base = entry.base_commit
    joined = subprocess.run(("git", "-C", str(repo), "merge-base", head, main),
                            capture_output=True, text=True)
    if joined.returncode == 0 and _is_ancestor(repo, base, joined.stdout.strip()):
        base = joined.stdout.strip()

    # (c) the diff sits inside the contract. The lane's own contract and open
    # record, which open_lane.py committed on the lane branch, are the farm's,
    # not the worker's change: they are judged against the open commit
    # instead (local-main-pr-only item 4).
    own, own_issues = own_file_issues(repo, entry, head, lane_own_files(repo, lane, entry))
    admitted, admitted_issues = admission_file_issues(repo, entry, contract, head)
    own = [*own, *admitted]
    own_issues = [*own_issues, *admitted_issues]
    changed = [p for p in git(repo, "diff", "--name-only",
                              f"{base}..{head}").split("\n") if p and p not in own]
    issues.extend(f"(c) {line}" for line in own_issues)
    issues.extend(f"(c) {line}" for line in scope_mod.check_scope(
        changed, contract.forbidden_paths))
    try:
        _load("spec").check_lane(repo, lane, contract, entry)
    except (ValueError, OSError) as exc:
        issues.append(f"(c) Spec binding/scope: {exc}")

    # (f) every fix commit carries a test change
    issues.extend(f"(f) {line}" for line in fixgate_mod.check_fix_commits(
        [(sha, subject, [p for p in paths if p not in own])
         for sha, subject, paths in commits_with_paths(repo, base, head)], contract.test_paths))

    return issues, head


EXIT_READY = 0
EXIT_REFUSED = 1
EXIT_BUSY = 4
EXIT_CANDIDATE = 5
EXIT_UNCLOSED = 6
EXIT_FETCH = 8
EXIT_UNMERGED = 9
EXIT_PREPARATION = 10
# `check_candidate` only: the lane has already landed. `--check-only` reports
# it as EXIT_READY; `_publish_ready` publishes nothing for it.
EXIT_LANDED = 11

LOCK_NAME = "farm-integrate.lock"


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def main_head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _is_ancestor(repo: Path, older: str, newer: str) -> bool:
    return subprocess.run(
        ("git", "-C", str(repo), "merge-base", "--is-ancestor", older, newer),
        capture_output=True, text=True).returncode == 0


def is_landed(repo: Path, main: str, head: str) -> bool:
    """Does main already carry the lane head?"""
    return _is_ancestor(repo, head, main)


@contextlib.contextmanager
def integration_lock(repo: Path):
    """Hold the one integration lock, or yield None when another landing has it.

    Kept in the common git dir so every worktree of the repository shares it,
    and released by the kernel if this process dies, so a crash cannot wedge
    the next landing.
    """
    common = Path(git(repo, "rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = (repo / common).resolve()
    with open(common / LOCK_NAME, "a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fh.seek(0)
            yield fh.read().strip() or "unknown"
            return
        fh.seek(0)
        fh.truncate()
        fh.write(f"pid {os.getpid()} since {_now()}\n")
        fh.flush()
        try:
            yield None
        finally:
            fh.seek(0)
            fh.truncate()
            fcntl.flock(fh, fcntl.LOCK_UN)


def build_candidate(repo: Path, lane: str, main: str, head: str, *, message: str | None = None
                    ) -> tuple[str, str] | str:
    """(tree, commit) for the merge of main and the lane head, or why not.

    `git merge-tree --write-tree` merges in the object store alone: no index
    and no worktree is touched, so a conflict leaves nothing to clean up.
    """
    result = subprocess.run(
        ("git", "-C", str(repo), "merge-tree", "--write-tree", "--no-messages",
         main, head), capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise ValueError(f"merge-tree could not run: {result.stderr.strip()}")
    if result.returncode != 0:
        lines = result.stdout.strip().splitlines()
        detail = "; ".join(lines[1:]) or result.stderr.strip()
        return f"main {main[:12]} and {head[:12]} do not merge cleanly: {detail}"
    tree = result.stdout.split()[0]
    commit = git(repo, "commit-tree", tree, "-p", main, "-p", head,
                 "-m", message or f"Merge lane {lane}").strip()
    return tree, commit


def combine_refused(lane: str, detail: str) -> int:
    print(f"integrate: {lane} cannot combine with main, which is unchanged, so the lane's next round "
          f"takes main in for its first worker to resolve the conflict: {detail}", file=sys.stderr)
    return EXIT_CANDIDATE


def refuse(lane: str, issues: list[str]) -> int:
    print(f"integrate: refusing {lane}, as {len(issues)} check(s) failed: " + ", ".join(issues),
          file=sys.stderr)
    return EXIT_REFUSED


def already_landed(lane: str, head: str, main: str) -> int:
    print(f"integrate: {lane} passes every check at {head[:12]}, and it has already "
          f"landed on main {main[:12]}; nothing to land")
    return EXIT_LANDED


def repo_policy():
    scripts = str(HERE.parents[1] / 'scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import repo_policy as policy
    return policy


class GhError(ValueError):
    def __init__(self, message, stderr):
        super().__init__(message)
        self.stderr = stderr


def gh_json(repo, *argv):
    # A timeout is the host's error, as Bitbucket.request raises BitbucketError
    # for its own, so a failed read is handled where GhError is
    # (docs/specs/git-hooks.md item 2).
    try:
        result = subprocess.run(['gh', *argv], cwd=repo, capture_output=True, text=True,
                                timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise GhError(f"gh {' '.join(argv)}: timed out after 60 seconds", '') from exc
    if result.returncode:
        raise GhError(f"gh {' '.join(argv)}: {result.stderr.strip()}", result.stderr)
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError('gh returned invalid JSON') from exc


# GitHub may still be computing whether a PR can be merged and answers 405.
MERGE_405_DELAYS = (2, 5, 10)


def merge_retrying(service, attempt):
    """Run `attempt`, which asks the service to merge; a GitHub 405 is tried
    again after 2, 5 and 10 seconds, and any other failure, or a 405 at the last
    try, is raised. On Bitbucket a write is not retried."""
    for delay in ((*MERGE_405_DELAYS, None) if service == 'github' else (None,)):
        try:
            return attempt()
        except GhError as exc:
            if delay is None or '405' not in exc.stderr:
                raise
        time.sleep(delay)


# How a merge task is waited for (docs/specs/landing-guard.md item 10).
TASK_READ_SECONDS = 5
TASK_WAIT_SECONDS = 60


class MergeRefused(ValueError):
    """The service refused the merge: its task read answered 400 or 409 while the PR stayed open."""


def await_merge(host, number, link, *, sleep=None, clock=None):
    """Wait for the merge asked for PR NUMBER and return the PR's state.

    With the task `link` Bitbucket gave, the task is read every 5 seconds for
    up to 60: `SUCCESS` is merged. Anything else (400 or 409, still `PENDING`
    after 60 seconds, another answer, a read that fails) reads the PR, since a
    400 also answers a task Bitbucket does not relate to this PR. Without a
    link (GitHub answers once the merge is done) the PR is read once. Returns
    'merged', 'open' or 'closed'; an open PR after a 400 or 409 raises
    `MergeRefused` with the HTTP status and the error's message. A failed read
    of the PR raises the host's error."""
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    refusal = None
    if link:
        deadline = clock() + TASK_WAIT_SECONDS
        while True:
            try:
                task = host.read_task(link)
            except BitbucketError as exc:
                if exc.status in (400, 409):
                    refusal = f'HTTP {exc.status}: {exc.message or exc.stderr}'
                break
            except (ValueError, OSError):
                break
            status = task.get('task_status') if isinstance(task, dict) else None
            if status == 'SUCCESS':
                return 'merged'
            if status != 'PENDING' or clock() + TASK_READ_SECONDS > deadline:
                break
            sleep(TASK_READ_SECONDS)
    state = host.read_pr(number)['state']
    if state == 'open' and refusal:
        raise MergeRefused(f'PR #{number}: the service refused the merge: {refusal}')
    return state


# The re-read after a push, which waits for the service to show the pushed head.
GH_READ_DELAYS = (2, 5)


def gh_read(repo, *argv):
    # Only for read-only GET requests. A failed read is made once and fails at
    # once, a server error (5xx) included (docs/specs/farm-rebuild.md item 7).
    return gh_json(repo, *argv)


# One PR interface for the configured routes.
# Every pull request operation of the farm and scripts/land_records.py goes
# through `hosting(repo, config)`, and every PR comes back in one form
# (item 4): number, url, title, body, source/destination repository and
# branch, source commit, and state 'open', 'merged' or 'closed'.

def head_matches(pr, head):
    """Whether the PR's source commit is `head`; Bitbucket abbreviates it."""
    commit = pr.get('source_commit') or ''
    return bool(commit) and bool(head) and head.startswith(commit)


class GitHub:
    service = 'github'

    def __init__(self, repo, config):
        self.repo, self.config = repo, config
        self.repository = config['repository']

    @staticmethod
    def form(pr):
        return dict(number=pr['number'], url=pr['html_url'], title=pr.get('title'), body=pr.get('body'),
                    source_repository=pr['head']['repo']['full_name'], source_branch=pr['head']['ref'],
                    source_commit=pr['head']['sha'],
                    destination_repository=pr['base']['repo']['full_name'],
                    destination_branch=pr['base']['ref'],
                    # A PR read gives `merged`; a `pulls` listing gives only `merged_at`.
                    state='merged' if pr.get('merged') or pr.get('merged_at') else 'open' if pr['state'] == 'open'
                    else 'closed')

    def open_prs(self, branch):
        prs = gh_read(self.repo, 'api', '--method', 'GET', f"repos/{self.repository}/pulls",
                      '-f', 'state=open', '-f', f"head={self.repository.split('/')[0]}:{branch}",
                      '-f', f"base={self.config['main_branch']}")
        return [self.form(pr) for pr in prs]

    def merged_prs(self, branch):
        """The merged PRs from `branch` into the main branch."""
        prs = gh_read(self.repo, 'api', '--method', 'GET', f"repos/{self.repository}/pulls",
                      '-f', 'state=closed', '-f', f"head={self.repository.split('/')[0]}:{branch}",
                      '-f', f"base={self.config['main_branch']}", '-f', 'per_page=100')
        return [pr for pr in map(self.form, prs) if pr['state'] == 'merged']

    def open_pr(self, branch, title, body):
        return self.form(gh_json(self.repo, 'api', f"repos/{self.repository}/pulls", '-f', f'title={title}',
                                 '-f', f'head={branch}', '-f', f"base={self.config['main_branch']}",
                                 '-f', f'body={body}'))

    def update_pr(self, number, title, body):
        gh_json(self.repo, 'api', '--method', 'PATCH', f"repos/{self.repository}/pulls/{number}",
                '-f', f'title={title}', '-f', f'body={body}')

    def read_pr(self, number):
        return self.form(gh_read(self.repo, 'api', f"repos/{self.repository}/pulls/{number}"))

    def merge_pr(self, number, head):
        # GitHub's own head guard: the merge is refused unless the head is `head`.
        gh_json(self.repo, 'api', '--method', 'PUT', f"repos/{self.repository}/pulls/{number}/merge",
                '-f', 'merge_method=merge', '-f', f'sha={head}')

    def close_pr(self, number):
        gh_json(self.repo, 'api', '--method', 'PATCH', f"repos/{self.repository}/pulls/{number}",
                '-f', 'state=closed')
        return True

    def attach_status(self, commit, branch, description):
        gh_json(self.repo, 'api', f"repos/{self.repository}/statuses/{commit}", '-f', 'state=success',
                '-f', 'context=farm/acceptance', '-f', f'description={description}')


class BitbucketError(GhError):
    """A failed Bitbucket Cloud REST API request; `stderr` carries `HTTP NNN`.

    `status` is the HTTP status, or None when no answer came, and `message`
    the error object's message when the answer carried one."""

    def __init__(self, message, stderr, status=None, detail=''):
        super().__init__(message, stderr)
        self.status = status
        self.message = detail


def error_message(text):
    """The message of a Bitbucket error object (`{"error": {"message": ...}}`), or the text."""
    try:
        found = json.loads(text)
        return str(found['error']['message'])
    except (ValueError, KeyError, TypeError):
        return text.strip()


BITBUCKET_API = 'https://api.bitbucket.org/2.0'
BITBUCKET_KEYCHAIN = 'agent-harness-bitbucket'


def bitbucket_credential():
    """The Atlassian account email and API token of the login Keychain item
    `agent-harness-bitbucket` (item 3); the token never leaves this process."""
    found = subprocess.run(['security', 'find-generic-password', '-s', BITBUCKET_KEYCHAIN],
                           capture_output=True, text=True, timeout=30)
    account = re.search(r'"acct"<blob>="([^"]*)"', found.stdout)
    token = subprocess.run(['security', 'find-generic-password', '-s', BITBUCKET_KEYCHAIN, '-w'],
                           capture_output=True, text=True, timeout=30)
    if found.returncode or token.returncode or not account or not token.stdout.strip():
        raise ValueError(f'the Keychain item {BITBUCKET_KEYCHAIN} (account: Atlassian email, '
                         'password: API token) could not be read')
    return account.group(1), token.stdout.strip()


class Bitbucket:
    service = 'bitbucket'

    def __init__(self, repo, config):
        self.repo, self.config = repo, config
        self.repository = config['repository']
        self._credential = None

    def request(self, method, path, body=None, query=None, form=None):
        return self.exchange(method, path, body=body, query=query, form=form)[2]

    def exchange(self, method, path, body=None, query=None, form=None):
        """(HTTP status, headers, decoded JSON) of one request; `query` is a
        mapping or a list of pairs, so a parameter may be given twice."""
        import base64
        import urllib.error
        import urllib.parse
        import urllib.request
        if self._credential is None:
            self._credential = bitbucket_credential()
        url = path if path.startswith('https://') else (
            f"{BITBUCKET_API}/repositories/{self.repository}/{path}"
            + (('?' + urllib.parse.urlencode(query)) if query else ''))
        auth = base64.b64encode(':'.join(self._credential).encode()).decode()
        # `form` is a form-encoded body, as the `src` endpoint that commits
        # files takes it (scripts/setup_repo.py); `body` is JSON.
        if form is not None:
            data, kind = urllib.parse.urlencode(form).encode(), 'application/x-www-form-urlencoded'
        else:
            data, kind = (None, None) if body is None else (json.dumps(body).encode(), 'application/json')
        request = urllib.request.Request(
            url, method=method, data=data,
            headers={'Authorization': 'Basic ' + auth, 'Accept': 'application/json',
                     **({'Content-Type': kind} if kind else {})})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
                status, headers = response.status, dict(response.headers.items())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors='replace')[:400]
            message = f'HTTP {exc.code}: {detail}'
            raise BitbucketError(f'bitbucket {method} {url.split("?")[0]}: {message}', message,
                                 status=exc.code, detail=error_message(detail)) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise BitbucketError(f'bitbucket {method} {url.split("?")[0]}: {exc}', str(exc)) from exc
        try:
            return status, headers, (json.loads(raw) if raw.strip() else {})
        except ValueError as exc:
            raise ValueError('Bitbucket returned invalid JSON') from exc

    def read(self, path, query=None):
        # Made once: a failed read, a server error (5xx) included, fails at once.
        return self.request('GET', path, query=query)

    @staticmethod
    def form(pr):
        source, destination = pr['source'], pr['destination']
        return dict(number=pr['id'], url=pr['links']['html']['href'], title=pr.get('title'),
                    body=pr.get('description'),
                    source_repository=source['repository']['full_name'],
                    source_branch=source['branch']['name'], source_commit=source['commit']['hash'],
                    destination_repository=destination['repository']['full_name'],
                    destination_branch=destination['branch']['name'],
                    state={'OPEN': 'open', 'MERGED': 'merged'}.get(pr['state'], 'closed'))

    def open_prs(self, branch):
        page = self.read('pullrequests', query={'state': 'OPEN', 'q': f'source.branch.name="{branch}"'})
        prs = list(page.get('values', []))
        while page.get('next'):
            page = self.read(page['next'])
            prs += page.get('values', [])
        # The listing has returned merged PRs of the branch despite state=OPEN
        # (f-ah-20261116-161404), so the state is read off each PR.
        return [pr for pr in map(self.form, prs)
                if pr['state'] == 'open' and pr['source_branch'] == branch
                and pr['destination_branch'] == self.config['main_branch']]

    def merged_prs(self, branch):
        """The merged PRs from `branch` into the main branch."""
        query = {'state': 'MERGED', 'q': f'source.branch.name="{branch}" AND '
                                         f'destination.branch.name="{self.config["main_branch"]}"'}
        page = self.read('pullrequests', query=query)
        prs = list(page.get('values', []))
        while page.get('next'):
            page = self.read(page['next'])
            prs += page.get('values', [])
        return [pr for pr in map(self.form, prs) if pr['state'] == 'merged' and pr['source_branch'] == branch
                and pr['destination_branch'] == self.config['main_branch']]

    def open_pr(self, branch, title, body):
        return self.form(self.request('POST', 'pullrequests', body=dict(
            title=title, description=body, source=dict(branch=dict(name=branch)),
            destination=dict(branch=dict(name=self.config['main_branch'])))))

    def update_pr(self, number, title, body):
        self.request('PUT', f'pullrequests/{number}', body=dict(title=title, description=body))

    def read_pr(self, number):
        return self.form(self.read(f'pullrequests/{number}'))

    def merge_pr(self, number, head):
        """Ask for the merge and return the link of its task, or None when
        Bitbucket answered with the merge done (docs/specs/landing-guard.md
        item 10). `async=true` makes Bitbucket answer at once with 202 and the
        task in `Location`; `close_source_branch: false` keeps the branch at
        the merge, which a follow deletes (item 9)."""
        # Bitbucket's merge takes no expected head: read the PR and merge only
        # when its source commit is the head that was pushed (item 5).
        if not head_matches(self.read_pr(number), head):
            raise ValueError(f'PR #{number} source commit is not the published head {head[:12]}, so it is not merged')
        status, headers, _ = self.exchange('POST', f'pullrequests/{number}/merge', query={'async': 'true'},
                                           body=dict(merge_strategy='merge_commit', close_source_branch=False))
        location = next((value for key, value in headers.items() if key.lower() == 'location'), None)
        return location if status == 202 and location else None

    def read_task(self, link):
        """The merge task's `task_status` (and `merge_result` once merged)."""
        return self.read(link)

    def close_pr(self, number):
        self.request('POST', f'pullrequests/{number}/decline')
        return True

    def attach_status(self, commit, branch, description):
        # The refname, the PR's source branch, links the status to the PR.
        workspace, slug = self.repository.split('/')
        self.request('POST', f'commit/{commit}/statuses/build', body=dict(
            state='SUCCESSFUL', key='farm-acceptance', name='farm/acceptance', refname=branch,
            description=description, url=f'https://bitbucket.org/{workspace}/{slug}/branch/{branch}'))


class LocalGit:
    def __init__(self, repo, config):
        self.repo = repo
        self.main_ref = repo_policy().selected_main_ref(config)
        self.directory = repo_policy().common_dir(repo) / repo_policy().LOCAL_PRS

    @contextlib.contextmanager
    def lock(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / 'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def path(self, number):
        return self.directory / f'{int(number)}.json'

    def read_pr(self, number):
        pr = json.loads(self.path(number).read_text(encoding='utf-8'))
        if pr['state'] == 'open' and is_landed(self.repo, self.main_ref, pr['merge_commit']):
            pr['state'] = 'merged'
        return pr

    def prs(self, branch):
        return [pr for path in self.directory.glob('*.json')
                if (pr := self.read_pr(path.stem))['source_branch'] == branch]

    def close_pr(self, number):
        with self.lock():
            pr = self.read_pr(number)
            if pr['state'] == 'merged':
                return False
            if pr['state'] == 'open':
                save_pr_journal(self.path(number), {**pr, 'state': 'closed'})
            git(self.repo, 'update-ref', '-d', self.candidate_ref(number))
            return pr['state'] == 'open'

    def open_prs(self, branch):
        return [pr for pr in self.prs(branch) if pr['state'] == 'open']

    def merged_prs(self, branch):
        return [pr for pr in self.prs(branch) if pr['state'] == 'merged']

    def open_pr(self, branch, title, body, *, head):
        base = git(self.repo, 'rev-parse', self.main_ref).strip()
        candidate = build_candidate(self.repo, branch, base, head, message=f'Merge {branch}')
        if isinstance(candidate, str):
            raise ValueError(candidate)
        return self.record_pr(branch, title, body, head, base, candidate[1])

    @staticmethod
    def candidate_ref(number):
        return f'refs/agent-harness/local-prs/{number}'

    def save_pr(self, pr):
        # Keep the candidate and its source commit reachable while the PR is open.
        number = pr['number']
        git(self.repo, 'update-ref', self.candidate_ref(number), pr['merge_commit'])
        save_pr_journal(self.path(number), pr)

    def record_pr(self, branch, title, body, head, base, candidate, *, number=None, evidence=None):
        with self.lock():
            if number is None:
                matches = self.open_prs(branch)
                if len(matches) > 1:
                    raise ValueError(f'multiple open local PRs for {branch}')
                number = (matches[0]['number'] if matches else
                          max((int(path.stem) for path in self.directory.glob('*.json')), default=0) + 1)
            elif (old := self.read_pr(number))['state'] != 'open' or old['source_branch'] != branch:
                raise ValueError(f'local PR #{number} is no longer open for {branch}')
            path = self.path(number)
            pr = dict(number=number, url=path.as_uri(), title=title, body=body,
                      source_repository=None, source_branch=branch, source_commit=head,
                      destination_repository=None, destination_branch='main', state='open',
                      base_commit=base, merge_commit=candidate, **(evidence or {}))
            self.save_pr(pr)
            return pr

    def merge_pr(self, number, head, *, candidate=None):
        with self.lock():
            pr = self.read_pr(number)
            if pr['source_commit'] != head or pr['state'] == 'closed':
                raise ValueError(f'local PR #{number} is not open at {head}')
            if candidate is not None and pr['merge_commit'] != candidate:
                raise ValueError(f'local PR #{number} changed after its checks')
            if pr['state'] == 'merged':
                git(self.repo, 'update-ref', '-d', self.candidate_ref(number))
                return
            if git(self.repo, 'rev-parse', 'refs/heads/' + pr['source_branch']).strip() != pr.get('judged', head):
                raise ValueError(f'local PR #{number} source branch moved after its checks')
            main = git(self.repo, 'rev-parse', self.main_ref).strip()
            if main != pr['base_commit']:
                raise ValueError(f'local PR #{number} needs merge checks against current main {main}')
            repo = _records().main_checkout(self.repo)
            if not followed_base(repo):
                record_followed(repo, main)
            # Opening a PR records its candidate. The landing route reaches
            # this point after its checks and authorizes that exact candidate.
            pr['checked_merge'] = pr['merge_commit']
            save_pr_journal(self.path(number), pr)
            # Setup's own PR adds the setting, so the checkout may not hold
            # it yet: main is named by the setting this service was given.
            problems = fast_forward_main(repo, pr['merge_commit'], self.main_ref)
            if problems:
                raise ValueError(', '.join(problems))
            pr['state'] = 'merged'
            save_pr_journal(self.path(number), pr)
            git(self.repo, 'update-ref', '-d', self.candidate_ref(number))


def hosting(repo, config):
    """The hosting interface of the configured `service`."""
    return {'github': GitHub, 'bitbucket': Bitbucket, 'local': LocalGit}[config['service']](repo, config)


def pr_read(repo, config, number):
    return hosting(repo, config).read_pr(number)


def pr_placed(pr, config, lane, number):
    """Whether the PR is number `number`, from `lane/LANE` of the configured
    repository into its main."""
    repository = config.get('repository')
    return (pr['number'] == int(number) and pr['destination_repository'] == repository
            and pr['destination_branch'] == config['main_branch']
            and pr['source_repository'] == repository
            and pr['source_branch'] == f'lane/{lane}')


class ClosedUnmerged(ValueError):
    """The PR is the lane's and is closed without a merge."""


def pr_identity(pr, config, lane, head, number):
    try:
        if not pr_placed(pr, config, lane, number) or not head_matches(pr, head):
            raise ValueError('PR repository, lane, base or approved head differs')
        if pr['state'] == 'closed':
            raise ClosedUnmerged('PR is closed without merge and not landed')
    except (KeyError, TypeError) as exc:
        raise ValueError('PR identity cannot be established') from exc


class FetchFailed(SystemExit):
    """The selected main could not be refreshed or read."""


def fetch_main(repo, config):
    # A SystemExit subclass, so every caller that stops on a failed git call
    # stops here too; --check-only tells it apart by type (EXIT_FETCH).
    policy = repo_policy()
    try:
        return policy.selected_main(repo, config)
    except policy.PolicyError as exc:
        raise FetchFailed(f'integrate: cannot read selected main: {exc}') from exc


def tracked_main(repo, config):
    """The selected main as the repository already holds it, fetching nothing.

    A round's PR publish takes no turn of the repository's turns, so it reads
    the remote-tracking ref the last turn's fetch left; the landing judgment
    (`--check-only`), which takes a turn, trial-merges the PR's commit against
    a freshly fetched main (docs/specs/farm-rebuild.md item 2)."""
    policy = repo_policy()
    try:
        return policy.value(repo, 'rev-parse', '--verify',
                            f'{policy.selected_main_ref(config)}^{{commit}}')
    except policy.PolicyError as exc:
        raise FetchFailed(f'integrate: cannot read selected main: {exc}') from exc


def pr_journal(repo, lane):
    if not re_lane(lane):
        raise ValueError('invalid lane name')
    return repo_policy().common_dir(repo) / 'agent-harness-pr' / (lane + '.json')


def re_lane(lane):
    return re.fullmatch(r'[a-z0-9]+(?:[-.][a-z0-9]+)*', lane)


def save_pr_journal(path, data):
    _todo_v3().atomic_write(path, json.dumps(data, indent=2) + '\n')


def clear_added_untracked(repo, current, target):
    """Remove each untracked file of the main checkout that `current..target`
    adds with the same content, so a fast-forward can put the committed file
    in its place (local-main-pr-only item 6). Returns (problems, kept): on any
    differing file nothing is removed; `kept` lets a failed merge restore them.
    """
    added = [p for p in git(repo, "diff", "--name-only", "-z", "--diff-filter=A",
                            current, target).split("\0") if p]
    present = [p for p in added if (repo / p).is_file() and not (repo / p).is_symlink()]
    equal, differing = [], []
    if present:
        local = subprocess.run(("git", "-C", str(repo), "hash-object", "--no-filters", "--stdin-paths"),
                               input="".join(f"{p}\n" for p in present), capture_output=True,
                               text=True, check=True).stdout.split()
        listed = {}
        for entry in git(repo, "ls-tree", "-z", target, "--", *present).split("\0"):
            if entry:
                meta, name = entry.split("\t", 1)
                listed[name] = meta.split()[2]
        for path, blob in zip(present, local):
            (equal if listed.get(path) == blob else differing).append(path)
    if differing:
        return [f"{path}: untracked in the main checkout and different from the file "
                f"{target[:12]} adds; nothing was changed" for path in differing], {}
    kept = {path: (repo / path).read_bytes() for path in equal}
    for path in equal:
        (repo / path).unlink()
    return [], kept


def restore_untracked(repo, kept):
    for path, data in kept.items():
        if not (repo / path).exists():
            (repo / path).write_bytes(data)


def fast_forward_main(repo, target, main_ref=None):
    """Fast-forward local main, `main_ref` or else the one the repository's
    setting names, to the hosted tip or the checked local merge.

    A record file the fast-forward adds may already be in the main checkout,
    untracked, because it was written there; one with the same content is
    removed first so the committed file takes its place. Returns the
    problems; on any, nothing is changed.
    """
    branch = subprocess.run(("git", "-C", str(repo), "symbolic-ref", "-q", "HEAD"),
                            capture_output=True, text=True).stdout.strip()
    main_ref = main_ref or repo_policy().main_ref(repo)
    if branch != main_ref:
        return [f"{repo} is not on main ({branch or 'detached'}); local main was not fast-forwarded"]
    current = main_head(repo)
    if current == target:
        return []
    if not _is_ancestor(repo, current, target):
        return [f"local main {current[:12]} cannot fast-forward to {target[:12]}"]
    problems, kept = clear_added_untracked(repo, current, target)
    if problems:
        return problems
    result = subprocess.run(("git", "-C", str(repo), "merge", "--ff-only", "-q", target),
                            capture_output=True, text=True)
    if result.returncode:
        restore_untracked(repo, kept)
        return [f"git merge --ff-only {target[:12]}: {(result.stderr or result.stdout).strip()}"]
    return []


def closed_by(repo, old, new):
    """Lanes whose close record the commits old..new brought in."""
    records = _records()
    lanes = []
    for path in git(repo, "diff", "--name-only", "-z", "--diff-filter=A", old, new,
                    "--", records.LANES_CLOSED).split("\0"):
        if path:
            lane = json.loads(git(repo, "show", f"{new}:{path}")).get("lane")
            if isinstance(lane, str) and lane not in lanes:
                lanes.append(lane)
    return lanes


def remove_closed(repo, lanes):
    """Remove the worktree and branch of each closed lane still holding them,
    committing nothing (`close_lane.py --after-merge`); returns the failures."""
    registry = _load("registry")
    close_lane = _load("close_lane")
    tree = registry.registry_path(repo)
    config = repo_policy().settings(repo, required=True)
    target = config['main_branch']
    failed = []
    for lane in lanes:
        try:
            entry = registry.find(tree, lane)
        except registry.RegistryError:
            continue
        branch = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q",
                                 f"refs/heads/lane/{lane}"), capture_output=True).returncode == 0
        pending = pr_journal(repo, lane).is_file()
        # A Claude project kept on an earlier pass is rechecked by the close.
        worktree = registry.worktree_path(entry)
        project = any(path.exists() for path in close_lane.claude_project_dirs(
            close_lane.claude_projects(), Path(os.path.realpath(worktree))))
        if not entry.closed_at or not (branch or worktree.exists() or pending or project):
            continue
        argv = [sys.executable, str(HERE / "close_lane.py"), lane, "--repo", str(repo), "--after-merge",
                "--target", target]
        sys.stdout.flush()
        if subprocess.run(argv).returncode:
            failed.append(f"{lane}: {shlex.join(argv)}")
    return failed


def lane_landed(repo, config, main, lane, journal):
    """Whether the lane's PR has merged, as its PR journal names it.

    The PR the journal names by `number` reads as `merged` on the configured
    service, is the PR `pr_identity` requires for the lane (number,
    destination and source), and either its head is the journal's `pr_head`
    or main holds that `pr_head` by ancestry. Main never holds the lane's own
    commits, so the PR's state, not ancestry alone, says the lane landed
    (docs/specs/git-hooks.md item 2). A failed read raises the host's error.
    """
    number = journal.get('number')
    pr_head = journal.get('pr_head', journal.get('head'))
    if number is None or not pr_head:
        return False
    pr = hosting(repo, config).read_pr(number)
    if pr['state'] != 'merged':
        return False
    try:
        placed = pr_placed(pr, config, lane, number)
    except (KeyError, TypeError) as exc:
        raise ValueError('PR identity cannot be established') from exc
    return placed and (head_matches(pr, pr_head) or is_landed(repo, main, pr_head))


def pending_landed_lanes(repo, config, main, lanes, problems):
    """Closed lanes whose merged PR still has a runtime journal.

    A PR that cannot be read holds up only its own lane: the lane is not
    yielded and the error, naming the lane, is appended to `problems`.
    """
    for lane in lanes:
        path = pr_journal(repo, lane)
        if not path.is_file():
            continue
        journal = json.loads(path.read_text())
        try:
            merged = lane_landed(repo, config, main, lane, journal)
        except ValueError as exc:
            problems.append(f'{lane}: its PR could not be read: {exc}')
            continue
        if merged:
            yield lane


def installed_tree(repo):
    """Whether `repo` is the installed agent-harness tree on main: the
    checkout holding this file, or the main checkout of its repository when
    this file is a worktree's copy, with HEAD on `main`.

    `land_records.py` run from a session worktree loads that worktree's copy
    and follows the main checkout, and `record_followed` then records the move,
    so that call is the one that must install."""
    top = subprocess.run(("git", "-C", str(repo), "rev-parse", "--show-toplevel"),
                         capture_output=True, text=True)
    head = subprocess.run(("git", "-C", str(repo), "symbolic-ref", "-q", "HEAD"),
                          capture_output=True, text=True)
    own = Path(__file__).resolve().parents[2]
    common = subprocess.run(("git", "-C", str(own), "rev-parse", "--path-format=absolute",
                             "--git-common-dir"), capture_output=True, text=True)
    trees = {own}
    if common.returncode == 0 and Path(common.stdout.strip()).name == ".git":
        trees.add(Path(common.stdout.strip()).resolve().parent)
    return (top.returncode == 0 and Path(top.stdout.strip()).resolve() in trees
            and head.stdout.strip() == "refs/heads/main")


def install_harness(repo, old):
    """Run the harness install when local main holds commits past `old`, in the
    installed tree; returns the problems (what `post-merge` did, docs/specs/git-hooks.md item 7)."""
    if not installed_tree(repo):
        return []
    past = git(repo, "rev-list", "--count", f"{old}..HEAD").strip()
    if past == "0":
        return []
    argv = [sys.executable, str(Path(repo) / "scripts/harnessctl.py"),
            "--machine", os.environ.get("AGENT_HARNESS_MACHINE") or "mac-main",
            "install", "--replace", "--retire-legacy"]
    done = subprocess.run(argv, capture_output=True, text=True)
    if done.returncode:
        tail = " ".join((done.stderr or done.stdout).split())[-300:]
        return [f"harnessctl install failed (exit {done.returncode}): {tail}; run it by hand: {shlex.join(argv)}"]
    return []


def follow_remote(repo, config, also=()):
    """Sync hosted main and clean up ended lanes and rows from local main.

    What arrived is read from the commit this last brought local main to
    (`MAIN_FOLLOWED`), not from local main's head before this fast-forward, so
    commits a hand-run `git pull` brought in are handled here too
    (docs/specs/row-end.md item 3).

    The followed commit is written unless the follow met a problem that no
    leftover record holds: a lane of the move with no close entry whose close
    failed, a linked investigation that was not told (but not one of a
    repository that is no longer served, which is only reported), or a failed
    `harnessctl install`. The next follow then starts again from the earlier
    followed commit (docs/specs/landing-guard.md item 5). In a hosted
    repository the merged branches on the remote are deleted after the
    fast-forward (item 9); what that meets is no problem of the follow."""
    main = fetch_main(repo, config)
    old = followed_base(repo) or main_head(repo)
    if config['service'] != 'local':
        problems = fast_forward_main(repo, main)
        if problems:
            return problems
        delete_merged_branches(repo, config, main)
    lanes = closed_by(repo, old, main)
    # The main session learns of each merged lane before its material goes
    # (docs/specs/escalation.md item 8).
    write_landed(repo, old, main, lanes)
    # Where the LANDED item is written, the agents of the linked investigations
    # learn of the landed Spec (docs/specs/spec-link.md item 8).
    # A linked investigation of a repository that is no longer served is
    # reported and does not hold the followed commit back
    # (docs/specs/precondition-gate.md item 4).
    unserved = []
    unlinked = tell_linked(repo, old, main, lanes, unserved)
    closing = list(dict.fromkeys([*lanes, *also]))
    # Every row whose ending state record this fast-forward brought in leaves
    # with its material (docs/specs/work-placement.md item 3). A row whose
    # removal kept material or raised is a problem of the follow, and its line
    # `row-material: ROW: not removed` is the Supervisor's to read.
    material = _load("row_material")
    ended = material.ended_between(repo, old, main)
    unclosed = []
    problems = material.remove_completed_lanes(
        repo, closing, remove_closed, hosted=config['service'] != 'local', unrecorded=unclosed)
    removals = material.remove_rows(repo, ended, shared_lanes=set(closing))
    unremoved = [removal.row for removal in removals if removal.kept]
    for row in unremoved:
        print(f"row-material: {row}: not removed", flush=True)
    installed = install_harness(repo, old)
    problems = [*problems, *[f"{row}: its material was not removed" for row in unremoved],
                *unlinked, *unserved, *installed]
    # Material kept is in its row's leftover record and taken up from there;
    # the three problems that have none leave the followed commit where it was.
    if not (unclosed or unlinked or installed):
        record_followed(repo, main)
    return problems


BRANCHES_WITHOUT_PR = Path("_dev/farm/controller/branches-without-pr.json")
# Bitbucket's `pullrequests` listing: its largest page, and the branches one `q` names.
BITBUCKET_PAGELEN = 50
BITBUCKET_BRANCHES_PER_LISTING = 20
GITHUB_PER_PAGE = 100


def remote_heads(repo, remote):
    """{branch: commit} of the branches on `remote`; raises on a failed listing."""
    done = subprocess.run(("git", "-C", str(repo), "ls-remote", "--heads", remote),
                          capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"git ls-remote --heads {remote}: {done.stderr.strip()}")
    heads = {}
    for line in done.stdout.splitlines():
        commit, _, ref = line.partition("\t")
        if ref.startswith("refs/heads/"):
            heads[ref[len("refs/heads/"):]] = commit
    return heads


def held_by(repo, main, heads):
    """The branches of `heads` (other than none) whose commit `main` holds."""
    if not heads:
        return {}
    history = set(git(repo, "rev-list", main).split())
    return {branch: commit for branch, commit in heads.items() if commit in history}


def merged_branches(repo, config, main):
    """{branch: commit} of each branch on the remote, other than the main
    branch, whose commit the selected main holds."""
    heads = remote_heads(repo, config['remote'])
    heads.pop(config['main_branch'], None)
    return held_by(repo, main, heads)


def _bitbucket_listing(host, branches):
    """The merged and open PRs from or into BRANCHES, read page by page."""
    def quoted(name):
        return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'
    names = " OR ".join(f'{side}.branch.name={quoted(branch)}' for branch in branches
                        for side in ("source", "destination"))
    query = [("state", "MERGED"), ("state", "OPEN"), ("pagelen", str(BITBUCKET_PAGELEN)), ("q", f"({names})")]
    page = host.read("pullrequests", query=query)
    found = list(page.get("values", []))
    while page.get("next"):
        page = host.read(page["next"])
        found += page.get("values", [])
    return [host.form(pr) for pr in found]


def _github_listing(host, branch):
    """The PRs from BRANCH (any state) and the open PRs into it, read page by page."""
    owner = host.repository.split("/")[0]
    found = []
    for fields in (["state=all", f"head={owner}:{branch}"], ["state=open", f"base={branch}"]):
        page = 1
        while True:
            argv = ["api", "--method", "GET", f"repos/{host.repository}/pulls",
                    *[x for field in fields for x in ("-f", field)],
                    "-f", f"per_page={GITHUB_PER_PAGE}", "-f", f"page={page}"]
            listed = gh_read(host.repo, *argv)
            found += [host.form(pr) for pr in listed]
            if len(listed) < GITHUB_PER_PAGE:
                break
            page += 1
    return found


def deletable(config, branch, commit, prs):
    """Whether BRANCH at COMMIT is to be deleted, by the PRs listed for it
    (docs/specs/landing-guard.md item 9)."""
    main = config['main_branch']
    merged = any(pr['state'] == 'merged' and pr['source_branch'] == branch
                 and pr['destination_branch'] == main and head_matches(pr, commit) for pr in prs)
    open_from = any(pr['state'] == 'open' and pr['source_branch'] == branch for pr in prs)
    open_into = any(pr['state'] == 'open' and pr['destination_branch'] == branch for pr in prs)
    return merged and not open_from and not open_into


def delete_merged_branches(repo, config, main):
    """Delete from the remote each branch whose PR into the main branch merged
    at its commit, whoever merged it (docs/specs/landing-guard.md item 9).

    Only the branches whose commit the selected main holds are asked about.
    A request that fails deletes nothing in this follow; a branch that cannot
    be read or deleted is left. The branches the service had no merged and
    no open PR for are kept in `branches-without-pr.json` with their commit
    and not asked about again while they stand there. Returns the branches
    deleted."""
    home = _records().main_checkout(Path(repo))
    path = home / BRANCHES_WITHOUT_PR
    try:
        candidates = merged_branches(repo, config, main)
    except (ValueError, SystemExit) as exc:
        print(f"follow: the branches on {config['remote']} were not read: {exc}", file=sys.stderr)
        return []
    try:
        known = json.loads(path.read_text(encoding="utf-8"))
        known = known if isinstance(known, dict) else {}
    except (OSError, ValueError):
        known = {}
    asked = {branch: commit for branch, commit in candidates.items() if known.get(branch) != commit}
    kept = {branch: commit for branch, commit in candidates.items() if known.get(branch) == commit}
    host = hosting(repo, config)
    listings = []  # (branches of one listing, their PRs)
    failed = False
    try:
        if config['service'] == 'bitbucket':
            names = sorted(asked)
            for start in range(0, len(names), BITBUCKET_BRANCHES_PER_LISTING):
                chunk = names[start:start + BITBUCKET_BRANCHES_PER_LISTING]
                listings.append((chunk, _bitbucket_listing(host, chunk)))
        else:
            for branch in sorted(asked):
                listings.append(([branch], _github_listing(host, branch)))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        failed = True
        print(f"follow: the PRs of the merged branches were not read, so nothing is deleted: "
              f"{str(exc).strip()[:300]}", file=sys.stderr)
    to_delete = []
    for chunk, prs in listings:
        for branch in chunk:
            mine = [pr for pr in prs if branch in (pr['source_branch'], pr['destination_branch'])]
            if not any(pr['state'] in ('merged', 'open') for pr in mine):
                kept[branch] = asked[branch]
            elif deletable(config, branch, asked[branch], mine):
                to_delete.append(branch)
    try:
        if kept != known:
            _todo_v3().atomic_write(path, json.dumps(kept, indent=2, sort_keys=True) + "\n")
    except OSError as exc:
        print(f"follow: {path} was not written: {exc}", file=sys.stderr)
    if failed:
        return []
    deleted = []
    for branch in to_delete:
        commit = asked[branch]
        done = subprocess.run(("git", "-C", str(repo), "-c", f"remote.{config['remote']}.pushurl=", "push",
                               "--quiet", f"--force-with-lease=refs/heads/{branch}:{commit}", config['remote'],
                               "--delete", branch), capture_output=True, text=True)
        if done.returncode:
            print(f"follow: {config['remote']} {branch} was not deleted: {done.stderr.strip()[:300]}",
                  file=sys.stderr)
        else:
            deleted.append(branch)
            print(f"follow: deleted {config['remote']} {branch}, merged at {commit[:12]}", file=sys.stderr)
    return deleted


def merge_of(repo, lane, old, new):
    """The first-parent commit of old..new that added the lane's close record."""
    merge = git(repo, "log", "--first-parent", "--diff-filter=A", "--format=%H", f"{old}..{new}",
                "--", f"{_records().LANES_CLOSED}/").split()
    return next((commit for commit in reversed(merge)
                 if lane in closed_by(repo, f"{commit}^", commit)), new)


def tell_linked(repo, old, new, lanes, unserved):
    """For each lane whose close came with old..new and whose investigation's
    Spec `new` holds, tell the agents of the linked investigations, those of
    other repositories in their own; returns the problems. A lane that closed
    without its Spec landing, as of a dropped row, is told to none. A linked
    investigation of a repository that is no longer served, or whose root cannot
    be read, is not told and is named in `unserved`."""
    problems = []
    for lane in lanes:
        spec = None
        try:
            registry = _load("registry")
            home = _records().main_checkout(Path(repo)).resolve()
            row = registry.find(registry.registry_path(repo), lane).row_id
            spec = next((each.get("spec") for each in _todo_v3().record_rows(repo) if each["id"] == row), None)
            if not spec or subprocess.run(("git", "-C", str(repo), "cat-file", "-e", f"{new}:{spec}"),
                                          capture_output=True).returncode:
                continue
            import investigation_links
            problems += investigation_links.tell_landed(home, Path(spec).stem, lane, merge_of(repo, lane, old, new),
                                                        unserved)
        except Exception as exc:  # The rest of the follow goes on whatever this meets.
            problems.append(f"{spec or f'lane {lane}'}: the linked investigations were not told of its landing: {exc}")
    return problems


def write_landed(repo, old, new, lanes):
    """One pending LANDED item in docs/human-input/ for each lane whose close
    record old..new brought in, addressed to its row's origin session as an
    ESCALATION is; its decision names the lane, the row and the merge
    (docs/specs/escalation.md item 8). Its answer resumes nothing."""
    if not lanes:
        return
    import hashlib
    sys.path.insert(0, str(HERE.parents[1]))
    from harness.supervisor.supervisor import row_origin
    V = _todo_v3()
    registry = _load("registry")
    tree = registry.registry_path(repo)
    rows = {row["id"]: row for row in V.record_rows(repo)}
    with V.queue_lock(repo):
        known = {item.get("id") for item in V.input_records(repo)}
        for lane in lanes:
            try:
                row = registry.find(tree, lane).row_id
            except registry.RegistryError:
                row = ""
            merge = merge_of(repo, lane, old, new)
            identity = hashlib.sha256(json.dumps(["LANDED", lane, merge]).encode()).hexdigest()[:20]
            if identity in known:
                continue
            command = (f"cd {shlex.quote(str(repo))} && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py "
                       f"answer --id {identity} --text W")
            decision = (f"Lane {lane} of row {row or '(none)'} landed on main in merge {merge}. "
                        f"Nothing waits on this item; answer it with `{command}`, which resumes no lane.")
            item = dict(id=identity, type="LANDED", recipient="session", rows=[row] if row else [],
                        lane=lane, decision=decision, evidence=dict(kind="landed", merge=merge),
                        created_at=datetime.datetime.now().astimezone().isoformat(), origin_writer=True)
            source = rows.get(row, {})
            if source.get("session"):
                item["session"] = source["session"]
                if origin := row_origin(source):
                    item["runtime"] = origin.split(":", 1)[0]
            V.write_input(repo, _records().INPUT_ITEMS, item)
            known.add(identity)


MAIN_FOLLOWED = Path("_dev/farm/controller/main-followed")


def followed_base(repo):
    """The commit `follow_remote` last brought local main to, or "" when none is
    recorded (docs/specs/row-end.md item 3).

    Commits that reached local main another way since (a hand-run `git pull`,
    `scripts/open_session.py close`) are handled from it, as if this call had
    made their fast-forward.
    """
    try:
        named = (Path(repo) / MAIN_FOLLOWED).read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    found = subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q",
                            f"{named}^{{commit}}"), capture_output=True, text=True)
    return found.stdout.strip() if named and not found.returncode else ""


def record_followed(repo, commit):
    _todo_v3().atomic_write(Path(repo) / MAIN_FOLLOWED, commit + "\n")


def _row_tree(repo, row_id):
    """The tree a lane's row is read from: todo_v3 `row_tree`."""
    return _todo_v3().row_tree(Path(repo), row_id)


def require_local_lane(repo, lane, host, pr):
    """Apply the newest row states across main and the lane before merging a
    local or hosted PR: a closed lane or an ended row closes the PR and raises."""
    registry = _load('registry')
    entry = registry.find(registry.registry_path(repo), lane)
    material = _load('row_material')
    records = _records()
    row = entry.row_id
    every = records.row_states(repo)
    tree = _row_tree(repo, row)
    if tree != repo:
        for identity, states in records.row_states(tree).items():
            every[identity] = every.get(identity, []) + states
    latest = {identity: max(states, key=lambda state: state[0])[1]
              for identity, states in every.items()}
    current = latest.get(row, {})
    status = current.get('status')
    if entry.closed_at or status in material.TERMINAL:
        if host.close_pr(pr['number']):
            print(f"integrate: PR #{pr['number']} for {lane} closed without merging")
        raise ValueError(f'lane {lane} is closed or its row {row} has ended')
    if status != 'open':
        raise ValueError(f'row {row} is not open for lane {lane}')


def merge_local_lane(repo, config, lane, host, pr, journal):
    repo = _records().main_checkout(repo)
    todo = _todo_v3()
    number = pr['number']
    if pr['base_commit'] != fetch_main(repo, config):
        with todo.queue_lock(repo):
            require_local_lane(repo, lane, host, pr)
        try:
            record = json.loads(Path(journal['record']).read_text())
            journal = _publish_ready(repo, lane, record)
        except FetchFailed:
            raise
        except (ValueError, OSError, KeyError, subprocess.SubprocessError, SystemExit) as exc:
            print(f'integrate: {lane}: PR readiness stopped: {exc}', file=sys.stderr)
            return EXIT_PREPARATION
        if journal is None:
            return EXIT_CANDIDATE
        pr = host.read_pr(number)
    pr_identity(pr, config, lane, journal['pr_head'], number)
    if pr.get('judged') != journal['judged']:
        raise ValueError('local PR judged head differs from the ready lane')
    with todo.queue_lock(repo):
        require_local_lane(repo, lane, host, pr)
        host.merge_pr(number, journal['pr_head'], candidate=pr['merge_commit'])
    return EXIT_READY


def merge_hosted_lane(repo, config, lane, host, pr, journal):
    """Ask the service to merge the lane's open hosted PR
    (docs/specs/automerge.md item 2). The queue lock is held for the check of
    the row and the lane and the calls of one try, and released between tries."""
    repo = _records().main_checkout(repo)
    pushed = journal.get('pr_head', journal.get('head'))
    main = fetch_main(repo, config)
    # In the object store alone: no index and no worktree is touched.
    built = build_candidate(repo, lane, main, pushed)
    if isinstance(built, str):
        return combine_refused(lane, built)
    todo = _todo_v3()

    def attempt():
        with todo.queue_lock(repo):
            require_local_lane(repo, lane, host, pr)
            return host.merge_pr(pr['number'], pushed)

    # The task link Bitbucket gives for the merge, read as `merge_branch`
    # reads it (docs/specs/landing-guard.md item 10).
    return EXIT_READY, merge_retrying(config['service'], attempt)


def finish_merged(repo, lane, args):
    """Merge a ready lane PR and finish merged lanes."""
    try:
        config = repo_policy().settings(repo, required=True)
        host = hosting(repo, config)
        journal = json.loads(pr_journal(repo, lane).read_text())
        number = journal['number']
        pushed = journal.get('pr_head', journal.get('head'))
        hosted = config['service'] != 'local'
        pr = host.read_pr(number)
        # The PR head must be the record commit the farm prepared.
        try:
            pr_identity(pr, config, lane, pushed, number)
        except ClosedUnmerged as exc:
            if not hosted:
                raise
            print(f"integrate: PR #{number} for {lane}: {exc}", file=sys.stderr)
            return EXIT_UNMERGED
        state = pr['state']
        if state == 'open':
            merge = merge_hosted_lane if hosted else merge_local_lane
            try:
                result = merge(repo, config, lane, host, pr, journal)
            except FetchFailed as exc:
                print(f"{exc}, so there is no verdict for {lane}", file=sys.stderr)
                return EXIT_FETCH
            result, link = result if isinstance(result, tuple) else (result, None)
            if result != EXIT_READY:
                return result
            try:
                state = await_merge(host, number, link)
            except MergeRefused as exc:
                # A refusal of the merge (docs/specs/automerge.md item 2).
                print(f"integrate: {lane}: {exc}", file=sys.stderr)
                return EXIT_REFUSED
        if state != 'merged':
            why = (f"{config['service']} took the merge and does not show it yet" if state == 'open'
                   else 'it is closed without a merge')
            print(f"integrate: PR #{number} for {lane} is not merged: {why}", file=sys.stderr)
            return EXIT_UNMERGED
        problems = follow_remote(repo, config, also=[lane])
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, SystemExit) as exc:
        print(f'integrate: {lane} was not finished: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    if problems:
        print(f'integrate: {lane} was not finished:', file=sys.stderr)
        for line in problems:
            print(f'  {line}', file=sys.stderr)
        return EXIT_UNCLOSED
    print(f"integrate: {lane} PR #{number} merged; local main carries it and the lane is removed")
    return EXIT_READY




def choose_outcome(repo, lane, args):
    """Reconcile an unmerged lane's PR with the controller's outcome.

    The reconciliation is in the record commit, built at the push
    (local-main-pr-only item 4), so the given outcome is kept in the PR
    journal and the record commit is rebuilt and pushed with it.
    """
    try:
        config = repo_policy().settings(repo, required=True)
        path = pr_journal(repo, lane)
        journal = json.loads(path.read_text())
        pr = pr_read(repo, config, journal['number'])
        if pr['state'] != 'open':
            print(f"integrate: PR #{journal['number']} for {lane} is no longer open, and its record "
                  f"commit already holds its reconciliation", file=sys.stderr)
            return EXIT_REFUSED
        record = json.loads(Path(journal['record']).read_text())
        chosen = {flag: getattr(args, flag) for flag in ('outcome', 'note')
                  if getattr(args, flag, None) is not None}
        save_pr_journal(path, {**journal, 'outcome': chosen})
        publish_ready(repo, lane, record)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'integrate: {lane}: the outcome was not published: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    print(f"integrate: {lane} PR #{journal['number']} now reconciles {chosen.get('outcome', 'DONE')}")
    return EXIT_READY


def publication_ready(repo, config, head):
    # The exceptional initial publish is the owner's operation. Its proof is
    # Git metadata, not a second policy file and not a standing force exception.
    # The lane's own reachable history is scanned before its push, so a lane
    # branched before the confirmed tip needs no ancestry here.
    if config['service'] == 'local':
        return
    policy = repo_policy()
    baseline = policy.git(repo, 'config', '--local', '--get',
                          'agent-harness.publicationBase', check=False).stdout.decode().strip()
    if not baseline or policy.git(repo, 'cat-file', '-e', baseline + '^{commit}', check=False).returncode:
        raise ValueError('Phase 0 is not confirmed, so the owner runs repo_policy.py confirm-publication '
                         'with all published refs once the history is rewritten, scanned and published')


def _shared_pr_record(value):
    if isinstance(value, dict):
        return {k: _shared_pr_record(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shared_pr_record(v) for v in value]
    if isinstance(value, str):
        return value.replace(str(Path.home()) + '/', '~/')
    return value


def pr_title(lane, contract):
    """A lane PR's title: the Spec's file stem and the lane id (pr-format)."""
    return f'{Path(contract.spec).stem} ({lane})' if contract.spec else lane


def pr_body(repo, lane, entry, contract, record, head, config):
    """A lane PR's body under the three headings every PR carries (pr-format):
    What, Check, Left out; the hosting service itself shows the changed files."""
    def section(title, lines):
        return f'## {title}\n\n' + '\n'.join(lines)
    # The round's open items hold all it left unfixed, not the reviewer's
    # findings alone (f-ah-20261116-192444); a record that holds no open items
    # has its findings only. Each finding's text already opens with "- ".
    items = record['open_items'] if isinstance(record.get('open_items'), list) else record.get('findings', [])
    findings = [(f.get('finding', '') if isinstance(f, dict) else str(f)).removeprefix('- ') for f in items]
    parts = [
        section('What', [f'Row `{contract.row_id}`; Spec `{contract.spec}`.']),
        # The round's verdict and its acceptance result; the reviewer's report
        # holds no verdict, checks or diffstat (docs/specs/lane-review-text.md
        # item 3).
        section('Check', [
            f'Round verdict: {record["verdict"]}.',
            f'Acceptance at `{head}`: '
            f'{json.dumps(_shared_pr_record(record["acceptance"]), ensure_ascii=False)}']),
        # The source is the round's findings alone; an empty list says that,
        # not that no record anywhere states a limitation.
        section('Left out', [f'- {f}' for f in findings]
                or ["The round's record holds no finding left unfixed."]),
    ]
    return _shared_pr_record('\n\n'.join(parts))


def publish_ready(repo, lane, record, fetch=True):
    """L1-L3: publish the checked head as a PR.

    A failed git or hosting call is a ValueError too: the lane stays unpublished
    and the caller's retry resumes here. With `fetch` false (a round's publish,
    which takes no turn) main is read from the ref already held (`tracked_main`).
    """
    # The lane runner (harness/workers/scripts/round.py) calls this in its own
    # process, which keeps the git guard's mark, and the push and the PR ref
    # written here are this script's (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    try:
        return _publish_ready(repo, lane, record, fetch=fetch)
    except (SystemExit, subprocess.SubprocessError) as exc:
        raise ValueError(f'PR readiness stopped: {exc}') from exc


def lane_input_files(home, lane):
    """The lane's escalations and their answers and withdrawals in the main
    checkout, as repository paths; they go into the lane's PR (item 4)."""
    records = _records()
    items = {r.get("id") for _, r in records.listing(home, records.INPUT_ITEMS) if r.get("lane") == lane}
    found = []
    for directory, field in ((records.INPUT_ITEMS, "id"), (records.INPUT_ANSWERS, "input"),
                             (records.INPUT_WITHDRAWALS, "input")):
        found += [f"{directory}/{identity}.json" for identity, r in records.listing(home, directory)
                  if r.get(field) in items]
    return found


def run_common_check(tree, commit):
    """Judge a checkout with the repository's common check."""
    command = _todo_v3().check_command(tree)
    checked = subprocess.run(command, shell=True, cwd=tree, capture_output=True, text=True)
    if checked.returncode:
        tail = " ".join((checked.stdout + checked.stderr).strip().splitlines()[-20:])
        raise ValueError(f"the check `{command}` fails at {commit[:12]}: {tail}")


def check_merge_candidate(repo, candidate):
    """Run the common check on the exact local PR merge candidate."""
    with tempfile.TemporaryDirectory(prefix="session-pr-check-") as scratch:
        tree = Path(scratch) / "tree"
        git(repo, "worktree", "add", "--detach", "-q", str(tree), candidate)
        try:
            run_common_check(tree, candidate)
        finally:
            git(repo, "worktree", "remove", "--force", str(tree))


def record_commit(repo, lane, entry, contract, head, main, outcome):
    """Build the lane's record commit, whose only parent is the judged head
    (local-main-pr-only item 4); returns its id.

    It is built in a temporary detached checkout of the judged head, which is
    removed afterwards, so neither the main checkout nor the lane's worktree
    changes. The records and Specs main added or modified, where the
    judged head left them as they were at its base, are put there for
    `preflight` to judge the outcome against, and left out of the commit
    unless `finish` edits them there.
    The repository's common check runs at the record commit, with those
    records and Specs of main beside it as the merge has them. A failed check
    stops readiness before a PR is opened or updated.
    """
    records = _records()
    spec = _load("spec")
    registry = _load("registry")
    home = records.main_checkout(repo)
    scratch = Path(tempfile.mkdtemp(prefix=f"farm-records-{lane}-"))
    tree = scratch / "tree"
    git(repo, "worktree", "add", "--detach", "-q", str(tree), head)
    try:
        # What main added or modified since the lane's base, where
        # the lane left the path as it was; restored after the judgement.
        base = git(repo, "merge-base", head, main).strip()
        def changed(tip):
            return {p for p in git(repo, "diff", "--name-only", "-z", "--diff-filter=AM", base, tip,
                                   "--", *records.ALL_DIRS, "docs/specs").split("\0") if p}
        overlay = {}
        for path in sorted(changed(main) - changed(head)):
            shown = subprocess.run(("git", "-C", str(repo), "show", f"{main}:{path}"),
                                   capture_output=True, check=True).stdout
            overlay[path] = ((tree / path).read_bytes() if (tree / path).exists() else None, shown)
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(shown)
        for path in lane_input_files(home, lane):
            if not (tree / path).exists():
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(records.locate(home, path), tree / path)
        if spec.binding(tree, contract, entry) is not None:
            spec.preflight(tree, contract, entry, head, outcome)
            spec.finish(tree, contract, entry, head, outcome, lane=lane)
        registry.close(tree, lane, _now())
        # A path `finish` edited keeps its edit: that edit is the record
        # commit's tree (item 4); one it left as main has it goes back.
        kept_out = {}
        for path, (original, shown) in overlay.items():
            if (tree / path).exists() and (tree / path).read_bytes() != shown:
                continue
            kept_out[path] = shown
            if original is None:
                (tree / path).unlink(missing_ok=True)
            else:
                (tree / path).write_bytes(original)
        # Only records and Spec edits: acceptance run there leaves other files.
        git(tree, "add", "-A", "--", *[d for d in records.ALL_DIRS if (tree / d).exists()], "docs/specs")
        written = git(tree, "write-tree").strip()
        commit = git(repo, "commit-tree", written, "-p", head,
                     "-m", f"farm: records of lane {lane} at {head}").strip()
        git(tree, "checkout", "-q", "--detach", commit)
        # The check sees the record commit beside what main added, as
        # the merge does: a state record `finish` wrote for a row only
        # main has (a relinked dependant) stands with that row's records and
        # Spec, which the commit itself does not carry.
        for path, shown in kept_out.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(shown)
        run_common_check(tree, commit)
        return commit
    finally:
        subprocess.run(("git", "-C", str(repo), "worktree", "remove", "--force", str(tree)),
                       capture_output=True)
        shutil.rmtree(scratch, ignore_errors=True)


def check_candidate(repo, lane, main, head):
    try:
        journal = json.loads(pr_journal(repo, lane).read_text())
    except (OSError, ValueError):
        journal = {}
    if is_landed(repo, main, head):
        return already_landed(lane, head, main)
    # Main never holds the lane's own commits: the PR's merged state says the
    # lane landed, and only for the head the journal names as judged.
    # A PR that cannot be read ends the call with the host's error.
    if journal.get('judged') == head and lane_landed(
            repo, repo_policy().settings(repo, required=True), main, lane, journal):
        return already_landed(lane, head, main)
    # At the judged head, trial-merge the record commit whose merge conflicted,
    # or else the PR's one commit.
    target = head
    trial = journal.get('trial') or {}
    if trial.get('judged') == head and trial.get('commit'):
        target = trial['commit']
    elif journal.get('judged') == head and journal.get('pr_head'):
        target = journal['pr_head']
    try:
        built = build_candidate(repo, lane, main, target)
    except ValueError as exc:
        return refuse(lane, [str(exc)])
    if isinstance(built, str):
        return combine_refused(lane, built)
    print(f'integrate: {lane} {head} passes candidate checks against current main {main}')
    return EXIT_READY


def _publish_ready(repo, lane, record, fetch=True):
    policy = repo_policy()
    config = policy.settings(repo, required=True)
    head = record['judged_commit']
    if (record.get('verdict') != 'ok' or not record.get('done')
            or not record.get('acceptance', {}).get('passed')
            or record['acceptance'].get('commit') != head):
        raise ValueError('PR readiness requires a done round and passing acceptance at the judged head')
    base = (fetch_main if fetch else tracked_main)(repo, config)
    issues, actual = gather_issues(repo, lane, base)
    if issues or actual != head:
        raise ValueError(f'lane is not ready at the checked head: {issues}')
    path = pr_journal(repo, lane)
    checked = check_candidate(repo, lane, base, head)
    if checked == EXIT_LANDED:
        # Nothing is built, scanned or pushed for a lane that has landed; the
        # journal stands as it is and `follow_remote` removes the lane.
        return json.loads(path.read_text()) if path.exists() else {}
    if checked == EXIT_CANDIDATE:
        # No PR: the round completes and the controller's own check-only
        # sends the lane back to rejoin main (docs/specs/controller.md item 3).
        return None
    if checked != 0:
        raise ValueError('integrate --check-only must succeed against current main')
    publication_ready(repo, config, head)
    branch = f'lane/{lane}'
    if git(repo, 'rev-parse', 'refs/heads/' + branch).strip() != head:
        raise ValueError('lane branch moved after readiness checks')
    registry = _load('registry')
    entry = registry.find(registry.registry_path(repo), lane)
    contract = _load('contract').load(_records().locate(repo, entry.contract))
    old = json.loads(path.read_text()) if path.exists() else {}
    if old.get('lane') != lane:
        old = {}
    # The outcome the record commit reconciles: the controller's when given
    # (`integrate.sh LANE --outcome ...`, kept in the PR journal), otherwise
    # DONE with a note naming the lane and the judged head.
    chosen = old.get('outcome') or {}
    outcome = argparse.Namespace(
        outcome=chosen.get('outcome') or 'DONE',
        note=chosen.get('note') or f'Landed lane {lane} at judged head {head}')
    record_head = record_commit(repo, lane, entry, contract, head, base, outcome)
    combined = build_candidate(repo, lane, base, record_head)
    if isinstance(combined, str):
        # Nothing is pushed, but the controller's check-only and every
        # recheck trial-merge this record commit, not the bare judged head,
        # so the conflict sends the lane back (item 4). `pr_head` stays the
        # lease of the last push.
        save_pr_journal(path, {**old, 'lane': lane, 'trial': dict(judged=head, commit=record_head)})
        combine_refused(lane, combined)
        return None
    body = pr_body(repo, lane, entry, contract, record, head, config)
    title = pr_title(lane, contract)
    # The one commit the PR holds: the record commit merged with `base`, on
    # `base`, whose message is the PR's title and body. The lane's own commits
    # are neither pushed nor merged.
    pr_head = git(repo, 'commit-tree', combined[0], '-p', base, '-m', f'{title}\n\n{body}').strip()
    host = hosting(repo, config)
    if config['service'] == 'local':
        # The farm merges this exact candidate, the merge of `base` and the
        # one commit, so the common check judges it with main's source
        # changes; a failure refuses the clean merge.
        candidate = build_candidate(repo, lane, base, pr_head)
        if isinstance(candidate, str):
            raise ValueError(candidate)
        check_merge_candidate(repo, candidate[1])
        evidence = _shared_pr_record(dict(
            judged=head, verdict=record['verdict'], acceptance=record['acceptance'],
            common_check=dict(passed=True, commit=candidate[1])))
        pr = host.record_pr(branch, title, body, pr_head, base, candidate[1],
                            number=old.get('number'), evidence=evidence)
        return save_ready_pr(path, old, pr, lane, record, pr_head, head, chosen)
    prs = host.open_prs(branch)
    if len(prs) > 1:
        raise ValueError('multiple open PRs for the ready lane')
    pr = prs[0] if prs else None
    # The lease is the PR head this farm last pushed; a branch never pushed
    # must not exist on the configured remote yet.
    lease = old.get('pr_head', old.get('head', ''))
    policy.publication_scan(repo, [pr_head])
    # The remote's `pushurl` is cleared for this one command: a plain push of
    # a repository `setup_repo.py` set up fails (docs/specs/git-hooks.md item 4).
    git(repo, '-c', f"remote.{config['remote']}.pushurl=", 'push',
        f'--force-with-lease=refs/heads/{branch}:{lease}', config['remote'],
        f'{pr_head}:refs/heads/{branch}')
    old.pop('trial', None)
    save_pr_journal(path, {**old, 'lane': lane, 'pr_head': pr_head, 'judged': head,
                           'record': record.get('paths', {}).get('record')})
    # Recheck the remote branch before attaching a result or opening the PR.
    if git(repo, 'ls-remote', '--exit-code', config['remote'], 'refs/heads/' + branch).split()[0] != pr_head:
        raise ValueError('pushed head differs from the record commit')
    host.attach_status(pr_head, branch, f'Farm review and acceptance passed at judged head {head[:12]}')
    if pr is None:
        pr = host.open_pr(branch, title, body)
    else:
        if pr.get('body') != body or pr.get('title') != title:
            host.update_pr(pr['number'], title, body)
        # Each publish pushes a new record commit, and the PR was read before
        # the push: read it back until the service shows the pushed head.
        for delay in (*GH_READ_DELAYS, None):
            pr = host.read_pr(pr['number'])
            if head_matches(pr, pr_head) or delay is None:
                break
            time.sleep(delay)
    pr_identity(pr, config, lane, pr_head, pr['number'])
    return save_ready_pr(path, old, pr, lane, record, pr_head, head, chosen)


def save_ready_pr(path, old, pr, lane, record, pr_head, head, chosen):
    result = dict(lane=lane, repository=pr['destination_repository'], number=pr['number'],
                  head=pr_head, pr_head=pr_head, judged=head, url=pr['url'], stage='ready',
                  record=record.get('paths', {}).get('record'),
                  **({'outcome': chosen} if chosen else {}))
    # Retain the merge-attempt journal on an idempotent readiness retry.
    if old.get('head') == pr_head and old.get('number') == result['number']:
        result = {**old, **result}
    save_pr_journal(path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true",
                        help="report and stop; do not merge")
    parser.add_argument("--outcome", choices=("DONE", "CONTINUE"))
    parser.add_argument("--note", help="controller's post-landing reconciliation evidence")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()

    try:
        config = repo_policy().settings(repo, required=True)
    except ValueError as exc:
        return refuse(args.lane, [str(exc)])
    if not args.check_only:
        with integration_lock(repo) as holder:
            if holder is not None:
                return EXIT_BUSY
            given = any(getattr(args, f) is not None
                        for f in ('outcome', 'note'))
            result = (choose_outcome if given else finish_merged)(repo, args.lane, args)
        return result

    try:
        # Fetched once, before any verdict, and used for every judgement below.
        main = fetch_main(repo, config)
    except FetchFailed as exc:
        print(f"{exc}, so there is no verdict for {args.lane}", file=sys.stderr)
        return EXIT_FETCH
    issues, head = gather_issues(repo, args.lane, main=main)
    if issues:
        return refuse(args.lane, issues)
    assert head is not None
    try:
        checked = check_candidate(repo, args.lane, main, head)
    except ValueError as exc:
        # A PR that cannot be read ends check_candidate with the host's error,
        # reported as its other errors are (docs/specs/git-hooks.md item 2).
        return refuse(args.lane, [str(exc)])
    return EXIT_READY if checked == EXIT_LANDED else checked


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    sys.exit(main())
