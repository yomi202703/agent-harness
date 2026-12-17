#!/usr/bin/env python3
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
from one_line_parser import OneLineParser

HERE = Path(__file__).resolve().parent


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"integrate: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


OWN_TREE = HERE.parents[1]
CODE_DIRECTORIES = ("harness", "scripts")


def own_head() -> str:
    done = subprocess.run(("git", "-C", str(OWN_TREE), "rev-parse", "--verify", "-q", "HEAD"),
                          capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


LOADED_AT = own_head()


def code_moved() -> bool:
    now = own_head()
    if not LOADED_AT or not now or now == LOADED_AT:
        return False
    done = subprocess.run(("git", "-C", str(OWN_TREE), "diff", "--name-only", "--no-renames", "-z",
                           LOADED_AT, now, "--", *CODE_DIRECTORIES), capture_output=True, text=True)
    return done.returncode != 0 or any(name.endswith(".py") for name in done.stdout.split("\0"))


def git(repo: Path, *args: str, given: str | None = None) -> str:
    result = subprocess.run(("git", "-C", str(repo)) + args,
                            input=given, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(
            f"integrate: git {' '.join(args)} failed in {repo}: "
            f"{result.stderr.strip()}")
    return result.stdout


RECEIPT_ROOT = "_dev/farm/"


def _is_receipt_path(status_line: str) -> bool:
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def commits_with_paths(repo: Path, base: str, head: str
                       ) -> list[tuple[str, str, list[str]]]:
    out = []
    revs = git(repo, "rev-list", "--no-merges", f"{base}..{head}").split()
    for sha in revs:
        subject = git(repo, "log", "-1", "--format=%s", sha).strip()
        changed = git(repo, "show", "--name-only", "--format=", sha).split("\n")
        out.append((sha, subject, [p for p in changed if p]))
    return out


def lane_own_files(repo: Path, lane: str, entry) -> list[str]:
    records = _records()
    home = records.main_checkout(repo)
    own = [entry.contract]
    found = records.lane_open_record(home, lane)
    if found is not None:
        own.append(records.repo_path(home, found))
    return own


def _blob(repo: Path, rev: str, path: str) -> str:
    return subprocess.run(("git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{rev}:{path}"),
                          capture_output=True, text=True).stdout.strip()


def own_file_issues(repo: Path, entry, head: str, own: list[str]) -> tuple[list[str], list[str]]:
    added = git(repo, "log", "--format=%H", "--diff-filter=A",
                f"{entry.base_commit}..{head}", "--", own[-1]).split()
    if len(own) < 2 or not added:
        return [], []
    opened = added[-1]
    issues = []
    for path in own:
        if _blob(repo, opened, path) != _blob(repo, head, path):
            issues.append(f"{path}: the lane's own file differs at {head[:12]} from what its open "
                          f"commit {opened[:12]} wrote")
    return own, issues


def admission_file_issues(repo: Path, entry, contract, head: str) -> tuple[list[str], list[str]]:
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
        if migrated_unit(repo, admitted, head, path):
            continue
        if _blob(repo, admitted, path) != _blob(repo, head, path):
            issues.append(f"{path}: the admission's file differs at {head[:12]} from what its admission "
                          f"commit {admitted[:12]} wrote")
    return files, issues


def migrated_unit(repo: Path, admitted: str, head: str, path: str) -> bool:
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

    if not entry.is_open:
        return [f"lane {lane} was closed at {entry.closed_at}, so there is nothing here to integrate as a closed lane "
                "has already landed and its contract may have been edited since"], None

    worktree = registry_mod.worktree_path(entry)
    if not (worktree / ".git").exists():
        return [f"worktree: {worktree} is not a git worktree"], None

    dirty = git(worktree, "status", "--porcelain", "--untracked-files=all").strip()
    for line in dirty.splitlines():
        if line.strip() and not _is_receipt_path(line):
            issues.append(f"(a) uncommitted: {line.strip()}")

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

    head = git(worktree, "rev-parse", "HEAD").strip()
    if len(head) != 40:
        return issues + [f"(e) head {head!r} is not a commit object id"], None

    base = entry.base_commit
    joined = subprocess.run(("git", "-C", str(repo), "merge-base", head, main),
                            capture_output=True, text=True)
    if joined.returncode == 0 and _is_ancestor(repo, base, joined.stdout.strip()):
        base = joined.stdout.strip()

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
    return _is_ancestor(repo, head, main)


@contextlib.contextmanager
def integration_lock(repo: Path):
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
          f"landed on main {main[:12]}, so there is nothing to land")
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


MERGE_405_DELAYS = (2, 5, 10)


def merge_retrying(service, attempt):
    for delay in ((*MERGE_405_DELAYS, None) if service == 'github' else (None,)):
        try:
            return attempt()
        except GhError as exc:
            if delay is None or '405' not in exc.stderr:
                raise
        time.sleep(delay)


TASK_READ_SECONDS = 5
TASK_WAIT_SECONDS = 60


class MergeRefused(ValueError):
    pass


def await_merge(host, number, link, *, sleep=None, clock=None):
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


GH_READ_DELAYS = (2, 5)


def gh_read(repo, *argv):
    return gh_json(repo, *argv)



def head_matches(pr, head):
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
                    state='merged' if pr.get('merged') or pr.get('merged_at') else 'open' if pr['state'] == 'open'
                    else 'closed')

    def open_prs(self, branch):
        prs = gh_read(self.repo, 'api', '--method', 'GET', f"repos/{self.repository}/pulls",
                      '-f', 'state=open', '-f', f"head={self.repository.split('/')[0]}:{branch}",
                      '-f', f"base={self.config['main_branch']}")
        return [self.form(pr) for pr in prs]

    def merged_prs(self, branch):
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

    def __init__(self, message, stderr, status=None, detail=''):
        super().__init__(message, stderr)
        self.status = status
        self.message = detail


