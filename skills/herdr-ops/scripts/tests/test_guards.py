"""Small guards for the approved reset guarantees, not legacy case preservation.

Oracles: test-reset-design.md §4 and evidence-driven-review-spec.md Part 2 Q2.
External process responses below are constructed boundary inputs, not captures.
"""
import contextlib
import io
import importlib
import json
import os
import re
import shlex
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import _common as C
import _run_state as R
import _reports as P
import _worker_failure as F
import _start as S
import spawn
import deliver
import wait_any as A
import cleanup
import wait_report as A_REPORT
import review_summary as V
import outside_check as O
import _worktree as W
import smoke_live
import scratch
import pending
ROUND = importlib.import_module('round')


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv('HERDR_ENV', '1')
    monkeypatch.setenv('HERDR_WORKSPACE_ID', 'guard-workspace')
    monkeypatch.setenv('HERDR_OPS_TRACE', str(tmp_path / 'trace.jsonl'))
    monkeypatch.setenv('HERDR_OPS_RUNS_ROOT', str(tmp_path / 'runs'))
    # The machine's live infrastructure monitor must not decide a guard's verdict.
    monkeypatch.setenv('AGENT_HARNESS_INFRA_STATE_DIR', str(tmp_path / 'infrastructure'))


def invoke(main, args):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), pytest.raises(SystemExit) as stopped:
        main([str(a) for a in args])
    value = json.loads(stream.getvalue())
    if value.get('detail_path'):
        value = json.loads(Path(value['detail_path']).read_text())
    return stopped.value.code, value


def worker(tmp_path, name='writer'):
    report = str(tmp_path / name / 'report.md')
    entry = dict(name=name, worker_id=name, run_id='guard-run', task_id='guard-task',
                 attempt_id=name + '-attempt', dispatch_id=name + '-dispatch', report=report,
                 pane_id=name + '-pane', tab_id=name + '-tab', kind='claude', spawn_state='running')
    R.atomic_json(report + '.identity.json', P.identity(entry))
    return entry


def agent(entry, status='done', **changes):
    return dict(exit=0, json={'result': {'agent': dict(
        {'name': entry['name'], 'pane_id': entry['pane_id'], 'tab_id': entry['tab_id'],
         'agent': entry['kind'], 'agent_status': status}, **changes)}})


def publish(entry, text='The work is complete.\n'):
    Path(entry['report'] + '.tmp').write_text(text)
    P.publish(entry['report'], entry['attempt_id'], entry['report'] + '.tmp')


def test_a_refused_tab_create_withdraws_its_dispatch_and_a_timeout_keeps_it(monkeypatch, tmp_path):
    """G2: only an uncertain allocation is refused again; a definite refusal made no tab."""
    path = tmp_path / 'run' / 'ledger.json'
    answers = {'tab': (1, {'error': {'code': 'workspace_not_found', 'message': 'no such workspace'}})}
    events = []

    def herdr(argv, timeout):
        events.append(argv)
        if argv[:2] == ['tab', 'create'] and answers['tab'] == 'timeout':
            raise subprocess.TimeoutExpired(argv, timeout)
        if argv[:2] == ['tab', 'create']:
            exit_code, body = answers['tab']
        elif argv[:2] == ['pane', 'process-info']:
            exit_code, body = 0, {'result': {'process_info': {'pane_id': 'guard-pane', 'shell_pid': 71}}}
        else:
            raise AssertionError(argv)
        return subprocess.CompletedProcess(argv, exit_code, json.dumps(body), '')

    monkeypatch.setattr(C, '_herdr_process', herdr)
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), '--']
    code, value = invoke(spawn.main, args)
    assert code != 0 and value['error']['code'] == 'error'
    assert not C.load_ledger(str(path))['dispatches'], 'a definite refusal created no tab'
    answers['tab'] = (0, {'result': {'root_pane': {'pane_id': 'guard-pane'}, 'tab': {'tab_id': 'guard-tab'}}})
    code, value = invoke(spawn.main, args)
    assert code == 0 and value['result']['tab_id'] == 'guard-tab'

    answers['tab'] = 'timeout'
    timed = args[:-1] + ['--attempt-number', '2', '--']
    code, value = invoke(spawn.main, timed)
    assert code != 0 and value['error']['code'] == 'error'
    calls = len(events)
    code, value = invoke(spawn.main, timed)
    assert code == 2 and value['error']['code'] == 'dispatch_unknown'
    assert len(events) == calls, 'a timed-out allocation must not be issued again'


def test_a_tab_create_herdr_could_not_launch_withdraws_its_dispatch(monkeypatch, tmp_path):
    """G2: a herdr that never started (not herdr_missing) made no tab either."""
    path = tmp_path / 'run' / 'ledger.json'
    answers = {'launch': False}

    def herdr(argv, timeout):
        if argv[:2] == ['tab', 'create'] and not answers['launch']:
            raise PermissionError(13, 'Permission denied', 'herdr')
        if argv[:2] == ['tab', 'create']:
            body = {'result': {'root_pane': {'pane_id': 'guard-pane'}, 'tab': {'tab_id': 'guard-tab'}}}
        elif argv[:2] == ['pane', 'process-info']:
            body = {'result': {'process_info': {'pane_id': 'guard-pane', 'shell_pid': 71}}}
        else:
            raise AssertionError(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps(body), '')

    monkeypatch.setattr(C, '_herdr_process', herdr)
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), '--']
    code, value = invoke(spawn.main, args)
    assert code != 0 and value['error']['code'] == 'error'
    assert not C.load_ledger(str(path))['dispatches'], 'a herdr that could not run created no tab'
    answers['launch'] = True
    code, value = invoke(spawn.main, args)
    assert code == 0 and value['result']['tab_id'] == 'guard-tab'


