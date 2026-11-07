"""Guards for the owner's status-view guarantees (docs/specs/status-view.md)."""
import contextlib
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)


def put(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data))
    return target


def lines(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(''.join(json.dumps(row) + '\n' for row in data))
    return target


@pytest.fixture
def view():
    spec = importlib.util.spec_from_file_location('status_view', ROOT / 'scripts/status_view.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', 'mine')
    monkeypatch.setenv('HERDR_OPS_RUNS_ROOT', str(tmp_path / 'workers'))
    monkeypatch.setenv('AGENT_HARNESS_INFRA_STATE_DIR', str(tmp_path / 'monitor'))
    lines(tmp_path, 'docs/TODO.jsonl', [])
    lines(tmp_path, 'docs/human-input.jsonl', [])
    lines(tmp_path, 'contracts/lanes.jsonl', [])
    lines(tmp_path, 'monitor/history.jsonl', [])
    (tmp_path / '_dev/farm/controller').mkdir(parents=True)
    (tmp_path / '_dev/explore').mkdir(parents=True)
    (tmp_path / 'workers').mkdir()
    return tmp_path


def request(identity='question', **extra):
    return dict(id=identity, type='ESCALATION', recipient='session', status='pending',
                rows=['row'], lane='123456-1', created_at='2020-01-01T00:00:00+00:00',
                evidence={'record': '_dev/farm/rounds/123456-1/round-1.json'}, **extra)


def lane(repo, name='123456-1', **extra):
    state = dict(row='row', state='waiting', input='question',
                 round_dir=f'_dev/farm/rounds/{name}')
    state.update(extra)
    put(repo, f'_dev/farm/controller/{name}.json', state)
    return state


def test_four_sections_investigations_workers_and_latest_round(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open'},
                                  {'id': 'adopted', 'status': 'open', 'spec': 'docs/specs/adopted.md'}])
    a = request('landing'); a.update(type='LANDING', recipient='owner')
    b = request('owner'); b.update(recipient='owner')
    lines(repo, 'docs/human-input.jsonl', [a, b, request()])
    lane(repo, state='running')
    first = put(repo, '_dev/farm/rounds/123456-1/round-1.json', {'round': 1})
    latest = put(repo, '_dev/farm/rounds/123456-1/round-10.json', {'round': 10})
    os.utime(first, (1800000000, 1800000000))
    os.utime(latest, (1700000000, 1700000000))
    lane(repo, '654321-1', row='starting', state='starting')
    lane(repo, '654322-1', row='landing', state='landing')
    for name, state, questions in [('questions', 'completed', 2), ('adopted', 'completed', 0),
                                    ('active', 'running', 0), ('failed', 'failed', 2)]:
        put(repo, f'_dev/explore/{name}/status.json', {'state': state, 'round': 2, 'owner_questions': questions})
    put(repo, 'workers/run/ledger.json', {'created': [{'name': 'writer', 'spawn_state': 'running',
        'attempt_id': 'a', 'report': 'report.md'}]})
    put(repo, 'workers/run/wait-state.json', {'workers': {'a': {'terminal': 'completed'}}})
    result = view.collect(repo, now=NOW)
    assert list(result['sections']) == ['waiting_owner', 'waiting_main', 'moving', 'stopped']
    assert {r['id'] for r in result['sections']['waiting_owner']['requests']} == {'owner', 'landing'}
    assert result['sections']['waiting_main']['requests'][0]['lane'] == '123456-1'
    inv = result['sections']['waiting_owner']['investigations']
    assert {i['name']: i['waits_for'] for i in inv} == {'questions': ['owner-questions', 'adopt']}
    moving = result['sections']['moving']
    assert moving['lanes'][0]['round'] == 10
    assert datetime.fromisoformat(moving['lanes'][0]['last_moved_at']).timestamp() == 1700000000
    assert moving['lanes'][1]['last_moved_at'] is None
    assert moving['investigations'][0]['name'] == 'active'
    assert moving['workers'][0]['state'] == 'completed'
    text = view.render(result)
    assert [text.index(s) for s in ['Waiting for the owner', 'Waiting for main', 'Moving', 'Stopped']] == sorted(
        text.index(s) for s in ['Waiting for the owner', 'Waiting for main', 'Moving', 'Stopped'])