def error_message(text):
    try:
        found = json.loads(text)
        return str(found['error']['message'])
    except (ValueError, KeyError, TypeError):
        return text.strip()


BITBUCKET_API = 'https://api.bitbucket.org/2.0'
BITBUCKET_KEYCHAIN = 'agent-harness-bitbucket'


def bitbucket_credential():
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
        return [pr for pr in map(self.form, prs)
                if pr['state'] == 'open' and pr['source_branch'] == branch
                and pr['destination_branch'] == self.config['main_branch']]

    def merged_prs(self, branch):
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
        if not head_matches(self.read_pr(number), head):
            raise ValueError(f'PR #{number} source commit is not the published head {head[:12]}, so it is not merged')
        status, headers, _ = self.exchange('POST', f'pullrequests/{number}/merge', query={'async': 'true'},
                                           body=dict(merge_strategy='merge_commit', close_source_branch=False))
        location = next((value for key, value in headers.items() if key.lower() == 'location'), None)
        return location if status == 202 and location else None

    def read_task(self, link):
        return self.read(link)

    def close_pr(self, number):
        self.request('POST', f'pullrequests/{number}/decline')
        return True

    def attach_status(self, commit, branch, description):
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
            pr['checked_merge'] = pr['merge_commit']
            save_pr_journal(self.path(number), pr)
            problems = fast_forward_main(repo, pr['merge_commit'], self.main_ref)
            if problems:
                raise ValueError(', '.join(problems))
            pr['state'] = 'merged'
            save_pr_journal(self.path(number), pr)
            git(self.repo, 'update-ref', '-d', self.candidate_ref(number))


def hosting(repo, config):
    return {'github': GitHub, 'bitbucket': Bitbucket, 'local': LocalGit}[config['service']](repo, config)


def pr_read(repo, config, number):
    return hosting(repo, config).read_pr(number)


def pr_placed(pr, config, lane, number):
    repository = config.get('repository')
    return (pr['number'] == int(number) and pr['destination_repository'] == repository
            and pr['destination_branch'] == config['main_branch']
            and pr['source_repository'] == repository
            and pr['source_branch'] == f'lane/{lane}')


class ClosedUnmerged(ValueError):
    pass


