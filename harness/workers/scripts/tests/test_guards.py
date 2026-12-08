"""Small guards for the approved reset guarantees, not legacy case preservation.

Oracles: test-reset-design.md §4 and evidence-driven-review-spec.md Part 2 Q2.
External process responses below are constructed boundary inputs, not captures.
"""
import contextlib
import io
import importlib
import json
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
import spawn
import smoke_live
import deliver
import wait_any as A
import cleanup
import wait_report as A_REPORT
import review_summary as V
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


CHOSEN = ['--model', 'claude-opus-5-5', '--effort', 'high']
ROLE_CHOICE = dict(provider='claude', model='claude-opus-5-5', effort='high')


@pytest.fixture(autouse=True)
def offered(monkeypatch):
    """No Supervisor answers here: every choice counts as offered."""
    monkeypatch.setattr(spawn.providers, 'require_offered', lambda role, choice: None)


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
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), *CHOSEN]
    code, value = invoke(spawn.main, args)
    assert code != 0 and value['error']['code'] == 'error'
    assert not C.load_ledger(str(path))['dispatches'], 'a definite refusal created no tab'
    answers['tab'] = (0, {'result': {'root_pane': {'pane_id': 'guard-pane'}, 'tab': {'tab_id': 'guard-tab'}}})
    code, value = invoke(spawn.main, args)
    assert code == 0 and value['result']['tab_id'] == 'guard-tab'

    answers['tab'] = 'timeout'
    timed = args + ['--attempt-number', '2']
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
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), *CHOSEN]
    code, value = invoke(spawn.main, args)
    assert code != 0 and value['error']['code'] == 'error'
    assert not C.load_ledger(str(path))['dispatches'], 'a herdr that could not run created no tab'
    answers['launch'] = True
    code, value = invoke(spawn.main, args)
    assert code == 0 and value['result']['tab_id'] == 'guard-tab'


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


def test_a_recorded_dispatch_on_a_cleaned_ledger_is_refused_as_the_cleaned_ledger(monkeypatch, tmp_path):
    """G2: a cleaned ledger refuses every spawn as report_in_use, as spawn.py's ERROR line says."""
    path = tmp_path / 'run' / 'ledger.json'

    class Interrupted(BaseException):
        pass

    def boundary(argv, timeout):
        if argv[:2] == ['tab', 'create']:
            raise Interrupted()
        raise AssertionError(argv)

    monkeypatch.setattr(C, '_herdr_process', boundary)
    args = ['--name', 'guard-worker', '--kind', 'claude', '--cwd', str(tmp_path), '--created-file', str(path), *CHOSEN]
    with pytest.raises(Interrupted):
        spawn.main(args)
    C.write_ledger(str(path), dict(C.load_ledger(str(path)), cleaned_at=C.now_iso()))
    code, value = invoke(spawn.main, args)
    assert (code, value['error']['code']) == (2, 'report_in_use'), value
    assert 'start a new run ledger' in value['error']['message']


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
                                      '--created-file', path, '--start-now', *CHOSEN])
    assert value['error']['code'] == 'timeout', value
    recorded = C.load_ledger(str(path))['created'][0]['attempt_id']
    assert value['error'].get('attempt_id') == recorded, 'the timeout envelope names the attempt cleanup.py takes'


def test_round_closes_the_reviewer_tab_before_the_common_check(monkeypatch, tmp_path):
    """f-ah-20261023-023714: a finished reviewer's tab stayed open through the hours-long check that followed."""
    monkeypatch.setattr(ROUND, 'task_text', lambda *a: 'Approved assignment')
    args = SimpleNamespace(worktree=str(tmp_path), row='row', round_dir=str(tmp_path))
    record = dict(round=1, loop_round=1, roles=['reviewer'], stage='review_summary', writer=dict(ROLE_CHOICE),
                  reviewer={**ROLE_CHOICE, 'report': 'report', 'attempt_id': 'reviewer-attempt'},
                  paths=dict(directory=str(tmp_path), ledger=str(tmp_path / 'ledger.json'),
                             task=str(tmp_path / 'task.txt')))
    calls = []
    def child(script, *opts):
        calls.append((script,) + tuple(str(o) for o in opts))
        if script == 'review_summary.py':
            return V.parse_report(b'Nothing was handed and nothing left to fix.\n')
        return {}
    monkeypatch.setattr(ROUND, 'call', child)
    def common_check(args, record, save):
        calls.append(('acceptance_run',))
        record.update(judged_commit='same', clean=True, acceptance=dict(passed=True, commit='same', failed=[]))
    monkeypatch.setattr(ROUND, 'acceptance', common_check)
    ROUND.run(args, [], record, lambda: None, resume=True)
    order = [c[0] for c in calls]
    close = calls.index(('cleanup.py', '--created-file', str(tmp_path / 'ledger.json'),
                         '--attempt-id', 'reviewer-attempt'))
    assert close < order.index('acceptance_run'), calls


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
    monkeypatch.setattr(ROUND, 'task_text', lambda *a: 'Approved assignment')
    for lane in ('docs-clear-1', 'docs-clear-ivy', 'docs-clear-1'):
        args = SimpleNamespace(worktree=str(tmp_path), row='row', round_dir=str(tmp_path),
                               lane=lane, timeout_ms=1000)
        record = dict(round=1, loop_round=1, roles=['writer'], stage='allocated', writer=dict(ROLE_CHOICE), reviewer={},
                      paths=dict(directory=str(tmp_path), ledger=str(tmp_path / 'ledger.json'),
                                 task=str(tmp_path / 'task.txt')))
        with pytest.raises(Spawned):
            ROUND.run(args, [], record, lambda: None, resume=False)
    assert len(set(names)) == 3, names


