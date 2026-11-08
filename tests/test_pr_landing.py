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


def test_owner_trailer():
    assert P.owner_words('Change\n\nOwner-words: please fix it\n')
    for text in ('Change', 'Change\n\nOwner-words:', 'Change\n\nOwner-words: yes\n\nMore prose'):
        assert not P.owner_words(text)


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


@pytest.mark.parametrize('message,allowed', [
    ('Change', False), ('Change\n\nOwner-words:', False),
    ('Change\n\nOwner-words: fix\n\nOrdinary body', False),
    ('Change\n\nOwner-words: fix it\n', True)])
def test_main_path_authorization(repo, message, allowed):
    stage(repo, 'source.py', 'new\n')
    if allowed:
        evaluate(repo, message)
    else:
        with pytest.raises(P.PolicyError, match='Owner-words'):
            evaluate(repo, message)
    git(repo, 'switch', '-qc', 'lane/demo')
    evaluate(repo, 'No trailer on a lane')


@pytest.mark.parametrize('together', [False, True])
@pytest.mark.parametrize('path,content', [
    (P.HUMAN, lines(human(), human('two'), human('three'))),
    (P.HUMAN, lines({**human(), 'status': 'answered', 'answer': '取り込み'}, human('two'))),
    (P.HUMAN, lines({**human(), 'status': 'withdrawn', 'withdrawn': 'superseded'}, human('two'))),
    (P.DONE, lines(done(), done('t-ah-20261028-100002')))])
def test_tool_commit_shapes(repo, together, path, content):
    stage(repo, path, content)
    if together:
        stage(repo, 'docs/TODO.jsonl', '{"queue": "tool rewrite"}\n')
    evaluate(repo)


@pytest.mark.parametrize('trailer', ['', '\n\nOwner-words: permitted'])
@pytest.mark.parametrize('path,content', [
    (P.HUMAN, None), (P.HUMAN, ''), (P.HUMAN, lines(human())),
    (P.HUMAN, lines(human('two'), human())),
    (P.HUMAN, lines(human(), human('replacement'))),
    (P.HUMAN, lines(human(), {**human('two'), 'id': None})),
    (P.HUMAN, lines(human(), human('two'), human('one'))),
    (P.HUMAN, b'{invalid}\n'),
    (P.DONE, None), (P.DONE, ''),
    (P.DONE, lines({**done(), 'body': 'rewrite'})),
    (P.DONE, lines(done())[:-2]),
    (P.DONE, lines(done()) + '{invalid}\n')])
def test_permanent_records_cannot_be_removed_replaced_or_reordered(repo, trailer, path, content):
    stage(repo, path, content)
    with pytest.raises(P.PolicyError):
        evaluate(repo, 'Change' + trailer)
    git(repo, 'switch', '-qc', 'lane/demo')
    with pytest.raises(P.PolicyError):
        evaluate(repo, 'Change' + trailer)


def failure():
    return ('# f-ah-20261028-100000\n\n- id: f-ah-20261028-100000\n'
            '- premise: The guard ran.\n- source: UNKNOWN\n- broke: It did not run.\n'
            '- decision: UNKNOWN\n- provenance: date=UNKNOWN; actor=UNKNOWN; model=UNKNOWN; '
            'observed=UNKNOWN; git=UNKNOWN\n')


def event(identity='f-ah-20261028-100000'):
    return dict(repo='fixture', id=identity, state='reviewed', at='now', sha256='abc',
                scanner='fixture', denylist='fixture', became='open')


@pytest.mark.parametrize('trailer', ['', '\n\nOwner-words: yes'])
@pytest.mark.parametrize('change', ['rewrite', 'delete', 'truncate', 'newline'])
def test_failure_and_collection_guards(repo, trailer, change):
    path = 'docs/failures/f-ah-20261028-100000.md'
    stage(repo, path, failure())
    stage(repo, P.COLLECTED, lines(event()).replace('\n', '\r\n'))
    evaluate(repo)
    commit(repo)
    stage(repo, path, None if change == 'delete' else failure() + 'changed\n')
    with pytest.raises(P.PolicyError):
        evaluate(repo, 'Change' + trailer)
    git(repo, 'reset', '--hard', 'HEAD')
    old = (repo / P.COLLECTED).read_bytes()
    proposed = {'rewrite': b'changed\n', 'delete': None, 'truncate': b'',
                'newline': old.replace(b'\r\n', b'\n')}[change]
    stage(repo, P.COLLECTED, proposed)
    with pytest.raises(P.PolicyError):
        evaluate(repo, 'Change' + trailer)
    git(repo, 'reset', '--hard', 'HEAD')
    stage(repo, P.COLLECTED, old + lines(event('f-ah-20261028-100001')).encode())
    evaluate(repo)