def pr_identity(pr, config, lane, head, number):
    try:
        if not pr_placed(pr, config, lane, number) or not head_matches(pr, head):
            raise ValueError('PR repository, lane, base or approved head differs')
        if pr['state'] == 'closed':
            raise ClosedUnmerged('PR is closed without merge and not landed')
    except (KeyError, TypeError) as exc:
        raise ValueError('PR identity cannot be established') from exc


class FetchFailed(SystemExit):
    pass


def fetch_main(repo, config):
    policy = repo_policy()
    try:
        return policy.selected_main(repo, config)
    except policy.PolicyError as exc:
        raise FetchFailed(f'integrate: cannot read selected main: {exc}') from exc


def tracked_main(repo, config):
    policy = repo_policy()
    try:
        return policy.value(repo, 'rev-parse', '--verify',
                            f'{policy.selected_main_ref(config)}^{{commit}}')
    except policy.PolicyError as exc:
        raise FetchFailed(f'integrate: cannot read selected main: {exc}') from exc


def remote_held_heads(repo, config, base, head):
    listed = git(repo, 'ls-remote', '--heads', config['remote'])
    tips = sorted({line.split()[0] for line in listed.splitlines() if line.strip()})
    held = [seen[0] for seen in (line.split() for line in git(
                repo, 'cat-file', '--batch-check', given=''.join(f'{tip}\n' for tip in tips)).splitlines())
            if len(seen) == 3 and seen[1] == 'commit']
    parents = {}
    for line in git(repo, 'rev-list', '--parents', head, '--not', base).splitlines():
        commit, *above = line.split()
        parents[commit] = above
    reached = set(git(repo, 'rev-list', '--stdin',
                      given=''.join(f'{tip}\n' for tip in held) + f'^{base}\n').splitlines())
    found = {commit for commit in parents if commit in reached}
    below = {parent for commit in found for parent in parents[commit]}
    return sorted(found - below)


def pr_journal(repo, lane):
    if not re_lane(lane):
        raise ValueError('invalid lane name')
    return repo_policy().common_dir(repo) / 'agent-harness-pr' / (lane + '.json')


def re_lane(lane):
    return re.fullmatch(r'[a-z0-9]+(?:[-.][a-z0-9]+)*', lane)


def save_pr_journal(path, data):
    _todo_v3().atomic_write(path, json.dumps(data, indent=2) + '\n')


def clear_added_untracked(repo, current, target):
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
                f"{target[:12]} adds, so nothing was changed" for path in differing], {}
    kept = {path: (repo / path).read_bytes() for path in equal}
    for path in equal:
        (repo / path).unlink()
    return [], kept


def restore_untracked(repo, kept):
    for path, data in kept.items():
        if not (repo / path).exists():
            (repo / path).write_bytes(data)


def fast_forward_main(repo, target, main_ref=None):
    branch = subprocess.run(("git", "-C", str(repo), "symbolic-ref", "-q", "HEAD"),
                            capture_output=True, text=True).stdout.strip()
    main_ref = main_ref or repo_policy().main_ref(repo)
    if branch != main_ref:
        return [f"{repo} is not on main ({branch or 'detached'}), so local main was not fast-forwarded"]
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
        return [f"harnessctl install failed (exit {done.returncode}): {tail}, so run it by hand: {shlex.join(argv)}"]
    return []


def follow_remote(repo, config, also=()):
    main = fetch_main(repo, config)
    old = followed_base(repo) or main_head(repo)
    if config['service'] != 'local':
        problems = fast_forward_main(repo, main)
        if problems:
            return problems
    if code_moved():
        return follow_in_landed_code(repo, old, main, also)
    return follow_landed(repo, config, old, main, also)


