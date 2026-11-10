"""Guards for the owner's status-view guarantees (docs/specs/status-view.md)."""
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)


def put(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data))
    return target


# The stores the view reads as one file per record (local-main-pr-only item 2).
STORES = {'docs/TODO.jsonl': 'docs/rows', 'docs/human-input.jsonl': 'docs/human-input/items',
          'contracts/lanes.jsonl': 'docs/lanes/opened'}


def lines(root, path, data):
    if path in STORES:
        target = root / STORES[path]
        target.mkdir(parents=True, exist_ok=True)
        for old in target.glob('*.json'):
            old.unlink()
        for number, row in enumerate(data):
            (target / f'20200101-{number:06d}.json').write_text(json.dumps(row, ensure_ascii=False))
        return target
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
    lines(repo, 'docs/human-input.jsonl', [item])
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