def test_candidate_rechecks_against_current_main(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'switch', '-qc', 'lane/demo')
    stage(repo, P.HUMAN, lines(human(), human('two'), human('three')))
    candidate = commit(repo)
    git(repo, 'switch', 'main')
    stage(repo, P.HUMAN, lines(human(), human('two'), human('main-added')))
    current = commit(repo)
    with pytest.raises(P.PolicyError, match='identities'):
        P.integrity(repo, current, candidate)
    P.integrity(repo, base, candidate)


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


@pytest.mark.parametrize('hook_set', ['git-hooks', 'git-hooks-global'])
def test_effective_hooks_cover_main_and_older_lane(repo, installation, hook_set):
    old = repo.parent / 'old-lane'
    git(repo, 'worktree', 'add', '-qb', 'lane/old', str(old))
    assert not (old / 'scripts/git-hooks/commit-msg').exists()
    hooks = installation / 'scripts' / hook_set
    git(repo, 'config', 'core.hooksPath', str(hooks))
    resolved = P.wiring(repo)
    assert len(resolved) == 8
    for tree in (repo, old):
        stage(tree, 'docs/specs/new.md', 'Approved scope\n')
        run(tree, 'git', 'commit', '-qm', 'Allowed')
        stage(tree, P.HUMAN, lines(human('replacement'), human('two')))
        result = run(tree, 'git', 'commit', '-qm', 'Invalid\n\nOwner-words: yes', check=False)
        assert result.returncode and 'identities' in result.stderr
        git(tree, 'reset', '--hard', 'HEAD')
    stage(repo, 'outside.py', 'change\n')
    assert run(repo, 'git', 'commit', '-qm', 'No words', check=False).returncode
    run(repo, 'git', 'commit', '-qm', 'Approved\n\nOwner-words: do it')
    checker = installation / 'scripts/check_failure_records.py'
    checker.unlink()
    stage(old, 'docs/specs/another.md', 'new\n')
    result = run(old, 'git', 'commit', '-qm', 'Missing checker', check=False)
    assert result.returncode and 'missing' in result.stderr


def test_todo_tool_refuses_an_invalid_config_as_its_own_error(repo):
    write(repo, 'docs/TODO.jsonl', '')
    (repo / P.CONFIG).write_text('{broken')
    result = run(repo, sys.executable, str(ROOT / 'scripts/todo_v3.py'), 'validate', '--lane', 'demo', check=False)
    assert result.returncode == 1 and 'ERROR: invalid .agent-harness.json' in result.stderr
    assert 'Traceback' not in result.stderr


@pytest.mark.parametrize('change', ['missing', 'invalid', 'unsupported', 'unreadable', 'staged-delete'])
def test_enabled_config_fails_closed(repo, change):
    path = repo / P.CONFIG
    if change == 'missing':
        path.unlink()
    elif change == 'invalid':
        path.write_text('{broken')
    elif change == 'unsupported':
        config = json.loads(path.read_text())
        config['service'] = 'bitbucket'
        path.write_text(json.dumps(config))
    elif change == 'unreadable':
        path.chmod(0)
    else:
        git(repo, 'rm', '--cached', P.CONFIG)
    try:
        with pytest.raises(P.PolicyError):
            evaluate(repo)
        assert P.enabled(repo)
    finally:
        if path.exists():
            path.chmod(0o644)


def test_index_content_is_checked_instead_of_unstaged_repair(repo):
    stage(repo, P.HUMAN, lines(human('replacement'), human('two')))
    write(repo, P.HUMAN, lines(human(), human('two')))
    with pytest.raises(P.PolicyError):
        evaluate(repo)


def confirm(repo):
    # What `confirm-publication` records once the owner's Phase 0 publication is read back.
    git(repo, 'config', 'agent-harness.publicationBase', git(repo, 'rev-parse', 'HEAD'))


def test_push_main_ref_transitions(repo):
    config = P.settings(repo)
    old = git(repo, 'rev-parse', 'HEAD')
    confirm(repo)
    stage(repo, 'docs/specs/allowed.md', 'yes')
    good = commit(repo)
    def check(new, previous=old):
        return P.push_updates(repo, config, f'refs/heads/main {new} refs/heads/main {previous}\n', 'origin')
    check(good)
    for new, previous in ((P.ZERO, good), (old, good), (good, 'e' * 40)):
        with pytest.raises(P.PolicyError):
            check(new, previous)
    stage(repo, 'outside.py', 'unauthorized')
    bad = commit(repo)
    with pytest.raises(P.PolicyError, match='Owner-words'):
        check(bad, good)
    # Already fetched PR history is the supplied remote old tip, so it is not
    # introduced again and is not judged as a local direct commit.
    check(bad, bad)
    P.push_updates(repo, config, f'refs/heads/lane/demo {bad} refs/heads/lane/demo {P.ZERO}\n', 'origin')


