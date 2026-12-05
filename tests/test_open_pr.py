"""scripts/open_pr.py opens the session PR on the configured service.

Ground: failure f-ah-20261116-145326. On a repository whose
`.agent-harness.json` names Bitbucket, `open_pr.py open` pushed the branch and
then asked GitHub's API for its PRs, so no PR was opened.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from git_fixtures import reached_without_mark, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import open_pr as O  # noqa: E402

BRANCH = 'records/demo'
CONFIG = dict(service='bitbucket', repository='workspace/demo', remote='bitbucket',
              main_branch='main', landing_mode='pr')


def git(root, *args):
    done = subprocess.run(['git', '-C', str(root), *args],
                          capture_output=True, text=True, env=unmarked())
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def bitbucket_pr(number, title, body):
    def side(branch):
        return dict(branch=dict(name=branch), commit=dict(hash='0' * 12),
                    repository=dict(full_name='workspace/demo'))
    return dict(id=number, title=title, description=body, state='OPEN',
                links=dict(html=dict(href=f'https://bitbucket.org/workspace/demo/pull-requests/{number}')),
                source=side(BRANCH), destination=side('main'))


@pytest.fixture
def session(tmp_path, monkeypatch):
    """A checkout on BRANCH with its body file, a bare remote named as the
    config names it, and a fake Bitbucket API holding `open` PRs."""
    repo, bare = tmp_path / 'repo', tmp_path / 'remote.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(tmp_path, 'init', '-q', '-b', 'main', str(repo))
    git(repo, 'config', 'user.name', 'Test')
    git(repo, 'config', 'user.email', 'test@example.invalid')
    (repo / 'a.txt').write_text('a\n')
    (repo / '.agent-harness.json').write_text(json.dumps(CONFIG) + '\n')
    git(repo, 'add', 'a.txt', '.agent-harness.json')
    git(repo, 'commit', '-q', '-m', 'Fixture')
    git(repo, 'switch', '-q', '-c', BRANCH)
    git(repo, 'remote', 'add', 'bitbucket', str(bare))
    reached_without_mark(monkeypatch)  # open_pr.py removes the mark as it starts.
    O.draft(repo).write_text('## What\n\nDemo.\n\n## Check\n\n## Left out\n\n')

    integrate = O._integrate()
    def no_gh(*args, **kwargs):
        raise AssertionError(f'gh called for a Bitbucket repository: {args[1:4]}')
    monkeypatch.setattr(integrate, 'gh_json', no_gh)
    monkeypatch.setattr(integrate, 'gh_read', no_gh)

    state = dict(prs=[], writes=[])
    def request(self, method, path, body=None, query=None):
        if method == 'GET' and path == 'pullrequests':
            return dict(values=state['prs'])
        state['writes'].append((method, path, body))
        if method == 'POST' and path == 'pullrequests':
            pr = bitbucket_pr(7, body['title'], body['description'])
            state['prs'].append(pr)
            return pr
        return {}
    monkeypatch.setattr(integrate.Bitbucket, 'request', request)
    return repo, bare, state


def test_open_creates_the_pr_on_bitbucket_when_the_config_names_bitbucket(session):
    repo, bare, state = session

    result = O.open_pr(repo)

    assert result == dict(number=7, url='https://bitbucket.org/workspace/demo/pull-requests/7')
    assert git(bare, 'rev-parse', BRANCH) == git(repo, 'rev-parse', 'HEAD')
    [(method, path, body)] = state['writes']
    assert (method, path) == ('POST', 'pullrequests')
    assert body['title'] == BRANCH
    assert body['description'].startswith('## What')
    assert body['source'] == dict(branch=dict(name=BRANCH))
    assert body['destination'] == dict(branch=dict(name='main'))


def test_open_updates_the_open_bitbucket_pr_of_the_branch(session):
    repo, _, state = session
    state['prs'].append(bitbucket_pr(9, 'old title', 'old body'))

    result = O.open_pr(repo)

    assert result == dict(number=9, url='https://bitbucket.org/workspace/demo/pull-requests/9')
    [(method, path, body)] = state['writes']
    assert (method, path) == ('PUT', 'pullrequests/9')
    assert body['title'] == BRANCH
    assert body['description'].startswith('## What')
