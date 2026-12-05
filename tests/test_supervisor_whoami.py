"""whoami's recorded identity and read-only, live-peer contract."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from git_fixtures import configure, unmarked
# Sibling guards are imported by name, also under --import-mode=importlib.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_supervisor import engine, session, ROOT, HERDR_PIN_STATUS, herdr_pin  # noqa: F401
from harness.supervisor import supervisor as S


def test_worker_identity_fields_and_recorded_links(engine):
    key = session(engine)
    worker = engine.s['work']['worker-one']
    worker.update(name='w-lane-r2', role='writer', lane='lane-1', row='t-row', round=2,
                  loop_round=5, started_by='codex:starter', origin='claude:origin')
    engine.s['sessions'][key]['opener'] = 'claude:opener'
    before = copy.deepcopy(engine.s)
    text = engine.handle(dict(op='whoami', identity='forged', pid=20, parents=[20]), 12)['text']
    for field in ('session: claude:one', 'name: w-lane-r2', 'role: writer', 'lane: lane-1', 'row: t-row',
                  'round (round directory): 2', 'loop_round (finding ids): 5',
                  'run_started_by: codex:starter', 'work_origin: claude:origin', 'opener: claude:opener'):
        assert field in text
    assert engine.s == before


def test_reverse_links_and_missing_fields_are_labelled_without_guesses(engine):
    parent = session(engine, worker=False)
    child = session(engine, 'codex', 'child', 20, 'pane-2')
    engine.s['sessions'][child]['opener'] = parent
    engine.s['work']['worker-codex-child']['started_by'] = parent
    text = engine.whoami(12)
    assert 'opened_session: codex:child' in text and 'started_worker: codex:child' in text
    assert 'role:' not in text and 'lane:' not in text
    child_text = engine.whoami(20)
    assert 'opener: claude:one' in child_text
    for field in ('role', 'lane', 'round (round directory)', 'loop_round (finding ids)'):
        assert f'{field}: not recorded' in child_text


@pytest.mark.parametrize('case', ['unmatched', 'reused_pid', 'ambiguous', 'pending'])
def test_unproved_binding_returns_no_identity(engine, monkeypatch, case):
    key = session(engine)
    monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', 'one')
    if case == 'reused_pid':
        engine.test_table[10]['start'] = 'different'
    elif case == 'ambiguous':
        engine.s['sessions'][key]['identity'] = 'ambiguous'
    elif case == 'pending':
        engine.s['sessions'][key]['identity'] = 'identity_pending'
    with pytest.raises(ValueError):
        engine.handle(dict(op='whoami', session=key, pid=10), 999 if case == 'unmatched' else 12)


def test_unreachable_whoami_exits_nonzero_without_stored_identity(engine, capsys):
    session(engine)
    engine.registry.save()
    before = (engine.directory / 'registry.sqlite3').read_bytes()
    assert S.main(['--state-dir', str(engine.directory), 'whoami']) != 0
    output = capsys.readouterr()
    assert not output.out and 'Supervisor:' in output.err
    assert (engine.directory / 'registry.sqlite3').read_bytes() == before
    assert not (engine.directory / 'inbox').exists()


def test_whoami_never_confirms_a_notice_or_changes_the_registry(engine, tmp_path):
    from test_supervisor import notice, send
    key = session(engine)
    notice(engine, tmp_path, key)
    attempt = send(engine, key)
    engine.registry.save()
    snapshot = engine.registry.db.serialize()
    engine.whoami(12)
    assert engine.registry.db.serialize() == snapshot
    assert not engine.s['deliveries'][attempt['delivery']]['confirmed']


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True, text=True, env=unmarked()).stdout.strip()


@pytest.mark.parametrize('role,number,offset', [('writer', 1, 0), ('reviewer', 1, 0),
                                              ('writer', 2, 4), ('reviewer', 2, 4)])
def test_round_passes_metadata_through_real_spawn_ledger(tmp_path, monkeypatch, herdr_pin, role, number, offset):
    # The round's actual spawn function invokes the actual spawn CLI. Only herdr is a stand-in.
    root, lane = tmp_path / 'repo', tmp_path / 'lane'
    root.mkdir()
    git(root, 'init', '-b', 'main')
    git(root, 'config', 'user.name', 'Fixture')
    git(root, 'config', 'user.email', 'fixture@example.invalid')
    configure(root)
    (root / 'seed').write_text('fixture')
    git(root, 'add', '.')
    git(root, 'commit', '-m', 'Fixture')
    git(root, 'worktree', 'add', '-b', 'lane/test', str(lane))
    # The row's origin reaches the worker's ledger entry through the real spawn path.
    (lane / 'docs/rows').mkdir(parents=True)
    (lane / 'docs/rows/20260101-000000.json').write_text(json.dumps(dict(id='row', runtime='codex', session='origin')) + '\n')
    fake = tmp_path / 'herdr'
    fake.write_text('#!' + sys.executable + '''
import json, sys
args = sys.argv[1:]
if args[:1] == ['status']:
    print(json.dumps(''' + repr(HERDR_PIN_STATUS) + '''))
    sys.exit(0)
if args[:2] == ['tab', 'create']:
    result = dict(tab=dict(tab_id='tab-1'), root_pane=dict(pane_id='pane-1'))
else:
    result = dict(process_info=dict(shell_pid=1, foreground_processes=[]))
print(json.dumps(dict(result=result)))
''')
    fake.chmod(0o755)
    monkeypatch.setenv('HERDR_ENV', '1')
    monkeypatch.setenv('HERDR_WORKSPACE_ID', 'fixture-workspace')
    monkeypatch.setenv('HERDR_BIN_PATH', str(fake))
    monkeypatch.setenv('HERDR_OPS_RUNS_ROOT', str(tmp_path / 'runs'))
    monkeypatch.setenv('AGENT_SUPERVISOR_STATE_DIR', str(tmp_path / 'offline-supervisor'))
    path = ROOT / 'harness/workers/scripts'
    sys.path.insert(0, str(path))
    spec = importlib.util.spec_from_file_location('whoami_round', path / 'round.py')
    r = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = r
    spec.loader.exec_module(r)
    ledger = tmp_path / 'run' / 'ledger.json'
    ledger.parent.mkdir()
    # The real spawn.py runs as a child; what the provider offers is not what
    # this guards, and no Supervisor answers here.
    stand_in = ('import os, runpy, sys; sys.argv = sys.argv[1:]; sys.path.insert(0, os.path.dirname(sys.argv[0])); '
                'import providers; providers.require_offered = lambda *a, **k: None; '
                'runpy.run_path(sys.argv[0], run_name="__main__")')
    def run_child(script, opts):
        proc = subprocess.run([sys.executable, '-c', stand_in, str(r.SCRIPTS / script), *map(str, opts)],
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout
    monkeypatch.setattr(r, 'run_child', run_child)
    args = SimpleNamespace(worktree=str(lane), row='row')
    record = dict(round=number, loop_round=number+offset,
                  **{role: dict(provider='claude', model='claude-opus-5-5', effort='high')})
    result = r.spawn_worker(args, record, role, 'worker-' + role, ledger)
    entry = json.loads(ledger.read_text())['created'][0]
    assert entry['role'] == role and entry['round'] == number and entry['loop_round'] == number+offset
    assert entry['name'] == 'worker-' + role and result['attempt_id'] == entry['attempt_id']
    # The Supervisor is unreachable here, so no starting session is claimed.
    assert entry['origin'] == 'codex:origin' and entry['started_by'] is None