def test_push_runs_external_guards_once_but_judges_each_commit(repo, monkeypatch):
    config = P.settings(repo)
    old = git(repo, 'rev-parse', 'HEAD')
    confirm(repo)
    stage(repo, 'outside.py', 'unauthorized')
    bad = commit(repo)
    stage(repo, 'docs/specs/later.md', 'yes')
    tip = commit(repo)
    calls = []
    real = P.checkers
    monkeypatch.setattr(P, 'checkers', lambda root, a, b, staged=False: (calls.append((a, b)), real(root, a, b, staged)))
    with pytest.raises(P.PolicyError, match='Owner-words'):
        P.push_updates(repo, config, f'refs/heads/main {tip} refs/heads/main {old}\n', 'origin')
    assert calls == []
    stage(repo, 'docs/specs/third.md', 'yes')
    commit(repo)
    stage(repo, 'docs/specs/fourth.md', 'yes')
    last = commit(repo)
    P.push_updates(repo, config, f'refs/heads/main {last} refs/heads/main {tip}\n', 'origin')
    assert calls == [(tip, last)]


def test_owner_words_refusal_names_the_blank_line_rule(repo):
    # f-ah-20261106-004115: an Owner-words line glued to the body is no trailer.
    config = P.settings(repo)
    with pytest.raises(P.PolicyError, match='last paragraph, after a blank line'):
        P.authorize(config, ['outside.py'], 'Fix the guard\nOwner-words: yes\n')
    P.authorize(config, ['outside.py'], 'Fix the guard\n\nOwner-words: yes\n')


def test_force_flag_is_not_in_hook_input_so_remote_main_is_judged_by_ancestry(repo, installation, tmp_path):
    # Git hands pre-push only the remote name/URL and old/new/ref lines, never
    # the literal --force flag: a forced fast-forward passes like any other,
    # and a non-fast-forward is refused whether or not --force was used.
    bare = tmp_path / 'remote.git'
    run(tmp_path, 'git', '-c', 'core.hooksPath=/dev/null', 'init', '--bare', '-q', str(bare))
    git(bare, 'config', 'core.hooksPath', '/dev/null')
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'push', '-q', 'origin', 'main')
    confirm(repo)
    git(repo, 'config', 'core.hooksPath', str(installation / 'scripts/git-hooks'))
    stage(repo, 'docs/specs/allowed.md', 'in scope\n')
    run(repo, 'git', 'commit', '-qm', 'In scope')
    run(repo, 'git', 'push', '-q', '--force', 'origin', 'main')
    git(repo, 'reset', '-q', '--hard', 'HEAD~1')
    stage(repo, 'docs/specs/other.md', 'diverged\n')
    run(repo, 'git', 'commit', '-qm', 'Diverged')
    result = run(repo, 'git', 'push', '-q', '--force', 'origin', 'main', check=False)
    assert result.returncode and 'fast-forward' in result.stderr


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


def test_unauthenticated_merge_is_not_a_legacy_attestation(repo):
    old = git(repo, 'rev-parse', 'HEAD')
    confirm(repo)
    git(repo, 'switch', '-qc', 'lane/demo')
    stage(repo, 'outside.py', 'lane work')
    head = commit(repo)
    git(repo, 'switch', 'main')
    tree = git(repo, 'merge-tree', '--write-tree', old, head).split()[0]
    merged = git(repo, 'commit-tree', tree, '-p', old, '-p', head, '-m', 'Merge lane demo')
    updates = f'refs/heads/main {merged} refs/heads/main {old}\n'
    with pytest.raises(P.PolicyError, match='unauthenticated'):
        P.push_updates(repo, P.settings(repo), updates, 'origin')
    proof = P.common_dir(repo) / 'agent-harness-integrations' / f'{merged}.json'
    proof.parent.mkdir()
    proof.write_text(json.dumps(dict(commit=merged, main=old, head=head, tree=tree)))
    P.push_updates(repo, P.settings(repo), updates, 'origin')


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


def test_two_commands_propagate_answer_then_accept_exact_remote_base_and_merge_once(pr_env):
    e = pr_env
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert e.tested and e.tested[0]['base'] == e.tested[0]['remote'] == e.answer
    assert git(e.repo, 'rev-parse', 'HEAD') == git(e.bare, 'rev-parse', 'refs/heads/main')
    state = json.loads(e.path.read_text())
    merges = [a for a in state['calls'] if a[:2] == ['pr', 'merge']]
    assert merges == [['pr', 'merge', '42', '--repo', 'yomi202703/agent-harness', '--merge',
                       '--match-head-commit', e.head]]
    assert e.closed
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert len([a for a in json.loads(e.path.read_text())['calls'] if a[:2] == ['pr', 'merge']]) == 1