def follow_in_landed_code(repo, old, main, also=()):
    with tempfile.TemporaryDirectory() as scratch:
        held = Path(scratch) / "problems.json"
        argv = [sys.executable, str(OWN_TREE / "harness/farm/follow.py"), "follow-landed", "--repo", str(repo),
                "--old", old, "--main", main, "--problems", str(held),
                *(word for lane in also for word in ("--also", lane))]
        sys.stdout.flush()
        sys.stderr.flush()
        done = subprocess.run(argv, stdin=subprocess.DEVNULL)
        try:
            problems = json.loads(held.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            problems = None
    if done.returncode == 0 and isinstance(problems, list):
        return problems
    return [f"the rest of the follow, run by `follow.py follow-landed` in the code main now holds, exited "
            f"{done.returncode} without returning what it left unfinished"]


def follow_landed(repo, config, old, main, also=()):
    if config['service'] != 'local':
        delete_merged_branches(repo, config, main)
    lanes = closed_by(repo, old, main)
    write_landed(repo, old, main, lanes)
    unlinked = tell_linked(repo, old, main, lanes)
    closing = list(dict.fromkeys([*lanes, *also]))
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
                *unlinked, *installed]
    if not (unclosed or unlinked or installed):
        record_followed(repo, main)
    return problems


BRANCHES_WITHOUT_PR = Path("_dev/farm/controller/branches-without-pr.json")
BITBUCKET_PAGELEN = 50
BITBUCKET_BRANCHES_PER_LISTING = 20
GITHUB_PER_PAGE = 100


def remote_heads(repo, remote):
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
    if not heads:
        return {}
    history = set(git(repo, "rev-list", main).split())
    return {branch: commit for branch, commit in heads.items() if commit in history}


def merged_branches(repo, config, main):
    heads = remote_heads(repo, config['remote'])
    heads.pop(config['main_branch'], None)
    return held_by(repo, main, heads)


def _bitbucket_listing(host, branches):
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
    main = config['main_branch']
    merged = any(pr['state'] == 'merged' and pr['source_branch'] == branch
                 and pr['destination_branch'] == main and head_matches(pr, commit) for pr in prs)
    open_from = any(pr['state'] == 'open' and pr['source_branch'] == branch for pr in prs)
    open_into = any(pr['state'] == 'open' and pr['destination_branch'] == branch for pr in prs)
    return merged and not open_from and not open_into


def delete_merged_branches(repo, config, main):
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
    listings = []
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
    merge = git(repo, "log", "--first-parent", "--diff-filter=A", "--format=%H", f"{old}..{new}",
                "--", f"{_records().LANES_CLOSED}/").split()
    return next((commit for commit in reversed(merge)
                 if lane in closed_by(repo, f"{commit}^", commit)), new)


def tell_linked(repo, old, new, lanes):
    problems = []
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    import board_service
    home = _records().main_checkout(Path(repo)).resolve()
    for lane in lanes:
        try:
            board_service.record_merge(board_service.B.state_directory(), home, lane, merge_of(repo, lane, old, new))
        except Exception as exc:
            problems.append(f"lane {lane}: its merge was not written to the board: {exc}")
    return problems


def home_word(path):
    home = Path.home()
    if not Path(path).is_relative_to(home):
        return shlex.quote(str(path))
    rest = Path(path).relative_to(home).as_posix()
    return "~" if rest == "." else f"~/{shlex.quote(rest)}"


def write_landed(repo, old, new, lanes):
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
            command = (f"cd {home_word(repo)} && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py "
                       f"answer --id {identity} --text W")
            decision = (f"Lane {lane} of row {row or '(none)'} landed on main in merge {merge}, and nothing waits on "
                        f"this item, which `{command}` answers without resuming a lane.")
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
    return _todo_v3().row_tree(Path(repo), row_id)


def require_local_lane(repo, lane, host, pr):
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


def ready_again(repo, lane, host, pr, journal):
    with _todo_v3().queue_lock(repo):
        require_local_lane(repo, lane, host, pr)
    try:
        record = json.loads(Path(journal['record']).read_text())
        journal = _publish_ready(repo, lane, record)
    except FetchFailed:
        raise
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, SystemExit) as exc:
        print(f'integrate: {lane}: PR readiness stopped: {exc}', file=sys.stderr)
        return EXIT_PREPARATION
    return EXIT_CANDIDATE if journal is None else journal