def test_deliver_confirms_a_done_agent_whose_state_moved_after_the_prompt(monkeypatch):
    """t-ah-20261110-160809: a fast turn went done -> done; herdr's state_change_seq moving proves the input was taken."""
    entry = dict(name='w', pane_id='w-pane', tab_id='w-tab', kind='claude')
    seq = [7]
    monkeypatch.setattr(C, 'run_herdr', lambda *args: agent(entry, 'done', state_change_seq=seq[0]))
    def send(*args):
        seq[0] += 1
        return {'exit': 0, 'json': {'result': {}}}
    monkeypatch.setattr(deliver, 'send_prompt', send)
    monkeypatch.setattr(deliver, 'wait_working', lambda *args: agent(entry, 'done', state_change_seq=seq[0]))
    code, value = invoke(deliver.main, ['--target', 'w', '--text', 'hello'])
    assert code == 0 and value['result']['confirmed_by'] == 'state_change', value
    assert value['result']['prompts'] == 1, 'a moved agent is never prompted twice'


def test_deliver_gives_a_done_agent_time_to_start(monkeypatch):
    """f-ah-20261204-132359: herdr's wait returns at once on the `done` shown before the prompt, so an agent
    already working on the text was reported as not having taken it."""
    entry = dict(name='w', pane_id='w-pane', tab_id='w-tab', kind='claude')
    sent, after = [], ['done', 'done', 'working']
    monkeypatch.setattr(C, 'run_herdr', lambda *args: agent(
        entry, after.pop(0) if sent and after else 'working' if sent else 'done', state_change_seq=7))
    monkeypatch.setattr(deliver, 'send_prompt', lambda *args: sent.append(1) or {'exit': 0, 'json': {'result': {}}})
    monkeypatch.setattr(deliver, 'wait_working', lambda *args: agent(entry, 'done', state_change_seq=7))
    code, value = invoke(deliver.main, ['--target', 'w', '--text', 'hello'])
    assert code == 0 and value['result']['prompts'] == 1, value


def test_cleanup_counts_the_tabs_of_a_closed_workspace_as_gone(monkeypatch, tmp_path):
    """A workspace herdr no longer has holds no tabs: its ledger's tabs are already gone, not a failure."""
    entry = worker(tmp_path, 'gone-workspace')
    path = tmp_path / 'ledger-gone-workspace.json'
    R.atomic_json(path, {'run_id': entry['run_id'], 'workspace': 'wGone', 'created': [entry]})
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: {
        'exit': 1, 'json': {'error': {'code': 'workspace_not_found', 'message': 'workspace wGone not found'}}})
    code, value = invoke(cleanup.main, ['--created-file', path])
    assert code == 0 and value['result']['already_gone'] == [entry['tab_id']], value