@pytest.mark.parametrize('change,expected', [
    ('unchanged', []), ('later-round', ['lane-advanced']), ('other-input', ['lane-advanced']),
    ('closed', ['lane-closed']), ('registry-closed', ['lane-closed']),
    ('later-lane', ['lane-recreated']), ('continuation', ['lane-recreated']), ('done', ['row-done'])])
def test_stale_state_reasons_and_counts_without_closing(view, repo, change, expected):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'done' if change == 'done' else 'open'}])
    original = lines(repo, 'docs/human-input.jsonl', [request()]).read_bytes()
    state = lane(repo)
    put(repo, '_dev/farm/rounds/123456-1/round-1.json', {'round': 1})
    if change == 'later-round':
        put(repo, '_dev/farm/rounds/123456-1/round-2.json', {'round': 2})
    if change == 'other-input': state['input'] = 'new'
    if change == 'closed': state['state'] = 'closed'
    if change == 'registry-closed': lines(repo, 'contracts/lanes.jsonl', [{'lane': '123456-1', 'closed_at': 'today'}])
    if change == 'later-lane': lane(repo, '123456-2')
    if change == 'continuation': state['round_dir'] += '-c1'
    put(repo, '_dev/farm/controller/123456-1.json', state)
    section = view.collect(repo, now=NOW)['sections']['waiting_main']
    assert section['requests'][0]['stale_reasons'] == expected
    assert section['stale_counts'] == {reason: 1 for reason in expected}
    assert section['requests'][0]['waited_seconds'] > 86400
    assert (repo / 'docs/human-input.jsonl').read_bytes() == original


def test_all_reasons_owner_marks_and_other_session_privacy(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'done', 'session': 'other'}])
    item = request(session='other'); item.update(recipient='owner', decision='PRIVATE')
    lines(repo, 'docs/human-input.jsonl', [item])
    lane(repo, state='closed', input=None)
    lane(repo, '123456-2', state='running')
    put(repo, 'workers/run/ledger.json', {'session': 'other', 'created': [
        {'name': 'peer', 'spawn_state': 'running', 'cwd': 'PRIVATE'}]})
    result = view.collect(repo, now=NOW)
    peer = result['other_sessions']['other']
    assert peer['pending_requests'] == 1
    assert peer['stale_counts'] == {r: 1 for r in ['lane-advanced', 'lane-closed', 'lane-recreated', 'row-done']}
    assert peer['workers'] == [{'name': 'peer', 'state': 'running'}]
    assert result['sections']['moving']['lanes'] == []
    assert 'PRIVATE' not in json.dumps(result)
    item['session'] = 'mine'
    lines(repo, 'docs/human-input.jsonl', [item])
    assert len(view.collect(repo, now=NOW)['sections']['waiting_owner']['requests'][0]['stale_reasons']) == 4


def test_non_escalation_stale_reasons(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'dropped'}])
    items = [dict(request(str(n)), type='LANDING', recipient='owner') for n in range(3)]
    lines(repo, 'docs/human-input.jsonl', items)
    section = view.collect(repo, now=NOW)['sections']['waiting_owner']
    assert section['stale_counts'] == {'all rows are done or dropped': 3, 'overlaps pending input(s)': 2}
    assert section['requests'][2]['stale_reasons'][1] == 'overlaps pending input(s): 0, 1'
    assert section['requests'][1]['stale_reasons'][1] == 'overlaps pending input(s): 0'


