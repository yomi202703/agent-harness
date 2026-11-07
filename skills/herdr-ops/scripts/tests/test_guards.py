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


@pytest.mark.parametrize('script', [
    'spawn.py', 'deliver.py', 'pin_check.py', 'review_summary.py', 'outside_check.py', 'round.py',
])
def test_script_owned_usage_failures_keep_json_and_name_the_move(script):
    """script-owned-herdr-ops.md: moved rules keep JSON and ERROR/NEXT diagnostics."""
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), '--unknown-option'],
                          capture_output=True, text=True)
    assert proc.returncode == 2
    value = json.loads(proc.stdout)
    assert value['error']['code'] in ('usage', 'round_usage')
    assert '--help' in value['error']['next']
    lines = proc.stderr.splitlines()
    assert len(lines) == 2 and lines[0].startswith('ERROR: ') and lines[1].startswith('NEXT: ')
    assert lines[1] == 'NEXT: ' + value['error']['next']


def test_script_owned_refusals_and_hooks_keep_the_answer_boundary(tmp_path):
    """The no-send-keys rule and actionable failure channels survive prose removal."""
    report = tmp_path / 'malformed.md'
    report.write_text('No verdict here.\n')
    proc = subprocess.run([sys.executable, str(SCRIPTS / 'review_summary.py'), '--report', str(report)],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and json.loads(proc.stdout)['error']['code'] == 'review_malformed'
    assert proc.stderr.startswith('ERROR: ') and '\nNEXT: ' in proc.stderr
    import deny_herdr_commands as hook
    for command in ('herdr agent send-keys worker Enter', 'herdr pane send-keys pane Enter'):
        assert hook.decide(command), 'raw key answers must be refused'
    assert hook.decide('herdr agent send-keys --help') is None
    assert hook.decide('herdr agent prompt worker "answer"') is None
    for script, payload in (
        ('deny_delegation.py', {'tool_name': 'Agent'}),
        ('deny_herdr_commands.py', {'tool_input': {'command': 'herdr agent send-keys worker Enter'}}),
    ):
        proc = subprocess.run([sys.executable, str(SCRIPTS / script)], input=json.dumps(payload),
                              capture_output=True, text=True, check=True)
        result = json.loads(proc.stdout)['hookSpecificOutput']
        assert result['permissionDecision'] == 'deny'
        assert result['permissionDecisionReason'].startswith('ERROR: ')
        assert '\nNEXT: ' in result['permissionDecisionReason']
        assert proc.stderr == result['permissionDecisionReason'] + '\n'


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


def test_dispatch_intent_and_delivery_survive_interruption(monkeypatch, tmp_path):
    """G2/G5: allocation and launch are separate write-ahead boundaries."""
    path = tmp_path / 'run' / 'ledger.json'
    events = []

    class Interrupted(BaseException):
        pass

    def boundary(argv, timeout):
        events.append(argv)
        if argv[:2] == ['tab', 'create']:
            assert C.load_ledger(str(path))['dispatches'], 'dispatch intent must precede external creation'
            raise Interrupted()
        raise AssertionError(argv)

    monkeypatch.setattr(C, '_herdr_process', boundary)
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), '--']
    with pytest.raises(Interrupted):
        spawn.main(args)
    code, value = invoke(spawn.main, args)
    assert code == 2 and value['error']['code'] == 'dispatch_unknown'
    assert len(events) == 1, 'uncertain allocation must not be issued again'

    # A different, counted attempt is a new dispatch; the first identity remains.
    def create(argv, timeout):
        events.append(argv)
        if argv[:2] == ['tab', 'create']:
            result = {'root_pane': {'pane_id': 'guard-pane'}, 'tab': {'tab_id': 'guard-tab'}}
        elif argv[:2] == ['pane', 'process-info']:
            result = {'process_info': {'pane_id': 'guard-pane', 'shell_pid': 71}}
        else:
            raise AssertionError(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps({'result': result}), '')

    monkeypatch.setattr(C, '_herdr_process', create)
    retry = args[:-1] + ['--attempt-number', '2', '--']
    code, value = invoke(spawn.main, retry)
    assert code == 0
    saved = C.load_ledger(str(path))
    entry = saved['created'][0]
    assert entry['attempt_number'] == 2 and len(saved['dispatches']) == 2
    calls = len(events)
    code, value = invoke(spawn.main, retry)
    assert code == 0 and value['result']['attempt_id'] == entry['attempt_id']
    assert len(events) == calls, 'recovery of an allocated dispatch must reuse it'

    # Interrupt after sending the launch, before confirmation. Resume observes only.
    selected = C.load_ledger(str(path))['created'][0]
    launches = []
    monkeypatch.setattr(S, 'shell_idle', lambda *a: (True, {}))
    monkeypatch.setattr(S, 'submit', lambda *a: launches.append(a) or {'exit': 0, 'json': {}})
    monkeypatch.setattr(S, 'observe', lambda *a: (_ for _ in ()).throw(Interrupted()))
    opts = SimpleNamespace(target=selected['pane_id'], created_file=str(path),
                           attempt_id=selected['attempt_id'], report=selected['report'])
    with pytest.raises(Interrupted):
        deliver.launch(opts, selected, 'guard task', deliver.Delivery(), {}, lambda *a: None)
    resumed = C.load_ledger(str(path))['created'][0]
    assert resumed['spawn_state'] == 'submitted'
    monkeypatch.setattr(S, 'observe', lambda *a: {'state': 'confirmed', 'confirmed_by': 'process_argv', 'start_pid': 72})
    code, _ = invoke(lambda _: deliver.launch(opts, resumed, 'guard task', deliver.Delivery(), {},
        lambda *a: C.emit_result('guard', {'confirmed': True})), [])
    assert code == 0
    assert len(launches) == 1, 'same dispatch cannot launch twice after interruption'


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