def test_a_published_unregistered_launch_is_closed_and_sealed_and_recovery_advice_holds(monkeypatch, tmp_path):
    """G5/G6/G7: a retry ends an idle unregistered launch rather than respawn its report; advice matches the checks."""
    entry = dict(worker(tmp_path, 'idle'), shell_pid=4242, launch_line='launch-line', start_pid=777,
                 launch_state='launched_unregistered')
    publish(entry)
    alive = [True]

    def boundary(argv, timeout):
        if argv[:2] == ['agent', 'get']:
            return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
        if not alive[0]:
            return {'exit': 1, 'json': {'error': {'code': 'pane_not_found'}}}
        return {'exit': 0, 'json': {'result': {'process_info': {
            'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 777,
            'foreground_processes': [{'pid': 777, 'name': 'claude', 'argv0': 'claude',
                                      'argv': ['claude', 'launch-line']}]}}}}
    monkeypatch.setattr(C, 'run_herdr', boundary)
    ledger = tmp_path / 'run' / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    closes = []

    def child(script, *args):
        assert script == 'cleanup.py' and '--attempt-id' in args, (script, args)
        closes.append(args)
        alive[0] = False
        return {'closed': [entry['tab_id']]}
    monkeypatch.setattr(ROUND, 'call', child)
    monkeypatch.setattr(ROUND, 'cleanup_retry', lambda *a: pytest.fail('a published report was respawned'))
    record = {'retry_count': 0, 'stage': 'wait_writer', 'reviewer': {},
              'paths': {'ledger': str(ledger)},
              'writer': {k: entry[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')}}
    ROUND.prepare_retry(None, record, lambda: None)
    assert closes and record['stage'] == 'wait_writer' and P.complete(entry), \
        'a retry closes an idle unregistered launch and seals its published report'
    assert 'TERMINAL_REFUSAL' in C.NEXT['occupied'], 'occupied advice names the refusal cleanup gives it'
    assert 'process-info' in pending.__doc__, 'pending names every herdr call it makes'
    own = worker(tmp_path, 'own')
    monkeypatch.setenv('HERDR_TAB_ID', own['tab_id'])
    monkeypatch.setattr(C, 'run_herdr', lambda *a: agent(own, 'done', name='another-worker'))
    tabs = SimpleNamespace(of=lambda *a, **kw: {own['tab_id']: {'agent_status': 'done', 'pane_count': 1}})
    closed, reason = scratch.close_tabs({'created': [own]}, tabs)
    assert not closed and "caller's own" in reason, 'the caller\'s own tab is named as such'


def test_cleanup_closes_a_died_workers_idle_shell_and_refuses_an_occupied_pane(monkeypatch, tmp_path):
    """G5/G6: a died worker's own idle shell is closable; a reused pane is not."""
    # A ledger written before spawn recorded shell_pid binds the pane's own shell.
    for foreground, closable, recorded in ((4242, True, 4242), (5151, False, 4242),
                                           (4242, True, None), (5151, False, None)):
        entry = dict(worker(tmp_path), shell_pid=recorded) if recorded else worker(tmp_path)
        path = tmp_path / ('ledger-%d-%s.json' % (foreground, recorded))
        R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
        closes = []
        monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({} if closes else {entry['tab_id']: {'pane_count': 1}}, None))
        monkeypatch.setattr(cleanup, 'close_tab', lambda tab: closes.append(tab) or {'exit': 0, 'json': {'result': {'type': 'ok'}}})
        def boundary(argv, timeout, fg=foreground):
            if argv[:2] == ['agent', 'get']:
                return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
            assert argv[:2] == ['pane', 'process-info'], argv
            return {'exit': 0, 'json': {'result': {'process_info': {
                'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': fg}}}}
        monkeypatch.setattr(C, 'run_herdr', boundary)
        code, value = invoke(cleanup.main, ['--created-file', path])
        if closable:
            assert code == 0 and closes == [entry['tab_id']], 'the died retry path must close its own tab'
        else:
            assert code == 1 and not closes, 'a pane running another process is not ours to close'
            assert value['error']['failure_event'] == F.TERMINAL_REFUSAL
    entry = dict(worker(tmp_path, 'transient'), shell_pid=4242)
    path = tmp_path / 'ledger-transient.json'
    R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
    closes = []
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({entry['tab_id']: {'pane_count': 1}}, None))
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: dict(
        exit=1, json={'error': {'code': 'timeout'}}, failure_event=F.TRANSIENT_FAILURE))
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 1 and not closes
    assert value['error']['failure_event'] == F.TRANSIENT_FAILURE and value['error']['recoverable'], \
        'a transient herdr failure leaves ownership unknown, not refused'
    # A live launched agent whose process-info times out is unknown, not foreign.
    entry = dict(worker(tmp_path, 'launched'), shell_pid=4242, launch_line='launch-line')
    path = tmp_path / 'ledger-launched.json'
    R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({entry['tab_id']: {'pane_count': 1}}, None))
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: agent(entry, 'working') if argv[:2] == ['agent', 'get']
                        else dict(exit=1, json={'error': {'code': 'timeout'}}, failure_event=F.TRANSIENT_FAILURE))
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 1 and not closes
    assert value['error']['failure_event'] == F.TRANSIENT_FAILURE and value['error']['recoverable'], \
        'a process-info timeout on a live launched agent leaves ownership unknown, not refused'
    # A dead agent record (here under a generic name) leaves the idle-shell check;
    # an agent get that herdr refuses stays a terminal refusal.
    for name, observed, closable in (
            ('exited', lambda e: agent(e, 'exited', name='claude'), True),
            ('refused', lambda e: dict(exit=1, json={'error': {'code': 'invalid_target'}}), False)):
        entry = dict(worker(tmp_path, name), shell_pid=4242)
        path = tmp_path / ('ledger-%s.json' % name)
        R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
        closes = []
        monkeypatch.setattr(cleanup, 'list_tabs', lambda *a, e=entry: ({} if closes else {e['tab_id']: {'pane_count': 1}}, None))
        monkeypatch.setattr(cleanup, 'close_tab', lambda tab: closes.append(tab) or {'exit': 0, 'json': {'result': {'type': 'ok'}}})
        def boundary(argv, timeout, e=entry, observed=observed):
            if argv[:2] == ['agent', 'get']:
                return observed(e)
            return {'exit': 0, 'json': {'result': {'process_info': {
                'pane_id': e['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 4242}}}}
        monkeypatch.setattr(C, 'run_herdr', boundary)
        code, value = invoke(cleanup.main, ['--created-file', path])
        if closable:
            assert code == 0 and closes == [entry['tab_id']], 'a died worker whose agent record remains must close its own tab'
        else:
            assert code == 1 and not closes
            assert value['error']['failure_event'] == F.TERMINAL_REFUSAL and not value['error']['recoverable'], \
                'a refused ownership observation is terminal, not recoverable'


def test_a_launch_herdr_never_registered_is_tracked_sealed_and_closed_by_its_process(monkeypatch, tmp_path):
    """G5/G6/G7: herdr not naming a launched worker leaves its launched process as its identity."""
    # These synthetic process observations have no machine outage or sleep.
    monkeypatch.setattr(F, "infrastructure", lambda: None)
    entry = dict(worker(tmp_path, 'unregistered'), shell_pid=4242, launch_line='launch-line', start_pid=777,
                 launch_state='launched_unregistered')
    path = tmp_path / 'ledger-unregistered.json'
    ledger = {'run_id': entry['run_id'], 'created': [entry]}
    R.atomic_json(path, ledger)
    alive = [True]

    def boundary(argv, timeout):
        if argv[:2] == ['agent', 'get']:
            return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
        assert argv[:2] == ['pane', 'process-info'], argv
        procs = [{'pid': 777, 'name': 'claude', 'argv0': 'claude', 'argv': ['claude', 'launch-line']}] if alive[0] else []
        return {'exit': 0, 'json': {'result': {'process_info': {
            'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 777 if alive[0] else 4242,
            'foreground_processes': procs}}}}
    monkeypatch.setattr(C, 'run_herdr', boundary)
    state, events = A.scan(ledger, R.initial_state(entry['run_id']), 0)
    assert events == [], 'a running unregistered launch has not died'
    publish(entry)
    assert not P.complete(entry, boundary(['agent', 'get', entry['pane_id']], 1)), \
        'a running launch can still rewrite its report'
    closes = []
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({} if closes else {entry['tab_id']: {'pane_count': 1}}, None))
    monkeypatch.setattr(cleanup, 'close_tab', lambda tab: closes.append(tab) or {'exit': 0, 'json': {'result': {'type': 'ok'}}})
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 0 and closes == [entry['tab_id']], 'the run must close its own unregistered launch'
    alive[0] = False
    state, events = A.scan(ledger, R.initial_state(entry['run_id']), 0)
    assert [e['kind'] for e in events] == ['result'], 'its exited launch seals its published report'
    assert P.complete(entry)
    silent = dict(worker(tmp_path, 'silent'), launch_line='launch-line', launch_state='launched_unregistered')
    state, events = A.scan({'run_id': silent['run_id'], 'created': [silent]}, R.initial_state(silent['run_id']), 0)
    assert [e['kind'] for e in events] == ['died'], 'an exited launch with no published report has died'


def test_an_exited_launch_seals_its_report_however_herdr_shows_the_exit_and_a_corrupt_seal_is_rewritten(monkeypatch, tmp_path):
    """G5/G7: a published report's finality does not depend on how herdr shows its launch's exit."""
    entry = dict(worker(tmp_path, 'exited'), launch_line='launch-line', start_pid=777,
                 launch_state='launched')

    def boundary(argv, timeout):
        assert argv[:2] == ['pane', 'process-info'], argv
        return {'exit': 0, 'json': {'result': {'process_info': {
            'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 4242,
            'foreground_processes': []}}}}
    monkeypatch.setattr(C, 'run_herdr', boundary)
    publish(entry)
    final = Path(entry['report'] + '.final.json')
    final.write_text('{not json')
    gone = {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
    assert P.complete(entry, gone), 'an unreadable seal is rewritten from the observation'
    final.unlink()
    assert P.complete(entry, agent(entry, 'exited')), 'an exited launch shown by agent get seals its report too'
    assert 'TERMINAL_REFUSAL' in C.NEXT['close_failed'] and 'no rerun' in C.NEXT['close_failed'], \
        'a refused ownership check under close_failed is not rerun'


def test_a_gone_worker_without_a_launch_line_seals_and_pending_finishes_a_gone_pre_g7_worker(monkeypatch, tmp_path):
    """G7: a published report whose worker herdr shows gone is final, with or without a launch line."""
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: pytest.fail('no launch to read: %r' % argv))
    entry = worker(tmp_path, 'started-now')
    publish(entry)
    gone = {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
    assert P.complete(entry, gone), 'a worker without a launch line that is gone seals its published report'
    old = {k: v for k, v in worker(tmp_path, 'pre-g7').items() if k not in ('task_id', 'dispatch_id')}
    Path(old['report'] + '.identity.json').unlink()
    Path(old['report']).write_text('The work is complete.\n')
    calls = []
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: calls.append(argv) or gone)
    assert not pending.worker_row(old, R.initial_state(old['run_id']))['active'], \
        'pending finishes a pre-G7 worker whose report is published and whose worker is gone'
    assert calls == [['agent', 'get', old['pane_id']]], calls
    assert not pending.worker_row(old, R.initial_state(old['run_id']), cleaned=True)['active']
    assert len(calls) == 1, 'a sealed or cleaned worker is not observed again'

def test_a_launched_worker_whose_pane_is_gone_seals_and_pending_writes_no_run_file(monkeypatch, tmp_path):
    """G5/G7: a gone pane holds no launch, so its published report is kept; pending only reads."""
    entry = dict(worker(tmp_path, 'delivered'), launch_line='launch-line', start_pid=777,
                 launch_state='launched')
    publish(entry)
    gone = {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
    pane_gone = {'exit': 1, 'json': {'error': {'code': 'pane_not_found'}}}
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout:
                        pane_gone if argv[:2] == ['pane', 'process-info'] else gone)
    ledger = tmp_path / 'run' / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    monkeypatch.setattr(ROUND, 'cleanup_retry', lambda *a: pytest.fail('a published report was respawned'))
    record = {'retry_count': 0, 'stage': 'deliver_writer', 'reviewer': {},
              'paths': {'ledger': str(ledger)},
              'writer': {k: entry[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')}}
    ROUND.prepare_retry(None, record, lambda: None)
    assert record['stage'] == 'wait_writer' and P.complete(entry), \
        'a launched worker whose pane is gone seals its published report'
    old = {k: v for k, v in worker(tmp_path, 'pre-g7').items() if k not in ('task_id', 'dispatch_id')}
    Path(old['report'] + '.identity.json').unlink()
    Path(old['report']).write_text('The work is complete.\n')
    before = sorted(p.name for p in Path(old['report']).parent.iterdir())
    assert not pending.worker_row(old, R.initial_state(old['run_id']))['active']
    assert sorted(p.name for p in Path(old['report']).parent.iterdir()) == before, \
        'pending reads disk plus one agent get and writes no run file'


def test_wait_report_binds_its_entry_through_a_symlinked_report_path(monkeypatch, tmp_path):
    """G3: the ledger binds the report file, whichever path names it."""
    real = tmp_path / 'real'
    entry = worker(real)
    entry['report'] = os.path.realpath(entry['report'])
    ledger = real / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    publish(entry)
    (tmp_path / 'link').symlink_to(real, target_is_directory=True)
    named = str(tmp_path / 'link' / 'writer' / 'report.md')
    monkeypatch.setattr(C, 'run_herdr', lambda *a: agent(entry, 'done'))
    code, value = invoke(A_REPORT.main, ['--target', entry['name'], '--report', named, '--created-file', ledger,
                                         '--timeout-ms', '1000'])
    assert code == 0, value


def test_wait_report_seals_a_published_report_past_the_idle_hold(monkeypatch, tmp_path):
    """G7: a finished worker's idle hold gives its published report time to seal."""
    clock = [1000.0]
    monkeypatch.setattr(A_REPORT.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(P.time, 'time', lambda: clock[0])
    monkeypatch.setattr(C, 'sleep', lambda s: clock.__setitem__(0, clock[0] + s))
    for published in (True, False):
        entry = worker(tmp_path, 'held' if published else 'silent')
        ledger = tmp_path / (entry['name'] + '-ledger.json')
        R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
        if published:
            publish(entry)
        monkeypatch.setattr(C, 'run_herdr', lambda *a, e=entry: agent(e, 'idle'))
        code, value = invoke(A_REPORT.main, ['--target', entry['name'], '--report', entry['report'],
                                             '--created-file', ledger, '--hold-ms', '0'])
        if published:
            assert code == 0 and P.complete(entry), value
        else:
            assert code == 1 and value['error']['code'] == 'protocol_violation', value


def test_wait_report_waits_on_a_running_unregistered_launch_and_scratch_keeps_its_idle_seal(monkeypatch, tmp_path):
    """G5/G7: wait_report reads an unregistered launch by its process, as wait_any does."""
    entry = dict(worker(tmp_path, 'unregistered'), shell_pid=4242, launch_line='launch-line', start_pid=777,
                 launch_state='launched_unregistered')
    ledger = tmp_path / 'ledger-unregistered.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    publish(entry)
    gets = [0]

    def boundary(argv, timeout):
        if argv[:2] == ['agent', 'get']:
            gets[0] += 1
            return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
        alive = gets[0] < 3
        procs = [{'pid': 777, 'name': 'claude', 'argv0': 'claude', 'argv': ['claude', 'launch-line']}] if alive else []
        return {'exit': 0, 'json': {'result': {'process_info': {
            'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 777 if alive else 4242,
            'foreground_processes': procs}}}}
    monkeypatch.setattr(C, 'run_herdr', boundary)
    monkeypatch.setattr(C, 'sleep', lambda s: None)
    code, value = invoke(A_REPORT.main, ['--target', entry['name'], '--report', entry['report'],
                                         '--created-file', ledger])
    assert code == 0 and gets[0] >= 3, ('a running unregistered launch has not died', value)
    assert P.complete(entry), 'its exited launch seals its published report'
    kept = scratch.records({'created': [entry]})
    assert os.path.realpath(entry['report'] + '.settled.json') in kept, 'a sweep must not reset an idle seal hold'


def test_delivery_without_the_ledger_of_a_spawned_report_is_refused_and_multiwait_names_the_seal(tmp_path):
    """G7: a brief never carries an attempt id publish_report.py refuses; completion is the sealed report."""
    entry = worker(tmp_path / 'apart')
    task = tmp_path / 'task.txt'
    task.write_text('task')
    code, value = invoke(deliver.main, ['--target', entry['pane_id'], '--task-file', task,
                                        '--report', entry['report']])
    assert (code, value['error']['code']) == (2, 'report_identity_missing'), value
    assert not (Path(entry['report']).parent / 'brief.txt').exists(), 'no unpublishable brief is written'
    text = (Path(deliver.__file__).parent.parent / 'reference' / 'ops' / 'multiwait.md').read_text()
    assert 'publication alone' not in text and 'a final report' not in text, 'completion is the sealed report'


def test_a_published_unregistered_launch_ends_both_waits_and_a_corrupt_ledger_is_one_envelope(monkeypatch, tmp_path):
    """G5/G7: a launch herdr never shows, once published, still ends a wait; every refusal is one JSON envelope."""
    # These synthetic process observations have no machine outage or sleep.
    monkeypatch.setattr(F, "infrastructure", lambda: None)
    entry = dict(worker(tmp_path, 'unregistered'), shell_pid=4242, launch_line='launch-line', start_pid=777,
                 launch_state='launched_unregistered')
    ledger = tmp_path / 'ledger-unregistered.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    publish(entry)

    def boundary(argv, timeout):
        if argv[:2] == ['agent', 'get']:
            return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
        return {'exit': 0, 'json': {'result': {'process_info': {
            'pane_id': entry['pane_id'], 'shell_pid': 4242, 'foreground_process_group_id': 777,
            'foreground_processes': [{'pid': 777, 'name': 'claude', 'argv0': 'claude', 'argv': ['claude', 'launch-line']}]}}}}
    clock = [1000.0]
    monkeypatch.setattr(A_REPORT.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(C, 'sleep', lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(C, 'run_herdr', boundary)
    code, value = invoke(A_REPORT.main, ['--target', entry['name'], '--report', entry['report'],
                                         '--created-file', ledger, '--hold-ms', '0'])
    assert (code, value['error']['code']) == (1, 'protocol_violation'), value
    assert 'cleanup.py --attempt-id' in value['error']['message'], 'the wait names the close that seals it'
    state, events = A.scan(json.loads(ledger.read_text()), R.initial_state(entry['run_id']), 0)
    assert [e['kind'] for e in events] == ['stalled_suspect'], 'wait_any wakes on a published launch at its prompt'
    corrupt = tmp_path / 'corrupt'
    corrupt.mkdir()
    (corrupt / 'ledger.json').write_text('{not json')
    code, value = invoke(A_REPORT.main, ['--target', 'w', '--report', corrupt / 'report.md'])
    assert (code, value['error']['code']) == (2, 'local_state_failed'), value
    text = (Path(A_REPORT.__file__).parent.parent / 'reference' / 'ops' / 'refusals.md').read_text()
    row = next(line for line in text.splitlines() if line.startswith('| `wait_report.py`'))
    assert '`died` (`agent get` says `agent_not_found`)' not in row, 'died names the launch line it waits on'


def test_a_recorded_dispatch_on_a_cleaned_ledger_is_refused_as_the_cleaned_ledger(monkeypatch, tmp_path):
    """G2: a cleaned ledger refuses every spawn as report_in_use, as refusals.md and recipes.md say."""
    path = tmp_path / 'run' / 'ledger.json'

    class Interrupted(BaseException):
        pass

    def boundary(argv, timeout):
        if argv[:2] == ['tab', 'create']:
            raise Interrupted()
        raise AssertionError(argv)

    monkeypatch.setattr(C, '_herdr_process', boundary)
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), '--']
    with pytest.raises(Interrupted):
        spawn.main(args)
    C.write_ledger(str(path), dict(C.load_ledger(str(path)), cleaned_at=C.now_iso()))
    code, value = invoke(spawn.main, args)
    assert (code, value['error']['code']) == (2, 'report_in_use'), value
    assert 'start a new run ledger' in value['error']['message']


def test_an_unanswered_process_info_is_no_died_verdict_and_recipes_name_the_launch_line(monkeypatch, tmp_path):
    """G5/G7: a launch line nobody could read is not a launch that has ended."""
    entry = dict(worker(tmp_path, 'unanswered'), shell_pid=4242, launch_line='launch-line', start_pid=777,
                 launch_state='launched_unregistered')
    ledger = tmp_path / 'ledger-unanswered.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})

    def boundary(argv, timeout):
        if argv[:2] == ['agent', 'get']:
            return {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
        raise C.HerdrCallError('herdr pane process-info failed: transient')
    clock = [1000.0]
    monkeypatch.setattr(A_REPORT.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(C, 'sleep', lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(C, 'run_herdr', boundary)
    state, events = A.scan(json.loads(ledger.read_text()), R.initial_state(entry['run_id']), 0)
    assert 'died' not in [e['kind'] for e in events], 'wait_any records no died for an unanswered process-info'
    code, value = invoke(A_REPORT.main, ['--target', entry['name'], '--report', entry['report'],
                                         '--created-file', ledger, '--timeout-ms', '5000'])
    assert (code, value['error']['code']) == (1, 'timeout'), value
    text = (Path(A_REPORT.__file__).parent.parent / 'reference' / 'recipes.md').read_text()
    row = next(line for line in text.splitlines() if line.startswith('| wait_report | `died`'))
    assert 'launch line' in row, 'recipes.md died names the launch line it waits on'


def test_a_corrupt_idle_marker_restarts_its_hold_and_a_spawn_timeout_names_its_attempt(monkeypatch, tmp_path):
    """G2/G7: an unreadable idle marker is one envelope's worth of state; a timed-out start names what to clean."""
    entry = worker(tmp_path, 'marker')
    publish(entry)
    Path(entry['report'] + '.settled.json').write_text('{not json')
    clock = [100.0]
    monkeypatch.setattr(P.time, 'time', lambda: clock[0])
    assert not P.complete(entry, agent(entry, 'idle')), 'a corrupt marker restarts the idle hold'
    clock[0] += 4
    assert P.complete(entry, agent(entry, 'idle')), 'the restarted hold seals the published report'

    path = tmp_path / 'run' / 'ledger.json'

    def boundary(argv, timeout):
        if argv[:2] == ['tab', 'create']:
            body = {'result': {'root_pane': {'pane_id': 'guard-pane'}, 'tab': {'tab_id': 'guard-tab'}}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(body), '')
        if argv[:2] == ['pane', 'process-info']:
            body = {'result': {'process_info': {'pane_id': 'guard-pane', 'shell_pid': 71}}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(body), '')
        if argv[:2] == ['agent', 'start']:
            return subprocess.CompletedProcess(argv, 1, json.dumps({'error': {'code': 'timeout'}}), '')
        raise AssertionError(argv)
    monkeypatch.setattr(C, '_herdr_process', boundary)
    code, value = invoke(spawn.main, ['--name', 'guard-worker', '--kind', 'claude', '--cwd', tmp_path,
                                      '--created-file', path, '--start-now', '--'])
    assert value['error']['code'] == 'timeout', value
    recorded = C.load_ledger(str(path))['created'][0]['attempt_id']
    assert value['error'].get('attempt_id') == recorded, 'the timeout envelope names the attempt cleanup.py takes'


def farm_controller():
    sys.path.insert(0, str(SCRIPTS.parents[2] / 'harness/farm'))
    return importlib.import_module('controller')


@pytest.mark.parametrize('command', [
    'python3 scripts/todo_v3.py acceptance-missing --row PENDING',
    'python3 scripts/todo_v3.py acceptance-missing --row wrong-id',
    'python3 ./scripts/todo_v3.py acceptance-missing --row t-ah-20990101-000000',
    'python3 "scripts/todo_v3.py" acceptance-missing --row anything',
])
def test_controller_never_starts_an_acceptance_placeholder(tmp_path, command):
    controller = farm_controller()
    spec = tmp_path / 'docs/specs/x.md'
    spec.parent.mkdir(parents=True)
    spec.write_text('# x\n\n## Scope\n\nx\n\n## Owned paths\n\n- `x`\n\n'
                    f'## Acceptance\n\n`{command}`\n\n## Execution notes\n')
    failure = controller.Controller(tmp_path).start_check(
        {'id': 't-ah-20990101-000000', 'spec': 'docs/specs/x.md'})
    assert failure and failure['reason'] == 'acceptance-missing'


def controller_question(tmp_path, monkeypatch, recipient='session'):
    controller = farm_controller()
    repo = tmp_path / 'repo'
    repo.mkdir()
    def git(*args):
        return subprocess.run(['git', '-C', str(repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()
    git('init', '-q')
    git('config', 'user.email', 'guard@example.invalid')
    git('config', 'user.name', 'Guard')
    (repo / 'README.md').write_text('Use the approved mode.\n')
    git('add', 'README.md')
    git('commit', '-qm', 'Record quotation source')
    base = git('rev-parse', 'HEAD')
    entry = worker(tmp_path / 'round-1')
    entry.update(cwd=str(repo), quotation_base=base)
    directory = Path(entry['report']).parent.parent
    ledger = directory / 'ledger.json'
    saved = {'run_id': entry['run_id'], 'created': [entry]}
    R.atomic_json(ledger, saved)
    line = 'needs-decision: [key=outside-owned-guard] choose a mode'
    Path(entry['report'] + '.status').write_text(line + '\n')
    state, events = A.scan(saved, R.initial_state(entry['run_id']), 0, observe_panes=False)
    R.commit(directory, state, events)
    question = next(iter(state['open_questions'].values()))
    record = dict(round=1, stage='wait_writer', stop_state='needs_decision', exit_code=12,
                  question=question, error=dict(code='needs_decision', message=line),
                  paths=dict(directory=str(directory), ledger=str(ledger)), writer=entry, reviewer={})
    path = tmp_path / 'round-1.json'
    R.atomic_json(path, record)
    item = dict(id='guard-input', type='ESCALATION', lane='guard-1', recipient=recipient,
                status='pending', rows=['guard-task'], decision=line, evidence=dict(exit_code=12))
    (repo / 'docs').mkdir()
    (repo / controller.V.INPUTS).write_text(json.dumps(item) + '\n')
    git('add', controller.V.INPUTS)
    git('commit', '-qm', 'Record question')
    driver = controller.Controller(repo)
    lane = dict(lane='guard-1', base_commit=base, worktree=str(repo))
    monkeypatch.setattr(driver, 'registry', lambda: [lane])
    waiting = dict(state='waiting', row='guard-task', input=item['id'], resume_kind=None,
                   round_dir=str(tmp_path), base=base, offset=0, continued=False)
    driver.save('guard-1', waiting)
    detached = []
    monkeypatch.setattr(controller, 'detach', lambda *args: detached.append(args))
    return controller, driver, waiting, item, record, path, entry, git, detached


def test_controller_checks_session_quotations_before_any_answer_write(monkeypatch, tmp_path):
    controller, driver, state, item, record, path, entry, git, detached = controller_question(tmp_path, monkeypatch)
    # This tracked HEAD text is absent from the lane base, so it cannot be quoted.
    (driver.root / 'README.md').write_text('A later instruction.\n')
    git('add', 'README.md')
    git('commit', '-qm', 'Change current text')
    before = (driver.root / controller.V.INPUTS).read_bytes()
    head = git('rev-parse', 'HEAD')
    for words in ('Unquoted session advice.', 'A later instruction.', ''):
        with pytest.raises(ValueError) as expected:
            C.bounded_answer(words, entry)
        with pytest.raises(ValueError, match=str(expected.value)):
            driver.answer(item['id'], words)
        assert (driver.root / controller.V.INPUTS).read_bytes() == before
        assert git('rev-parse', 'HEAD') == head
        assert not (driver.directory / 'answers' / (item['id'] + '.txt')).exists()
        assert not detached
    driver.answer(item['id'], 'Use the approved mode.')
    answered = controller.V.input_records(driver.root)[0]
    assert answered['status'] == 'answered'
    restored = json.loads((driver.directory / 'guard-1.json').read_text())
    assert driver.actionable(restored), 'an old null resume_kind must recover after its answer'


@pytest.mark.parametrize('envelope', ['record', 'error', 'overflow'])
@pytest.mark.parametrize('recipient', ['session', 'owner'])
def test_controller_answers_resume_the_same_round_and_reach_the_worker(monkeypatch, tmp_path, envelope, recipient):
    controller, driver, state, item, record, path, entry, git, detached = controller_question(
        tmp_path, monkeypatch, recipient)
    monkeypatch.setattr(driver, 'escalate', lambda *args: item)
    def stopped(argv, cwd=None):
        error = {'error': dict(record['error'], round=record, questions=[record['question']])}
        if envelope == 'record':
            record['observed_at'] = 'new invocation'
            R.atomic_json(path, record)
        elif envelope == 'overflow':
            detail = tmp_path / 'detail-round.json'
            R.atomic_json(detail, error)
            error = {'detail_path': str(detail)}
        return subprocess.CompletedProcess(argv, 12, json.dumps(error), '')
    monkeypatch.setattr(driver, 'call', stopped)
    state.update(state='running', flags=['--resume'])
    driver.drive_loop('guard-1', state)
    assert state['resume_kind'] == 12
    words = 'Use the approved mode.' if recipient == 'session' else 'Owner chose another mode.'
    driver.answer(item['id'], words)
    monkeypatch.setattr(controller.V, 'ready_rows', lambda root: [])
    # This fixture has no queue; replacement questions are guarded elsewhere.
    monkeypatch.setattr(driver, 'replacement_questions', lambda: None)
    driver.pass_once()
    assert (driver.root, 'drive', 'guard-1') in detached
    prompts, calls = [], []
    monkeypatch.setattr(C, 'run_herdr', lambda *args: agent(entry, 'idle'))
    monkeypatch.setattr(deliver, 'send_prompt', lambda target, text, *args:
                        prompts.append(text) or {'exit': 0, 'json': {'result': {}}})
    monkeypatch.setattr(deliver, 'wait_working', lambda *args: agent(entry, 'working'))
    def call(argv, cwd=None):
        calls.append(list(map(str, argv)))
        if str(argv[1]).endswith('deliver.py'):
            code, body = invoke(deliver.main, argv[2:])
            return subprocess.CompletedProcess(argv, code, json.dumps(body), '')
        assert '--resume' in argv and '--retry' not in argv
        ROUND.resume_ready(record)
        finished = dict(record, exit_code=0, stage='complete', stop_state=None)
        R.atomic_json(path, finished)
        return subprocess.CompletedProcess(argv, 0, json.dumps({'result': finished}), '')
    monkeypatch.setattr(driver, 'call', call)
    landed = []
    def landing(lane, state, *args):
        landed.append((lane, state, *args))
        state.update(state='landing')
    monkeypatch.setattr(driver, 'landing', landing)
    driver.drive_loop('guard-1', state)
    assert len(calls) == 2 and landed
    expected = words if recipient == 'session' else C.OWNER_WORDS + words
    assert len(prompts) == 1 and 'Exact answer text follows:\n' + expected in prompts[0]


@pytest.mark.parametrize('repeated_before_answer', [False, True])
def test_round_resume_follows_answered_key_revision_but_rejects_a_new_unanswered_one(monkeypatch, tmp_path, repeated_before_answer):
    _, _, _, _, record, _, entry, _, _ = controller_question(tmp_path, monkeypatch)
    directory = Path(record['paths']['directory'])
    saved = C.load_ledger(record['paths']['ledger'])
    # The same explicit key is repeated later in the append-only status file.
    if repeated_before_answer:
        with Path(entry['report'] + '.status').open('a') as stream:
            stream.write('activity: continued diagnosis\n' + record['question']['line'] + '\n')
    state, _ = R.load(directory, entry['run_id'])
    state, events = A.scan(saved, state, 0, observe_panes=False)
    R.commit(directory, state, events)
    latest = state['open_questions'][record['question']['question_key']]
    assert (latest['event_id'] != record['question']['event_id']) == repeated_before_answer
    R.record_answer(directory, entry['run_id'], latest, 'Use the approved mode.')
    ROUND.resume_ready(record)
    with Path(entry['report'] + '.status').open('a') as stream:
        stream.write(record['question']['line'] + ' (new revision)\n')
    state, _ = R.load(directory, entry['run_id'])
    state, events = A.scan(saved, state, 0, observe_panes=False)
    R.commit(directory, state, events)
    with pytest.raises(ROUND.Refusal):
        ROUND.resume_ready(record)
    # Closing a later revision manually does not give it the older answer.
    current = state['open_questions'][record['question']['question_key']]
    R.close_question(directory, entry['run_id'], current['question_key'], current['event_id'])
    with pytest.raises(ROUND.Refusal):
        ROUND.resume_ready(record)


def test_cleanup_keeps_a_live_worker_with_no_report_until_told_to_discard(monkeypatch, tmp_path):
    """f-ah-20261021-151831, f-ah-20261021-172152, f-ah-20261023-133059, f-ah-20261024-225024:
    a blocked or stalled worker's tab was closed before anyone read it."""
    entry = worker(tmp_path)
    path = tmp_path / 'ledger.json'
    R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
    closes, reads = [], []
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({} if closes else {entry['tab_id']: {'pane_count': 1}}, None))
    monkeypatch.setattr(cleanup, 'close_tab', lambda tab: closes.append(tab) or {'exit': 0, 'json': {'result': {'type': 'ok'}}})

    def boundary(argv, timeout):
        if argv[:2] == ['pane', 'read']:
            reads.append(argv)
            return {'exit': 0, 'json': {'result': {'read': {'text': 'Do you want to proceed?\n'}}}}
        return agent(entry, 'blocked')
    monkeypatch.setattr(C, 'run_herdr', boundary)
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 2 and not closes and value['error']['code'] == 'unfinished_worker'
    assert 'cleaned_at' not in R.read_json(path)
    code, value = invoke(cleanup.main, ['--created-file', path, '--discard-unfinished'])
    assert code == 0 and closes == [entry['tab_id']] and reads
    assert (tmp_path / 'screens' / f"discarded-{entry['attempt_id']}.txt").read_text() == 'Do you want to proceed?\n'
    # A worker that published its report closes without the override.
    finished = worker(tmp_path, 'finished')
    publish(finished)
    path = tmp_path / 'ledger-finished.json'
    R.atomic_json(path, {'run_id': finished['run_id'], 'created': [finished]})
    closes.clear()
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({} if closes else {finished['tab_id']: {'pane_count': 1}}, None))
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: agent(finished, 'idle'))
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 0 and closes == [finished['tab_id']]


def test_wait_any_saves_the_screen_of_a_blocked_worker(monkeypatch, tmp_path):
    """f-ah-20261021-194815, f-ah-20261021-201356: a worker blocked with no report
    and no status line left no cause once its tab closed."""
    entry = worker(tmp_path)
    ledger = {'run_id': entry['run_id'], 'created': [entry]}
    state = {'last_seq': 0, 'workers': {}, 'open_questions': {}, 'ack_seq': 0}

    def boundary(argv, timeout):
        if argv[:2] == ['pane', 'read']:
            return {'exit': 0, 'json': {'result': {'read': {'text': 'Allow this command? (y/n)\n'}}}}
        return dict(agent(entry, 'blocked'), exit=1, json={'error': {'code': 'agent_blocked'}},
                    failure_event=F.WORKER_BLOCKED)
    monkeypatch.setattr(C, 'run_herdr', boundary)
    monkeypatch.setattr(F, 'observation', lambda call: call.get('failure_event'))
    state, events = A.scan(ledger, state, 1000, screens=str(tmp_path / 'screens'))
    blocked = [e for e in events if e['kind'] in A.SCREEN_KINDS]
    assert blocked, events
    assert Path(blocked[0]['payload']['screen']).read_text() == 'Allow this command? (y/n)\n'


def test_herdr_hook_reads_a_heredoc_body_as_text(tmp_path):
    """f-ah-20261023-145551: a brief line starting with "herdr" inside a heredoc was refused as a herdr call."""
    import deny_herdr_commands as hook
    brief = "cat > brief.md <<'EOF'\nherdr pane split is forbidden for workers\nEOF\necho done"
    assert hook.decide(brief) is None
    assert hook.decide("cat > f <<EOF && herdr pane split\nbody\nEOF") is not None, 'the opening line still runs'
    assert hook.decide("cat > f <<EOF\nbody\nEOF\nherdr server stop") is not None, 'commands after the body still run'


def test_round_closes_the_reviewer_tab_before_the_outside_check(monkeypatch, tmp_path):
    """f-ah-20261023-023714: a finished reviewer's tab stayed open through a 6.5-hour outside check."""
    docs = tmp_path / 'docs'
    (docs / 'decisions/units').mkdir(parents=True)
    (docs / 'TODO.jsonl').write_text(json.dumps(dict(id='row', decision='unit', status='open')) + '\n')
    (docs / 'decisions/units/unit.md').write_text('Approved assignment')
    args = SimpleNamespace(worktree=str(tmp_path), row='row', unit='unit', round_dir=str(tmp_path))
    record = dict(round=1, roles=['reviewer'], stage='review_summary', writer={},
                  reviewer={'report': 'report', 'attempt_id': 'reviewer-attempt'},
                  paths=dict(directory=str(tmp_path), ledger=str(tmp_path / 'ledger.json'),
                             task=str(tmp_path / 'task.txt')))
    calls = []
    def child(script, *opts):
        calls.append((script,) + tuple(str(o) for o in opts))
        if script == 'review_summary.py':
            return V.parse_report(b'verdict: ok\n', set())
        return {}
    monkeypatch.setattr(ROUND, 'call', child)
    def outside(args, record, save):
        calls.append(('outside_check',))
        record.update(judged_commit='same', clean=True, outside=dict(complete=True, findings=[], commit='same'))
    monkeypatch.setattr(ROUND, 'outside_check', outside)
    monkeypatch.setattr(ROUND, 'acceptance', lambda args, record, save: record.update(
        acceptance=dict(passed=True, commit='same', failed=[])))
    ROUND.run(args, [], record, lambda: None, resume=True)
    order = [c[0] for c in calls]
    close = calls.index(('cleanup.py', '--created-file', str(tmp_path / 'ledger.json'),
                         '--attempt-id', 'reviewer-attempt'))
    assert close < order.index('outside_check'), calls


def test_the_owners_words_supersede_a_wrong_recorded_answer(monkeypatch, tmp_path):
    """f-ah-20261025-182101: a recorded answer carrying the session's gloss could not be
    replaced, and every replay carried the wrong text."""
    entry = worker(tmp_path / 'round-1')
    directory = Path(entry['report']).parent.parent
    ledger = directory / 'ledger.json'
    saved = {'run_id': entry['run_id'], 'created': [entry]}
    R.atomic_json(ledger, saved)
    Path(entry['report'] + '.status').write_text('needs-decision: [key=gap] close the gap first?\n')
    state, events = A.scan(saved, R.initial_state(entry['run_id']), 0, observe_panes=False)
    R.commit(directory, state, events)
    question = next(iter(state['open_questions'].values()))
    prompts = []
    monkeypatch.setattr(C, 'run_herdr', lambda *args: agent(entry, 'idle'))
    monkeypatch.setattr(deliver, 'send_prompt', lambda target, text, *args:
                        prompts.append(text) or {'exit': 0, 'json': {'result': {}}})
    monkeypatch.setattr(deliver, 'wait_working', lambda *args: agent(entry, 'working'))
    base = ['--target', entry['pane_id'], '--created-file', ledger, '--resolve-key', 'gap', '--owner-answer']
    invoke(deliver.main, base + ['--text', 'close the gap (the session added this gloss)'])
    R.close_question(directory, entry['run_id'], question['question_key'], question['event_id'])
    code, value = invoke(deliver.main, base + ['--text', 'close the gap'])
    assert code == 0, value
    latest = max(R.answers(directory, entry['run_id']), key=lambda a: a['sequence'])
    assert latest['sequence'] == 2 and latest['answer'] == C.OWNER_WORDS + 'close the gap'
    assert 'Exact answer text follows:\n' + C.OWNER_WORDS + 'close the gap' in prompts[-1]


def test_a_closing_lane_does_not_keep_runs_for_questions_nobody_will_answer(tmp_path):
    """f-ah-20261020-182048, f-ah-20261025-174022: closing a lane kept its run, and
    exited nonzero, for an open question the lane's close made moot."""
    entry = worker(tmp_path / 'run')
    ledger = Path(entry['report']).parent.parent / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    Path(entry['report'] + '.status').write_text('needs-decision: [key=moot] measure live?\n')
    done, kept = [], []
    scratch.settle(str(ledger), lambda *a: None, done, kept)
    assert kept and 'open question' in kept[0]['reason'] and not done, 'an open lane still keeps the run'
    done, kept = [], []
    scratch.settle(str(ledger), lambda *a: None, done, kept, questions=False)
    assert not kept and done and 'moot' in done[0]['closed_with_lane']
    assert Path(entry['report'] + '.status').is_file(), 'the records stay'


def test_an_opus_outside_check_leaves_no_transcript_behind(monkeypatch, tmp_path):
    # f-ah-20261020-160431: every Opus outside check kept its full material as a
    # session transcript under ~/.claude/projects, and nothing removed it.
    repo = tmp_path / 'repo'
    repo.mkdir()
    for argv in (['init', '-q'], ['config', 'user.email', 'g@example.invalid'], ['config', 'user.name', 'g']):
        subprocess.run(['git', *argv], cwd=repo, check=True)
    (repo / 'a.txt').write_text('a\n')
    subprocess.run(['git', 'add', '.'], cwd=repo, check=True)
    subprocess.run(['git', 'commit', '-qm', 'a'], cwd=repo, check=True)
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, capture_output=True, text=True).stdout.strip()
    config = tmp_path / 'claude-config'
    fake = tmp_path / 'claude'
    fake.write_text(
        '#!/usr/bin/env python3\nimport json, os, sys\nfrom pathlib import Path\n'
        'argv = sys.argv\nflag = "--resume" if "--resume" in argv else "--session-id"\n'
        'sid = argv[argv.index(flag) + 1]\n'
        'folder = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / os.getcwd().replace("/", "-")\n'
        'folder.mkdir(parents=True, exist_ok=True)\n'
        '(folder / (sid + ".jsonl")).write_text("material\\n")\n'
        'print(json.dumps({"type": "result", "session_id": sid, "structured_output":'
        ' {"complete": True, "findings": [], "need": []}}))\n')
    fake.chmod(0o755)
    monkeypatch.setenv('HERDR_OPS_CLAUDE_BIN', str(fake))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(config))
    out = tmp_path / 'out'
    out.mkdir()
    args = SimpleNamespace(commit=commit, worktree=str(repo), timeout_ms=60000)
    result = {}
    O.rally('opus', args, 'HEADER', ['FILE a.txt'], {'initial_paths': ['row', 'a.txt']}, out, result)
    assert result['findings'] == []
    assert list((config / 'projects').glob('*/*.jsonl')) == []


def test_a_second_run_in_one_directory_is_refused_before_any_worker_with_its_own_next(monkeypatch, tmp_path):
    # f-ah-20261005-153841: a reviewer ledger got another run_id in the writer's run directory;
    # f-ah-20261005-153842: the identity error carried the generic "A herdr call failed" next.
    run = tmp_path / 'run'
    run.mkdir()
    R.atomic_json(run / 'run-owner.json', {'run_id': 'writer-run', 'created_file': str(run / 'ledger.json')})
    calls = []

    def boundary(argv, timeout):
        calls.append(argv)
        raise AssertionError(f'spawn reached herdr for a second run: {argv}')

    monkeypatch.setattr(C, '_herdr_process', boundary)
    code, value = invoke(spawn.main, ['--name', 'guard-reviewer', '--kind', 'claude', '--cwd', str(tmp_path),
                                      '--created-file', str(run / 'reviewer-ledger.json'), '--'])
    assert code == 2 and value['error']['code'] == 'run_identity_mismatch'
    assert 'another run' in value['error']['next'] and 'herdr call failed' not in value['error']['next']
    assert calls == []


def test_rounds_on_different_lanes_get_distinct_worker_names(monkeypatch, tmp_path):
    # f-ah-20261007-011922: parallel rounds collided on agent name w-r1 (role and round only).
    class Spawned(Exception):
        pass

    names = []
    def child(script, *opts):
        if script == 'spawn.py':
            names.append(opts[opts.index('--name') + 1])
            raise Spawned
        return {}
    monkeypatch.setattr(ROUND, 'call', child)
    docs = tmp_path / 'docs'
    (docs / 'decisions/units').mkdir(parents=True)
    (docs / 'TODO.jsonl').write_text(json.dumps(dict(id='row', decision='unit', status='open')) + '\n')
    (docs / 'decisions/units/unit.md').write_text('Approved assignment')
    for lane in ('docs-clear-1', 'docs-clear-ivy', 'docs-clear-1'):
        args = SimpleNamespace(worktree=str(tmp_path), row='row', unit='unit', round_dir=str(tmp_path),
                               lane=lane, timeout_ms=1000)
        record = dict(round=1, roles=['writer'], stage='allocated', writer={'kind': 'codex'}, reviewer={},
                      paths=dict(directory=str(tmp_path), ledger=str(tmp_path / 'ledger.json'),
                                 task=str(tmp_path / 'task.txt')))
        with pytest.raises(Spawned):
            ROUND.run(args, [], record, lambda: None, resume=False)
    assert len(set(names)) == 3, names


def test_an_unconfirmed_first_delivery_still_answers_the_question(monkeypatch, tmp_path):
    # f-ah-20261007-015237: deliver --resolve-key exited delivery_unconfirmed while the writer
    # worked on the answer, and round --resume still stopped on the same open question.
    run = tmp_path / 'run'
    entry = worker(run)
    ledger = run / 'ledger.json'
    saved = {'run_id': entry['run_id'], 'created': [entry]}
    R.atomic_json(ledger, saved)
    Path(entry['report'] + '.status').write_text('needs-decision: [key=choice] choose a mode\n')
    state, events = A.scan(saved, R.initial_state(entry['run_id']), 0, observe_panes=False)
    R.commit(run, state, events)
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout=None: agent(entry, status='done'))
    monkeypatch.setattr(deliver.time, 'sleep', lambda s: None, raising=False)
    code, value = invoke(deliver.main, ['--target', entry['pane_id'], '--created-file', ledger,
                                        '--resolve-key', 'choice', '--owner-answer', '--text', 'Use the approved mode.'])
    answers = R.answers(run, entry['run_id'])
    assert [a['question_key'].split(':', 1)[-1] for a in answers] == ['choice'], (code, value)
    recovered, _ = R.load(run, entry['run_id'])
    assert recovered['open_questions'] == {}
    assert not scratch.open_question(run, saved)


def test_a_deferred_launch_carries_the_multi_line_brief_by_file(monkeypatch, tmp_path):
    # f-ah-20261009-161132: herdr refused the composed multi-line brief as the last agent argument.
    run = tmp_path / 'run'
    entry = dict(worker(run, 'guard-codex'), kind='codex', spawn_state='deferred')
    ledger = run / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    typed = []

    class Submitted(BaseException):
        pass

    def submit(pane, script):
        typed.append(script)
        raise Submitted
    monkeypatch.setattr(S, 'shell_idle', lambda pane, kind: (True, {}))
    monkeypatch.setattr(S, 'submit', submit)
    brief = 'Line one of the brief.\nLine two.\n'
    with pytest.raises(Submitted):
        deliver.main(['--target', entry['pane_id'], '--created-file', str(ledger), '--text', brief])
    script = Path(typed[0]).read_text()
    last = shlex.split(script.split('exec ', 1)[1])[-1]
    assert '\n' not in last and S.argv_safe(last), last
    named = re.search(r'`([^`]+)`', last).group(1)
    assert Path(named).read_text() == brief


def test_an_exhausted_round_closes_its_tabs_before_the_lane_continues(tmp_path):
    # f-ah-20261020-145434: lane 210908-1's round 6 tab stayed open after the lane moved on.
    controller = farm_controller()
    farm = controller.Controller(tmp_path)
    calls, saved = [], []
    farm.call = lambda args, cwd=None: calls.append([str(a) for a in args])
    farm.save = lambda lane, state: saved.append(dict(state))
    state = {'round_dir': str(tmp_path / 'rounds/lane-1'), 'offset': 0, 'flags': [], 'inflight': 1}
    farm.continue_lane('lane-1', state, 6)
    ledger = str(tmp_path / 'rounds/lane-1/round-6/ledger.json')
    assert any(c[1].endswith('cleanup.py') and c[2:4] == ['--created-file', ledger] for c in calls), calls
    assert saved and saved[-1]['continued'] and 'inflight' not in saved[-1]


def test_a_launch_read_blocked_for_a_moment_and_then_working_is_confirmed(monkeypatch):
    """f-ah-20261026-030544: one blocked reading at launch stopped a worker that went on working."""
    proc = {'pid': 81, 'argv': ['claude', 'line']}
    monkeypatch.setattr(S, 'launched_process', lambda *a: (proc, True))
    monkeypatch.setattr(C, 'sleep', lambda s: None)
    agent = lambda status: {'exit': 0, 'json': {'result': {'agent': {
        'agent': 'claude', 'agent_status': status, 'pane_id': 'p1'}}}}
    readings = iter([agent('blocked'), agent('working')])
    calls = []

    def herdr(argv, timeout):
        calls.append(argv[:2])
        if argv[:2] == ['agent', 'rename']:
            return {'exit': 0, 'json': {'result': {}}}
        return next(readings) if argv[2] == 'p1' else agent('working')
    monkeypatch.setattr(C, 'run_herdr', herdr)
    seen = S.observe('p1', 'claude', 'r-1', 'line', lambda: False, bound_s=60)
    assert seen['state'] == 'confirmed', seen
    # A block that lasts is still a block.
    monkeypatch.setattr(S, 'LAUNCH_BLOCKED_HOLD_S', 0.0)
    readings = iter([agent('blocked')])
    assert S.observe('p1', 'claude', 'r-1', 'line', lambda: False, bound_s=60)['state'] == 'blocked'


def test_codex_conversation_fits_the_files_it_ran_out_on():
    # f-ah-20261027-023044: lanes 034711-2 and 160338-1 ended outside_incomplete; the
    # 100 KB budget sized for ChatGPT's paste could not hold round.py beside the first message.
    root = Path(__file__).resolve().parents[4]
    files = ['skills/herdr-ops/scripts/round.py', 'harness/farm/controller.py',
             'skills/herdr-ops/scripts/_worker_failure.py', 'skills/herdr-ops/scripts/_run_state.py']
    material = sum((root / f).stat().st_size for f in files)
    assert O.FIRST_MESSAGE_TARGET_BYTES + material <= O.CONVERSATION_BUDGET_BYTES


@pytest.mark.parametrize('untracked, clean', [
    ('_dev/farm/receipts/lane-1/spec-acceptance.json', True),
    ('stray.txt', False),
])
def test_farm_receipts_in_the_lane_worktree_do_not_make_a_round_unclean(monkeypatch, tmp_path, untracked, clean):
    # f-ah-20261107-222005: the controller's landing receipt kept lane 170738-1 changes-needed.
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / untracked).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / untracked).write_text('{}\n')
    monkeypatch.setattr(ROUND, 'call', lambda *a: dict(complete=True, commit='same', client='opus',
                                                        findings=['- [minor] a.py:1 finding.']))
    monkeypatch.setattr(ROUND, 'head_of', lambda worktree: 'same')
    monkeypatch.setattr(ROUND, 'judged_base', lambda worktree, base: 'base')
    args = SimpleNamespace(worktree=str(tmp_path), base='base', row='row', unit='', outside_timeout_ms=1000)
    record = dict(round=3, paths=dict(directory=str(tmp_path)))
    ROUND.outside_check(args, record, lambda: None)
    assert record['clean_before_check'] is clean


def test_a_codex_pause_runs_every_worker_and_outside_check_on_claude(monkeypatch, tmp_path):
    # f-ah-20261107-225425: the Codex plan ran out of usage and stopped four lanes at the outside check.
    import _common
    monkeypatch.setattr(_common, 'CODEX_PAUSE', tmp_path / 'codex-paused')
    assert [O.client_for(r) for r in (1, 2)] == ['opus', 'codex']
    assert (_common.family('codex'), _common.family('claude')) == ('codex', 'claude')
    (tmp_path / 'codex-paused').write_text('')
    assert [O.client_for(r) for r in (1, 2)] == ['opus', 'opus']
    assert (_common.family('codex'), _common.family('claude')) == ('claude', 'claude')