def test_wait_created_commit_and_unknown(view, repo):
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    legacy = request('legacy'); legacy.pop('created_at')
    lines(repo, 'docs/human-input.jsonl', [legacy])
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
    env = {**os.environ, 'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
           'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid',
           'GIT_COMMITTER_DATE': '2026-11-06T12:00:00+00:00'}
    subprocess.run(['git', '-C', str(repo), '-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'fixture'], env=env, check=True)
    unknown = request('unknown'); unknown.pop('created_at')
    created = request('created'); created['created_at'] = '2026-11-07T11:00:00+00:00'
    lines(repo, 'docs/human-input.jsonl', [legacy, unknown, created])
    items = {r['id']: r for r in view.collect(repo, now=NOW)['sections']['waiting_main']['requests']}
    assert items['legacy']['waited_seconds'] == 86400
    assert items['legacy']['time_source'] == 'git-commit'
    assert items['created']['waited_seconds'] == 3600
    assert items['unknown']['waited_seconds'] is None


def test_stops_and_recorded_infrastructure_intervals(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'blocked', 'status': 'blocked', 'reason': 'x',
                                  'blocked_at': '2026-11-07T10:00:00+00:00'}])
    lane(repo, resume_kind='exhausted')
    p = put(repo, '_dev/farm/rounds/123456-1/round-1.json', {'round': 1, 'stop_state': 'exhausted'})
    os.utime(p, (NOW.timestamp() - 7200, NOW.timestamp() - 7200))
    lane(repo, '654321-1', state='blocked')
    lines(repo, 'monitor/history.jsonl', [
        {'kind': 'sleep', 'start': '2026-11-07T10:30:00+00:00', 'end': '2026-11-07T11:00:00+00:00'},
        {'kind': 'network', 'start': '2026-11-07T11:00:00+00:00', 'end': None},
        {'kind': 'sleep', 'start': '2026-11-06T10:30:00+00:00', 'end': '2026-11-06T11:00:00+00:00'}])
    stopped = view.collect(repo, now=NOW)['sections']['stopped']['items']
    assert {i['kind'] for i in stopped} == {'row', 'lane', 'round'}
    blocked = next(i for i in stopped if i.get('row') == 'blocked')
    assert [e['kind'] for e in blocked['infrastructure']] == ['sleep', 'network']
    assert next(i for i in stopped if i['kind'] == 'round')['stopped_at'] is not None


def test_supervisor_absent_stored_and_unreadable_and_bad_file(view, repo):
    assert view.collect(repo, now=NOW)['supervisor']['state'] == 'not-installed'
    path = repo / 'harness/supervisor/supervisor.py'
    path.parent.mkdir(parents=True)
    path.write_text('import json\nprint(json.dumps({"source": "stored", "running": False}))\n')
    assert view.collect(repo, now=NOW)['supervisor']['source'] == 'stored'
    path.write_text('raise SystemExit(2)\n')
    (repo / 'docs/human-input.jsonl').write_text('{broken\n' + json.dumps(request()) + '\n')
    (repo / 'docs/TODO.jsonl').unlink()
    result = view.collect(repo, now=NOW)
    assert result['supervisor']['state'] == 'unreadable'
    assert any(e['path'].endswith('docs/TODO.jsonl') for e in result['unreadable'])
    assert any(e['path'].endswith('docs/human-input.jsonl') for e in result['unreadable'])
    assert len(result['sections']['waiting_main']['requests']) == 1