def merge_local_lane(repo, config, lane, host, pr, journal):
    repo = _records().main_checkout(repo)
    todo = _todo_v3()
    number = pr['number']
    if pr['base_commit'] != fetch_main(repo, config):
        journal = ready_again(repo, lane, host, pr, journal)
        if isinstance(journal, int):
            return journal
        pr = host.read_pr(number)
    pr_identity(pr, config, lane, journal['pr_head'], number)
    if pr.get('judged') != journal['judged']:
        raise ValueError('local PR judged head differs from the ready lane')
    with todo.queue_lock(repo):
        require_local_lane(repo, lane, host, pr)
        host.merge_pr(number, journal['pr_head'], candidate=pr['merge_commit'])
    return EXIT_READY


def moved_beyond_records(repo, pushed, main):
    base = git(repo, 'rev-parse', pushed + '^1').strip()
    if base == main:
        return False
    changed = git(repo, 'diff', '--name-only', '--no-renames', '-z', base, main).split('\0')
    return any(path and not path.startswith(('docs/', 'contracts/')) for path in changed)


def merge_hosted_lane(repo, config, lane, host, pr, journal):
    repo = _records().main_checkout(repo)
    todo = _todo_v3()
    pushed = journal.get('pr_head', journal.get('head'))
    main = fetch_main(repo, config)
    if moved_beyond_records(repo, pushed, main):
        journal = ready_again(repo, lane, host, pr, journal)
        if isinstance(journal, int):
            return journal
        pushed = journal['pr_head']
        pr = host.read_pr(journal['number'])
        pr_identity(pr, config, lane, pushed, journal['number'])
        main = fetch_main(repo, config)
    built = build_candidate(repo, lane, main, pushed)
    if isinstance(built, str):
        return combine_refused(lane, built)

    def attempt():
        with todo.queue_lock(repo):
            require_local_lane(repo, lane, host, pr)
            return host.merge_pr(pr['number'], pushed)

    return EXIT_READY, merge_retrying(config['service'], attempt)


def finish_merged(repo, lane, args):
    try:
        config = repo_policy().settings(repo, required=True)
        host = hosting(repo, config)
        journal = json.loads(pr_journal(repo, lane).read_text())
        number = journal['number']
        pushed = journal.get('pr_head', journal.get('head'))
        hosted = config['service'] != 'local'
        pr = host.read_pr(number)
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
    print(f"integrate: {lane} PR #{number} merged, and local main carries it and the lane is removed")
    return EXIT_READY




def choose_outcome(repo, lane, args):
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
    return f'{Path(contract.spec).stem} ({lane})' if contract.spec else lane


def report_refusal(repo, config):
    if config['service'] == 'local':
        return None
    policy = repo_policy()

    def refused(text):
        shared = _shared_pr_record(text)
        try:
            policy.scan_text(repo, shared, "the PR body's landing report")
        except policy.PolicyError:
            return True
        return str(Path.home()) in shared

    return refused


def pr_body(repo, lane, entry, contract, record, head, config, main):
    def section(title, lines):
        return f'## {title}\n\n' + '\n'.join(lines)
    items = record['open_items'] if isinstance(record.get('open_items'), list) else record.get('findings', [])
    findings = [(f.get('finding', '') if isinstance(f, dict) else str(f)).removeprefix('- ') for f in items]
    parts = [
        section('What', [f'Row `{contract.row_id}`; Spec `{contract.spec}`.']),
        section('Check', [
            f'Round verdict: {record["verdict"]}.',
            f'Acceptance at `{head}`: '
            f'{json.dumps(_shared_pr_record(record["acceptance"]), ensure_ascii=False)}']),
        *_load('landing_report').sections(Path(repo), main, head, refused=report_refusal(repo, config)),
        section('Left out', [f'- {f}' for f in findings]
                or ["The round's record holds no finding left unfixed."]),
    ]
    return _shared_pr_record('\n\n'.join(parts))


def publish_ready(repo, lane, record, fetch=True):
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    try:
        return _publish_ready(repo, lane, record, fetch=fetch)
    except (SystemExit, subprocess.SubprocessError) as exc:
        raise ValueError(f'PR readiness stopped: {exc}') from exc