@pytest.mark.parametrize('mutation', ['refusal', 'withdrawn', 'wrong-pr', 'head', 'repository', 'lane',
                                     'base', 'context', 'status', 'status-sha', 'closed'])
def test_exact_authorized_subject_and_sha_status_required(pr_env, mutation):
    e = pr_env
    state = json.loads(e.path.read_text())
    if mutation in ('refusal', 'withdrawn', 'wrong-pr'):
        item = json.loads((e.repo / P.HUMAN).read_text().splitlines()[0])
        if mutation == 'refusal':
            item['answer'] = 'Do not merge'
        elif mutation == 'withdrawn':
            item['status'] = 'withdrawn'
        else:
            item['decision'] = 'Land PR #43'
        stage(e.repo, P.HUMAN, lines(item, human('two')))
        commit(e.repo)
    elif mutation == 'head':
        state['pr']['head']['sha'] = 'f' * 40
    elif mutation == 'repository':
        state['pr']['base']['repo']['full_name'] = 'wrong/repo'
    elif mutation == 'lane':
        state['pr']['head']['ref'] = 'lane/other'
    elif mutation == 'base':
        state['pr']['base']['ref'] = 'other'
    elif mutation == 'context':
        state['context'] = 'combined-green'
    elif mutation == 'status':
        state['status'] = 'failure'
    elif mutation == 'status-sha':
        state['status_sha'] = 'f' * 40
    else:
        state['pr']['state'] = 'closed'
    e.path.write_text(json.dumps(state))
    assert e.I.pr_land(e.repo, 'demo', e.args) != 0
    assert not e.closed and not e.tested
    assert not any(a[:2] == ['pr', 'merge'] for a in json.loads(e.path.read_text()).get('calls', []))


@pytest.mark.parametrize('scenario', ['divergence', 'changed-tree', 'base-race', 'ambiguous-open'])
def test_partial_states_never_report_unqualified_success(pr_env, scenario, capsys):
    e = pr_env
    if scenario == 'divergence':
        base = git(e.bare, 'rev-parse', 'refs/heads/main')
        tree = git(e.bare, 'rev-parse', base + '^{tree}')
        other = git(e.bare, 'commit-tree', tree, '-p', base, '-m', 'Remote advanced')
        git(e.bare, 'update-ref', 'refs/heads/main', other)
    else:
        update_state(e, **{'changed-tree': dict(changed_tree=True),
                          'base-race': dict(race_base=True),
                          'ambiguous-open': dict(no_merge=True, ambiguous=True)}[scenario])
    assert e.I.pr_land(e.repo, 'demo', e.args) != 0
    assert not e.closed
    error = capsys.readouterr().err
    assert 'answer record retained' in error
    if scenario in ('changed-tree', 'base-race'):
        assert 'merged but not verified' in error
    if scenario == 'ambiguous-open':
        # A retry reads back the open, unmerged PR before one new request,
        # and a still-unmerged result is again not a success.
        assert e.I.pr_land(e.repo, 'demo', e.args) != 0
        assert not e.closed
        assert len([a for a in json.loads(e.path.read_text())['calls'] if a[:2] == ['pr', 'merge']]) == 2
        update_state(e, no_merge=False, ambiguous=False)
        assert e.I.pr_land(e.repo, 'demo', e.args) == 0


def test_changed_base_invalidates_candidate_even_without_text_conflict(pr_env, monkeypatch):
    e = pr_env
    original = e.I.pr_candidate
    once = []
    def candidate(*args):
        checked = original(*args)
        if not once:
            once.append(True)
            base = git(e.bare, 'rev-parse', 'refs/heads/main')
            tree = git(e.bare, 'rev-parse', base + '^{tree}')
            changed = git(e.bare, 'commit-tree', tree, '-p', base, '-m', 'Nonconflicting main move')
            git(e.bare, 'update-ref', 'refs/heads/main', changed)
        return checked
    monkeypatch.setattr(e.I, 'pr_candidate', candidate)
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert len(e.tested) == 2 and e.tested[0]['base'] != e.tested[1]['base']


def test_timeout_reads_back_without_resending(pr_env, monkeypatch):
    e = pr_env
    actual = subprocess.run
    def timed(argv, *a, **kw):
        if argv[:3] == ['gh', 'pr', 'merge']:
            actual(argv, *a, **kw)
            raise subprocess.TimeoutExpired(argv, 60)
        return actual(argv, *a, **kw)
    monkeypatch.setattr(e.I.subprocess, 'run', timed)
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert len([a for a in json.loads(e.path.read_text())['calls'] if a[:2] == ['pr', 'merge']]) == 1