def test_cli_changes_no_file(view, repo):
    script = repo / 'scripts/status_view.py'
    script.parent.mkdir()
    script.write_bytes((ROOT / 'scripts/status_view.py').read_bytes())
    def snapshot():
        return {str(p.relative_to(repo)): (p.read_bytes(), p.stat().st_mtime_ns) for p in repo.rglob('*') if p.is_file()}
    before = snapshot()
    run = subprocess.run([sys.executable, str(script), '--json'], cwd=repo, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert len(json.loads(run.stdout)['sections']) == 4
    assert snapshot() == before


def test_request_writers_new_retry_and_legacy(repo, monkeypatch):
    sys.path.insert(0, str(ROOT / 'scripts'))
    sys.path.insert(0, str(ROOT))
    import todo_v3 as v
    from harness.farm.controller import Controller
    rows = [{'id': 'row', 'status': 'open'}]
    lines(repo, 'docs/TODO.jsonl', rows)
    monkeypatch.setattr(v, 'queue_lock', lambda root: contextlib.nullcontext())
    monkeypatch.setattr(v, 'load', lambda root: (rows, None))
    monkeypatch.setattr(v, 'publish', lambda *args: None)
    monkeypatch.setattr(v, 'commit_paths', lambda *args: None)
    controller = Controller(repo)
    monkeypatch.setattr(controller, 'spec_blob', lambda row: '')
    for kind in ['LANDING', 'IRREVERSIBLE', 'RECURRENCE']:
        lines(repo, 'docs/human-input.jsonl', [])
        args = (repo, ['row'], kind, 'decision', 'recommendation', ['evidence'])
        new = v.register_input(*args)
        assert datetime.fromisoformat(new['created_at']).tzinfo is not None
        retry = v.register_input(*args)
        assert retry['id'] == new['id'] and retry['created_at'] == new['created_at']
        new.pop('created_at')
        lines(repo, 'docs/human-input.jsonl', [new])
        assert 'created_at' not in v.register_input(*args)
    lines(repo, 'docs/human-input.jsonl', [])
    new = controller.escalate('row', '123456-1', 'condition', 'decision', {})
    assert datetime.fromisoformat(new['created_at']).tzinfo is not None
    assert controller.escalate('row', '123456-1', 'condition', 'decision', {})['created_at'] == new['created_at']
    new.pop('created_at')
    lines(repo, 'docs/human-input.jsonl', [new])
    assert 'created_at' not in controller.escalate('row', '123456-1', 'condition', 'decision', {})


def test_actual_worker_lane_binding_and_saved_status(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open', 'session': 'other'}])
    lane(repo)
    put(repo, 'workers/run/ledger.json', {'created': [{'name': 'peer', 'spawn_state': 'running',
        'lane': {'name': '123456-1', 'repo': str(repo)}, 'report': str(repo / 'peer-report.md')}]})
    (repo / 'peer-report.md.status').write_text('activity: working\nblocked: PRIVATE\n')
    result = view.collect(repo, now=NOW)
    assert result['other_sessions']['other']['workers'] == [{'name': 'peer', 'state': 'blocked'}]
    assert 'PRIVATE' not in json.dumps(result)


def test_later_investigation_round_supersedes_completed(view, repo):
    put(repo, '_dev/explore/example/status.json', {'state': 'completed', 'round': 1, 'owner_questions': 3})
    (repo / '_dev/explore/example/round-2').mkdir()
    inv = view.collect(repo, now=NOW)['sections']['waiting_owner']['investigations']
    # The later round hides only the questions; /adopt still waits (Finished 2).
    assert [(i['name'], i['waits_for']) for i in inv] == [('example', ['adopt'])]
    lines(repo, 'docs/TODO.jsonl', [{'id': 'r', 'status': 'open', 'spec': 'docs/specs/example.md'}])
    assert view.collect(repo, now=NOW)['sections']['waiting_owner']['investigations'] == []


def test_exhausted_round_remains_visible_after_continuation(view, repo):
    lane(repo, state='running', round_dir='_dev/farm/rounds/123456-1-c1')
    put(repo, '_dev/farm/rounds/123456-1/round-3.json', {'round': 3, 'stop_state': 'exhausted'})
    put(repo, '_dev/farm/rounds/123456-1-c1/round-4.json', {'round': 4})
    result = view.collect(repo, now=NOW)
    assert result['sections']['moving']['lanes'][0]['round'] == 4
    assert result['sections']['stopped']['items'][0]['round'] == 3


def test_ledgers_nested_inside_a_run_are_not_workers(view, repo):
    # A run keeps its ledger in RUN/ (pending.py) or RUN/round-N/ (round.py);
    # copies in worker scratch or outside-check material are not workers.
    put(repo, 'workers/run/ledger.json', {'created': [{'name': 'real', 'spawn_state': 'running'}]})
    put(repo, 'workers/lane/round-1/ledger.json', {'created': [{'name': 'round', 'spawn_state': 'running'}]})
    put(repo, 'workers/run/round-1/w-x/scratch/pytest/test0/ledger.json',
        {'created': [{'name': 'fixture', 'spawn_state': 'running'}]})
    put(repo, '_dev/farm/rounds/123456-1/round-1/ledger.json',
        {'created': [{'name': 'farm', 'spawn_state': 'running'}]})
    put(repo, '_dev/farm/rounds/123456-1/round-1/outside-1/part-001/work/_dev/plan/g1/ledger.json',
        {'created': [{'name': 'copy', 'spawn_state': 'running'}]})
    names = sorted(w['name'] for w in view.collect(repo, now=NOW)['sections']['moving']['workers'])
    assert names == ['farm', 'real', 'round']


def test_closed_lane_rounds_are_not_stopped(view, repo):
    lane(repo, state='closed', round_dir='_dev/farm/rounds/123456-1-c1')
    put(repo, '_dev/farm/rounds/123456-1/round-3.json', {'round': 3, 'stop_state': 'exhausted'})
    put(repo, '_dev/farm/rounds/123456-1-c1/round-1.json', {'round': 1, 'stop_state': 'exhausted'})
    assert view.collect(repo, now=NOW)['sections']['stopped']['items'] == []


@pytest.mark.parametrize('status', [
    {'state': 'completed', 'round': 1, 'owner_questions': None},
    {'state': 'completed', 'round': None, 'owner_questions': 2},
])
def test_null_investigation_counts_are_unreadable_not_fatal(view, repo, status):
    put(repo, '_dev/explore/bad/status.json', status)
    put(repo, '_dev/explore/ok/status.json', {'state': 'running', 'round': 1})
    result = view.collect(repo, now=NOW)
    assert [i['name'] for i in result['sections']['moving']['investigations']] == ['ok']
    assert any(e['path'].endswith('bad/status.json') for e in result['unreadable'])


def test_null_evidence_does_not_stop_the_view(view, repo):
    lines(repo, 'docs/human-input.jsonl', [dict(request(), evidence=None)])
    assert [r['id'] for r in view.collect(repo, now=NOW)['sections']['waiting_main']['requests']] == ['question']


def test_line_separator_inside_a_string_keeps_the_record(view, repo):
    item = {'id': 'i1', 'type': 'ESCALATION', 'recipient': 'session', 'status': 'pending',
            'rows': [], 'lane': 'x-1', 'decision': 'a b c'}
    (repo / 'docs/human-input.jsonl').write_text(json.dumps(item, ensure_ascii=False) + '\n', encoding='utf-8')
    result = view.collect(repo, now=NOW)
    assert result['unreadable'] == []
    assert [r['id'] for r in result['sections']['waiting_main']['requests']] == ['i1']


def test_saved_worker_error_overrides_last_pane_status(view, repo):
    # wait_any.py scan stores WORKER_BLOCKED in error and leaves pane_status.
    put(repo, 'workers/run/ledger.json', {'created': [{'name': 'w', 'attempt_id': 'a', 'spawn_state': 'running'}]})
    put(repo, 'workers/run/wait-state.json', {'workers': {'a': {'pane_status': 'working', 'error': 'WORKER_BLOCKED'}}})
    assert [w['state'] for w in view.collect(repo, now=NOW)['sections']['moving']['workers']] == ['blocked']


def test_text_audit_drops_other_session_blocks(view, repo):
    lines(repo, 'docs/human-input.jsonl', [dict(request(), session='other')])
    path = repo / 'harness/supervisor/supervisor.py'
    path.parent.mkdir(parents=True)
    path.write_text("print('supervisor: running\\nsession other\\n  notice PRIVATE1\\n"
                    "session unseen\\n  lane PRIVATE2\\nsessions:\\n  peer: PRIVATE3\\n  mine: idle')\n")
    state = view.collect(repo, now=NOW)['supervisor']
    assert state['text'] == ['supervisor: running', 'sessions:', '  mine: idle']


def test_workers_found_under_owner_named_ledger_and_run_rounds(view, repo):
    # run-owner.json names a ledger of any --created-file name (_run_state.py),
    # and round.py --round-dir "$RUN/rounds" keeps one in RUN/rounds/round-N/.
    ledger = put(repo, 'workers/run/custom-run.json', {'run_id': 'r', 'created': [
        {'name': 'custom', 'spawn_state': 'running'}]})
    put(repo, 'workers/run/run-owner.json', {'run_id': 'r', 'created_file': str(ledger)})
    put(repo, 'workers/other/rounds/round-1/ledger.json', {'run_id': 's', 'created': [
        {'name': 'writer', 'spawn_state': 'running'}]})
    workers = view.collect(repo, now=NOW)['sections']['moving']['workers']
    assert sorted(w['name'] for w in workers) == ['custom', 'writer']


def test_worker_without_session_shows_only_name_and_state(view, repo):
    put(repo, 'workers/run/ledger.json', {'run_id': 'r', 'created': [
        {'name': 'loose', 'spawn_state': 'running', 'cwd': 'PRIVATE'}]})
    result = view.collect(repo, now=NOW)
    assert [w['name'] for w in result['sections']['moving']['workers']] == ['loose']
    assert 'PRIVATE' not in json.dumps(result)


def test_foreign_overlap_id_not_named(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'ready'}])
    theirs = dict(request('THEIRS'), type='LANDING', recipient='owner', session='other')
    mine = dict(request('mine-1'), type='LANDING', recipient='owner', session='mine')
    lines(repo, 'docs/human-input.jsonl', [theirs, mine])
    result = view.collect(repo, now=NOW)
    shown = result['sections']['waiting_owner']
    assert shown['requests'][0]['stale_reasons'] == ['overlaps pending input(s): 1 of another session']
    assert shown['stale_counts'] == {'overlaps pending input(s)': 1}
    assert 'THEIRS' not in json.dumps(result['sections']), 'another session request id was in the output'