def lane_input_files(home, lane):
    records = _records()
    items = {r.get("id") for _, r in records.listing(home, records.INPUT_ITEMS) if r.get("lane") == lane}
    found = []
    for directory, field in ((records.INPUT_ITEMS, "id"), (records.INPUT_ANSWERS, "input"),
                             (records.INPUT_WITHDRAWALS, "input")):
        found += [f"{directory}/{identity}.json" for identity, r in records.listing(home, directory)
                  if r.get(field) in items]
    return found


def publication_commit(repo, tree, parent, inputs):
    records = _records()
    home = records.main_checkout(repo)
    with tempfile.TemporaryDirectory(prefix="publication-commit-") as scratch:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(scratch) / "index"))
        env.pop("AGENT_HARNESS_GIT_GUARD", None)

        def run(*args):
            done = subprocess.run(("git", "-C", str(repo), *args), capture_output=True, text=True, env=env)
            if done.returncode:
                raise ValueError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
            return done.stdout.strip()

        run("read-tree", tree)
        for path in inputs:
            if not _blob(repo, tree, path):
                blob = run("hash-object", "-w", str(records.locate(home, path)))
                run("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}")
        return run("commit-tree", run("write-tree"), "-p", parent, "-m", "farm: publication scan")


class CheckFailed(ValueError):
    def __init__(self, message, command, tail):
        super().__init__(message)
        self.command, self.tail = command, tail


def run_common_check(repo, main, tree, commit):
    command = _todo_v3().main_check_command(repo, main)
    import run_marks
    env = run_marks.mark_command(dict(os.environ))
    with tempfile.TemporaryFile() as output:
        checked = subprocess.Popen(command, shell=True, cwd=tree, stdout=output, stderr=subprocess.STDOUT, env=env)
        try:
            checked.wait()
        finally:
            if checked.poll() is None:
                checked.kill()
                checked.wait()
            run_marks.after_command(env, repository=_records().main_checkout(Path(repo)), runner="common check",
                                    cwd=tree)
        output.seek(0)
        said = output.read().decode("utf-8", "replace")
    if checked.returncode:
        tail = " ".join(said.strip().splitlines()[-20:])
        raise CheckFailed(f"the check `{command}` fails at {commit[:12]}: {tail}", command, tail)


def check_merge_candidate(repo, candidate, main):
    with tempfile.TemporaryDirectory(prefix="session-pr-check-") as scratch:
        tree = Path(scratch) / "tree"
        git(repo, "worktree", "add", "--detach", "-q", str(tree), candidate)
        try:
            run_common_check(repo, main, tree, candidate)
        finally:
            git(repo, "worktree", "remove", "--force", str(tree))


def check_landing_tree(repo, lane, main, head, landing, record):
    line = accepted_line(record)
    if line is not None and line == _todo_v3().main_check_command(repo, main) and _is_ancestor(repo, main, head):
        return
    try:
        check_merge_candidate(repo, landing, main)
    except CheckFailed as merged:
        try:
            check_merge_candidate(repo, main, main)
        except CheckFailed as alone:
            raise ValueError(
                f"the check `{alone.command}` fails on main {main[:12]} alone (its output ends: {alone.tail}) "
                f"and on the tree that would land, {landing[:12]}, which is lane {lane} merged with it (its output "
                f"ends: {merged.tail}), so main has to be mended before this lane can land and this waits for the "
                f"owner") from alone
        raise ValueError(
            f"the check `{merged.command}` fails on the tree that would land, {landing[:12]}, which is lane "
            f"{lane} merged with main {main[:12]}, though main passes it alone: {merged.tail}") from merged


def accepted_line(record):
    acceptance = record.get('acceptance') or {}
    line = acceptance.get('check_line')
    return line if acceptance.get('fresh') is True and isinstance(line, str) and line else None


