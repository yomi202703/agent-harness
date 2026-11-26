"""Guards for the owner-adopted agent-supervisor2 delivery contract."""
import asyncio
import copy
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S


class Clock:
    def __init__(self):
        self.now = 1000.
    def __call__(self):
        return self.now
    def advance(self, seconds=1):
        self.now += seconds


@pytest.fixture
def engine(tmp_path):
    clock = Clock()
    table = {10: dict(pid=10, parent=1, start='runtime-1', name='claude'),
             11: dict(pid=11, parent=10, start='shell-1', name='sh'),
             12: dict(pid=12, parent=11, start='show-1', name='python'),
             20: dict(pid=20, parent=1, start='runtime-2', name='codex')}
    e = S.Supervisor(tmp_path / 'state', clock=clock, processes=lambda: table)
    e.test_clock, e.test_table = clock, table
    yield e
    e.close()


def session(e, runtime='claude', native='one', pid=10, pane='pane-1', worker=True):
    key = S.session_key(runtime, native)
    e.register(dict(runtime=runtime, session_id=native), pid)
    bind_pane(e, key, pane)
    if worker:
        e.register_work(dict(id=('worker-' + native if runtime == 'claude' else 'worker-codex-' + native), kind='worker', runtime=runtime,
            origin=key, pane_id=pane, runtime_pid=pid, runtime_start=e.test_table[pid]['start'], name='worker-' + native, row='row', codex_thread=native))
    observe(e, key, 'idle')
    return key


def bind_pane(e, key, pane):
    # Stand-in for a herdr fetch: the pane comes from herdr, never the hook (item 3).
    e.s['sessions'][key].setdefault('pane', pane)


def observe(e, key, status, **override):
    s = e.s['sessions'][key]
    e.observe(key, dict(binding=s['binding'], pane=s.get('pane'), pid=s.get('pid'),
        start=s.get('start'), agent='agent-' + s['native'], ready=True, status=status, **override))


INPUTS = 'docs/human-input'