def test_working_config_cannot_temporarily_broaden_scope_or_move_main(repo):
    config = json.loads((repo / P.CONFIG).read_text())
    config['main_branch'] = 'elsewhere'
    config['direct_commit_scope'] = ['**']
    write(repo, P.CONFIG, json.dumps(config))
    stage(repo, 'outside.py', 'needs owner words')
    # Stage only the feature: even an unstaged policy edit cannot disable main.
    git(repo, 'reset', '-q', '--', P.CONFIG)
    with pytest.raises(P.PolicyError, match='Owner-words'):
        evaluate(repo)


def test_empty_archive_still_cannot_be_deleted(repo):
    write(repo, P.DONE, '')
    commit(repo)
    stage(repo, P.DONE, None)
    with pytest.raises(P.PolicyError, match='deletion'):
        evaluate(repo, 'Change\n\nOwner-words: yes')


def test_resolve_landing_answer_is_committed_without_owner_words(repo, installation, monkeypatch):
    import todo_v3 as V
    git(repo, 'config', 'core.hooksPath', str(installation / 'scripts/git-hooks'))
    monkeypatch.setattr(V, 'trigger_controller', lambda root: None)
    V.resolve_input(repo, 'one', '取り込み')
    committed = json.loads(P.blob(repo, 'HEAD', P.HUMAN).splitlines()[0])
    assert committed['status'] == 'answered' and committed['answer'] == '取り込み'
    assert not P.owner_words(git(repo, 'show', '-s', '--format=%B', 'HEAD'))


def test_commit_msg_rechecks_integrity_even_if_precommit_was_skipped(repo, installation):
    stage(repo, P.HUMAN, lines(human('replacement'), human('two')))
    message = repo.parent / 'message'
    message.write_text('Approved\n\nOwner-words: yes\n')
    for hooks in ('git-hooks', 'git-hooks-global'):
        p = run(repo, str(installation / 'scripts' / hooks / 'commit-msg'), str(message), check=False)
        assert p.returncode and 'identities' in p.stderr


def test_readiness_posts_only_the_checked_head_and_opens_pr(pr_env, monkeypatch):
    e = pr_env
    record = dict(verdict='ok', review_verdict='ok', done=True, judged_commit=e.head,
                  acceptance=dict(passed=True, commit=e.head, command='acceptance'), checks=[])
    monkeypatch.setattr(e.I, 'main', lambda argv: 0)
    monkeypatch.setattr(e.I, 'publication_ready', lambda *a: None)
    update_state(e, no_pr=True)
    checked = []
    def reviewer(body):
        checked.append((body, len(json.loads(e.path.read_text()).get('calls', []))))
    ready = e.I.publish_ready(e.repo, 'demo', record, reviewer)
    assert ready['head'] == e.head and ready['number'] == 42
    calls = json.loads(e.path.read_text())['calls']
    status = next(a for a in calls if a[1].endswith('/statuses/' + e.head))
    assert 'context=farm/acceptance' in status and 'state=success' in status
    opened = next(a for a in calls if a[1].endswith('/pulls') and '--method' not in a)
    # L2: the body the reviewer checked is the body published, checked before any write.
    assert len(checked) == 1 and 'body=' + checked[0][0] in opened
    assert all('--method' in a for a in calls[:checked[0][1]])
    record['acceptance']['commit'] = 'f' * 40
    with pytest.raises(ValueError, match='readiness'):
        e.I.publish_ready(e.repo, 'demo', record, reviewer)


@pytest.mark.parametrize('wired', [True, False])
def test_landing_scans_history_itself_only_when_the_pre_push_hook_is_unconfirmed(pr_env, monkeypatch, wired):
    # The confirmed pre-push hook runs the full-history scan; a second scan
    # by the landing cost one more pass over the whole history.
    e = pr_env
    scans = []
    monkeypatch.setattr(P, 'publication_scan', lambda root, refs: scans.append(list(refs)) or [])
    def wiring(root):
        if not wired:
            raise P.PolicyError('hook not installed')
        return []
    monkeypatch.setattr(P, 'wiring', wiring)
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert git(e.repo, 'rev-parse', 'HEAD') == git(e.bare, 'rev-parse', 'refs/heads/main')
    assert len(scans) == (0 if wired else 1)