def test_owner_answers_and_events_survive_resume_without_cross_worker_leaks(monkeypatch, tmp_path):
    """G1/G4: save before acknowledgement; recovery is ledger/attempt specific."""
    one, two = worker(tmp_path), worker(tmp_path, 'reviewer')
    ledger = {'run_id': one['run_id'], 'created': [one, two]}
    Path(one['report'] + '.status').write_text('needs-decision: [key=choice] choose a mode\n')
    state, events = A.scan(ledger, R.initial_state(one['run_id']), 0, observe_panes=False)
    R.commit(tmp_path, state, events)
    question = next(iter(state['open_questions'].values()))
    answer = R.record_answer(tmp_path, one['run_id'], question, 'Use the approved mode.')
    # A crash here precedes any send/receipt; the saved answer is already authoritative.
    recovered, history = R.load(tmp_path, one['run_id'])
    assert recovered['open_questions'] == {}
    assert R.answers(tmp_path, one['run_id']) == [answer]
    assert answer['attempt_id'] == one['attempt_id']
    assert two['attempt_id'] not in json.dumps(answer)
    assert [e['event_id'] for e in history] == [e['event_id'] for e in events]
    assert A.scan(ledger, recovered, 0, observe_panes=False)[1] == []
    with Path(one['report'] + '.status').open('a') as f:
        f.write('needs-decision: [key=later] a new question after the snapshot\n')
    assert scratch.open_question(tmp_path, ledger), 'a stale saved snapshot cannot hide a newer question'
    with pytest.raises(R.RunIdentityMismatch):
        R.snapshot(tmp_path, 'other-run')
    # A worker that published its report after its question was answered has
    # finished; a lost controller's resume or replay never re-sends that answer.
    run = tmp_path / 'resumed'
    entry = worker(run)
    ledger = run / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry]})
    Path(entry['report'] + '.status').write_text('needs-decision: [key=choice] choose a mode\n')
    state, events = A.scan({'run_id': entry['run_id'], 'created': [entry]},
                           R.initial_state(entry['run_id']), 0, observe_panes=False)
    R.commit(run, state, events)
    answer = R.record_answer(run, entry['run_id'], next(iter(state['open_questions'].values())), 'Use it.')
    publish(entry)
    sends = []
    monkeypatch.setattr(ROUND, 'call', lambda script, *opts: sends.append(script))
    monkeypatch.setattr(ROUND, 'task_text', lambda *a: 'task')
    class Waited(BaseException):
        pass
    monkeypatch.setattr(ROUND, 'wait', lambda *a: (_ for _ in ()).throw(Waited()))
    record = {'round': 1, 'stage': 'wait_writer', 'wait_seq': 0, 'reviewer': {},
              'paths': {'directory': str(run), 'ledger': str(ledger), 'task': str(run / 'task.txt')},
              'writer': {k: entry[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')}}
    with pytest.raises(Waited):
        ROUND.run(SimpleNamespace(round_dir=str(run), timeout_ms=1000), [], record, lambda: None, resume=True)
    assert not sends, 'resume re-sent an answer to a worker whose report is published'
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: pytest.fail('replay touched the pane: %r' % argv))
    code, value = invoke(deliver.main, ['--target', entry['pane_id'], '--created-file', ledger,
                                        '--answer-id', answer['answer_id']])
    assert code == 0 and value['result']['confirmed_by'] == 'published_report', value


def test_only_matching_final_reports_complete_and_terminal_workers_stay_finished(monkeypatch, tmp_path):
    """G3/G7: identity and observed finality, never file existence or prose."""
    entry = worker(tmp_path)
    other = worker(tmp_path, 'other')
    ledger = {'run_id': entry['run_id'], 'created': [entry, other]}
    Path(entry['report']).write_text('DONE\n')
    assert not P.complete(entry, agent(entry)), 'a stale same-name body is not a report'
    fresh = R.initial_state(entry['run_id'])
    assert pending.worker_row(entry, fresh)['active'], 'pending cannot finish a worker on file existence'
    publish(entry)
    ready_path = Path(entry['report'] + '.ready.json')
    receipt = json.loads(ready_path.read_text())
    R.atomic_json(ready_path, {**receipt, 'run_id': 'other-run'})
    assert not P.complete(entry, agent(entry)), 'a foreign run is not completion'
    R.atomic_json(ready_path, receipt)
    assert not P.complete(entry), 'body plus receipt does not prove response finality'
    assert not P.complete(entry, agent(entry, 'working'))
    assert not P.complete(entry, agent(entry, 'done', name='foreign-worker'))
    Path(entry['report'] + '.tmp').write_text('still writing')
    assert not P.complete(entry, agent(entry)), 'an in-progress publication cannot complete'
    Path(entry['report'] + '.tmp').unlink()
    clock = [100.0]
    monkeypatch.setattr(P.time, 'time', lambda: clock[0])
    assert not P.complete(entry, agent(entry, 'idle')), 'one idle observation is not finality'
    clock[0] += 4
    assert P.complete(entry, agent(entry, 'idle')), 'a held idle on the bound process is a finished response'
    assert not pending.worker_row(entry, fresh)['active'], 'a sealed report finishes the worker'
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: agent(entry) if argv[-1] == entry['pane_id'] else agent(other, 'working'))
    state, events = A.scan(ledger, R.initial_state(entry['run_id']), 0)
    assert [e['attempt_id'] for e in events if e['kind'] == 'result'] == [entry['attempt_id']]
    assert state['workers'][entry['attempt_id']]['terminal'] == 'result'
    R.commit(tmp_path, state, events)
    recovered, _ = R.load(tmp_path, entry['run_id'])
    monkeypatch.setattr(C, 'run_herdr', lambda *a: (_ for _ in ()).throw(AssertionError('terminal worker observed again')))
    assert A.scan({'run_id': entry['run_id'], 'created': [entry]}, recovered, 0)[1] == []
    assert P.complete(entry), 'sealed completion survives a gone pane'
    trace = Path(entry['report']).parent / 'trace.jsonl'
    trace.write_text('durable failure evidence\n')
    scratch.remove_scratch(str(tmp_path / 'ledger.json'), ledger)
    assert trace.read_text() == 'durable failure evidence\n'
    assert P.complete(entry), 'scratch cleanup must preserve completion metadata'
    Path(entry['report']).write_text('changed since judgement')
    assert not P.complete(entry), 'seal must bind the exact report bytes'
    # A ledger written before G7 has no dispatch or identity request; its
    # directly written report still finishes only on an observed bound agent.
    old = {k: v for k, v in worker(tmp_path, 'legacy').items() if k not in ('task_id', 'dispatch_id')}
    Path(old['report'] + '.identity.json').unlink()
    Path(old['report']).write_text('The work is complete.\n')
    assert P.prepared(old) and not P.complete(old), 'a legacy report is not final unobserved'
    assert not P.complete(old, agent(old, 'done', name='foreign-worker'))
    assert P.complete(old, agent(old)), 'an in-flight pre-G7 attempt can still finish'
    assert not pending.worker_row(old, fresh)['active']
    assert not P.prepared({**old, 'dispatch_id': 'new'}), 'a G7 dispatch never falls back to the file'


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


def test_cleanup_refuses_a_foreign_tab_even_if_its_id_is_in_the_ledger(monkeypatch, tmp_path):
    """G6: a bound identity, not a remembered tab number, authorizes closure."""
    entry = worker(tmp_path)
    path = tmp_path / 'ledger.json'
    R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
    closes = []
    monkeypatch.setattr(cleanup, 'list_tabs', lambda *a: ({entry['tab_id']: {'pane_count': 1}} if not closes else {}, None))
    monkeypatch.setattr(cleanup, 'close_tab', lambda tab: closes.append(tab) or {'exit': 0, 'json': {'result': {'type': 'ok'}}})
    monkeypatch.setattr(C, 'run_herdr', lambda *a: agent(entry, 'done', name='another-worker'))
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 1 and not closes
    assert 'ownership unconfirmed' in value['error']['message']
    assert 'cleaned_at' not in R.read_json(path)
    tabs = SimpleNamespace(of=lambda *a, **kw: {entry['tab_id']: {'agent_status': 'done', 'pane_count': 1}})
    closed, reason = scratch.close_tabs(R.read_json(path), tabs)
    assert not closed and 'ownership unconfirmed' in reason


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


def test_briefs_and_hooks_hold_the_scope_and_execution_boundaries(tmp_path):
    """G8 plus the independent hook contract in Part 2 Q2(a)."""
    report = str(tmp_path / 'report.md')
    # A pre-G7 entry has no identity request: its brief renames the .tmp, which publish would refuse.
    assert 'publish_report.py' not in C.compose_brief(report, 'approved task', True, 'aid'), \
        'a pre-G7 brief must not ask for a publish that refuses it'
    (tmp_path / 'report.md.identity.json').write_text('{}')  # spawn writes this before any brief
    briefs = [C.compose_brief(report, 'approved task', True, 'aid'),
              C.compose_reviewer_brief(report, 'approved task', 'base', 'branch', 'aid', [], True)]
    for brief in briefs:
        assert C.SCOPE_RULE in brief
        for forbidden in ('herdr server stop', 'herdr update', 'herdr machine', 'herdr --machine'):
            assert forbidden in brief
        assert 'publish_report.py' in brief
    assert C.REVIEW_RULE in briefs[1]
    reader = C.compose_reviewer_brief(report, 'approved task', 'base', 'branch', 'aid', [])
    assert C.REVIEW_RULE in reader and 'efactor' not in reader, 'a reader is never told to change code'
    # main's finding line (d-ah-20261016-170728): five of them fit review_summary's byte bound.
    assert '<path>:<line> <one sentence>\n' in reader and '| DEFECT |' not in reader, \
        "the brief's finding format must fit review_summary's 1500-byte report"
    assert 'efactor' not in O.prompt('material'), 'the outside check only reads'
    import deny_herdr_commands as hook
    assert hook.decide('herdr server stop') is not None
    assert hook.decide('herdr agent get owned-pane --json') is None
    for tool in ('Agent', 'Task', 'Workflow'):
        proc = subprocess.run([sys.executable, str(SCRIPTS / 'deny_delegation.py')],
            input=json.dumps({'tool_name': tool}), capture_output=True, text=True, check=True)
        assert json.loads(proc.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny'
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv('HERDR_ENV', raising=False)
        code, result = invoke(spawn.main, ['--name', 'guard-worker', '--created-file', tmp_path / 'unused.json'])
        assert code != 0 and result['error']['code'] == 'not_in_herdr'
        assert not (tmp_path / 'unused.json').exists()


def test_start_boundary_quotes_data_and_refuses_credentials(monkeypatch, tmp_path):
    """Part 2 Q2(a): launch arguments remain data and secrets cannot be exported."""
    marker = tmp_path / 'must-not-exist'
    payload = '$(touch ' + str(marker) + ')`touch ' + str(marker) + '`;\n日本語'
    target = tmp_path / 'argv.json'
    script = tmp_path / 'launch.sh'
    S.write_script(str(script), [sys.executable, '-c',
        'import json,sys;open(sys.argv[1],"w").write(json.dumps(sys.argv[2:]))', str(target), payload])
    subprocess.run(['/bin/sh', str(script)], check=True)
    assert json.loads(target.read_text()) == [payload] and not marker.exists()
    for key in ('OPENAI_API_KEY', 'SERVICE_TOKEN', 'SERVICE_SECRET'):
        code, _ = invoke(spawn.parse_environment, [key + '=private-placeholder'])
        assert code == 2
    assert spawn.parse_environment(['MODE=safe']) == {'MODE': 'safe'}


def test_review_reports_and_outside_findings_preserve_main_tolerance():
    """d-ah-20261016-171130 keeps main's d-ah-20261016-170728 parser."""
    headers = 'verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -1\n'
    assert V.parse_report(headers.encode())['findings'] == []
    with pytest.raises(V.Malformed):
        V.parse_report(b'')
    # Only the byte bound and a verdict are required. Findings remain prose;
    # the grounded-defect instruction belongs to the brief/outside checker.
    with pytest.raises(V.Malformed):
        V.parse_report(b'verdict: ok\n' + b'x' * V.MAX_BYTES)
    assert V.parse_report(headers.replace('unit=pass', 'unit=fail').encode())['checks'] == 'unit=fail'
    assert V.parse_report(b'Notes before the verdict\nverdict: ok\nExtra note\n')['ignored'] == 2
    prefix = headers.replace('verdict: ok', 'verdict: changes-needed')
    prose = '- [minor] Unlocated finding in freeform prose.'
    parsed = V.parse_report((prefix + prose + '\n').encode())
    assert parsed['findings'] == [{'finding': '- [minor] report:1 Unlocated finding in freeform prose.'}]
    finding = ('- [blocking] src/a.py:1 Empty input crashes. | DEFECT | trigger=empty input reaches parse '
               '| expected=empty input accepted, contract section 2 | actual=IndexError '
               '| evidence=src/a.py:1 indexes input[0]')
    result = V.parse_report((prefix + finding + '\n').encode())
    assert result['findings'] == [{'finding': finding}]
    first = V.parse_report((prefix + finding + ' same_theme_as: 1:1 left_behind\n').encode(), {'1:1'})
    assert first['left_behind'] is True
    unmarked = V.parse_report((prefix + finding + ' same_theme_as: 1:1 invalid\n').encode(), {'1:1'})
    assert unmarked['findings'] == [{'finding': finding}] and not unmarked['left_behind']
    assert ROUND.escalation_of({'escalation': {'to': 'owner'}}) == 'orchestrator'
    with pytest.raises(O.Unreadable):
        O.findings_of({'complete': True, 'findings': [{}]})
    with pytest.raises(O.Incomplete):
        O.findings_of({'complete': False, 'findings': []})
    # main's outside_check.py stands (d-ah-20261016-171130): four fields make a finding.
    outside = dict(severity='blocking', path='src/a.py', line=1, finding='Empty input crashes.')
    assert O.findings_of({'complete': True, 'findings': [outside]}) == [
        '- [blocking] src/a.py:1 Empty input crashes.']
    with pytest.raises(O.Unreadable):
        O.findings_of({'complete': True, 'findings': [{**outside, 'finding': ' '}]})


def test_counted_retry_and_done_bind_a_single_judged_commit(monkeypatch, tmp_path):
    """G5 and Part 2 Q2(a): unknown/failed work cannot become done."""
    entry = worker(tmp_path)
    publish(entry)
    silent = worker(tmp_path, 'silent')
    ledger = tmp_path / 'run' / 'ledger.json'
    R.atomic_json(ledger, {'run_id': entry['run_id'], 'created': [entry, silent]})
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: agent(entry, 'idle'))
    monkeypatch.setattr(ROUND, 'cleanup_retry', lambda *a: pytest.fail('a published report was respawned'))
    record = {'retry_count': 0, 'stage': 'deliver_writer', 'reviewer': {},
              'paths': {'ledger': str(ledger), 'directory': str(ledger.parent)},
              'writer': {k: entry[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')}}
    ROUND.prepare_retry(None, record, lambda: None)
    assert record['stage'] == 'wait_writer' and record['writer']['attempt_id'] == entry['attempt_id']
    # A published report whose worker is gone is sealed by that exit: wait, not respawn.
    gone = {'exit': 1, 'json': {'error': {'code': 'agent_not_found'}}}
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: gone)
    record.update(retry_count=0, stage='deliver_writer',
                  writer={k: entry[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')})
    ROUND.prepare_retry(None, record, lambda: None)
    assert record['stage'] == 'wait_writer' and P.complete(entry), 'a gone worker\'s published report is kept'
    # No published report on a gone pane: respawn, not wait.
    respawned = []
    monkeypatch.setattr(ROUND, 'cleanup_retry', lambda *a: respawned.append(a))
    record.update(retry_count=0, stage='deliver_writer',
                  writer={k: silent[k] for k in ('kind', 'attempt_id', 'pane_id', 'report')})
    ROUND.prepare_retry(None, record, lambda: None)
    assert record['stage'] == 'spawn_writer' and respawned, 'a gone worker with no report spent the retry on a wait'
    record = {'retry_count': 0}
    F.persist_stop(record, {'code': 'controller_died'}, F.TRANSIENT_FAILURE)
    assert record['stop_state'] == 'died'
    record.update(stage='allocated', paths={}, writer={}, reviewer={})
    ROUND.prepare_retry(None, record, lambda: R.atomic_json(tmp_path / 'record.json', record))
    record = R.read_json(tmp_path / 'record.json')
    assert record['retry_count'] == 1, 'retry count must survive restart'
    F.persist_stop(record, {'code': 'controller_died'}, F.TRANSIENT_FAILURE)
    assert record['stop_state'] == 'exhausted' and record['exit_code'] == 2
    with pytest.raises(ROUND.Refusal):
        ROUND.prepare_retry(None, record, lambda: None)
    args = SimpleNamespace()
    good = dict(round=1, findings=[], review_verdict='ok', judged_commit='same', clean=True,
                outside={'complete': True, 'findings': [], 'commit': 'same'},
                acceptance={'passed': True, 'commit': 'same', 'failed': []})
    ROUND.judge(args, [], good)
    assert good['done'] is True
    for part, field, value in [('outside', 'complete', False), ('acceptance', 'passed', False),
                                ('acceptance', 'commit', 'different')]:
        damaged = json.loads(json.dumps(good))
        damaged[part][field] = value
        ROUND.judge(args, [], damaged)
        assert damaged['done'] is False


def test_destructive_worktree_cleanup_preserves_external_inputs(monkeypatch, tmp_path):
    """Part 2 Q2(a): destructive work is limited to an identified owned tree."""
    root = tmp_path / 'repo'
    root.mkdir()
    def git(*args):
        return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, check=True).stdout.strip()
    git('init', '-b', 'main')
    git('config', 'user.email', 'guard@example.invalid')
    git('config', 'user.name', 'Guard')
    (root / '.gitignore').write_text('data/\n')
    git('add', '.gitignore')
    git('commit', '-m', 'Guard fixture')
    (root / 'data').mkdir()
    (root / 'data' / 'input').write_text('immutable external input')
    monkeypatch.setenv('HERDR_OPS_WORKTREE_ROOT', str(tmp_path / 'owned'))
    writer = W.prepare_writer(str(root), 'guard-worker', None)
    own = Path(writer['worktree'])
    assert (own / 'data' / 'input').is_symlink()
    import worktrees
    code, value = invoke(worktrees.main, ['close', '--repo', root, '--branch', 'main', '--discard'])
    assert code == 2 and own.exists()
    code, value = invoke(worktrees.main, ['close', '--repo', root, '--branch', writer['branch']])
    assert code == 0 and not own.exists()
    assert (root / 'data' / 'input').exists(), 'external input must survive owned worktree removal'
    assert (root / 'data' / 'input').read_text() == 'immutable external input'


def test_bounded_output_retains_complete_failure_evidence_and_smoke_root_is_safe(monkeypatch, tmp_path):
    """Part 2 Q2(a): bounded display never discards evidence; smoke validates its target."""
    C.set_trace_path(str(tmp_path / 'ledger.json'))
    payload = {'failure': 'guard failure evidence ' * 1000}
    text = C.output_line({'id': 'herdr-ops:guard', 'result': payload}, 'guard')
    assert len(text.encode()) <= C.STDOUT_CAP
    pointer = json.loads(text)['detail_path']
    assert json.loads(Path(pointer).read_text()).get('result') == payload
    unsafe = tmp_path / 'not-a-smoke-repository'
    unsafe.mkdir()
    (unsafe / 'owner-file').write_text('keep')
    code, result = invoke(lambda _: smoke_live.make_repo(str(unsafe)), [])
    assert code == 2 and result['error']['code'] == 'smoke_repo_refused'
    assert (unsafe / 'owner-file').read_text() == 'keep'


def test_row_admission_and_independent_sequential_review(monkeypatch, tmp_path):
    """Part 2 Q2(a): admit only the named open row/unit; one writer at a time."""
    docs = tmp_path / 'docs'
    units = docs / 'decisions/units'
    units.mkdir(parents=True)
    row = dict(id='guard-row', decision='guard-unit', status='open', body='approved work')
    queue = docs / 'TODO.jsonl'
    queue.write_text(json.dumps(row) + '\n')
    args = SimpleNamespace(worktree=str(tmp_path), unit='guard-unit', row='guard-row')
    with pytest.raises(ROUND.Refusal):
        ROUND.assignment(args)
    (units / 'guard-unit.md').write_text('Approved unit')
    assert 'guard-row' in ROUND.assignment(args)
    queue.write_text(json.dumps(dict(row, status='done')) + '\n')
    with pytest.raises(ROUND.Refusal):
        ROUND.assignment(args)
    queue.write_text(json.dumps(dict(row, decision='another-unit')) + '\n')
    with pytest.raises(ROUND.Refusal):
        ROUND.assignment(args)
    queue.write_text(json.dumps(row) + '\n')

    # Drive the real role transitions, replacing only external worker steps.
    args.lane, args.branch, args.base = 'guard-lane', 'lane/guard', 'base'
    args.round_dir, args.timeout_ms = str(tmp_path / 'rounds'), 10000
    Path(args.round_dir).mkdir()
    args.writer_kind, args.resume, args.retry = 'codex', False, False
    captured = []
    class Allocated(BaseException):
        pass
    original_run = ROUND.run
    def allocation(args, previous, record, save, **kwargs):
        captured.append(record)
        raise Allocated()
    monkeypatch.setattr(ROUND, 'run', allocation)
    with pytest.raises(Allocated):
        ROUND.drive(args, Path(args.round_dir))
    record = captured[0]
    assert record['reviewer']['kind'] == 'claude' and record['writer']['kind'] == 'codex'
    monkeypatch.setattr(ROUND, 'run', original_run)
    calls = []
    live = []
    def child(script, *opts):
        calls.append((script, opts))
        if script == 'pin_check.py':
            return {}
        if script == 'spawn.py':
            assert not live, 'fixing reviewer cannot overlap its writer'
            kind = opts[opts.index('--kind') + 1]
            live.append(kind)
            return dict(model='pinned', attempt_id=kind, report=str(tmp_path / (kind + '.md')),
                        status_file=str(tmp_path / (kind + '.status')), pane_id=kind + '-pane')
        if script == 'deliver.py':
            return {}
        if script == 'cleanup.py':
            live.clear()
            return {}
        if script == 'review_summary.py':
            return dict(verdict='ok', checks='unit=pass', diffstat='1 files, +1 -1', findings=[])
        raise AssertionError(script)
    monkeypatch.setattr(ROUND, 'call', child)
    monkeypatch.setattr(ROUND, 'wait', lambda *a: 1)
    monkeypatch.setattr(ROUND, 'outside_check', lambda *a: None)
    # Stop after worker handoff; acceptance is independently guarded above.
    class AtAcceptance(BaseException):
        pass
    monkeypatch.setattr(ROUND, 'acceptance', lambda *a: (_ for _ in ()).throw(AtAcceptance()))
    with pytest.raises(AtAcceptance):
        ROUND.run(args, [], record, lambda: None)
    kinds = [opts[opts.index('--kind') + 1] for script, opts in calls if script == 'spawn.py']
    assert kinds == ['codex', 'claude'], 'fixing reviewer must be from the other family'
    assert [script for script, opts in calls].index('cleanup.py') < [i for i,(script,opts) in enumerate(calls) if script == 'spawn.py'][1]


@pytest.mark.parametrize('disposition', ['fixed', 'already resolved', 'wrong', 'out of scope'])
def test_closed_handed_items_do_not_reach_the_next_round(monkeypatch, tmp_path, disposition):
    """Retire verified closures; t-ah-20261024-034149 requires a passing test for wrong."""
    closed_text = '- [minor] src/closed.py:1 The handed defect.'
    open_text = '- [minor] src/open.py:2 An independent open defect.'
    previous = [dict(round=1, findings=[], open_items=[
        dict(source='outside', finding=closed_text), dict(source='outside', finding=open_text)]),
        dict(round=2, findings=[], open_items=[dict(source='reviewer', finding=closed_text,
             same_theme_as='1:1', label='left_behind')])]
    reason = 'Verified on the current branch.'
    closure = dict(id='2:1', disposition=disposition, reason=reason)
    if disposition == 'wrong':
        test = '_dev/explore/test_handed_defect.py'
        reason = 'test ' + test + ' passed: ' + reason
        closure.update(reason=reason, test=test)
    completed = dict(round=3, findings=[], open_items=[], closed_items=[closure])
    assert {row['id'] for row in ROUND.prior_findings(previous + [completed])} == {'1:2'}, \
        'a closed handed item and its earlier occurrence must not be handed back'
    confirmed = dict(completed, open_items=[dict(source='reviewer', finding=closed_text,
                                                same_theme_as='2:1', label='left_behind')])
    assert '3:1' in {row['id'] for row in ROUND.prior_findings(previous + [confirmed])}, \
        'a current confirmation overrides a contradictory closure'
    introduced = dict(completed, open_items=[dict(source='reviewer', finding=open_text,
                                                 same_theme_as='2:1', label='introduced')])
    assert {row['id'] for row in ROUND.prior_findings(previous + [introduced])} == {'1:2', '3:1'}

    report = ('verdict: ok\nclosed: 2:1 ' + disposition + ': ' + reason + '\n').encode()
    summary = V.parse_report(report, {'1:1', '1:2', '2:1'})
    assert summary['closed_items'] == [closure] and not summary['left_behind']
    for invalid in ['closed: 9:1 fixed: Unknown id.', 'closed: 2:1 fixed:',
                    'closed: 2:1 unsupported: No such disposition.',
                    'closed: 2:1 wrong: Verified on the current branch.',
                    'closed: 2:1 wrong: test tests/test_handed_defect.py passed: No crash.',
                    'closed: 2:1 wrong: test _dev/explore/test_handed_defect.py failed: A crash.']:
        rejected = V.parse_report(('verdict: ok\n' + invalid).encode(), {'2:1'})
        assert not rejected['closed_items'] and rejected['rejected_closures'] == [2], 'a lost closure is visible'
    dashed = V.parse_report(('verdict: ok\n- closed: 2:1 ' + disposition + ': ' + reason + '\n').encode(), {'2:1'})
    assert dashed['closed_items'] == [closure] and not dashed['rejected_closures']
    with pytest.raises(V.Malformed, match='same root left_behind'):
        V.parse_report(report + (closed_text + ' same_theme_as: 2:1 left_behind\n').encode(), {'2:1'})

    docs = tmp_path / 'docs'
    docs.mkdir()
    (docs / 'TODO.jsonl').write_text(json.dumps(dict(id='row', decision='unit', status='open')) + '\n')
    (docs / 'decisions/units').mkdir(parents=True)
    (docs / 'decisions/units/unit.md').write_text('Approved assignment')
    args = SimpleNamespace(worktree=str(tmp_path), row='row', unit='unit', round_dir=str(tmp_path))
    record = dict(round=3, roles=['reviewer'], stage='review_summary', writer={}, reviewer={'report': 'report'},
                  paths=dict(directory=str(tmp_path), ledger=str(tmp_path / 'ledger.json'),
                             task=str(tmp_path / 'task.txt')))
    def child(script, *opts):
        if script == 'review_summary.py':
            return V.parse_report(report, {row['id'] for row in V.load_prior(opts[-1])})
        assert script == 'cleanup.py'
        return {}
    monkeypatch.setattr(ROUND, 'call', child)
    def outside(args, record, save):
        record.update(judged_commit='same', clean=True,
                      outside=dict(complete=True, findings=[], commit='same'))
    monkeypatch.setattr(ROUND, 'outside_check', outside)
    monkeypatch.setattr(ROUND, 'acceptance', lambda args, record, save: record.update(
        acceptance=dict(passed=True, commit='same', failed=[])))
    saved = tmp_path / 'record.json'
    ROUND.run(args, previous, record, lambda: R.atomic_json(saved, record), resume=True)
    completed = R.read_json(saved)
    assert completed['closed_items'] == [closure] and completed['done']
    history = previous + [completed]
    next_record = dict(round=4)
    task = ROUND.task_text(args, history, next_record)
    assert closed_text not in task and open_text in task
    assert not ROUND.handed_items(history, next_record)
    brief = C.compose_reviewer_brief(str(tmp_path / 'next.md'), task, 'base', 'branch',
                                    prior_findings=ROUND.prior_findings(history), fixing=True)
    assert closed_text not in brief and 'closed: <id>' in brief
    assert 'Never drop a finding' not in brief

    # A claimed closure cannot suppress an acceptance test that still fails.
    previous[1]['open_items'][0].update(source='acceptance', test='test_still_fails')
    completed.update(acceptance=dict(passed=False, commit='same', failed=['test_still_fails']))
    ROUND.judge(args, previous, completed)
    assert completed['open_items'][0]['label'] == 'left_behind'
    assert '3:1' in {row['id'] for row in ROUND.prior_findings(previous + [completed])}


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


def test_a_worker_stopped_by_an_api_error_is_an_outage_not_a_stall(monkeypatch, tmp_path):
    """Owner 2026-11-04: 「このfailuresakini対応して」 (f-ah-20261104-170546): a worker idle at its
    prompt after an API error ends its wait as an outage, so the round retries without spending."""
    monkeypatch.setattr(F, "infrastructure", lambda: None)
    screens = {'stopped': "> Read the file brief.txt\n\u23fa API Error: Can't reach the API server (ENOTFOUND)\n"
                          "\u2500\u2500\u2500\n>\n",
               'quiet': "> Read the file brief.txt\n\u23fa I have read the brief.\n\u2500\u2500\u2500\n>\n"}
    entries = {name: worker(tmp_path, name) for name in screens}

    def boundary(argv, timeout):
        name = next(n for n, e in entries.items() if e['pane_id'] in argv)
        if argv[:2] == ['agent', 'get']:
            return agent(entries[name], 'idle')
        assert argv[:2] == ['pane', 'read'], argv
        return {'exit': 0, 'json': {'result': {'read': {'text': screens[name]}}}}
    monkeypatch.setattr(C, 'run_herdr', boundary)
    ledger = {'run_id': 'guard-run', 'created': list(entries.values())}
    state, events = A.scan(ledger, R.initial_state('guard-run'), 0, screens=str(tmp_path / 'screens'))
    kinds = {e['worker']: e['kind'] for e in events}
    assert kinds == {'stopped': 'died', 'quiet': 'stalled_suspect'}, events
    died = next(e for e in events if e['worker'] == 'stopped')
    assert F.policy(died['payload']['failure_event']) == 'infrastructure_hold'
    assert 'ENOTFOUND' in Path(died['payload']['screen']).read_text()
    assert state['workers']['stopped-attempt']['terminal'] == 'died'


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


def test_even_outside_check_resumes_without_shell_and_supplies_whole_material(monkeypatch, tmp_path):
    """inv-outside-codex4: even checks use one shell-free thread and commit material."""
    assert [O.client_for(n) for n in (1, 2, 3, 4)] == ['opus', 'codex', 'opus', 'codex']
    repo = tmp_path / 'repo'
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=repo, text=True).strip()

    git('init', '-q')
    (repo / 'docs/specs').mkdir(parents=True)
    (repo / 'docs/specs/check.md').write_text('# Check\nSPEC-MARK\n')
    (repo / 'docs/TODO.jsonl').write_text(json.dumps({'id': 'row', 'spec': 'docs/specs/check.md'}) + '\n')
    (repo / 'z').mkdir()
    (repo / 'z/n.txt').write_text('GLOB-BODY\n')
    (repo / 'r').mkdir()
    body = 'COMPLETE-FILE\n' + 'x' * 10000 + '\nFILE-END\n'
    (repo / 'r/w.txt').write_text(body)
    (repo / 'a').write_text('before\n')
    git('add', '.')
    git('-c', 'user.name=Guard', '-c', 'user.email=guard@users.noreply.github.com', 'commit', '-qm', 'fixture')
    base = git('rev-parse', 'HEAD')
    (repo / 'a').write_text('after\n')
    git('add', '.')
    git('-c', 'user.name=Guard', '-c', 'user.email=guard@users.noreply.github.com', 'commit', '-qm', 'change')
    commit = git('rev-parse', 'HEAD')
    # A live checkout edit must not replace the requested commit's text.
    (repo / 'r/w.txt').write_text('WRONG-WORKTREE\n')
    out = tmp_path / 'outside'
    out.mkdir()
    calls = []
    prompts = []

    def runner(argv, *, cwd, env, timeout, input):
        calls.append(argv)
        prompts.append(input.decode('utf-8'))
        assert Path(cwd).name == 'codex-work' and not list(Path(cwd).iterdir())
        reply = {'complete': len(calls) > 1, 'findings': [],
                 'need': [] if len(calls) > 1 else ['z/*.txt', 'r/w.txt']}
        Path(argv[argv.index('-o') + 1]).write_text(json.dumps(reply))
        stream = [{'type': 'thread.started', 'thread_id': 'guard-thread'},
                  {'type': 'turn.completed', 'usage': {}}]
        return 0, '\n'.join(json.dumps(event) for event in stream), ''

    monkeypatch.setattr(O.cx, 'check_version', lambda *a: None)
    monkeypatch.setattr(O.cx, '_subprocess_runner', runner)
    args = SimpleNamespace(worktree=repo, base=base, commit=commit, row='row', unit='', timeout_ms=10000)
    header, files, summary = O.material_sections(repo, base, commit, 'row', '')
    result = {}
    O.rally('codex', args, header, files, summary, out, result)
    assert len(calls) == 2 and calls[1][1:4] == ['exec', 'resume', 'guard-thread']
    for argv in calls:
        for required in (O.cx.NO_SHELL_ARGS, O.cx.READ_ONLY_NETWORK_ARGS):
            assert any(argv[i:i + len(required)] == list(required) for i in range(len(argv)))
    assert all(argv[-1] == '-' for argv in calls)
    assert 'SPEC-MARK' in prompts[0] and 'COMPLETE-FILE' not in prompts[0]
    assert body in prompts[1] and 'WRONG-WORKTREE' not in prompts[1]
    assert 'z/n.txt' in prompts[1] and 'GLOB-BODY' not in prompts[1]
    assert result['findings'] == []
    with pytest.raises(O.Incomplete, match='repeated request'):
        O.requested_sections(repo, commit, ['z/*.txt'], {'z/*.txt'})
    unmatched = O.requested_sections(repo, commit, ['z/no?.txt'], set())
    assert 'No tracked paths match.' in unmatched[0][1] and unmatched[0][2] is False


@pytest.mark.parametrize('event_type,failed', [('item.started', False), ('item.completed', False),
                                              ('item.completed', True)])
def test_codex_outside_check_rejects_command_items_even_on_failed_turns(monkeypatch, tmp_path, event_type, failed):
    """inv-outside-codex4: any command_execution item makes the check incomplete."""
    item = {'type': 'command_execution', 'command': 'ls', 'id': 'forbidden-command'}
    run = O.cx.Run(stdout=json.dumps({'type': event_type, 'item': item}),
                   thread_id='guard-thread', payload={'complete': True, 'findings': [], 'need': []})

    def execute(*args, **kwargs):
        if failed:
            raise O.cx.CodexOpsError('exit', 'fixture failure', run)
        return run

    monkeypatch.setattr(O.cx, 'run_exec', execute)
    with pytest.raises(O.Incomplete, match='command_execution.*forbidden-command'):
        O.ask_codex('fixture', 10, tmp_path, {'directory': str(tmp_path)})
    assert (tmp_path / 'stdout.txt').read_text() == run.stdout


def test_codex_conversation_fits_the_files_it_ran_out_on():
    # f-ah-20261027-023044: lanes 034711-2 and 160338-1 ended outside_incomplete; the
    # 100 KB budget sized for ChatGPT's paste could not hold round.py beside the first message.
    root = Path(__file__).resolve().parents[4]
    files = ['skills/herdr-ops/scripts/round.py', 'harness/farm/controller.py',
             'skills/herdr-ops/scripts/_worker_failure.py', 'skills/herdr-ops/scripts/_run_state.py']
    material = sum((root / f).stat().st_size for f in files)
    assert O.FIRST_MESSAGE_TARGET_BYTES + material <= O.CONVERSATION_BUDGET_BYTES


@pytest.mark.parametrize('first, second, rounds, findings', [
    ([], [], [3, 4], []),
    (['- [minor] a.py:1 Opus finding.'], None, [3], ['- [minor] a.py:1 Opus finding.']),
    ([], ['- [minor] a.py:2 Codex finding.'], [3, 4], ['- [minor] a.py:2 Codex finding.']),
])
def test_a_round_is_clean_only_when_both_outside_families_found_nothing(monkeypatch, tmp_path, first, second,
                                                                         rounds, findings):
    # d-ah-20261028-211649: a clean check is repeated on the same commit by the other family.
    asked = []
    def child(script, *opts):
        assert script == 'outside_check.py'
        loop = int(opts[opts.index('--round') + 1])
        asked.append(loop)
        return dict(complete=True, commit='same', client=O.client_for(loop),
                    findings=first if len(asked) == 1 else second)
    monkeypatch.setattr(ROUND, 'call', child)
    monkeypatch.setattr(ROUND, 'head_of', lambda worktree: 'same')
    monkeypatch.setattr(ROUND, 'judged_base', lambda worktree, base: 'base')
    monkeypatch.setattr(ROUND.W, 'git', lambda *a, **k: SimpleNamespace(stdout='', returncode=0))
    args = SimpleNamespace(worktree=str(tmp_path), base='base', row='row', unit='', outside_timeout_ms=1000)
    record = dict(round=3, paths=dict(directory=str(tmp_path)))
    ROUND.outside_check(args, record, lambda: None)
    assert asked == rounds
    assert record['outside']['findings'] == findings and record['outside']['complete'] is True
    assert record['outside']['clients'] == [O.client_for(r) for r in rounds]
    # A --retry after the first clean check resumes at the confirming check only.
    if rounds == [3, 4]:
        asked.clear()
        record['outside_checks'] = record['outside_checks'][:1]
        ROUND.outside_check(args, record, lambda: None)
        assert asked == [4]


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