def queue_records(repo):
    """The queue's items as a reader sees them, status derived."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import records as R
    return R.input_items(repo) if (repo / INPUTS).is_dir() else []


def resolve(repo, identity, status):
    """An answer or withdrawal is a new file naming the item; the item is unchanged."""
    kind = dict(answered='answers', withdrawn='withdrawals')[status]
    directory = repo / INPUTS / kind
    directory.mkdir(parents=True, exist_ok=True)
    # A record file is written once and never rewritten: one name per record.
    (directory / f'{kind}-{identity}.json').write_text(json.dumps(dict(input=identity)))


def queue(tmp_path, records=()):
    # The queue as record files (local-main-pr-only item 2): one file per
    # item, and an answer or withdrawal file where an item is resolved.
    repo = tmp_path / 'queue'
    (repo / 'docs/rows').mkdir(parents=True, exist_ok=True)
    shutil.rmtree(repo / INPUTS, ignore_errors=True)
    (repo / INPUTS / 'items').mkdir(parents=True)
    for record in records:
        record = dict(record)
        status = record.pop('status', 'pending')
        # One name per record, never rewritten with another (supervisor-stall item 6).
        (repo / INPUTS / 'items' / f'item-{record["id"]}.json').write_text(json.dumps(record))
        if status in {'answered', 'withdrawn'}:
            resolve(repo, record['id'], status)
    return repo


def notice(e, tmp_path, key, identity='A', recipient='owner', **extra):
    repo = tmp_path / 'queue'
    records = queue_records(repo)
    runtime, native = key.split(':', 1)
    record = dict(id=identity, type='ESCALATION', recipient=recipient, status='pending',
                  runtime=runtime, session=native, rows=['row'], decision='Please inspect the result', **extra)
    records.append(record)
    queue(tmp_path, records)
    e.read_queue(repo)
    return str(repo) + '#' + identity


def send(e, key, result='submitted'):
    a = e.reserve(key)
    assert a
    assert e.dispatching(a['id'])
    e.result(a['id'], dict(result=result))
    return e.s['attempts'][a['id']]


UNREADABLE = dict(windows=[], reason='cannot read')


def test_single_writer_lock_and_restart_preserve_attempts(engine, tmp_path):
    with pytest.raises(ValueError, match='another Supervisor'):
        S.Supervisor(engine.directory)
    key = session(engine)
    n = notice(engine, tmp_path, key)
    a = engine.reserve(key)
    assert engine.dispatching(a['id'])
    engine.close()
    recovered = S.Supervisor(engine.directory, clock=engine.test_clock, processes=lambda: engine.test_table)
    try:
        assert recovered.s['attempts'][a['id']]['result'] == 'outcome_unknown'
        assert recovered.s['notices'][n]['origin'] == key
        assert recovered.s['sessions'][key]['response'] == 'unknown'
        assert not recovered.s['deliveries'][a['delivery']]['confirmed']
    finally:
        recovered.close()
    # fixture owns the replacement only to close it at teardown
    engine.registry = S.Registry(engine.directory)
    engine.lock = open(engine.directory / 'unused-test-lock', 'a')


def test_runtime_queue_and_opener_are_distinct_identities(engine, tmp_path):
    a = session(engine)
    b = session(engine, 'codex', 'one', 20, 'pane-2')
    engine.s['sessions'][b]['opener'] = a
    n = notice(engine, tmp_path, b)
    assert engine.reserve(a) is None
    assert engine.reserve(b)['notice'] == n
    other = tmp_path / 'other'
    other.mkdir()
    repo = queue(other, [dict(id='A', type='ESCALATION', status='pending', runtime='claude', session='one')])
    engine.read_queue(repo)
    assert len(engine.s['notices']) == 2
    assert S.origin_of(dict(runtime='claude', session='one')) != S.origin_of(dict(runtime='codex', session='one'))


def test_states_turn_end_and_background_work_are_independent(engine, tmp_path):
    key = session(engine)
    engine.register_work(dict(id='background', kind='background', origin=key, status='running'))
    n = notice(engine, tmp_path, key)
    for status in ('working', 'blocked', 'unknown'):
        observe(engine, key, status)
        assert engine.reserve(key) is None
    observe(engine, key, 'done')
    a = send(engine, key)
    observe(engine, key, 'working')
    for status in ('blocked', 'unknown'):
        observe(engine, key, status)
        assert a['phase'] == 'submitted'
    observe(engine, key, 'done')
    assert a['phase'] == 'ended'
    assert engine.s['work']['background']['status'] == 'running'
    del engine.test_table[10]
    observe(engine, key, 'idle')
    assert engine.s['sessions'][key]['liveness'] == 'closed'
    assert engine.s['work']['background']['status'] == 'running'
    assert not engine.s['notices'][n]['resolved']


def test_bad_registration_and_old_binding_never_change_new_instance(engine):
    key = session(engine)
    before = copy.deepcopy(engine.s['sessions'][key])
    engine.register(dict(runtime='claude', session_id='one', agent_id='child'), 12)
    assert engine.s['sessions'][key] == before
    engine.register(dict(runtime='claude', session_id='one', source='compact', pane='pane-1'), 12)
    assert engine.s['sessions'][key]['response'] == 'waiting'
    engine.observe(key, dict(binding=0, status='working'))
    assert engine.s['sessions'][key]['response'] == 'waiting'
    engine.test_table[10]['start'] = 'reused-pid'
    engine.observe(key, dict(binding=1, status='idle'))
    assert engine.s['sessions'][key]['liveness'] == 'closed'


def test_migration_is_fixed_once_and_new_missing_origins_never_broadcast(engine, tmp_path):
    key = session(engine)
    repo = queue(tmp_path, [dict(id='legacy', type='ESCALATION', status='pending'),
                           dict(id='old-claude', type='ESCALATION', session='one', status='pending')])
    engine.read_queue(repo, legacy_writer=True, install=True)
    assert engine.s['notices'][str(repo) + '#legacy']['legacy']
    assert engine.s['notices'][str(repo) + '#old-claude']['origin'] == key
    fixed = copy.deepcopy(engine.s['migrations'])
    queue(tmp_path, [dict(id='new', type='ESCALATION', status='pending')])
    engine.read_queue(repo, legacy_writer=True, install=True)
    assert engine.s['migrations'] == fixed
    assert not engine.s['notices'][str(repo) + '#new']['legacy']
    later = tmp_path / 'later'
    later.mkdir()
    later_repo = queue(later, [dict(id='late', type='ESCALATION', status='pending')])
    engine.read_queue(later_repo)
    assert not engine.s['notices'][str(later_repo) + '#late']['legacy']


def test_only_queue_answer_or_withdrawal_resolves_and_bad_reads_keep_last_state(engine, tmp_path):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    repo = tmp_path / 'queue'
    # Its rows ending resolves nothing, and no staleness is judged (supervisor-stall item 8).
    (repo / 'docs/rows/20260101-000000.json').write_text(json.dumps(dict(id='row', status='done')) + '\n')
    engine.read_queue(repo)
    assert n in engine.s['notices'] and 'stale_reason' not in engine.s['notices'][n]
    assert 'stale:' not in engine.show(n, None)
    # An unreadable new record is a queue fault; the notice keeps its last state.
    broken = repo / INPUTS / 'items' / 'item-broken.json'
    broken.write_text('{')
    engine.read_queue(repo)
    assert n in engine.s['notices']
    assert engine.s['faults'][json.dumps([str(repo.resolve()), 'queue'])]['active']
    broken.unlink()
    shutil.rmtree(repo / INPUTS)
    engine.read_queue(repo)
    assert n in engine.s['notices']
    assert not engine.s['faults'].get(json.dumps([str(repo.resolve()), 'queue']), {}).get('active')
    resolve(repo, 'A', 'withdrawn')
    engine.read_queue(repo)
    # A resolved notice leaves with its deliveries (supervisor-stall item 16).
    assert n not in engine.s['notices']
    assert not [d for d in engine.s['deliveries'].values() if d['notice'] == n]


def test_unavailable_queue_keeps_notices_and_other_queues_readable(engine, tmp_path):
    key = session(engine)
    pending = notice(engine, tmp_path, key)
    repo = tmp_path / 'queue'
    moved = tmp_path / 'moved'
    repo.rename(moved)

    engine.read_queue(repo)

    fault = json.dumps([str(repo), 'queue'])
    assert engine.s['faults'][fault]['active']
    assert pending in engine.s['notices']
    other = tmp_path / 'other'
    other.mkdir()
    other_queue = queue(other, [dict(id='other', type='ESCALATION', status='pending')])
    engine.read_queue(other_queue)
    assert str(other_queue) + '#other' in engine.s['notices']

    moved.rename(repo)
    engine.read_queue(repo)
    assert not engine.s['faults'].get(fault, {}).get('active')
    assert pending in engine.s['notices']


@pytest.mark.parametrize('runtime,pid', [('claude', 10), ('codex', 20)])
def test_show_alone_confirms_live_matching_peer_after_dispatch(engine, tmp_path, runtime, pid):
    key = session(engine, runtime, 'one', pid)
    n = notice(engine, tmp_path, key)
    engine.show(n, pid)  # Before sending cannot confirm.
    a = send(engine, key)
    d = engine.s['deliveries'][a['delivery']]
    assert not d['confirmed']
    observe(engine, key, 'working')
    assert not d['confirmed']
    engine.show(n, None)  # Inbox use has no live chain.
    assert not d['confirmed']
    engine.show(n, 999)
    assert not d['confirmed']
    engine.test_table[pid]['start'] = 'other-start'
    engine.show(n, pid)
    assert not d['confirmed']
    engine.test_table[pid]['start'] = 'runtime-1' if pid == 10 else 'runtime-2'
    text = engine.show(n, 12 if runtime == 'claude' else pid)
    assert 'Please inspect the result' in text
    assert d['confirmed'] and not engine.s['notices'][n]['resolved']
    assert engine.reserve(key) is None


def test_serial_slot_survives_one_repeat_and_other_sessions_continue(engine, tmp_path):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    notice(engine, tmp_path, key, 'B')
    a = send(engine, key)
    observe(engine, key, 'working')
    observe(engine, key, 'idle')
    assert engine.reserve(key) is None
    engine.finish_without_show(a['id'], UNREADABLE)
    repeat = send(engine, key)
    assert repeat['notice'] == n and repeat['text'] == a['text']
    observe(engine, key, 'working')
    observe(engine, key, 'idle')
    engine.finish_without_show(repeat['id'], UNREADABLE)
    assert engine.s['deliveries'][a['delivery']]['state'] == 'not_acted'
    assert send(engine, key)['notice'].endswith('#B')
    other = session(engine, 'codex', 'other', 20, 'pane-2')
    notice(engine, tmp_path, other, 'C')
    assert send(engine, other)['notice'].endswith('#C')


def test_nothing_sent_frees_slot_and_new_notice_does_not_retry_old(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    a = send(engine, key, 'nothing_sent')
    assert not engine.s['deliveries'][a['delivery']]['slot']
    for _ in range(3):
        observe(engine, key, 'idle')
        assert engine.reserve(key) is None
    notice(engine, tmp_path, key, 'B')
    assert send(engine, key)['notice'].endswith('#B')


def test_wake_deadline_counts_only_watched_time_and_working_stops_it(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    a = send(engine, key)
    engine.test_clock.advance(600)
    engine.tick()
    assert a['watched'] == 0
    for _ in range(60):
        engine.test_clock.advance()
        engine.tick()
    assert a['phase'] == 'timed_out'
    engine.finish_without_show(a['id'], UNREADABLE)
    repeat = send(engine, key)
    observe(engine, key, 'working')
    for _ in range(100):
        engine.test_clock.advance()
        engine.tick()
    assert repeat['phase'] == 'submitted'
    assert not engine.s['sessions'][key].get('cannot_wake')


@pytest.mark.parametrize('windows,expected', [
    ([dict(used_percent=100, reset_at=2000)], 2000),
    ([dict(used_percent=100, reset_at=None)], None),
    ([dict(used_percent=None, reset_at=2000)], None),
    ([dict(used_percent=99, reset_at=2000)], None),
    ([], None),
    ([dict(name='5h', used_percent=100, reset_at=2000), dict(name='weekly', used_percent=100, reset_at=3000)], 3000),
    ([dict(used_percent=100, reset_at=2000), dict(used_percent=90, reset_at=9000)], 2000)])
def test_usage_limit_requires_full_window_and_read_reset(windows, expected):
    assert S.limit_reset(dict(windows=windows, limit_reached=True)) == expected


def test_usage_limit_preserves_slot_and_repeat_budget(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    notice(engine, tmp_path, key, 'B')
    a = send(engine, key)
    a['phase'] = 'timed_out'
    engine.finish_without_show(a['id'], dict(windows=[dict(used_percent=100, reset_at=1100)]))
    d = engine.s['deliveries'][a['delivery']]
    assert d['slot'] and d['repeats'] == 0 and d['state'] == 'usage_limit'
    assert engine.reserve(key) is None
    engine.test_clock.advance(100)
    retry = engine.reserve(key)
    assert retry['notice'] == a['notice']
    assert engine.usage('claude', dict(windows=[dict(used_percent=100, reset_at=1200)])) == 1200
    engine.at_limit(engine.s['attempts'][retry['id']], 1200)
    assert engine.reserve(key) is None
    assert not any(f['kind'] == 'wake' and f['active'] for f in engine.s['faults'].values())


@pytest.mark.parametrize('state', ['waiting', 'working', 'blocked', 'unknown', 'closed'])
def test_reset_time_reapplies_state_rules_and_holds_b(engine, tmp_path, state):
    """A reset time is only a trigger (item 10): its hand-off follows the
    session's state then, and B waits until A's is settled (item 8)."""
    key = session(engine)
    a_key = notice(engine, tmp_path, key)
    notice(engine, tmp_path, key, 'B')
    a = send(engine, key)
    a['phase'] = 'timed_out'
    engine.finish_without_show(a['id'], dict(windows=[dict(used_percent=100, reset_at=1100)]))
    d = engine.s['deliveries'][a['delivery']]
    assert engine.reserve(key) is None  # Before the reset time: none, B neither.
    engine.test_clock.advance(100)
    if state == 'closed':
        engine.test_table.pop(10)
    observe(engine, key, {'waiting': 'idle', 'unknown': 'odd'}.get(state, state))
    resident = S.Resident(engine, dict(queues=[], file_notifications=False))
    async def usage(runtime):
        return dict(runtime=runtime, windows=[dict(used_percent=20, reset_at=5000)])
    resident.usage = usage
    asyncio.run(resident.reset_delivery(d))
    retry = engine.reserve(key)
    if state == 'closed':
        assert retry is None and d['state'] == 'closed_origin'
        assert d in S.audit_sections(engine.s, engine.directory)['closed_origins']
        return
    if state != 'waiting':
        assert retry is None and d['slot']  # Waits; B is not handed over.
        observe(engine, key, 'working')
        observe(engine, key, 'idle')
        retry = engine.reserve(key)
    assert retry['notice'] == a_key
    assert engine.dispatching(retry['id'])
    engine.result(retry['id'], dict(result='submitted'))
    assert engine.reserve(key) is None  # A's reset-time hand-off is not settled yet.
    engine.show(a_key, 12)
    b = engine.reserve(key)
    assert b and b['notice'].endswith('#B')


def test_backup_reservation_is_distinct_deduplicated_and_uses_same_text(engine, tmp_path):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    a = send(engine, key)
    backup = engine.handle(dict(op='backup', repository=str(tmp_path / 'queue'), event_id='prompt-1'), 12)
    assert backup['text'] == a['text']
    assert engine.handle(dict(op='backup', repository=str(tmp_path / 'queue'), event_id='prompt-1'), 12)['duplicate']
    engine.handle(dict(op='printed', attempt=backup['attempt']), 12)
    observe(engine, key, 'working')
    engine.show(n, 12)
    assert engine.s['deliveries'][a['delivery']]['confirmed']


def test_routes_waiter_lock_and_handoff_text(engine, tmp_path):
    key = session(engine, worker=False)
    n = notice(engine, tmp_path, key)
    assert engine.route(engine.s['sessions'][key]) == 'waiter'
    assert S.audit_sections(engine.s, engine.directory)['wake_kinds'][key] == 'waiter'  # Item 13.
    assert engine.reserve(key) is None
    assert engine.s['sessions'][key]['cannot_wake']
    lock_path = S.addressed_path(engine.directory, key, '.lock')
    lock_path.parent.mkdir(exist_ok=True)
    # A waiter is another process; a record lock reads as free to its owner.
    holder = subprocess.Popen([sys.executable, '-c', 'import fcntl, sys\n'
        'stream = open(sys.argv[1], "a"); fcntl.lockf(stream, fcntl.LOCK_EX)\n'
        'print("held", flush=True); sys.stdin.read()', str(lock_path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == 'held'
    try:
        engine.check_waiter(engine.s['sessions'][key])
        a = engine.reserve(key)
        assert a['route'] == 'waiter'
        result = asyncio.run(S.Resident(engine).wake(a))
        assert result['result'] == 'submitted'
        assert S.addressed_path(engine.directory, key, '.notice').read_text() == a['text']
    finally:
        holder.stdin.close()
        holder.wait(timeout=5)
    text = a['text']
    for word in ('Supervisor', 'This session admitted', n, 'ESCALATION', 'recipient: owner',
                 'In this turn', 'show', 'If it arrives inside', 'not an error'):
        assert word in text
    legacy = dict(engine.s['notices'][n], origin=None)
    assert 'This session admitted' not in S.handoff(legacy, key)


def test_handoff_show_command_keeps_path_and_key_as_single_shell_words(monkeypatch):
    # protected: fixing review 150258-2-c2 round 10, handed item 43:2.
    import re, shlex
    monkeypatch.setattr(S, 'ROOT', Path('/tmp/a b/agent-harness'))
    key = '/tmp/my repo;touch x#abc'
    text = S.handoff(dict(key=key, record=dict(type='ESCALATION'), origin=None), ('claude', 's'))
    command = re.search(r'run `([^`]*)`', text).group(1)
    assert shlex.split(command) == ['python3', '/tmp/a b/agent-harness/harness/supervisor/supervisor.py',
                                    'show', key]


def test_usage_and_queue_builders_are_unchecked_without_changing_checked_api(monkeypatch):
    from harness.supervisor.wake_codex import client
    c = client()
    def refused(*a, **k):
        raise c.CodexOpsError('binary', 'probe refused')
    monkeypatch.setattr(c, 'check_version', refused)
    assert c.queue_argv_unchecked('thread', 'text') == ['codex', 'queue', '--thread', 'thread', '--message', 'text']
    assert c.usage_argv_unchecked() == ['codex', 'app-server']
    with pytest.raises(c.CodexOpsError):
        c.queue_argv('thread', 'text')
    with pytest.raises(c.CodexOpsError):
        c.queue_argv_unchecked('', 'text')


def test_usage_parsers_and_cost_fault(engine):
    from harness.supervisor import usage_claude, usage_codex
    assert usage_claude.parse('100% used resets 2030-01-01T00:00:00Z')['windows'][0]['used_percent'] == 100
    windows = usage_codex.parse({'rateLimits': {'primary': {'usedPercent': 100, 'resetsAt': 2000}}})['windows']
    assert S.limit_reset(dict(windows=windows)) == 2000
    assert engine.usage('claude', dict(windows=windows, num_turns=1, cost=.01)) is None
    assert any(f['kind'] == 'usage-part' and f['active'] for f in engine.s['faults'].values())


def test_hook_manifest_has_only_registration_waiter_and_backup(monkeypatch, tmp_path):
    import tomllib
    hooks = tomllib.loads((ROOT / 'harness/config/hooks.toml').read_text())['hooks']
    signal = next(h for h in hooks if h['id'] == 'supervisor-signal')
    assert signal['claude_events'] == signal['codex_events'] == ['SessionStart']
    waiter = next(h for h in hooks if h['id'] == 'supervisor-waiter')
    assert waiter['claude_events'] == ['SessionStart', 'Stop'] and waiter['asyncRewake']
    assert not waiter['codex_events'] and waiter['default_timeout'] > 86400
    spec = importlib.util.spec_from_file_location('supervisor_renderer', ROOT / 'scripts/render_harness.py')
    renderer = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = renderer
    spec.loader.exec_module(renderer)
    context = renderer.machine_context(None)
    claude, codex = renderer.render_hooks(context)
    assert any(h.get('asyncRewake') for group in claude['hooks']['Stop'] for h in group['hooks'])
    assert all('supervisor_signal.py' not in h['command'] for event, groups in codex['hooks'].items()
               if event != 'SessionStart' for group in groups for h in group['hooks'])
    real_load = renderer.load_toml
    def altered(path):
        data = real_load(path)
        if path.name == 'hooks.toml':
            data['hooks'] = [dict(waiter, codex_events=['Stop'])]
        return data
    monkeypatch.setattr(renderer, 'load_toml', altered)
    with pytest.raises(ValueError, match='asyncRewake'):
        renderer.render_hooks(context)


def test_progress_heartbeat_and_worker_verdicts(engine, tmp_path):
    status, report = tmp_path / 'status', tmp_path / 'report'
    status.write_text('activity: unit 1\nheartbeat: 1\n')
    report.write_text('one unit')
    work = dict(id='lane', kind='lane', status='running', status_file=str(status), report=str(report))
    resident = S.Resident(engine)
    resident.read_work(work)
    first = work['progress_at']
    engine.test_clock.advance(901)
    status.write_text('activity: unit 1\nheartbeat: 2\n')
    resident.read_work(work)
    assert work['heartbeat'] == 'heartbeat: 2' and work['progress_at'] == first and work['stalled_suspect']
    report.write_text('two units')
    resident.read_work(work)
    assert not work['stalled_suspect']
    # A worker's files are neither read nor watched (supervisor-stall item 10).
    engine.register_work(dict(id='w', kind='worker', runtime='claude', status_file=str(status), report=str(report)))
    resident.read_files()
    assert {'heartbeat', 'progress_at', 'stalled_suspect'}.isdisjoint(engine.s['work']['w'])


def test_launch_tokens_join_only_their_verified_session(engine):
    opener = session(engine)
    token = engine.handle(dict(op='launch', record=dict(name='child')), 12)['token']
    engine.handle(dict(op='launch_target', token=token, target=dict(pane='new-pane', tab='tab')), 12)
    engine.test_table[30] = dict(pid=30, parent=1, start='new', name='claude')
    # A session herdr shows in another pane never joins the launch, whatever
    # pane its hook environment claims: the hook reports no pane (item 3).
    engine.test_table[31] = dict(pid=31, parent=1, start='foreign', name='claude')
    engine.register(dict(runtime='claude', session_id='foreign-pane', token=token, pane='new-pane'), 31)
    bind_pane(engine, 'claude:foreign-pane', 'wrong')
    observe(engine, 'claude:foreign-pane', 'idle')
    assert not engine.s['launches'][token].get('session')
    joined = engine.register(dict(runtime='claude', session_id='new', token=token), 30)
    assert joined['session'] == 'claude:new' and not engine.s['launches'][token].get('session')
    bind_pane(engine, 'claude:new', 'new-pane')
    observe(engine, 'claude:new', 'idle')
    assert engine.s['sessions']['claude:new']['opener'] == opener
    reused = engine.register(dict(runtime='claude', session_id='foreign', token=token, pane='new-pane'), 30)
    # the session still registers; only the join of a reused token is refused
    assert reused.get('token_refused') and engine.s['launches'][token]['session'] == 'claude:new'
    assert not engine.s['sessions']['claude:foreign'].get('opener')
    missing = engine.handle(dict(op='launch', record={}), 12)['token']
    assert missing in S.audit_sections(engine.s, engine.directory)['incomplete_launches']


def test_new_binding_cannot_receive_old_result_or_reused_worker_pane(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    attempt = send(engine, key)
    engine.test_table[10]['start'] = 'new-generation'
    engine.register(dict(runtime='claude', session_id='one', pane='pane-1'), 12)
    new = copy.deepcopy(engine.s['sessions'][key])
    engine.result(attempt['id'], dict(result='nothing_sent', reason='late failure'))
    assert engine.s['sessions'][key] == new
    assert attempt['phase'] == 'old_binding'
    engine.test_table[30] = dict(pid=30, parent=1, start='other-runtime', name='claude')
    engine.register(dict(runtime='claude', session_id='different', pane='pane-1'), 30)
    assert engine.s['sessions']['claude:different'].get('worker') is None


def test_confirmation_of_one_key_never_confirms_unsent_other_key(engine, tmp_path):
    key = session(engine)
    a_key = notice(engine, tmp_path, key)
    b_key = notice(engine, tmp_path, key, 'B')
    attempt = send(engine, key)
    engine.show(b_key, 12)
    assert not any(d['confirmed'] for d in engine.s['deliveries'].values())
    engine.show(a_key, 20)
    assert not engine.s['deliveries'][attempt['delivery']]['confirmed']
    engine.show(a_key, 12)
    assert engine.s['deliveries'][attempt['delivery']]['confirmed']


def test_same_idle_never_retries_but_return_from_blocked_is_a_trigger(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    attempt = send(engine, key, 'nothing_sent')
    for _ in range(3):
        observe(engine, key, 'idle')
        assert engine.reserve(key) is None
    observe(engine, key, 'blocked')
    observe(engine, key, 'idle')
    assert engine.reserve(key)['notice'] == attempt['notice']
    assert engine.reserve(key) is None


def test_repeat_wake_fault_gets_no_more_repeat_and_late_working_clears_fault(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    first = send(engine, key)
    first['phase'] = 'timed_out'
    engine.finish_without_show(first['id'], UNREADABLE)
    second = send(engine, key)
    second['phase'] = 'timed_out'
    engine.finish_without_show(second['id'], UNREADABLE)
    assert engine.reserve(key) is None
    assert engine.s['sessions'][key]['cannot_wake']
    observe(engine, key, 'working')
    assert not engine.s['sessions'][key].get('cannot_wake')


def test_durable_registration_and_show_inbox_recovery_never_forges_confirmation(engine, tmp_path):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    attempt = send(engine, key)
    S.submit(dict(op='show', key=n, event_id='offline-show'), engine.directory)
    S.Resident(engine, {}).read_files()
    assert not engine.s['deliveries'][attempt['delivery']]['confirmed']
    assert engine.s['show_uses'][-1]['process_chain_walked'] is False
    assert not list((engine.directory / 'inbox').glob('*.json'))



def test_inbox_registration_written_while_down_is_taken_up_on_recovery(engine):
    # Item 1: a SessionStart registration made while the Supervisor is down is
    # kept in the durable inbox and registered on recovery, with no caller to
    # verify, so no binding or destination is guessed (item 3).
    out = S.submit(dict(op='register', runtime='claude', session_id='late', source='startup',
                        event_id='offline-register'), engine.directory)
    assert out['ok'] is False and list((engine.directory / 'inbox').glob('*.json'))
    S.Resident(engine, {}).read_files()
    late = engine.s['sessions'][S.session_key('claude', 'late')]
    assert late['identity'] == 'identity_pending' and late['liveness'] == 'unknown'
    assert not list((engine.directory / 'inbox').glob('*.json'))

def test_inbox_tokened_registration_keeps_the_session_and_leaves_its_launch_incomplete(engine):
    # Item 1 and item 3: an open_session.py pane's SessionStart written to the
    # inbox while the Supervisor was down carries its launch token but has no
    # caller to verify on recovery. The session still registers as
    # identity_pending; only the join is refused, so the launch stays incomplete.
    session(engine)
    token = engine.handle(dict(op='launch', record=dict(name='child')), 12)['token']
    out = S.submit(dict(op='register', runtime='claude', session_id='late', source='startup',
                        token=token, event_id='offline-tokened'), engine.directory)
    assert out['ok'] is False
    S.Resident(engine, {}).read_files()
    late = engine.s['sessions'].get(S.session_key('claude', 'late'))
    assert late and late['identity'] == 'identity_pending'
    assert not engine.s['launches'][token].get('session')
    assert token in S.audit_sections(engine.s, engine.directory)['incomplete_launches']

def test_parts_receive_usage_before_each_wake_and_never_switch_routes(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    resident = S.Resident(engine)
    called = []
    async def usage(runtime):
        called.append('usage')
        return dict(windows=[])
    async def wake(attempt):
        called.append(attempt['route'])
        return dict(result='nothing_sent', reason='unsupported')
    resident.usage, resident.wake = usage, wake
    attempt = engine.reserve(key)
    asyncio.run(resident.dispatch(attempt))
    assert called == ['usage', 'herdr']
    assert engine.reserve(key) is None
    # A full usage window prevents all outside sends and retains the slot.
    engine.trigger(key, 'route-return-1')
    async def full(runtime):
        called.append('usage-full')
        return dict(windows=[dict(used_percent=100, reset_at=2000)])
    resident.usage = full
    asyncio.run(resident.dispatch(engine.reserve(key)))
    assert called[-1] == 'usage-full' and len(called) == 3
    assert next(iter(engine.s['deliveries'].values()))['slot']


def test_waiter_consumes_only_its_address_and_duplicate_waiter_exits(engine, tmp_path):
    key = session(engine, worker=False)
    lock_path = S.addressed_path(engine.directory, key, '.lock')
    lock_path.parent.mkdir(exist_ok=True)
    script = ROOT / 'harness/hooks/supervisor_waiter.py'
    env = dict(os.environ, AGENT_SUPERVISOR_STATE_DIR=str(engine.directory))
    with lock_path.open('a') as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX)
        result = subprocess.run([sys.executable, str(script)], input=json.dumps(dict(session_id='one')),
                                capture_output=True, text=True, env=env, timeout=5)
        assert result.returncode == 0 and not result.stdout and not result.stderr
    other = S.addressed_path(engine.directory, 'claude:other', '.notice')
    other.write_text('other only')
    own = S.addressed_path(engine.directory, key, '.notice')
    own.write_text('own request')
    result = subprocess.run([sys.executable, str(script)], input=json.dumps(dict(session_id='one')),
                            capture_output=True, text=True, env=env, timeout=5)
    assert result.returncode == 2 and result.stderr.strip() == 'own request'
    assert other.read_text() == 'other only' and not own.exists()


def test_resolved_notice_cancels_reserved_dispatch(engine, tmp_path):
    """A queue answer arriving during the usage read must prevent a send."""
    key = session(engine)
    n = notice(engine, tmp_path, key)
    attempt = engine.reserve(key)
    repo = tmp_path / 'queue'
    resolve(repo, queue_records(repo)[0]['id'], 'answered')
    engine.read_queue(repo)
    assert not engine.dispatching(attempt['id'])
    # The resolved notice left with its delivery and attempt (supervisor-stall item 16).
    assert n not in engine.s['notices'] and attempt['delivery'] not in engine.s['deliveries']
    assert attempt['id'] not in engine.s['attempts']


def test_backup_confirmation_does_not_heal_failed_routine_route(engine, tmp_path):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    first = send(engine, key)
    first['phase'] = 'timed_out'
    engine.finish_without_show(first['id'], UNREADABLE)
    backup = engine.handle(dict(op='backup', repository=str(tmp_path / 'queue'), event_id='owner-input'), 12)
    engine.handle(dict(op='printed', attempt=backup['attempt']), 12)
    # Reloaded JSON object key order must not decide which handoff was latest.
    engine.s['attempts'] = dict(reversed(list(engine.s['attempts'].items())))
    observe(engine, key, 'working')
    engine.show(n, 12)
    assert engine.s['deliveries'][first['delivery']]['confirmed']
    assert engine.s['sessions'][key].get('cannot_wake') == 'wake fault'


def test_content_notifications_watch_existing_files_and_replacements(tmp_path):
    if not hasattr(S.select, 'kqueue'):
        pytest.skip('vnode content notifications require macOS')
    import threading
    changed = threading.Event()
    path = tmp_path / 'queue.jsonl'
    path.write_text('first')
    watcher = S.FileNotifications(changed.set)
    try:
        watcher.watch([path])
        deadline = time.monotonic() + 3
        while str(path) not in watcher.descriptors and time.monotonic() < deadline:
            time.sleep(.02)
        assert str(path) in watcher.descriptors, 'watch the file itself, as well as its directory'
        changed.clear()
        path.write_text('second')
        assert changed.wait(2), 'an in-place content write must notify immediately'
        changed.clear()
        replacement = tmp_path / 'replacement'
        replacement.write_text('third')
        replacement.replace(path)
        assert changed.wait(2)
        time.sleep(.4)
        changed.clear()
        path.write_text('fourth')
        assert changed.wait(2), 're-arm the content watch after atomic replacement'
    finally:
        watcher.close()


def test_closed_binding_ends_handoff_without_later_timeout_or_repeat(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    attempt = send(engine, key)
    del engine.test_table[10]
    observe(engine, key, 'unknown')
    assert attempt['phase'] == 'closed_origin'
    delivery = engine.s['deliveries'][attempt['delivery']]
    assert not delivery['slot'] and delivery.get('active') is None
    for _ in range(61):
        engine.test_clock.advance()
        engine.tick()
    assert attempt['phase'] == 'closed_origin' and delivery['repeats'] == 0
    assert S.audit_sections(engine.s, engine.directory)['closed_origins']



def test_closed_origin_is_handed_again_only_when_the_same_session_resumes(engine, tmp_path):
    # Item 10: a closed origin is only listed; the owner resuming the same
    # session key manages it as open again, and no other session gets it.
    key = session(engine)
    other = session(engine, 'codex', 'two', 20, 'pane-2')
    n = notice(engine, tmp_path, key)
    attempt = send(engine, key)
    del engine.test_table[10]
    observe(engine, key, 'unknown')
    assert attempt['phase'] == 'closed_origin' and engine.reserve(other) is None
    # Its worker record left with the closed session (supervisor-stall item 11).
    assert 'worker-one' not in engine.s['work']
    engine.test_table[30] = dict(pid=30, parent=1, start='runtime-3', name='claude')
    engine.register(dict(runtime='claude', session_id='one', source='resume'), 30)
    bind_pane(engine, key, 'pane-3')
    # The worker tools register the resumed worker again (round.py after a reboot).
    engine.register_work(dict(id='worker-one', kind='worker', runtime='claude', origin=key, pane_id='pane-3',
                              runtime_pid=30, runtime_start='runtime-3', name='worker-one', row='row'))
    observe(engine, key, 'idle')
    again = engine.reserve(key)
    assert again and again['delivery'] == attempt['delivery']
    assert engine.s['deliveries'][again['delivery']]['notice'] == n
    assert engine.reserve(other) is None
    assert not [d for d in engine.s['deliveries'].values() if d['session'] == other]

def test_unreadable_process_identity_is_unknown_instead_of_closed(engine):
    key = session(engine)
    engine.test_table[10]['start'] = None
    observe(engine, key, 'idle')
    assert engine.s['sessions'][key]['liveness'] == 'unknown'
    assert engine.s['sessions'][key]['response'] == 'unknown'


def test_usage_parts_run_only_their_usage_read(monkeypatch):
    from harness.supervisor import usage_claude, usage_codex, wake_codex
    runs = []
    class Done:
        returncode, stdout = 0, json.dumps(dict(result='5h: 10% used', num_turns=0, total_cost_usd=0))
    monkeypatch.setattr(usage_claude.subprocess, 'run', lambda argv, **k: runs.append(argv) or Done())
    assert usage_claude.read()['windows'][0]['used_percent'] == 10
    (argv,) = runs
    assert argv[:3] == ['claude', '-p', '/usage']
    assert not {'--resume', '-r', '--continue', '-c', '--session-id'} & set(argv)
    c = wake_codex.client()
    def refused(*a, **k):
        raise c.CodexOpsError('binary', 'probe refused')
    monkeypatch.setattr(c, 'check_version', refused)
    monkeypatch.setattr(wake_codex, 'client', lambda: c)
    methods, started = [], []
    class App:
        def __init__(self, argv, **kwargs):
            started.append(argv)
            out, self._write = os.pipe()
            self.stdout = os.fdopen(out, 'rb')
            app = self
            class In:
                def write(self, data):
                    message = json.loads(data)
                    methods.append(message['method'])
                    if 'id' in message:
                        result = ({} if message['id'] == 1 else
                                  {'rateLimits': {'primary': {'usedPercent': 100, 'resetsAt': 2000}}})
                        os.write(app._write, (json.dumps(dict(id=message['id'], result=result)) + '\n').encode())
                def flush(self):
                    pass
                def close(self):
                    os.close(app._write)
            self.stdin = In()
        def poll(self):
            return 0
    monkeypatch.setattr(usage_codex.subprocess, 'Popen', App)
    assert S.limit_reset(usage_codex.read()) == 2000
    assert started == [c.usage_argv_unchecked()]
    assert methods == ['initialize', 'initialized', 'account/rateLimits/read']


@pytest.mark.parametrize('crash', ['reserved', 'dispatching', 'answered', 'confirming'])
def test_crash_around_a_dispatch_loses_nothing_and_never_confirms(engine, tmp_path, crash):
    key = session(engine)
    n = notice(engine, tmp_path, key)
    a = engine.reserve(key)
    if crash != 'reserved':
        assert engine.dispatching(a['id'])
    if crash in {'answered', 'confirming'}:
        engine.result(a['id'], dict(result='submitted'))
    if crash == 'confirming':
        # The process dies inside show, before the confirmation is stored.
        def die():
            raise KeyboardInterrupt
        engine.registry.save = die
        with pytest.raises(KeyboardInterrupt):
            engine.show(n, 12)
    engine.close()
    again = S.Supervisor(engine.directory, clock=engine.test_clock, processes=lambda: engine.test_table)
    try:
        assert n in again.s['notices']
        delivery = again.s['deliveries'][a['delivery']]
        assert not delivery['confirmed'] and delivery['session'] == key
        attempt = again.s['attempts'][a['id']]
        assert attempt['session'] == key and attempt['phase'] != 'confirmed'
    finally:
        again.close()
    engine.registry, engine.lock = again.registry, again.lock  # the fixture closes these


def test_audit_reports_a_supervisor_that_holds_its_lock_but_does_not_answer(engine):
    report = S.audit(engine.directory)
    assert report['status'] == 'running but not answering' and report['state_as_last_stored']


def test_audit_lists_an_orphaned_lane_with_its_notices_and_invalid_origins(engine, tmp_path):
    """Items 6 and 13: an open lane whose origin closed is listed with its
    notices, and a new record with no valid origin is listed, not broadcast."""
    key = session(engine, worker=False)
    engine.register_work(dict(id='lane-a', kind='lane', lane='lane-a', row='lane-row', origin=key, status='running'))
    lane_notice = notice(engine, tmp_path, key, 'L', lane='lane-a')
    other = notice(engine, tmp_path, key, 'O')
    sections = S.audit_sections(engine.s, engine.directory)
    assert sections['orphaned_lanes'] == [] and sections['invalid_origins'] == []
    del engine.test_table[10]
    observe(engine, key, 'unknown')
    assert engine.s['sessions'][key]['liveness'] == 'closed'
    queue(tmp_path, queue_records(tmp_path / 'queue') + [dict(id='X', type='ESCALATION', recipient='owner',
        status='pending', rows=['row'], decision='No origin')])
    engine.read_queue(tmp_path / 'queue')
    sections = S.audit_sections(engine.s, engine.directory)
    [orphan] = sections['orphaned_lanes']
    assert orphan['id'] == 'lane-a' and orphan['notices'] == [lane_notice]
    assert other not in orphan['notices']
    assert sections['invalid_origins'] == [str(tmp_path / 'queue') + '#X']
    assert not [d for d in engine.s['deliveries'].values() if d['notice'].endswith('#X')]
    engine.s['work']['lane-a']['status'] = 'done'
    assert S.audit_sections(engine.s, engine.directory)['orphaned_lanes'] == []


def test_reconciliation_after_a_restart_takes_up_the_status_subscription(engine, tmp_path, monkeypatch):
    """The subscription names each followed pane, after the fresh herdr read,
    and is not asked again while that set is unchanged (supervisor-stall item 19)."""
    import socket as socketlib
    import threading
    monkeypatch.chdir(tmp_path)
    path = 'herdr.sock'
    server = socketlib.socket(socketlib.AF_UNIX, socketlib.SOCK_STREAM)
    server.bind(path)
    server.listen(4)
    requests = []
    def accept():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection, connection.makefile('rb') as stream:
                requests.append(json.loads(stream.readline()))
                # herdr 0.9.0 accepts a subscription whose entries each name a pane.
                connection.sendall((json.dumps(dict(id='supervisor-status',
                    result=dict(type='subscription_started'))) + '\n').encode())
                stream.read()  # Held open until the Supervisor lets it go.
    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    monkeypatch.setenv('HERDR_SOCKET_PATH', path)
    key = session(engine)
    s = engine.s['sessions'][key]
    seen = [dict(agent='agent-one', pane='pane-1', runtime='claude', native='one', status='idle',
                 ready=True, pid=s['pid'], start=s['start'])]
    engine.fault('herdr', 'subscription', 'invalid_request: missing field pane_id')
    try:
        for start in range(1, 3):  # the first start, then a restart on the same state
            resident = S.Resident(engine, dict(queues=[], file_notifications=False))
            asked_before_read = []
            async def snapshot():
                asked_before_read.append(len(requests))
                return seen
            resident.snapshot = snapshot
            async def run():
                await resident.reconcile()
                deadline = time.monotonic() + 3
                while len(requests) < start and time.monotonic() < deadline:
                    await asyncio.sleep(.02)
                await asyncio.sleep(.1)
                # The accepting reply forces a herdr read; it finds the same panes.
                await resident.fetch()
                await asyncio.sleep(.1)
                resident.subscription_task.cancel()
                await asyncio.gather(resident.subscription_task, return_exceptions=True)
            asyncio.run(run())
            assert asked_before_read[0] == start - 1, 'reconciliation reads herdr afresh before subscribing'
        assert [r['method'] for r in requests] == ['events.subscribe'] * 2
        assert requests[-1]['params']['subscriptions'] == [{'type': 'pane.agent_status_changed', 'pane_id': 'pane-1'}]
        assert not engine.s['faults'].get(json.dumps(['herdr', 'subscription']), {}).get('active')
        assert engine.s['fault_history'][-1] == dict(target='herdr', kind='subscription', event='cleared',
                                                     at=engine.test_clock())
    finally:
        server.close()
        (tmp_path / path).unlink(missing_ok=True)


def registry_bytes(directory):
    return {p.name: p.read_bytes() for p in Path(directory).glob('registry.sqlite3*')}


class FakeFacts:
    """Stand-in for the herdr reader a wake part loads; records every herdr call."""
    def __init__(self, facts, prompt_error=None):
        self.facts, self.prompt_error, self.calls = facts, prompt_error, []
    def herdr_snapshot(self):
        return self.facts
    def herdr_call(self, *args):
        self.calls.append(args)
        if self.prompt_error:
            raise ValueError(self.prompt_error)
        return {}


def herdr_wake(monkeypatch, fake, target):
    from harness.supervisor import wake_herdr
    class Loader:
        def exec_module(self, module):
            pass
    class Spec:
        loader = Loader()
    monkeypatch.setattr(wake_herdr.importlib.util, 'spec_from_file_location', lambda *a, **k: Spec())
    monkeypatch.setattr(wake_herdr.importlib.util, 'module_from_spec', lambda spec: fake)
    try:
        return wake_herdr.wake(target)
    finally:
        monkeypatch.undo()


def test_herdr_wake_part_prompts_only_its_checked_worker(monkeypatch, engine):
    target = dict(agent='w', pane='p', pid=10, start='runtime-1', text='hand-off')
    worker = dict(agent='w', pane='p', pid=10, start='runtime-1', ready=True, status='idle')
    before = registry_bytes(engine.directory)
    replaced = FakeFacts([dict(worker, start='runtime-other')])
    assert herdr_wake(monkeypatch, replaced, target)['result'] == 'nothing_sent' and not replaced.calls
    blocked = FakeFacts([dict(worker, status='blocked')])
    answer = herdr_wake(monkeypatch, blocked, target)
    assert (answer['result'], answer['reason']) == ('nothing_sent', 'agent_blocked') and not blocked.calls
    raced = FakeFacts([worker], prompt_error='agent_blocked')
    assert herdr_wake(monkeypatch, raced, target)['result'] == 'nothing_sent'
    unknown = FakeFacts([worker], prompt_error='timeout')
    assert herdr_wake(monkeypatch, unknown, target)['result'] == 'outcome_unknown'
    ready = FakeFacts([worker])
    assert herdr_wake(monkeypatch, ready, target)['result'] == 'submitted'
    assert ready.calls == [('agent', 'prompt', 'w', 'hand-off')]
    assert registry_bytes(engine.directory) == before


def test_codex_wake_part_queues_only_on_a_recorded_thread(monkeypatch, engine):
    from harness.supervisor import wake_codex
    c = wake_codex.client()
    def refused(*a, **k):
        raise c.CodexOpsError('binary', 'probe refused')
    monkeypatch.setattr(c, 'check_version', refused)
    monkeypatch.setattr(wake_codex, 'client', lambda: c)
    runs = []
    class Done:
        returncode = 0
    monkeypatch.setattr(wake_codex.subprocess, 'run', lambda argv, **k: runs.append(argv) or Done())
    before = registry_bytes(engine.directory)
    missing = wake_codex.wake(dict(text='hand-off'))
    assert (missing['result'], missing['reason']) == ('nothing_sent', 'codex_thread_missing') and not runs
    assert wake_codex.wake(dict(thread='thread-1', text='hand-off'))['result'] == 'submitted'
    assert runs == [c.queue_argv_unchecked('thread-1', 'hand-off')]
    assert not any('app-server' in argv for argv in runs)
    assert registry_bytes(engine.directory) == before


def test_hooks_read_no_prompt_or_transcript_print_nothing_and_never_write_the_registry(engine, tmp_path):
    key = session(engine, worker=False)
    notice(engine, tmp_path, key)
    engine.registry.save()
    before = registry_bytes(engine.directory)
    # A transcript a hook opened would block on this FIFO and time the hook out.
    transcript = tmp_path / 'transcript.fifo'
    os.mkfifo(transcript)
    env = dict(os.environ, AGENT_SUPERVISOR_STATE_DIR=str(engine.directory))
    env.pop('AGENT_SUPERVISOR_LAUNCH_TOKEN', None)
    payload = dict(hook_event_name='SessionStart', session_id='one', source='startup', cwd=str(tmp_path),
                   prompt='PROMPT-TEXT', last_assistant_message='REPLY-TEXT', transcript_path=str(transcript))
    for runtime in ('claude', 'codex'):
        result = subprocess.run([sys.executable, str(ROOT / 'harness/hooks/supervisor_signal.py'), runtime],
                                input=json.dumps(payload), capture_output=True, text=True, env=env, timeout=10)
        assert (result.returncode, result.stdout, result.stderr) == (0, '', '')
    backup = subprocess.run([sys.executable, str(ROOT / 'harness/hooks/human_input_stale.py')],
                            input=json.dumps(dict(payload, hook_event_name='UserPromptSubmit')),
                            capture_output=True, text=True, env=env, timeout=10)
    assert backup.returncode == 0 and not backup.stdout
    inbox = [p.read_text() for p in (engine.directory / 'inbox').glob('*.json')]
    assert inbox and not any(word in text for text in inbox
                             for word in ('PROMPT-TEXT', 'REPLY-TEXT', str(transcript)))
    # Item 3's list: runtime, session id, source, agent_id, order and time, and
    # the launch token; the cwd and an inherited pane are never reported.
    registrations = [json.loads(text) for text in inbox if json.loads(text).get('op') == 'register']
    assert registrations and all(set(r) <= {'op', 'runtime', 'session_id', 'source', 'agent_id',
                                            'observed_at', 'event_id', 'token'} for r in registrations)
    assert registry_bytes(engine.directory) == before


def test_supervisor_opens_no_transcript_and_probes_no_network(engine, tmp_path, monkeypatch):
    import builtins
    import socket
    opened, connected = [], []
    real_open, real_connect = builtins.open, socket.socket.connect
    def watch_open(path, *a, **k):
        opened.append(str(path))
        return real_open(path, *a, **k)
    def watch_connect(self, address):
        if self.family != socket.AF_UNIX:
            connected.append(address)
            raise OSError('network probe refused by the test')
        return real_connect(self, address)
    monkeypatch.setattr(builtins, 'open', watch_open)
    monkeypatch.setattr(socket.socket, 'connect', watch_connect)
    transcript = tmp_path / 'transcript.jsonl'
    key = session(engine)
    engine.register(dict(runtime='claude', session_id='one', pane='pane-1', repository='/repo',
                         transcript_path=str(transcript), prompt='PROMPT-TEXT'), 10)
    observe(engine, key, 'idle')
    n = notice(engine, tmp_path, key)
    a = send(engine, key)
    engine.show(n, 12)
    resident = S.Resident(engine, dict(queues=[str(tmp_path / 'queue')], file_notifications=False))
    async def snapshot():
        return []
    resident.snapshot = snapshot
    asyncio.run(resident.fetch())
    resident.read_files()
    engine.tick()
    assert engine.s['deliveries'][a['delivery']]['confirmed']
    assert not connected
    assert str(transcript) not in opened and not transcript.exists()


def test_session_start_stamped_before_a_herdr_fetch_still_joins_its_launch(engine):
    # protected: a herdr fetch that finds a launched session first must not
    # make its own SessionStart registration look old (item 3).
    opener = session(engine)
    token = engine.handle(dict(op='launch', record=dict(name='child')), 12)['token']
    engine.handle(dict(op='launch_target', token=token, target=dict(pane='new-pane', tab='tab')), 12)
    engine.test_table[30] = dict(pid=30, parent=1, start='new', name='claude')
    hook_stamp = engine.test_clock()
    engine.test_clock.advance(0.2)
    resident = S.Resident(engine, {})
    async def snapshot():
        return [dict(agent='agent-new', pane='new-pane', runtime='claude', native='new',
                     status='idle', ready=True, pid=30, start='new')]
    resident.snapshot = snapshot
    asyncio.run(resident.fetch())
    result = engine.handle(dict(op='register', runtime='claude', session_id='new', token=token,
                                pane='new-pane', observed_at=hook_stamp, event_id='launch-1'), 30)
    assert 'ignored' not in result
    observe(engine, 'claude:new', 'idle')
    assert engine.s['sessions']['claude:new'].get('opener') == opener
    assert engine.s['launches'][token].get('session') == 'claude:new'


def test_new_session_id_in_the_same_process_ends_the_older_binding(engine):
    # protected: Claude Code /clear or /resume registers a new session id from
    # the same runtime process; the caller must stay one session (items 2, 9).
    old = session(engine, native='before-clear', worker=False)
    engine.register(dict(runtime='claude', session_id='after-clear', pane='pane-1', repository='/repo'), 12)
    new = S.session_key('claude', 'after-clear')
    assert engine.identify(12)['key'] == new
    assert engine.s['sessions'][old]['liveness'] == 'closed'
    resident = S.Resident(engine, {})
    async def snapshot():  # herdr still names the older id
        return [dict(agent='agent', pane='pane-1', runtime='claude', native='before-clear',
                     status='idle', ready=True, pid=10, start='runtime-1')]
    resident.snapshot = snapshot
    asyncio.run(resident.fetch())
    assert engine.identify(12)['key'] == new
    engine.test_clock.advance(5)
    engine.register(dict(runtime='claude', session_id='before-clear', pane='pane-1', repository='/repo'), 12)
    assert engine.identify(12)['key'] == old
    assert engine.s['sessions'][new]['liveness'] == 'closed'


# spawn.py checks the herdr pin first (pin_check.py): a stand-in herdr answers
# `status --json` and the socket `ping` with the pinned 0.9.0 values.
HERDR_PIN_STATUS = dict(
    client=dict(version='0.9.0', protocol=22, endpoint_protocol_generation=1),
    server=dict(running=True, version='0.9.0', protocol=22, compatible=True,
                endpoint_compatible=True, restart_needed=False))


@pytest.fixture
def herdr_pin(monkeypatch, tmp_path):
    import socket
    import threading
    # The real spawn subprocess inherits this cwd and can connect with the
    # same short address even when the fixture's absolute path exceeds sun_path.
    monkeypatch.chdir(tmp_path)
    path = 'herdr.sock'
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(path)
    server.listen()
    pong = dict(result=dict(version='0.9.0', protocol=22, capabilities=dict(endpoint_protocol_generation=1)))
    def answer():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection, connection.makefile('rb') as stream:
                stream.readline()
                connection.sendall((json.dumps(pong) + '\n').encode())
    threading.Thread(target=answer, daemon=True).start()
    monkeypatch.setenv('HERDR_SOCKET_PATH', path)
    try:
        yield
    finally:
        server.close()
        (tmp_path / path).unlink()


def test_herdr_ops_start_path_stores_worker_run_and_origin(engine, tmp_path, monkeypatch, herdr_pin):
    # The real round.py spawn function runs the real spawn.py CLI; only herdr
    # and the Supervisor's identity answer are stand-ins (item 3, start paths).
    import socket
    import threading
    from types import SimpleNamespace
    root, lane = tmp_path / 'repo', tmp_path / 'lane'
    root.mkdir()
    run = lambda *a, cwd=root: subprocess.run(['git', '-C', str(cwd), *a], check=True, capture_output=True)
    run('init', '-b', 'main')
    (root / 'seed').write_text('fixture')
    run('add', '.')
    run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-m', 'Fixture')
    run('worktree', 'add', '-b', 'lane/test', str(lane))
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
    result = dict(tab=dict(tab_id='tab-1'), root_pane=dict(pane_id='pane-9'))
else:
    result = dict(process_info=dict(shell_pid=1, foreground_processes=[]))
print(json.dumps(dict(result=result)))
''')
    fake.chmod(0o755)
    state = tmp_path / 'sv'
    state.mkdir()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    with S.socket_directory(state):
        server.bind('control.sock')
    server.listen()
    asked, sent = [], []
    def answer():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection, connection.makefile('rb') as stream:
                message = json.loads(stream.readline())
                asked.append(message['op'])
                sent.append(message)
                reply = dict(ok=True, key='claude:starter') if message['op'] == 'controller_identity' else dict(ok=True)
                connection.sendall((json.dumps(reply) + '\n').encode())
    threading.Thread(target=answer, daemon=True).start()
    for name, value in dict(HERDR_ENV='1', HERDR_WORKSPACE_ID='fixture-workspace', HERDR_BIN_PATH=str(fake),
                            HERDR_OPS_RUNS_ROOT=str(tmp_path / 'runs'), AGENT_SUPERVISOR_STATE_DIR=str(state)).items():
        monkeypatch.setenv(name, value)
    path = ROOT / 'harness/workers/scripts'
    monkeypatch.syspath_prepend(str(path))
    spec = importlib.util.spec_from_file_location('start_path_round', path / 'round.py')
    r = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, r)
    spec.loader.exec_module(r)
    ledger = tmp_path / 'run' / 'ledger.json'
    ledger.parent.mkdir()
    try:
        result = r.spawn_worker(SimpleNamespace(worktree=str(lane), row='row'),
                                dict(round=1, loop_round=1, writer=dict(kind='claude')), 'writer', 'worker-w', ledger)
    finally:
        server.close()
    assert 'controller_identity' in asked
    # The record spawn.py sends is the Supervisor's source; no ledger is read
    # (supervisor-stall item 9).
    [registration] = [m for m in sent if m['op'] == 'work']
    engine.handle(registration, None)
    work = engine.s['work'][result['attempt_id']]
    assert work['kind'] == 'worker' and work['worker_id'] == work['name'] == 'worker-w'
    assert work['run_id'] == json.loads(ledger.read_text())['run_id'] and work['row'] == 'row'
    assert work['pane_id'] == 'pane-9' and work['ledger'] == str(ledger)
    # The work's origin is the row's; the session that started the run is kept apart.
    assert work['origin'] == 'codex:origin' and work['started_by'] == 'claude:starter'


@pytest.mark.parametrize('case', ['nothing_sent', 'deferred', 'wake_fault'])
def test_wait_shows_a_notice_no_attempt_presented(engine, tmp_path, case):
    # controller.py wait uses the backup's delivery state (item 11): a wake
    # that sent nothing, was deferred or was never seen presented nothing.
    key = session(engine)
    n = notice(engine, tmp_path, key)
    if case == 'nothing_sent':
        send(engine, key, 'nothing_sent')
    elif case == 'deferred':
        attempt = engine.reserve(key)
        observe(engine, key, 'working')
        assert not engine.dispatching(attempt['id'])
    else:
        attempt = send(engine, key)
        for _ in range(61):
            engine.test_clock.advance(1)
            engine.tick()
        assert attempt['phase'] == 'timed_out'
    answer = engine.handle(dict(op='backup', repository=str(tmp_path / 'queue'), event_id='wait', fresh=True), 12)
    assert answer.get('text') and n in answer['text'], answer


def test_wait_does_not_repeat_a_notice_already_presented(engine, tmp_path):
    def wait(event):
        return engine.handle(dict(op='backup', repository=str(tmp_path / 'queue'), event_id=event, fresh=True), 12) or {}
    key = session(engine)
    notice(engine, tmp_path, key)
    first = wait('first')
    engine.handle(dict(op='printed', attempt=first['attempt']), 12)
    assert not wait('after-print').get('text')
    other = session(engine, 'codex', 'two', 20, 'pane-2')
    notice(engine, tmp_path, other, identity='B')
    send(engine, other)
    observe(engine, other, 'working')
    assert engine.reserve(other) is None


def test_ticket_trim_keeps_the_newest_tickets_across_a_restart(tmp_path, monkeypatch):
    # The registry is stored with sorted keys, so after a reload dict order is
    # ticket order, not age; trimming must still drop only the oldest tickets.
    table = {10: dict(pid=10, parent=1, start='runtime-1', name='claude'),
             12: dict(pid=12, parent=10, start='show-1', name='python')}
    ids = iter(['f' * 32, 'e' * 32, 'd' * 32, 'c' * 32] + ['%032x' % i for i in range(1, 50)])
    monkeypatch.setattr(S.uuid, 'uuid4', lambda: type('U', (), {'hex': next(ids)})())
    clock, settings = Clock(), dict(history_limit=3)
    e = S.Supervisor(tmp_path / 'state', clock=clock, processes=lambda: table, settings=settings)
    e.register(dict(runtime='claude', session_id='one'), 10)
    minted = [e.handle(dict(op='controller_request'), 12)['ticket'] for _ in range(3)]
    e.close()
    e = S.Supervisor(tmp_path / 'state', clock=clock, processes=lambda: table, settings=settings)
    try:
        minted.append(e.handle(dict(op='controller_request'), 12)['ticket'])
        assert set(e.s['controller_requests']) == set(minted[1:])
    finally:
        e.close()


def test_a_wait_found_at_dispatch_frees_the_slot_and_is_not_a_route_fault(engine, tmp_path):
    # Item 8: nothing_sent ends the hand-off and frees the slot; item 10:
    # the same waiting fetched again is no trigger, and a normal wait is
    # told apart from a broken route.
    key = session(engine)
    notice(engine, tmp_path, key)
    a = engine.reserve(key)
    observe(engine, key, 'weird')
    assert not engine.dispatching(a['id'])
    assert not engine.s['deliveries'][a['delivery']]['slot']
    observe(engine, key, 'idle')
    assert engine.reserve(key) is None
    other = session(engine, 'claude', 'two', 10, 'pane-2')
    notice(engine, tmp_path, other, 'B')
    b = engine.reserve(other)
    engine.s['sessions'][other]['liveness'] = 'unknown'
    assert not engine.dispatching(b['id'])
    assert 'cannot_wake' not in engine.s['sessions'][other]


def test_a_worker_not_ready_in_an_unknown_state_is_a_wait_not_a_route_fault(engine, tmp_path):
    # Item 10: a gone target, a broken route and a normal wait are told
    # apart; item 4: an unknown state hands nothing over and records why.
    key = session(engine)
    notice(engine, tmp_path, key)
    a = engine.reserve(key)
    assert engine.dispatching(a['id'])
    s = engine.s['sessions'][key]
    seen = dict(agent='agent-one', pane=s['pane'], pid=s['pid'], start=s['start'], ready=True, status='unknown')
    engine.result(a['id'], dict(result='nothing_sent', accepted=False, reason='worker not ready', observation=seen))
    assert 'cannot_wake' not in engine.s['sessions'][key]
    assert not [f for f in engine.s['faults'].values() if f['kind'] == 'route' and f['active']]
    assert not engine.s['deliveries'][a['delivery']]['slot']
    observe(engine, key, 'idle')
    assert engine.reserve(key) is None


def test_finished_work_and_its_faults_leave_the_registry(engine, tmp_path):
    # The registry was rewritten whole on every save; finished workers and
    # faults about their vanished files made it 40MB and never shrank. No run
    # root or ledger is searched or read (supervisor-stall item 9).
    run = tmp_path / 'runs' / 'run-1'
    run.mkdir(parents=True)
    entry = lambda name: dict(worker_id=name, kind='claude', task_id='row', cwd=str(tmp_path),
                              status_file=str(run / f'{name}.status'))
    (run / 'ledger.json').write_text(json.dumps(dict(created=[entry('done-w'), entry('live-w')])))
    engine.register_work(dict(entry('live-w'), id='live-w', kind='worker', ledger=str(run / 'ledger.json')))
    engine.register_work(dict(id='done-w', kind='background', status='result'))
    resident = S.Resident(engine, dict(queues=[], file_notifications=False))
    engine.fault('gone-w', 'status_file', 'missing')
    engine.fault('cleared', 'queue', 'x')
    engine.fault('cleared', 'queue')
    resident.read_files()
    engine.trim()
    assert set(engine.s['work']) == {'live-w'}
    targets = {f['target'] for f in engine.s['faults'].values()}
    assert 'gone-w' not in targets and 'done-w' not in targets and 'cleared' not in targets
    resident.read_files()
    assert set(engine.s['work']) == {'live-w'}


def test_a_slow_reply_and_a_long_hold_are_recorded_outside_the_registry(engine, monkeypatch):
    # supervisor-stall items 1 to 5: what held up a reply is kept in
    # stalls.jsonl beside the registry, by name, time, duration and size only.
    import socket as socketlib
    import struct
    import threading
    from datetime import datetime
    lines = []
    server = socketlib.socket(socketlib.AF_UNIX, socketlib.SOCK_STREAM)
    with S.socket_directory(engine.directory):
        server.bind('control.sock')
    server.listen()
    def answer():
        connection, _ = server.accept()
        with connection, connection.makefile('rb') as stream:
            lines.append(json.loads(stream.readline()))
            connection.sendall(b'{"ok": true}\n')
    threading.Thread(target=answer, daemon=True).start()
    before = time.time()
    S.rpc(dict(op='audit'), engine.directory)
    server.close()
    (engine.directory / 'control.sock').unlink()
    assert before <= lines[0]['sent_at'] <= time.time(), 'a request carries when it was sent (item 1)'
    session(engine)
    stored = registry_bytes(engine.directory)
    resident = S.Resident(engine, {})
    class Peer:
        def getsockopt(self, *args):
            return 12 if len(args) == 2 else struct.pack('3i', 12, os.getuid(), 0)
    class Reader:
        async def readline(self):
            return (json.dumps(dict(op='identity', sent_at=time.time() - 2)) + '\n').encode()
    class Writer:
        def get_extra_info(self, name):
            return Peer()
        def write(self, data):
            pass
        async def drain(self):
            raise BrokenPipeError(32, 'Broken pipe')  # The caller has left.
        def close(self):
            pass
        async def wait_closed(self):
            pass
    asyncio.run(resident.connection(Reader(), Writer()))
    path = engine.directory / 'stalls.jsonl'
    [reply] = [json.loads(line) for line in path.read_text().splitlines()]
    assert set(reply) == {'kind', 'at', 'seconds', 'op', 'read', 'handled', 'caller_left'}
    assert (reply['kind'], reply['op'], reply['caller_left']) == ('reply', 'identity', True)
    assert reply['seconds'] >= 2 and reply['read'] >= 2 and reply['handled'] < 1
    assert datetime.fromisoformat(reply['at']).utcoffset() is not None
    async def held():
        ready = asyncio.Event()
        ready.set()
        with resident.stalls.part('first'):
            time.sleep(.6)
            # Returns without suspending: the hold goes on (item 3).
            await asyncio.wait_for(ready.wait(), 1)
            time.sleep(.6)
        await asyncio.sleep(0)  # Suspends: the hold ends.
    async def main():
        await resident.spawn('dispatch', held())
    asyncio.run(main())
    hold = json.loads(path.read_text().splitlines()[-1])
    assert (hold['kind'], hold['task'], hold['op'], hold['woke'], hold['paths']) == ('hold', 'dispatch', None, [], [])
    assert hold['seconds'] >= 1.2 and [p['part'] for p in hold['parts']] == ['first']
    assert hold['parts'][0]['seconds'] >= 1.2 and hold['state_bytes'] == engine.registry.stored_bytes
    assert registry_bytes(engine.directory) == stored, 'recording adds no registry write (item 4)'
    monkeypatch.setattr(S, 'STALL_RECORDS', 3)
    for number in range(5):
        resident.stalls.append(dict(kind='reply', number=number))
    assert [json.loads(line).get('number') for line in path.read_text().splitlines()] == [2, 3, 4]


def test_queue_files_are_read_once_and_a_notice_keeps_only_what_is_used(engine, tmp_path, monkeypatch):
    # supervisor-stall items 6, 7 and 16.
    sys.path.insert(0, str(ROOT / 'scripts'))
    import records as R
    key = session(engine)
    repo = queue(tmp_path, [dict(id='A', type='ESCALATION', recipient='owner', runtime='claude', session='one',
                                 rows=['row'], decision='Inspect', evidence='x' * 1000, recommendation='merge'),
                            dict(id='done', type='ESCALATION', runtime='claude', session='one', status='answered')])
    reads = []
    real = R.read
    monkeypatch.setattr(R, 'read', lambda path: reads.append(Path(path).name) or real(path))
    engine.read_queue(repo)
    n = str(repo) + '#A'
    assert set(engine.s['notices'][n]['record']) <= S.NOTICE_FIELDS
    assert engine.s['notices'][n]['record']['decision'] == 'Inspect'
    assert str(repo) + '#done' not in engine.s['notices'], 'answered before the read: no notice'
    assert sorted(reads) == ['answers-done.json', 'item-A.json', 'item-done.json']
    reads.clear()
    engine.read_queue(repo)
    assert reads == [], 'a file read once is not read again while the Supervisor runs'
    (repo / INPUTS / 'items' / 'item-B.json').write_text(json.dumps(dict(
        id='B', type='ESCALATION', runtime='claude', session='one', rows=['row'], decision='Merge')))
    engine.read_queue(repo)
    assert reads == ['item-B.json']
    a = engine.reserve(key)
    assert a['notice'] == n and engine.dispatching(a['id'])
    resolve(repo, 'A', 'answered')
    engine.read_queue(repo)
    assert n not in engine.s['notices'] and a['id'] not in engine.s['attempts']
    assert not [d for d in engine.s['deliveries'].values() if d['notice'] == n]
    engine.close()
    again = S.Supervisor(engine.directory, clock=engine.test_clock, processes=lambda: engine.test_table)
    try:
        reads.clear()
        again.read_queue(repo)  # A start reads every file once.
        assert sorted(reads) == ['answers-A.json', 'answers-done.json', 'item-A.json', 'item-B.json', 'item-done.json']
        assert n not in again.s['notices'] and str(repo) + '#B' in again.s['notices']
    finally:
        again.close()
    engine.registry, engine.lock = again.registry, again.lock  # the fixture closes these


def test_an_unchanged_state_and_a_continuing_fault_are_not_written(engine, monkeypatch):
    # supervisor-stall items 14 and 15.
    engine.fault('herdr', 'watch', 'down')
    engine.registry.save()
    fault = engine.s['faults'][json.dumps(['herdr', 'watch'])]
    at, history = fault['at'], len(engine.s['fault_history'])
    stored = registry_bytes(engine.directory)
    serialized = []
    real = S.json.dumps
    monkeypatch.setattr(S.json, 'dumps', lambda value, *a, **k: (
        serialized.append(1) if value is engine.s else None) or real(value, *a, **k))
    engine.test_clock.advance(5)
    engine.fault('herdr', 'watch', 'down')
    engine.tick()
    engine.registry.save()
    assert fault['at'] == at and len(engine.s['fault_history']) == history
    assert not serialized and registry_bytes(engine.directory) == stored
    engine.fault('herdr', 'watch', 'refused')
    engine.registry.save()
    assert fault['reason'] == 'refused' and fault['at'] != at and serialized
    assert registry_bytes(engine.directory) != stored


def test_ended_work_and_sessions_leave_the_registry(engine, tmp_path):
    # supervisor-stall items 11, 13, 17 and 18.
    key = session(engine)
    resident = S.Resident(engine, dict(queues=[], file_notifications=False))
    def read():
        engine.pass_table = engine.test_table
        try:
            resident.read_files()
        finally:
            engine.pass_table = None
    engine.test_table[40] = dict(pid=40, parent=10, start='driver', name='python')
    engine.register_work(dict(id='controller:40:driver', kind='controller', pid=40, start='driver', origin=key,
                              repository=str(tmp_path), status='running', process='running', command='drive',
                              lane='lane-a'))
    status = tmp_path / 'lane-a.json'
    status.write_text(json.dumps(dict(state='running')))
    engine.register_work(dict(id='lane:lane-a', kind='lane', lane='lane-a', origin=key, repository=str(tmp_path),
                              status_path=str(status)))
    read()
    assert {'controller:40:driver', 'lane:lane-a', 'worker-one'} <= set(engine.s['work'])
    del engine.test_table[40]
    read()
    assert 'controller:40:driver' not in engine.s['work'], 'an ended controller leaves (item 13)'
    assert not any(f.get('target') == 'controller:40:driver' for f in engine.s['faults'].values())
    assert not any(h['target'] == 'controller:40:driver' for h in engine.s.get('fault_history', []))
    del engine.test_table[10]
    observe(engine, key, 'unknown')
    assert engine.s['sessions'][key]['liveness'] == 'closed'
    assert 'worker-one' not in engine.s['work'], 'a worker leaves with its session (item 11)'
    read()
    read()
    assert key in engine.s['sessions'], 'a closed session stays while a lane names it'
    assert any(n['record']['type'] == S.LANE_STOPPED for n in engine.s['notices'].values())
    status.unlink()
    read()
    assert 'lane:lane-a' not in engine.s['work'], 'a lane whose state file is gone leaves (item 18)'
    assert not engine.s['notices'] and not engine.s['deliveries']
    assert key not in engine.s['sessions'], 'then nothing waits for the closed session (item 17)'
    status.write_text(json.dumps(dict(state='closed')))
    engine.register_work(dict(id='lane:lane-b', kind='lane', lane='lane-b', status_path=str(status)))
    read()
    assert 'lane:lane-b' not in engine.s['work'], 'a closed lane leaves (item 18)'
    # Once, on the first start that reads no ledger (item 11).
    engine.register_work(dict(id='gone', kind='worker', ledger=str(tmp_path / 'gone.json')))
    engine.register_work(dict(id='pytest', kind='worker', ledger='/var/x/pytest-of-u/pytest-1/run/ledger.json'))
    engine.register_work(dict(id='kept', kind='worker', ledger=str(ROOT / 'README.md'), heartbeat='h',
                              stalled_suspect=True))
    engine.fault(str(tmp_path / 'gone.json'), 'ledger', 'missing')
    engine.s['cleanups'].pop('supervisor-stall')
    engine.registry.save()
    engine.close()
    again = S.Supervisor(engine.directory, clock=engine.test_clock, processes=lambda: engine.test_table)
    try:
        assert set(again.s['work']) == {'kept'}
        assert {'heartbeat', 'stalled_suspect'}.isdisjoint(again.s['work']['kept'])
        assert not any(f['kind'] == 'ledger' for f in again.s['faults'].values())
        again.register_work(dict(id='later', kind='worker', ledger=str(tmp_path / 'gone.json')))
        again.registry.save()
    finally:
        again.close()
    again = S.Supervisor(engine.directory, clock=engine.test_clock, processes=lambda: engine.test_table)
    try:
        assert 'later' in again.s['work'], 'the drop runs once'
    finally:
        again.close()
    engine.registry, engine.lock = again.registry, again.lock  # the fixture closes these


def test_worker_tools_send_the_ledger_facts_the_supervisor_uses(engine, tmp_path, monkeypatch):
    # supervisor-stall item 9: the herdr session id remember_session() records
    # reaches the worker's record with the whole ledger entry, Codex thread included.
    monkeypatch.syspath_prepend(str(ROOT / 'harness/workers/scripts'))
    import _reports as P
    monkeypatch.setenv('AGENT_SUPERVISOR_STATE_DIR', str(tmp_path / 'offline'))
    monkeypatch.setattr(P, 'matches_agent', lambda entry, agent: True)
    monkeypatch.setattr(P, 'predates_reboot', lambda entry: False)
    entry = dict(attempt_id='attempt-7', worker_id='w', kind='codex', task_id='row', cwd=str(tmp_path),
                 origin='codex:origin', pane_id='pane-7', codex_thread='thread-7')
    ledger = tmp_path / 'run' / 'ledger.json'
    ledger.parent.mkdir()
    ledger.write_text(json.dumps(dict(run_id='r', created=[entry])))
    agent = dict(agent='codex', agent_session=dict(agent='codex', kind='id', source='herdr:codex', value='thread-7'))
    P.remember_session(str(ledger), dict(entry), agent)
    [sent] = [json.loads(p.read_text()) for p in (tmp_path / 'offline' / 'inbox').glob('*.json')]
    record = sent['record']
    assert sent['op'] == 'work' and record['id'] == 'attempt-7' and record['kind'] == 'worker'
    assert (record['runtime'], record['row'], record['repository']) == ('codex', 'row', str(tmp_path))
    assert record['ledger'] == str(ledger) and record['agent_session']['value'] == 'thread-7'
    engine.register_work(dict(id='attempt-7', kind='worker', runtime='codex', origin='codex:origin', pane_id='pane-7'))
    engine.handle(sent, None)
    work = engine.s['work']['attempt-7']
    assert work['codex_thread'] == 'thread-7' and work['agent_session']['value'] == 'thread-7'


def test_a_controller_registered_during_an_older_table_read_is_kept(tmp_path):
    # supervisor-stall item 13: a controller leaves when its process has ended.
    # A table read begun before it registered does not show it and proves no
    # end, so a running driver is kept and its lane is not reported stopped.
    import threading
    table = {10: dict(pid=10, parent=1, start='runtime-1', name='claude')}
    gate, calls, armed = threading.Event(), [], []

    def processes():
        snapshot = dict(table)  # the table as it was when the read began
        if armed:
            calls.append(1)
            if len(calls) == 1:
                gate.wait(5)  # the pass's read returns after the registration
        return snapshot

    e = S.Supervisor(tmp_path / 'state', clock=Clock(), processes=processes)
    try:
        key = S.session_key('claude', 'one')
        e.s['sessions'][key] = dict(key=key, runtime='claude', native='one', pid=10, start='runtime-1',
                                    binding=1, identity='confirmed', liveness='open', response='waiting')
        status = tmp_path / 'lane-a.json'
        status.write_text(json.dumps(dict(state='running')))
        e.register_work(dict(id='lane:lane-a', kind='lane', lane='lane-a', origin=key,
                             repository=str(tmp_path), status_path=str(status)))
        resident = S.Resident(e, dict(queues=[], file_notifications=False))

        async def main_pass():
            await resident.hold_table()
            try:
                resident.read_files()
            finally:
                resident.release_table()

        async def scenario():
            armed.append(1)
            first = asyncio.create_task(main_pass())
            while not calls:
                await asyncio.sleep(0.01)
            # The driver starts and registers while the pass's read runs.
            table[40] = dict(pid=40, parent=10, start='driver', name='python')
            e.register_work(dict(id='controller:40:driver', kind='controller', pid=40, start='driver',
                                 origin=key, repository=str(tmp_path), status='running',
                                 process='running', command='drive', lane='lane-a'))
            gate.set()
            await first
            for _ in range(3):  # later passes with fresh tables, the driver running
                await main_pass()

        asyncio.run(scenario())
        assert 'controller:40:driver' in e.s['work'], 'a running driver was dropped'
        assert not any(n['record']['type'] == S.LANE_STOPPED for n in e.s['notices'].values())
        del table[40]
        asyncio.run(main_pass())
        assert 'controller:40:driver' not in e.s['work'], 'an ended driver leaves'
    finally:
        e.close()
