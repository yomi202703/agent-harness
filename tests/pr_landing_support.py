import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

from git_fixtures import configure, reached_without_mark, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import repo_policy as P


REPOSITORY = 'example/repo'


def run(root, *args, check=True, env=None, input=None):
    p = subprocess.run(list(args), cwd=root, capture_output=True, text=True,
                       env=env, input=input)
    if check:
        assert p.returncode == 0, p.stdout + p.stderr
    return p


def git(root, *args, check=True):
    return run(root, 'git', *args, check=check, env=unmarked()).stdout.strip()


def write(root, path, content):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content if isinstance(content, bytes) else content.encode())


def commit(root, message='Fixture'):
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', message)
    return git(root, 'rev-parse', 'HEAD')


def human(identity='one', **kwargs):
    return dict(id=identity, rows=['t-ah-20261028-100000'], type='ESCALATION', recipient='owner',
                decision='Land lane demo', evidence=['head'], status='pending', **kwargs)


def done(identity='t-ah-20261028-100001'):
    return dict(id=identity, body='Approved completed work', p=2, status='done')


def lines(*rows):
    return ''.join(json.dumps(r) + '\n' for r in rows)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    git(root, 'init', '-qb', 'main')
    git(root, 'config', 'user.name', 'Policy Test')
    git(root, 'config', 'user.email', address('policy', 'example.invalid'))
    git(root, 'config', 'commit.gpgsign', 'false')
    write(root, '.gitignore', '_dev/farm/\n')
    write(root, P.CONFIG, json.dumps(dict(service='github', repository=REPOSITORY,
                                          remote='origin', main_branch='main')) + '\n')
    write(root, 'docs/human-input.jsonl', lines(human(), human('two')))
    write(root, 'docs/TODO.done.jsonl', lines(done()))
    commit(root)
    return root


def stage(root, path, content):
    if content is None:
        (root / path).unlink()
    else:
        write(root, path, content)
    git(root, 'add', '-A')


def failure():
    return ('# f-ah-20261028-100000\n\n- id: f-ah-20261028-100000\n'
            '- premise: The guard ran.\n- source: UNKNOWN\n- broke: It did not run.\n'
            '- decision: UNKNOWN\n- provenance: date=UNKNOWN; actor=UNKNOWN; model=UNKNOWN; '
            'observed=UNKNOWN; git=UNKNOWN\n')


def event(identity='f-ah-20261028-100000'):
    return dict(repo='fixture', id=identity, state='reviewed', at='now', sha256='abc',
                scanner='fixture', denylist='fixture', became='open')




def address(local, domain='gmail.com'):
    return '@'.join((local, domain))


def confirm(repo):
    git(repo, 'config', 'agent-harness.publicationBase', git(repo, 'rev-parse', 'HEAD'))


def load_integrate():
    spec = importlib.util.spec_from_file_location('pr_landing_integrate', ROOT / 'harness/farm/integrate.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module