def test_non_round_evidence_record_not_recreated(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open'}])
    item = request(); item['evidence'] = {'record': '_dev/farm/rounds/123456-1/round-1/r-x/report.md'}
    lines(repo, 'docs/human-input.jsonl', [item])
    lane(repo)
    put(repo, '_dev/farm/rounds/123456-1/round-1.json', {'round': 1})
    section = view.collect(repo, now=NOW)['sections']['waiting_main']
    assert section['requests'][0]['stale_reasons'] == []


def test_foreign_repo_lane_binding_not_ours(view, repo):
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open', 'session': 'mine'}])
    lane(repo, session='mine')
    put(repo, 'workers/run/ledger.json', {'created': [{'name': 'foreign', 'spawn_state': 'running',
        'cwd': 'PRIVATE', 'lane': {'name': '123456-1', 'repo': str(repo / 'elsewhere')}}]})
    result = view.collect(repo, now=NOW)
    assert result['sections']['moving']['workers'] == [
        {'name': 'foreign', 'state': 'running', 'source': 'stored', 'session': None}]
    assert 'PRIVATE' not in json.dumps(result)


def test_foreign_worker_status_path_not_exposed(view, repo):
    # Another session's or an unassigned worker shows only name and state
    # (4a), so its missing status file is not listed as unreadable.
    put(repo, 'workers/run/ledger.json', {'created': [
        {'name': 'peer', 'spawn_state': 'running', 'session': 'other', 'report': str(repo / 'PRIVATE/a.md')},
        {'name': 'loose', 'spawn_state': 'running', 'status_file': str(repo / 'PRIVATE/b.status')}]})
    result = view.collect(repo, now=NOW)
    assert result['other_sessions']['other']['workers'] == [{'name': 'peer', 'state': 'running'}]
    assert 'PRIVATE' not in json.dumps(result)


def test_foreign_lane_round_dir_not_exposed(view, repo):
    # Another session's lane feeds only its counts (4a), so its unreadable
    # or missing round directory is not listed as unreadable.
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open', 'session': 'other'}])
    asked = request()
    asked['evidence'] = {'record': '_dev/farm/rounds/PRIVATE-1/round-1.json'}
    lines(repo, 'docs/human-input.jsonl', [asked])
    lane(repo, round_dir='_dev/farm/rounds/PRIVATE-1')
    target = repo / '_dev/farm/rounds/PRIVATE-1/round-1.json'
    target.parent.mkdir(parents=True)
    target.write_text('{broken')
    result = view.collect(repo, now=NOW)
    assert result['other_sessions']['other']['pending_requests'] == 1
    assert 'PRIVATE' not in json.dumps(result)
    target.unlink()
    target.parent.rmdir()
    assert 'PRIVATE' not in json.dumps(view.collect(repo, now=NOW))


def test_foreign_unreadable_investigation_not_exposed(view, repo):
    # An unreadable investigation owned by another session through its row
    # feeds only that session's counts (4a), so its path is not listed.
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open', 'session': 'other',
                                    'spec': 'docs/specs/PRIVATE.md'}])
    target = repo / '_dev/explore/PRIVATE/status.json'
    target.parent.mkdir(parents=True)
    target.write_text('{broken')
    assert 'PRIVATE' not in json.dumps(view.collect(repo, now=NOW))
    lines(repo, 'docs/TODO.jsonl', [{'id': 'row', 'status': 'open', 'spec': 'docs/specs/PRIVATE.md'}])
    assert any('PRIVATE' in e['path'] for e in view.collect(repo, now=NOW)['unreadable'])