def test_a_later_text_to_a_submitted_launch_is_sent_once_the_launch_is_confirmed(monkeypatch, tmp_path):
    """t-ah-20261117-152522: a bare check's findings to an investigate agent whose launch
    stayed submitted exited 0 without being sent; only the launch's own brief is a rerun."""
    import _start as S
    monkeypatch.setattr(F, 'infrastructure', lambda: None)
    brief = 'the launch brief\n'
    entry = dict(worker(tmp_path, 'inv'), spawn_state='submitted', launch_line='launch-line',
                 launch_script=str(tmp_path / 'launch.sh'), brief_file=str(tmp_path / 'brief.txt'),
                 submitted_epoch=0, report_at_submit=None)
    Path(entry['brief_file']).write_text(brief)
    seen = {}
    monkeypatch.setattr(S, 'observe', lambda *a, **k: dict(seen))
    monkeypatch.setattr(C, 'run_herdr', lambda argv, timeout: agent(entry, 'idle', state_change_seq=3))
    sent = []
    monkeypatch.setattr(deliver, 'send_prompt', lambda target, text, *a: sent.append(text) or {'exit': 0, 'json': {'result': {}}})
    monkeypatch.setattr(deliver, 'wait_working', lambda *a: agent(entry, 'working'))

    def run(text, state):
        path = tmp_path / 'ledger.json'
        R.atomic_json(path, {'run_id': entry['run_id'], 'created': [entry]})
        seen.clear()
        seen.update({'state': state, 'confirmed_by': 'process_argv', 'start_pid': 1} if state == 'confirmed'
                    else {'state': state, 'call': {'exit': 1, 'json': {'error': {'code': 'agent_blocked'}}}})
        sent.clear()
        return invoke(deliver.main, ['--target', 'inv', '--created-file', path, '--text', text])

    code, value = run('[bare check] findings', 'confirmed')
    assert code == 0 and sent == ['[bare check] findings'], value
    assert value['result']['prompts'] == 1 and value['result']['prior_status'] == 'idle', value
    code, value = run(brief, 'confirmed')
    assert code == 0 and sent == [] and value['result']['confirmed_by'] == 'process_argv', \
        "the launch's own brief is never submitted again"
    code, value = run('[main session] hello', 'blocked')
    assert code != 0 and sent == [], 'an unconfirmed launch is refused with nothing sent'


@pytest.mark.parametrize('kind', ['claude', 'codex'])
def test_a_live_smoke_given_no_model_names_one_to_spawn(monkeypatch, tmp_path, kind):
    """The default smoke ended at spawn.py's choice_missing; a Codex one runs on the Codex client's pin."""
    monkeypatch.setenv('HERDR_OPS_LIVE', '1')
    monkeypatch.setattr(spawn.flags.codex_client, 'check_version', lambda *a, **k: '1.2.3')
    monkeypatch.setattr(spawn.providers, 'committed_choice', lambda role, root=None: dict(ROLE_CHOICE))
    asked = []
    monkeypatch.setattr(spawn.providers, 'require_offered', lambda role, choice: asked.append(choice))
    monkeypatch.setattr(C, '_herdr_process', lambda argv, timeout: subprocess.CompletedProcess(
        argv, 1, json.dumps({'error': {'code': 'workspace_not_found', 'message': 'no such workspace'}}), ''))
    refused = []

    def step(run_dir, script, args, record_as=None):
        if script != 'spawn':
            return dict(exit=0, stdout={'result': {}})
        code, value = invoke(spawn.main, args)
        refused.append(value['error']['code'])
        return dict(exit=code, stdout=value)
    monkeypatch.setattr(smoke_live, 'step', step)
    invoke(smoke_live.main, ['--out', tmp_path / 'out', '--runs', '1', '--kind', kind])
    assert refused == ['error'], 'spawn.py went on to its first herdr call'
    pin = spawn.flags.codex_client
    assert asked == [ROLE_CHOICE if kind == 'claude' else dict(provider='codex', model=pin.MODEL, effort=pin.TUI_EFFORT)]


def test_a_live_worker_that_stops_working_rests_and_is_never_ended(monkeypatch, tmp_path):
    """docs/specs/worker-alive.md items 1, 2 and 7: eight rounds ended a live worker as died, with no saved screen."""
    monkeypatch.setattr(F, 'infrastructure', lambda: None)
    entry = worker(tmp_path, 'resting')
    ledger = {'run_id': entry['run_id'], 'created': [entry]}
    status = ['idle']

    def herdr(argv, timeout):
        if argv[:2] == ['pane', 'read']:
            return {'exit': 0, 'json': {'error': {'code': 'unparseable'}}, 'stdout': 'the screen as printed\n'}
        return agent(entry, status[0])

    monkeypatch.setattr(C, 'run_herdr', herdr)
    state, ended = R.initial_state(entry['run_id']), []
    for status[0] in ('idle', 'done', 'blocked', 'unknown'):
        for _ in range(2):
            state, events = A.scan(ledger, state, 0, screens=str(tmp_path / 'screens'))
            ended += [e['kind'] for e in events if e['kind'] != 'resting']
    held = state['workers'][entry['attempt_id']]
    assert ended == [] and not held.get('terminal') and not state['open_questions'], (ended, held)
    assert Path(held['rest']['screen']).read_text() == 'the screen as printed\n'