def record_commit(repo, lane, entry, contract, head, main, outcome):
    records = _records()
    spec = _load("spec")
    registry = _load("registry")
    home = records.main_checkout(repo)
    scratch = Path(tempfile.mkdtemp(prefix=f"farm-records-{lane}-"))
    tree = scratch / "tree"
    git(repo, "worktree", "add", "--detach", "-q", str(tree), head)
    try:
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
        kept_out = {}
        for path, (original, shown) in overlay.items():
            if (tree / path).exists() and (tree / path).read_bytes() != shown:
                continue
            kept_out[path] = shown
            if original is None:
                (tree / path).unlink(missing_ok=True)
            else:
                (tree / path).write_bytes(original)
        git(tree, "add", "-A", "--", *[d for d in records.ALL_DIRS if (tree / d).exists()], "docs/specs")
        written = git(tree, "write-tree").strip()
        commit = git(repo, "commit-tree", written, "-p", head,
                     "-m", f"farm: records of lane {lane} at {head}").strip()
        git(tree, "checkout", "-q", "--detach", commit)
        for path, shown in kept_out.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(shown)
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
    if journal.get('judged') == head and lane_landed(
            repo, repo_policy().settings(repo, required=True), main, lane, journal):
        return already_landed(lane, head, main)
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
        return json.loads(path.read_text()) if path.exists() else {}
    if checked == EXIT_CANDIDATE:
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
    chosen = old.get('outcome') or {}
    outcome = argparse.Namespace(
        outcome=chosen.get('outcome') or 'DONE',
        note=chosen.get('note') or f'Landed lane {lane} at judged head {head}')
    if config['service'] != 'local':
        merged = build_candidate(repo, lane, base, head)
        if not isinstance(merged, str):
            inputs = lane_input_files(_records().main_checkout(repo), lane)
            policy.publication_scan(repo, [publication_commit(repo, merged[0], base, inputs)])
    record_head = record_commit(repo, lane, entry, contract, head, base, outcome)
    combined = build_candidate(repo, lane, base, record_head)
    if isinstance(combined, str):
        save_pr_journal(path, {**old, 'lane': lane, 'trial': dict(judged=head, commit=record_head)})
        combine_refused(lane, combined)
        return None
    body = pr_body(repo, lane, entry, contract, record, head, config, base)
    title = pr_title(lane, contract)
    held = [] if config['service'] == 'local' else remote_held_heads(repo, config, base, head)
    pr_head = git(repo, 'commit-tree', combined[0], '-p', base, *(arg for each in held for arg in ('-p', each)),
                  '-m', f'{title}\n\n{body}').strip()
    check_landing_tree(repo, lane, base, head, pr_head, record)
    host = hosting(repo, config)
    if config['service'] == 'local':
        candidate = build_candidate(repo, lane, base, pr_head)
        if isinstance(candidate, str):
            raise ValueError(candidate)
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
    lease = old.get('pr_head', old.get('head', ''))
    policy.publication_scan(repo, [pr_head])
    git(repo, '-c', f"remote.{config['remote']}.pushurl=", 'push',
        f'--force-with-lease=refs/heads/{branch}:{lease}', config['remote'],
        f'{pr_head}:refs/heads/{branch}')
    old.pop('trial', None)
    save_pr_journal(path, {**old, 'lane': lane, 'pr_head': pr_head, 'judged': head,
                           'record': record.get('paths', {}).get('record')})
    if git(repo, 'ls-remote', '--exit-code', config['remote'], 'refs/heads/' + branch).split()[0] != pr_head:
        raise ValueError('pushed head differs from the record commit')
    host.attach_status(pr_head, branch, f'Farm review and acceptance passed at judged head {head[:12]}')
    if pr is None:
        pr = host.open_pr(branch, title, body)
    else:
        if pr.get('body') != body or pr.get('title') != title:
            host.update_pr(pr['number'], title, body)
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
    if old.get('head') == pr_head and old.get('number') == result['number']:
        result = {**old, **result}
    save_pr_journal(path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser()
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--outcome", choices=("DONE", "CONTINUE"))
    parser.add_argument("--note")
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
        return refuse(args.lane, [str(exc)])
    return EXIT_READY if checked == EXIT_LANDED else checked


if __name__ == "__main__":
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    sys.exit(main())
