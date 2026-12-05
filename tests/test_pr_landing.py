"""Normal-workflow guarantees approved in docs/specs/inv-pr-landing6.md.

GitHub's head precondition cannot lock its base: the race tests require
detection and an honest partial result.
"""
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
    git(root, 'config', 'user.email', 'policy@example.invalid')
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


def test_todo_tool_refuses_an_invalid_config_as_its_own_error(repo):
    write(repo, 'docs/TODO.jsonl', '')
    (repo / P.CONFIG).write_text('{broken')
    result = run(repo, sys.executable, str(ROOT / 'scripts/todo_v3.py'), 'validate', '--lane', 'demo', check=False)
    assert result.returncode == 1 and 'ERROR: invalid .agent-harness.json' in result.stderr
    assert 'Traceback' not in result.stderr


def confirm(repo):
    # What `confirm-publication` records once the owner's Phase 0 publication is read back.
    git(repo, 'config', 'agent-harness.publicationBase', git(repo, 'rev-parse', 'HEAD'))


def load_integrate():
    spec = importlib.util.spec_from_file_location('pr_landing_integrate', ROOT / 'harness/farm/integrate.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_lane_branched_before_the_confirmed_tip_may_publish(repo, monkeypatch):
    reached_without_mark(monkeypatch)  # integrate.py removes the mark as it starts.
    lane_base = git(repo, 'rev-parse', 'HEAD')
    stage(repo, 'docs/specs/later.md', 'main moved\n')
    commit(repo)
    confirm(repo)
    git(repo, 'checkout', '-qb', 'lane/x', lane_base)
    stage(repo, 'docs/specs/lane.md', 'lane work\n')
    load_integrate().publication_ready(repo, P.settings(repo), commit(repo))


def test_publication_scan_drops_only_the_pushers_own_identity(repo, monkeypatch):
    # The publication scan drops the pusher's exact identity line and scans
    # every other one.
    reached_without_mark(monkeypatch)  # The scripts that scan remove the mark as they start.
    git(repo, 'config', 'user.name', 'Pat Doe')
    git(repo, 'config', 'user.email', 'pat.doe.work@gmail.com')  # leak-ok
    stage(repo, 'a.txt', 'plain content\n')
    own = commit(repo)
    P.publication_scan(repo, [own])
    stage(repo, 'b.txt', 'plain content\n')
    git(repo, '-c', 'user.email=someone.else.real@gmail.com',  # leak-ok
        'commit', '-qm', 'Other author')
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])


def test_collaborator_push_drops_identities_the_remote_already_holds(repo, monkeypatch):
    # The leak-check hook's baseid filter: a collaborator's push is not refused
    # for the owner's identity already published on the configured remote.
    reached_without_mark(monkeypatch)  # The scripts that scan remove the mark as they start.
    git(repo, 'config', 'user.name', 'Owner Person')
    git(repo, 'config', 'user.email', 'owner.person.real@gmail.com')  # leak-ok
    stage(repo, 'a.txt', 'plain content\n')
    published = commit(repo)
    # The Phase 0 scan publishes nothing yet, so it still judges that identity.
    git(repo, 'config', 'user.email', 'collab.person.real@gmail.com')  # leak-ok
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])
    git(repo, 'update-ref', 'refs/remotes/origin/main', published)
    confirm(repo)
    git(repo, 'switch', '-qc', 'lane/collab')
    stage(repo, 'b.txt', 'plain content\n')
    commit(repo)
    P.publication_scan(repo, ['HEAD'])


def test_phase0_scan_leaves_out_history_the_remote_already_holds(repo, monkeypatch):
    # Spec publication-accept item 1-3: before confirmation too, history and
    # identities the configured remote's refs hold are not published again;
    # a finding the remote does not hold still fails.
    reached_without_mark(monkeypatch)  # The scripts that scan remove the mark as they start.
    git(repo, 'config', 'user.email', 'author.person.real@gmail.com')  # leak-ok
    stage(repo, 'a.txt', 'plain content\n')
    held = commit(repo)
    git(repo, 'config', 'user.email', 'policy@example.invalid')
    stage(repo, 'a.txt', None)
    commit(repo)
    git(repo, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    assert not git(repo, 'config', '--local', '--get', 'agent-harness.publicationBase', check=False)
    P.publication_scan(repo, ['HEAD'])
    git(repo, 'update-ref', 'refs/remotes/origin/main', held + '~1')
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])


def test_publication_scan_refuses_an_added_path_the_common_ignore_block_matches(repo, capsys, monkeypatch):
    # Spec git-hooks item 3: with the pre-commit hook gone, the publication scan
    # is where a commit that adds a path the common ignore block matches stops.
    reached_without_mark(monkeypatch)  # The scripts that scan remove the mark as they start.
    confirm(repo)
    git(repo, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(repo, 'switch', '-qc', 'lane/ignored')
    stage(repo, 'data/raw/export.csv', 'plain content\n')
    commit(repo)
    with pytest.raises(P.PolicyError, match='ignored-additions=1'):
        P.publication_scan(repo, ['HEAD'])
    assert 'adds data/raw/export.csv' in capsys.readouterr().err


def test_setup_refuses_a_plain_push_on_every_remote(tmp_path, monkeypatch):
    # Spec git-hooks item 4: a plain push of a set-up repository fails through
    # git's own configuration; the push scripts clear the value for one command.
    reached_without_mark(monkeypatch)  # setup_repo.py removes the mark as it starts.
    import setup_repo
    root = tmp_path / 'repo'
    root.mkdir()
    git(root, 'init', '-qb', 'main')
    git(root, 'config', 'user.name', 'Policy Test')
    git(root, 'config', 'user.email', 'policy@example.invalid')
    git(root, 'config', 'commit.gpgsign', 'false')
    # No hook decides the push here: only the pushurl can refuse it.
    (tmp_path / 'no-hooks').mkdir()
    git(root, 'config', 'core.hooksPath', str(tmp_path / 'no-hooks'))
    write(root, 'README.md', 'fixture\n')
    configure(root)
    head = commit(root)
    for name in ('origin', 'backup'):
        git(tmp_path, 'init', '-q', '--bare', f'{name}.git')
        git(root, 'remote', 'add', name, str(tmp_path / f'{name}.git'))
    git(root, 'config', '--add', 'remote.backup.pushurl', str(tmp_path / 'elsewhere.git'))
    setup_repo.refuse_plain_push(root)
    for name in ('origin', 'backup'):
        assert git(root, 'config', '--get-all', f'remote.{name}.pushurl') == setup_repo.PUSH_ONLY
        refused = run(root, 'git', 'push', name, 'HEAD:refs/heads/main', check=False, env=unmarked())
        assert refused.returncode != 0
        assert setup_repo.PUSH_ONLY in refused.stderr
        assert git(tmp_path / f'{name}.git', 'for-each-ref') == ''
        git(root, '-c', f'remote.{name}.pushurl=', 'push', '-q', name, f'{head}:refs/heads/main')
        assert git(tmp_path / f'{name}.git', 'rev-parse', 'refs/heads/main') == head
        assert git(root, 'rev-parse', f'refs/remotes/{name}/main') == head
    assert not (tmp_path / 'elsewhere.git').exists()
