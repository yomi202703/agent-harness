"""Normal-workflow guarantees approved in docs/specs/inv-pr-landing6.md.

Hooks are cooperative client controls. GitHub's head precondition cannot lock
its base: the race tests require detection and an honest partial result.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import repo_policy as P


def run(root, *args, check=True, env=None, input=None):
    p = subprocess.run(list(args), cwd=root, capture_output=True, text=True,
                       env=env, input=input)
    if check:
        assert p.returncode == 0, p.stdout + p.stderr
    return p


def git(root, *args, check=True):
    return run(root, 'git', *args, check=check).stdout.strip()


def write(root, path, content):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content if isinstance(content, bytes) else content.encode())


def commit(root, message='Fixture'):
    git(root, 'add', '-A')
    git(root, '-c', 'core.hooksPath=/dev/null', 'commit', '-qm', message)
    return git(root, 'rev-parse', 'HEAD')


def human(identity='one', **kwargs):
    return dict(id=identity, rows=['t-ah-20261028-100000'], type='LANDING', recipient='owner',
                decision='Land lane demo', evidence=['head'], status='pending', **kwargs)


def done(identity='t-ah-20261028-100001'):
    return dict(id=identity, body='Approved completed work', p=2, status='done')


def lines(*rows):
    return ''.join(json.dumps(r) + '\n' for r in rows)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    git(root, '-c', 'core.hooksPath=/dev/null', 'init', '-qb', 'main')
    git(root, 'config', 'user.name', 'Policy Test')
    git(root, 'config', 'user.email', 'policy@example.invalid')
    git(root, 'config', 'commit.gpgsign', 'false')
    git(root, 'config', 'core.hooksPath', '/dev/null')
    write(root, '.gitignore', '_dev/farm/\n')
    write(root, P.CONFIG, (ROOT / P.CONFIG).read_bytes())
    write(root, P.HUMAN, lines(human(), human('two')))
    write(root, P.DONE, lines(done()))
    commit(root)
    return root


def stage(root, path, content):
    if content is None:
        (root / path).unlink()
    else:
        write(root, path, content)
    git(root, 'add', '-A')


def evaluate(root, message='Fixture'):
    return P.staged(root, P.settings(root, required=True), message)


def failure():
    return ('# f-ah-20261028-100000\n\n- id: f-ah-20261028-100000\n'
            '- premise: The guard ran.\n- source: UNKNOWN\n- broke: It did not run.\n'
            '- decision: UNKNOWN\n- provenance: date=UNKNOWN; actor=UNKNOWN; model=UNKNOWN; '
            'observed=UNKNOWN; git=UNKNOWN\n')


def event(identity='f-ah-20261028-100000'):
    return dict(repo='fixture', id=identity, state='reviewed', at='now', sha256='abc',
                scanner='fixture', denylist='fixture', became='open')


@pytest.fixture
def installation(tmp_path):
    dest = tmp_path / 'installation'
    shutil.copytree(ROOT / 'scripts', dest / 'scripts')
    # Existing decision checker imports the metrics checker lazily.
    shutil.copytree(ROOT / 'harness/metrics', dest / 'harness/metrics')
    for event in ('pre-commit', 'pre-push'):
        write(dest, 'skills/leak-check/hooks/' + event, '#!/bin/sh\nexit 0\n')
    write(dest, 'skills/leak-check/leak_scan.sh', '#!/bin/sh\nexit 0\n')
    return dest


def test_todo_tool_refuses_an_invalid_config_as_its_own_error(repo):
    write(repo, 'docs/TODO.jsonl', '')
    (repo / P.CONFIG).write_text('{broken')
    result = run(repo, sys.executable, str(ROOT / 'scripts/todo_v3.py'), 'validate', '--lane', 'demo', check=False)
    assert result.returncode == 1 and 'ERROR: invalid .agent-harness.json' in result.stderr
    assert 'Traceback' not in result.stderr


def confirm(repo):
    # What `confirm-publication` records once the owner's Phase 0 publication is read back.
    git(repo, 'config', 'agent-harness.publicationBase', git(repo, 'rev-parse', 'HEAD'))


def test_owner_words_refusal_names_the_blank_line_rule(repo):
    # f-ah-20261106-004115: an Owner-words line glued to the body is no trailer.
    config = P.settings(repo)
    with pytest.raises(P.PolicyError, match='last paragraph, after a blank line'):
        P.authorize(config, ['outside.py'], 'Fix the guard\nOwner-words: yes\n')
    P.authorize(config, ['outside.py'], 'Fix the guard\n\nOwner-words: yes\n')


def test_owner_phase0_may_create_or_replace_remote_main_before_confirmation(repo):
    # Spec item 8: the routine non-fast-forward restriction starts only after
    # the owner's initial publication/history replacement is confirmed.
    config = P.settings(repo)
    head = git(repo, 'rev-parse', 'HEAD')
    P.push_updates(repo, config, f'refs/heads/main {head} refs/heads/main {P.ZERO}\n', 'origin')
    stage(repo, 'outside.py', 'original history\n')
    original = commit(repo)
    git(repo, 'reset', '-q', '--hard', head)
    stage(repo, 'outside.py', 'rewritten history\n')
    rewritten = commit(repo)
    P.push_updates(repo, config, f'refs/heads/main {rewritten} refs/heads/main {original}\n', 'origin')
    with pytest.raises(P.PolicyError, match='deletion'):
        P.push_updates(repo, config, f'refs/heads/main {P.ZERO} refs/heads/main {rewritten}\n', 'origin')
    confirm(repo)
    with pytest.raises(P.PolicyError, match='fast-forward'):
        P.push_updates(repo, config, f'refs/heads/main {original} refs/heads/main {rewritten}\n', 'origin')
    assert P.main(['--root', str(repo), 'begin-publication']) == 1


def load_integrate():
    spec = importlib.util.spec_from_file_location('pr_landing_integrate', ROOT / 'harness/farm/integrate.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


FAKE_GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
path = Path(os.environ['FAKE_GH_STATE'])
s = json.loads(path.read_text())
a = sys.argv[1:]
s.setdefault('calls', []).append(a)
def g(*args):
    p = subprocess.run(['git', '--git-dir=' + s['bare'], *args], text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr)
    return p.stdout.strip()
if a[:2] == ['pr', 'merge']:
    if not s.get('no_merge'):
        base = g('rev-parse', 'refs/heads/main')
        if s.get('race_base'):
            t = g('rev-parse', base + '^{tree}')
            base = g('commit-tree', t, '-p', base, '-m', 'Concurrent main record')
        head = s['pr']['head']['sha']
        tree = g('merge-tree', '--write-tree', base, head).split()[0]
        if s.get('changed_tree'):
            tree = g('rev-parse', base + '^{tree}')
        merged = g('commit-tree', tree, '-p', base, '-p', head, '-m', 'Merge PR')
        g('update-ref', 'refs/heads/main', merged)
        s['pr'].update(merged=True, state='closed', merge_commit_sha=merged)
    path.write_text(json.dumps(s))
    sys.exit(1 if s.get('ambiguous') else 0)
endpoint = next((x for x in a if x.startswith('repos/')), '')
# Injected API errors: each entry fails the next call whose endpoint holds it.
for fault in s.get('http_errors', []):
    if fault['count'] and fault['match'] in endpoint:
        fault['count'] -= 1
        path.write_text(json.dumps(s))
        print('gh: HTTP %d' % fault['code'], file=sys.stderr)
        sys.exit(1)
if '/statuses?' in endpoint:
    result = [[dict(context=s.get('context', 'farm/acceptance'), state=s.get('status', 'success'),
                    sha=s.get('status_sha', s['pr']['head']['sha']))]]
elif '/pulls/' in endpoint:
    result = s['pr']
elif endpoint.endswith('/pulls'):
    result = ([] if s.get('no_pr') else [s['pr']]) if '--method' in a else s['pr']
else:
    result = {}
path.write_text(json.dumps(s))
print(json.dumps(result))
'''


@pytest.fixture
def pr_env(repo, tmp_path, monkeypatch):
    I = load_integrate()
    bare = tmp_path / 'remote.git'
    run(tmp_path, 'git', '-c', 'core.hooksPath=/dev/null', 'init', '--bare', '-q', str(bare))
    git(bare, 'config', 'user.name', 'Fake GitHub')
    git(bare, 'config', 'user.email', 'github@example.invalid')
    git(bare, 'config', 'core.hooksPath', '/dev/null')
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'push', '-q', 'origin', 'main')
    git(repo, 'switch', '-qc', 'lane/demo')
    stage(repo, 'feature.py', 'accepted feature\n')
    head = commit(repo)
    git(repo, 'push', '-q', 'origin', 'lane/demo')
    git(repo, 'switch', 'main')
    pr = dict(number=42, html_url='https://github.com/example/repo/pull/42', state='open', merged=False,
              base=dict(ref='main', repo=dict(full_name='yomi202703/agent-harness')),
              head=dict(ref='lane/demo', sha=head, repo=dict(full_name='yomi202703/agent-harness')))
    state_path = tmp_path / 'gh-state.json'
    state_path.write_text(json.dumps(dict(pr=pr, bare=str(bare))))
    fake = tmp_path / 'bin/gh'
    write(tmp_path, 'bin/gh', FAKE_GH)
    fake.chmod(0o755)
    monkeypatch.setenv('PATH', str(fake.parent) + os.pathsep + os.environ['PATH'])
    monkeypatch.setenv('FAKE_GH_STATE', str(state_path))
    item = {**human(), 'decision': f'Land PR #42 lane demo at {head}', 'evidence': [head],
            'status': 'answered', 'answer': '取り込み'}
    stage(repo, P.HUMAN, lines(item, human('two')))
    answer_commit = commit(repo, 'Record LANDING answer')
    # The real registry/acceptance functions have their own scratch-repo tests;
    # keep the PR tests focused on remote state and real object comparisons.
    contract = SimpleNamespace(row_id='t-ah-20261028-100000', spec='docs/specs/demo.md', acceptance=[])
    entry = SimpleNamespace(contract='contracts/demo.toml')
    actual_load = I._load
    def load(name):
        if name == 'registry':
            return SimpleNamespace(registry_path=lambda root: root / 'contracts/lanes.jsonl',
                                   find=lambda path, lane: entry)
        if name == 'contract':
            return SimpleNamespace(load=lambda path: contract)
        if name == 'spec':
            return SimpleNamespace(approves=actual_load('spec').approves, preflight=lambda *a: None)
        return actual_load(name)
    monkeypatch.setattr(I, '_load', load)
    monkeypatch.setattr(I, 'gather_issues', lambda root, lane: ([], head))
    monkeypatch.setattr(I, 'earlier_acceptance', lambda *a: [])
    tested = []
    def accept(root, commit, acceptance):
        tested.append(dict(commit=commit, base=git(root, 'rev-parse', commit+'^1'),
                           remote=git(bare, 'rev-parse', 'refs/heads/main')))
        return [], []
    monkeypatch.setattr(I, 'run_acceptance', accept)
    monkeypatch.setattr(P, 'publication_scan', lambda *a: [])
    closed = []
    monkeypatch.setattr(I, 'after_merge', lambda *a: closed.append(a) or 0)
    I.save_pr_journal(I.pr_journal(repo, 'demo'), dict(repository='yomi202703/agent-harness',
        lane='demo', number=42, head=head, stage='ready'))
    args = SimpleNamespace(owner_input='one', pr=42, outcome=None, note=None)
    return SimpleNamespace(I=I, repo=repo, bare=bare, path=state_path, args=args, head=head,
                           answer=answer_commit, tested=tested, closed=closed)


def update_state(env, **updates):
    state = json.loads(env.path.read_text())
    state.update(updates)
    env.path.write_text(json.dumps(state))
    return state


def test_lane_branched_before_the_confirmed_tip_may_publish(repo):
    lane_base = git(repo, 'rev-parse', 'HEAD')
    stage(repo, 'docs/specs/later.md', 'main moved\n')
    commit(repo)
    confirm(repo)
    git(repo, 'checkout', '-qb', 'lane/x', lane_base)
    stage(repo, 'docs/specs/lane.md', 'lane work\n')
    load_integrate().publication_ready(repo, P.settings(repo), commit(repo))


def test_landing_retries_a_transient_5xx_on_reads_only(pr_env, monkeypatch, capsys):
    # f-ah-20261106-011152: one HTTP 500 on the statuses read stopped a landing.
    e = pr_env
    monkeypatch.setattr(e.I.time, 'sleep', lambda seconds: None)
    def requests(match):
        return [a for a in json.loads(e.path.read_text())['calls'] if any(match in x for x in a)]
    update_state(e, http_errors=[dict(match='/statuses?', code=500, count=1),
                                 dict(match='/pulls/42', code=502, count=1)])
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert e.closed and len([a for a in json.loads(e.path.read_text())['calls']
                             if a[:2] == ['pr', 'merge']]) == 1
    # A persistent 5xx stops after a bounded number of reads.
    e.closed.clear()
    update_state(e, calls=[], http_errors=[dict(match='/statuses?', code=503, count=99)])
    e.I.save_pr_journal(e.I.pr_journal(e.repo, 'demo'), dict(repository='yomi202703/agent-harness',
        lane='demo', number=42, head=e.head, stage='ready'))
    state = update_state(e)
    state['pr'].update(merged=False, state='open')
    e.path.write_text(json.dumps(state))
    assert e.I.pr_land(e.repo, 'demo', e.args) != 0
    assert not e.closed and 1 < len(requests('/statuses?')) <= 5
    assert 'HTTP 503' in capsys.readouterr().err
    # A 4xx is never retried.
    update_state(e, calls=[], http_errors=[dict(match='/statuses?', code=404, count=99)])
    assert e.I.pr_land(e.repo, 'demo', e.args) != 0
    assert len(requests('/statuses?')) == 1
    # A write is never retried, even on a 5xx.
    config = P.settings(e.repo)
    update_state(e, calls=[], http_errors=[dict(match='/statuses/' + e.head, code=500, count=99)])
    with pytest.raises(ValueError, match='HTTP 500'):
        e.I.gh_json(e.repo, 'api', f"repos/{config['repository']}/statuses/{e.head}",
                    '-f', 'state=success')
    assert len(requests('/statuses/' + e.head)) == 1


def test_publication_scan_drops_only_the_pushers_own_identity(repo):
    # skills/leak-check/hooks/pre-push drops the pusher's exact identity line;
    # the publication scan that replaces it keeps that and scans every other one.
    git(repo, 'config', 'user.name', 'Pat Doe')
    git(repo, 'config', 'user.email', 'pat.doe.work@gmail.com')  # leak-ok
    git(repo, 'config', 'leak-check.allowEmail', 'pat.doe.work@gmail.com')  # leak-ok
    stage(repo, 'a.txt', 'plain content\n')
    own = commit(repo)
    P.publication_scan(repo, [own])
    stage(repo, 'b.txt', 'plain content\n')
    git(repo, '-c', 'core.hooksPath=/dev/null', '-c', 'user.email=someone.else.real@gmail.com',  # leak-ok
        'commit', '-qm', 'Other author')
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])


def test_collaborator_push_drops_identities_the_remote_already_holds(repo):
    # The leak-check hook's baseid filter: a collaborator's push is not refused
    # for the owner's identity already published on the configured remote.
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


@pytest.mark.parametrize('hook_set', ['git-hooks', 'git-hooks-global'])
def test_hooks_let_git_create_a_repository(tmp_path, hook_set):
    # git init and clone write their first ref before the repository exists;
    # the global hooks apply to every repository on the machine.
    hooks = ROOT / 'scripts' / hook_set
    run(tmp_path, 'git', '-c', f'core.hooksPath={hooks}', 'init', '-q', str(tmp_path / 'new'))
    run(tmp_path, 'git', '-c', f'core.hooksPath={hooks}', 'clone', '-q', str(tmp_path / 'new'),
        str(tmp_path / 'copy'))


def test_numeric_claim_guard_reads_the_staged_unit_not_a_working_tree_repair(repo):
    unit = (ROOT / 'docs/decisions/units/d-ah-20261028-172119.md').read_text()
    stage(repo, 'docs/decisions/units/d-ah-20261028-172119.md', unit)
    stage(repo, 'docs/decisions/relations/README.md', 'Relations\n')
    commit(repo)
    path = 'docs/decisions/units/d-ah-20261028-999999.md'
    good = unit.replace('d-ah-20261028-172119', 'd-ah-20261028-999999')
    stage(repo, path, good.replace('The owner changes the adopted purpose or requirements.',
                                   'The owner changes it after 45 ms latency.'))
    write(repo, path, good)
    with pytest.raises(P.PolicyError, match='numeric claim'):
        evaluate(repo)