def test_readiness_publishes_nothing_without_a_passing_body_check(pr_env, monkeypatch):
    e = pr_env
    record = dict(verdict='ok', review_verdict='ok', done=True, judged_commit=e.head,
                  acceptance=dict(passed=True, commit=e.head, command='acceptance'), checks=[])
    monkeypatch.setattr(e.I, 'main', lambda argv: 0)
    monkeypatch.setattr(e.I, 'publication_ready', lambda *a: None)
    update_state(e, no_pr=True)
    def reject(body):
        raise ValueError('the read-only reviewer found the PR body unsupported')
    for check in (None, reject):
        with pytest.raises(ValueError, match='reviewer'):
            e.I.publish_ready(e.repo, 'demo', record, check)
    calls = json.loads(e.path.read_text()).get('calls', [])
    assert calls and all('--method' in a and 'GET' in a for a in calls)


def test_phase_zero_and_migration_precede_routine_hooks(repo):
    with pytest.raises(P.PolicyError, match='Phase 0'):
        P.install(repo)
    I = load_integrate()
    with pytest.raises(ValueError, match='Phase 0'):
        I.publication_ready(repo, P.settings(repo), git(repo, 'rev-parse', 'HEAD'))


def test_lane_branched_before_the_confirmed_tip_may_publish(repo):
    lane_base = git(repo, 'rev-parse', 'HEAD')
    stage(repo, 'docs/specs/later.md', 'main moved\n')
    commit(repo)
    confirm(repo)
    git(repo, 'checkout', '-qb', 'lane/x', lane_base)
    stage(repo, 'docs/specs/lane.md', 'lane work\n')
    load_integrate().publication_ready(repo, P.settings(repo), commit(repo))


def test_status_reader_accepts_rest_shape_but_not_an_older_success(pr_env, monkeypatch):
    e = pr_env
    status = dict(context='farm/acceptance', state='success',
                  url='https://api.github.com/repos/yomi202703/agent-harness/statuses/' + e.head)
    monkeypatch.setattr(e.I, 'gh_json', lambda *a: [[status]])
    e.I.pr_status(e.repo, P.settings(e.repo), e.head)
    monkeypatch.setattr(e.I, 'gh_json', lambda *a: [[{**status, 'state': 'failure'}, status]])
    with pytest.raises(ValueError, match='farm/acceptance'):
        e.I.pr_status(e.repo, P.settings(e.repo), e.head)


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


def test_already_published_answer_fast_forwards_local_and_uses_new_base(pr_env):
    e = pr_env
    git(e.repo, 'push', '-q', 'origin', 'main')
    tree = git(e.bare, 'rev-parse', e.answer + '^{tree}')
    newer = git(e.bare, 'commit-tree', tree, '-p', e.answer, '-m', 'Remote governance')
    git(e.bare, 'update-ref', 'refs/heads/main', newer)
    assert e.I.pr_land(e.repo, 'demo', e.args) == 0
    assert e.tested[0]['base'] == newer


def test_push_race_refuses_without_rewriting_answer(pr_env, monkeypatch):
    e = pr_env
    actual = e.I.git
    def race(root, *argv):
        if argv[0] == 'push':
            old = git(e.bare, 'rev-parse', 'refs/heads/main')
            tree = git(e.bare, 'rev-parse', old + '^{tree}')
            newer = git(e.bare, 'commit-tree', tree, '-p', old, '-m', 'Push race')
            git(e.bare, 'update-ref', 'refs/heads/main', newer)
        return actual(root, *argv)
    monkeypatch.setattr(e.I, 'git', race)
    assert e.I.pr_land(e.repo, 'demo', e.args) != 0
    assert git(e.repo, 'rev-parse', 'HEAD') == e.answer
    assert not e.tested and not e.closed


def test_publication_scan_reads_deleted_blobs_and_owner_home_even_if_suppressed(repo, installation, monkeypatch):
    capture = repo.parent / 'scan-records'
    write(installation, 'skills/leak-check/leak_scan.sh',
          '#!/bin/sh\ncp "$2" "$CAPTURE_SCAN_RECORDS"\nexit 0\n')
    monkeypatch.setattr(P, 'INSTALL', installation)
    monkeypatch.setenv('CAPTURE_SCAN_RECORDS', str(capture))
    write(repo, 'deleted.md', str(Path.home()) + '/private\n')
    introduced = commit(repo)
    oid = git(repo, 'rev-parse', introduced + ':deleted.md')
    git(repo, 'rm', 'deleted.md')
    commit(repo)
    with pytest.raises(P.PolicyError, match='private-home=True'):
        P.publication_scan(repo, ['HEAD'])
    assert oid.encode() in capture.read_bytes() and b'deleted.md' in capture.read_bytes()


def test_a_confirmed_push_scans_only_what_the_remote_lacks(repo, installation, monkeypatch):
    # d-ah-20261108-052025 (owner 2026-11-08 「全履歴とはしない。」): after Phase 0,
    # history the configured remote already holds is not scanned again.
    capture = repo.parent / 'scan-records'
    write(installation, 'skills/leak-check/leak_scan.sh',
          '#!/bin/sh\ncp "$2" "$CAPTURE_SCAN_RECORDS"\ntr "\\0" "\\n" < "$2" | tail -1 | xargs cat >> "$CAPTURE_SCAN_RECORDS"\nexit 0\n')
    monkeypatch.setattr(P, 'INSTALL', installation)
    monkeypatch.setenv('CAPTURE_SCAN_RECORDS', str(capture))
    write(repo, 'published.md', 'already on the remote\n')
    published = commit(repo, 'Published before')
    old = git(repo, 'rev-parse', published + ':published.md')
    git(repo, 'update-ref', 'refs/remotes/origin/main', published)
    confirm(repo)
    git(repo, 'switch', '-qc', 'lane/new')
    write(repo, 'removed.md', 'added then deleted\n')
    added = commit(repo, 'New and unpublished')
    removed = git(repo, 'rev-parse', added + ':removed.md')
    git(repo, 'rm', '-q', 'removed.md')
    commit(repo, 'Delete it again')
    P.publication_scan(repo, ['HEAD'])
    records = capture.read_bytes()
    assert removed.encode() in records and b'New and unpublished' in records
    assert old.encode() not in records and b'Published before' not in records


def test_install_resolves_the_common_implementation_for_every_worktree(repo, installation, monkeypatch):
    old = repo.parent / 'older-lane'
    git(repo, 'worktree', 'add', '-qb', 'lane/older', str(old))
    git(repo, 'config', 'agent-harness.publicationBase', git(repo, 'rev-parse', 'HEAD'))
    monkeypatch.setattr(P, 'INSTALL', installation)
    resolved = P.install(repo)
    assert len(resolved) == 8
    assert all(Path(path).is_absolute() and str(installation) in path for _, _, path in resolved)
    assert not (old / 'scripts/git-hooks/commit-msg').exists()


def test_retained_repository_records_keep_the_existing_tool_formats():
    assert P.records((ROOT / P.HUMAN).read_bytes(), P.HUMAN)
    assert P.records((ROOT / P.DONE).read_bytes(), P.DONE)


def test_controller_escalation_shape_can_rewrite_existing_evidence_object(repo):
    escalation = {**human(), 'type': 'ESCALATION', 'recipient': 'session',
                  'lane': 'demo', 'evidence': {'exit_code': 12}}
    stage(repo, P.HUMAN, lines(escalation, human('two')))
    evaluate(repo)
    commit(repo)
    stage(repo, P.HUMAN, lines({**escalation, 'status': 'answered', 'answer': 'Retry'}, human('two')))
    evaluate(repo)


def test_copied_global_hooks_resolve_shared_sources_for_older_lane(repo, installation):
    old = repo.parent / 'old-copy-lane'
    git(repo, 'worktree', 'add', '-qb', 'lane/old-copy', str(old))
    copied = repo.parent / 'read-only-hooks'
    shutil.copytree(installation / 'scripts/git-hooks-global', copied)
    git(repo, 'config', 'agent-harness.installRoot', str(installation))
    git(repo, 'config', 'core.hooksPath', str(copied))
    assert len(P.wiring(repo)) == 8
    stage(old, 'docs/specs/new.md', 'Allowed through a copied global dispatcher\n')
    run(old, 'git', 'commit', '-qm', 'Allowed')
    stage(old, P.HUMAN, lines(human('replacement'), human('two')))
    p = run(old, 'git', 'commit', '-qm', 'Invalid', check=False)
    assert p.returncode and 'identities' in p.stderr


def test_amend_checks_the_actual_parent_and_final_message(repo, installation):
    git(repo, 'config', 'core.hooksPath', str(installation / 'scripts/git-hooks'))
    stage(repo, 'outside.py', 'Approved change\n')
    run(repo, 'git', 'commit', '-qm', 'Change\n\nOwner-words: fix it')
    tip = git(repo, 'rev-parse', 'HEAD')
    result = run(repo, 'git', 'commit', '--amend', '-qm', 'Remove owner trailer', check=False)
    assert result.returncode and git(repo, 'rev-parse', 'HEAD') == tip
    assert 'Owner-words' in result.stderr
    stage(repo, P.HUMAN, lines(human(), human('two'), human('three')))
    run(repo, 'git', 'commit', '-qm', 'Append record')
    # An amendment must preserve records committed by its parent, even if the
    # worktree/index comparison alone could confuse the amendment with a new commit.
    result = run(repo, 'git', 'commit', '--amend', '-qm', 'Valid amendment', check=False)
    assert result.returncode == 0, result.stderr


def test_fetched_remote_pr_ref_is_not_an_ordinary_direct_main_commit(repo, installation):
    stage(repo, 'outside.py', 'Remote PR contents\n')
    remote = commit(repo, 'Remote PR has no local owner trailer')
    git(repo, 'config', 'core.hooksPath', str(installation / 'scripts/git-hooks'))
    (repo / P.CONFIG).unlink()
    # An older lane with no working config can still fetch remote history.
    # Commit/push policy remains fail closed for that lane.
    git(repo, 'update-ref', 'refs/remotes/origin/main', remote)
    assert git(repo, 'rev-parse', 'refs/remotes/origin/main') == remote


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
@pytest.mark.parametrize('lanes', [False, True])
def test_local_main_fast_forwards_to_a_fetched_github_merge_with_hooks_installed(
        repo, installation, tmp_path, hook_set, lanes):
    shutil.copytree(ROOT / 'harness/farm', installation / 'harness/farm', dirs_exist_ok=True)
    if lanes:
        write(repo, 'contracts/lanes.jsonl', '')
        commit(repo, 'Registry')
    bare = tmp_path / 'remote.git'
    run(tmp_path, 'git', '-c', 'core.hooksPath=/dev/null', 'init', '--bare', '-q', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'push', '-q', 'origin', 'main')
    git(repo, 'switch', '-qc', 'lane/demo')
    stage(repo, 'outside.py', 'Lane change outside the direct scope\n')
    head = commit(repo, 'Lane change with no Owner-words trailer')
    git(repo, 'push', '-q', 'origin', 'lane/demo')
    git(repo, 'switch', '-q', 'main')
    # GitHub merges the PR remotely; no local hook sees that merge.
    base = git(bare, 'rev-parse', 'refs/heads/main')
    tree = git(bare, 'merge-tree', '--write-tree', base, head).split()[0]
    merged = git(bare, 'commit-tree', tree, '-p', base, '-p', head, '-m', 'Merge pull request #42')
    git(bare, 'update-ref', 'refs/heads/main', merged)
    git(repo, 'config', 'core.hooksPath', str(installation / 'scripts' / hook_set))
    git(repo, 'fetch', '-q', 'origin')
    git(repo, 'merge', '-q', '--ff-only', 'origin/main')
    assert git(repo, 'rev-parse', 'main') == merged


@pytest.mark.parametrize('hook_set', ['git-hooks', 'git-hooks-global'])
def test_hooks_let_git_create_a_repository(tmp_path, hook_set):
    # git init and clone write their first ref before the repository exists;
    # the global hooks apply to every repository on the machine.
    hooks = ROOT / 'scripts' / hook_set
    run(tmp_path, 'git', '-c', f'core.hooksPath={hooks}', 'init', '-q', str(tmp_path / 'new'))
    run(tmp_path, 'git', '-c', f'core.hooksPath={hooks}', 'clone', '-q', str(tmp_path / 'new'),
        str(tmp_path / 'copy'))


@pytest.mark.parametrize('hook_set', ['git-hooks', 'git-hooks-global'])
def test_a_clone_made_inside_a_checkout_does_not_judge_that_checkout(repo, installation, hook_set):
    # Owner 2026-11-04: 「clone時は必要なくね?」. git runs the clone's ref hook from
    # the caller's directory; the checkout's own unapproved main history is not the clone's.
    stage(repo, 'outside.py', 'change\n')
    commit(repo, 'No words')
    hooks = installation / 'scripts' / hook_set
    git(repo, 'config', 'core.hooksPath', str(hooks))
    # A clone reads no config of the repository it stands in.
    run(repo, 'git', '-c', f'core.hooksPath={hooks}', 'clone', '-q', '--no-local', '--no-checkout',
        '.', '_dev/farm/copy')
    stage(repo, 'outside.py', 'again\n')
    assert run(repo, 'git', 'commit', '-qm', 'No words', check=False).returncode


def test_ledger_copy_reads_all_blobs_in_one_batch(repo, monkeypatch):
    # A process per ledger file made each judged range cost about 40 s.
    unit = (ROOT / 'docs/decisions/units/d-ah-20261028-172119.md').read_text()
    for n in range(5):
        identity = f'd-ah-20261028-17212{n}'
        stage(repo, f'docs/decisions/units/{identity}.md', unit.replace('d-ah-20261028-172119', identity))
    stage(repo, 'docs/decisions/relations/README.md', 'Relations\n')
    base = commit(repo)
    stage(repo, 'docs/specs/later.md', 'yes')
    tip = commit(repo)
    reads = []
    real = P.git
    def counting(root, *args, **kwargs):
        if args[:1] == ('cat-file',):
            reads.append(args)
        return real(root, *args, **kwargs)
    monkeypatch.setattr(P, 'git', counting)
    P.checkers(repo, base, tip)
    assert len(reads) == 2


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
