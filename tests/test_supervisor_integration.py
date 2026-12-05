"""Real resident subprocesses; local stand-ins perform no model calls."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from git_fixtures import configure, reached_without_mark, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S


def eventually(function, timeout=12):
    until = time.monotonic() + timeout
    last = None
    while time.monotonic() < until:
        try:
            last = function()
            if last:
                return last
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.05)
    raise AssertionError(f'condition did not become true: {last}')


def environment(tmp_path):
    directory = tmp_path / 'state'
    repo = tmp_path / 'repo'
    # The queue as record files (local-main-pr-only item 2).
    (repo / 'docs/rows').mkdir(parents=True)
    (repo / 'docs/human-input/items').mkdir(parents=True)
    facts = tmp_path / 'facts.json'
    table = S.process_table()
    facts.write_text(json.dumps([dict(runtime='codex', native='fixture', agent='fixture-agent', pane='pane-1',
        pid=os.getpid(), start=table[os.getpid()]['start'], ready=True, status='idle')]))
    calls = tmp_path / 'calls.jsonl'
    fake = tmp_path / 'parts.py'
    fake.write_text('''import json, sys, time
from pathlib import Path
mode, facts, calls = sys.argv[1:]
data = json.load(sys.stdin)
if mode == 'snapshot':
    print(Path(facts).read_text())
elif mode == 'usage':
    print(json.dumps(dict(runtime='codex', windows=[])))
else:
    with Path(calls).open('a') as stream:
        stream.write(json.dumps(data) + '\\n')
    if data.get('native') == 'slow':
        time.sleep(20)
    print(json.dumps(dict(result='submitted', accepted=True)))
''')
    argv = lambda mode: [sys.executable, str(fake), mode, str(facts), str(calls)]
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(dict(queues=[str(repo)],
        settings=dict(reconcile_seconds=.3, herdr_seconds=.2),
        herdr_argv=argv('snapshot'), usage_argv={'codex': argv('usage')},
        wake_argv={'codex': argv('wake'), 'unsupported': argv('wake')})))
    return directory, repo, facts, calls, config


@contextmanager
def daemon(directory, config, tmp_path):
    log = (tmp_path / ('resident-' + str(time.time_ns()) + '.log')).open('w')
    # The resident is the Supervisor, whose environment lacks the mark.
    isolated = {k: v for k, v in unmarked().items() if k != 'HERDR_SOCKET_PATH'}
    isolated['AGENT_HARNESS_INFRA_STATE_DIR'] = str(tmp_path / 'infrastructure')
    process = subprocess.Popen([sys.executable, str(ROOT / 'harness/supervisor/supervisor.py'),
        '--state-dir', str(directory), 'serve', '--config', str(config)], stdout=log, stderr=log, env=isolated)
    try:
        eventually(lambda: S.rpc({'op': 'identity'}, directory))
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=8)
        log.close()


def request(repo, identity, native='fixture'):
    # One new item file, as every writer adds it; pending follows from no answer.
    items = repo / 'docs/human-input/items'
    (items / f'20260101-{len(list(items.iterdir())):06d}.json').write_text(json.dumps(dict(
        id=identity, type='ESCALATION', runtime='codex', session=native,
        rows=['row'], recipient='owner', decision='Please inspect this request')))
    return str(repo) + '#' + identity


def worker(directory, native='fixture', pane='pane-1'):
    S.rpc(dict(op='work', record=dict(id='worker-' + native, kind='worker', runtime='codex',
        pane_id=pane, codex_thread=native, name='named-worker', role='writer', round=1, loop_round=3,
        row='row', lane='test-lane', origin='codex:fixture', started_by='codex:fixture')), directory)


def test_resident_detects_file_changes_dispatches_and_recovers_unknown_attempt(tmp_path):
    directory, repo, facts, calls, config = environment(tmp_path)
    settings = json.loads(config.read_text())
    settings['file_notifications'] = False  # Deliberately drop every file notification.
    config.write_text(json.dumps(settings))
    # A request written before the start is read at the start (supervisor-stall item 6).
    key = request(repo, 'A')
    with daemon(directory, config, tmp_path) as process:
        worker(directory)
        eventually(lambda: calls.exists() and calls.read_text())
        state = S.rpc(dict(op='audit'), directory)['state']
        assert key in state['notices'] and process.poll() is None
        assert S.audit(directory)['answering'], 'audit of a running Supervisor answers live'
        assert any(a['notice'] == key for a in state['attempts'].values())
        # A file change whose notification is dropped is not found by the
        # file-read interval, but by the next backup from its repository.
        key_b = request(repo, 'B')
        time.sleep(1)  # Over three file-read intervals.
        assert key_b not in S.rpc(dict(op='audit'), directory)['state']['notices']
        S.rpc(dict(op='backup', repository=str(repo), event_id='owner-prompt'), directory)
        eventually(lambda: key_b in S.rpc(dict(op='audit'), directory)['state']['notices'])
        start = state['starts'][-1]['generation']
        before = {i: a.get('result') for i, a in S.rpc(dict(op='audit'), directory)['state']['attempts'].items()}
        process.kill()
        process.wait(timeout=5)
    with daemon(directory, config, tmp_path):
        state = eventually(lambda: S.rpc(dict(op='audit'), directory)['state'])
        assert state['starts'][-1]['generation'] != start
        assert key in state['notices'] and key_b in state['notices']
        # Every attempt in progress is kept: an answered send keeps its result
        # and only one cut short before its part answered is outcome_unknown.
        assert set(before) <= set(state['attempts'])
        for i, result in before.items():
            assert state['attempts'][i]['result'] == (result or 'outcome_unknown')
        assert not any(d['confirmed'] for d in state['deliveries'].values())
    stopped = S.audit(directory)
    assert stopped['status'] == 'stopped' and stopped['state_as_last_stored']


def test_resident_immediate_content_event_precedes_reconciliation(tmp_path):
    if not hasattr(S.select, 'kqueue'):
        pytest.skip('immediate vnode notification check requires macOS')
    directory, repo, facts, calls, config = environment(tmp_path)
    settings = json.loads(config.read_text())
    settings['settings']['reconcile_seconds'] = 30
    config.write_text(json.dumps(settings))
    with daemon(directory, config, tmp_path):
        worker(directory)
        time.sleep(.6)  # Allow the initial worker registration and watch to finish.
        request(repo, 'immediate')
        # Well inside the 30 s reconciliation, so only the content event can
        # explain it; each stand-in part is a fresh interpreter under load.
        eventually(lambda: calls.exists() and 'immediate' in calls.read_text(), timeout=10)


def test_slow_send_does_not_block_other_queue_detection_or_audit(tmp_path):
    directory, repo, facts, calls, config = environment(tmp_path)
    observations = json.loads(facts.read_text())
    # Distinct real processes give distinct runtime bindings, without starting an AI.
    sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(40)'])
    try:
        table = eventually(lambda: S.process_table().get(sleeper.pid))
        observations.append(dict(runtime='codex', native='slow', agent='slow-agent', pane='pane-2',
            pid=sleeper.pid, start=table['start'], ready=True, status='idle'))
        facts.write_text(json.dumps(observations))
        with daemon(directory, config, tmp_path):
            worker(directory, 'slow', 'pane-2')
            request(repo, 'slow-A', 'slow')
            eventually(lambda: calls.exists() and 'slow-A' in calls.read_text())
            key = request(repo, 'fast-B')
            worker(directory)
            before = time.monotonic()
            eventually(lambda: key in S.rpc(dict(op='audit'), directory)['state']['notices'])
            eventually(lambda: 'fast-B' in calls.read_text())
            assert time.monotonic() - before < 10
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=5)


def test_live_ipc_show_and_whoami_authenticate_the_kernel_peer(tmp_path, monkeypatch):
    directory, repo, facts, calls, config = environment(tmp_path)
    with daemon(directory, config, tmp_path):
        worker(directory)
        key = request(repo, 'A')
        eventually(lambda: calls.exists() and calls.read_text())
        monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', 'forged')
        result = subprocess.run([sys.executable, str(ROOT / 'harness/supervisor/supervisor.py'),
            '--state-dir', str(directory), 'whoami'], capture_output=True, text=True)
        assert result.returncode == 0 and 'codex:fixture' in result.stdout and 'forged' not in result.stdout
        shown = S.rpc(dict(op='show', key=key, pid=999, session='forged', parents=[]), directory)
        assert 'Please inspect this request' in shown['text']
        state = S.rpc(dict(op='audit'), directory)['state']
        assert any(d['confirmed'] for d in state['deliveries'].values())
        assert state['show_uses'][-1]['session'] == 'codex:fixture'


def git(root, *args):
    subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True, text=True, env=unmarked())


def seeded_repo(tmp_path, files):
    root = tmp_path / 'project'
    root.mkdir()
    git(root, 'init', '-qb', 'main')
    git(root, 'config', 'user.name', 'Fixture')
    git(root, 'config', 'user.email', 'fixture@example.invalid')
    configure(root)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    git(root, 'add', '.')
    git(root, 'commit', '-qm', 'Seed fixture', '--allow-empty')
    return root


def test_open_session_records_opener_and_incomplete_launch_without_guessing(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import open_session as O
    directory, repo, facts, calls, config = environment(tmp_path)
    root = seeded_repo(tmp_path, {})
    fake = tmp_path / 'herdr'
    fake.write_text('#!' + sys.executable + '''
import json
print(json.dumps(dict(result=dict(tab=dict(tab_id='tab-new'), root_pane=dict(pane_id='pane-new')))))
''')
    fake.chmod(0o755)
    monkeypatch.setenv('HERDR_BIN_PATH', str(fake))
    monkeypatch.setenv('AGENT_SUPERVISOR_STATE_DIR', str(directory))
    with daemon(directory, config, tmp_path):
        reached_without_mark(monkeypatch)  # open_session.py removes the mark as it starts.
        opened = O.open_session(root, 'new-fixture', 'owner role')
        assert opened['opened']
        state = S.rpc(dict(op='audit'), directory)['state']
        launch = next(iter(state['launches'].values()))
        assert launch['opener'] == 'codex:fixture' and launch['pane'] == 'pane-new'
        assert not launch.get('session')
        assert 'codex:fixture' in state['sessions'] and len(state['sessions']) == 1


def test_a_stop_while_a_request_waits_for_a_hung_first_list_read_ends_at_once(tmp_path):
    """The shutdown waited for the request's connection before it ended the job the request waits for."""
    directory, _, _, _, config = environment(tmp_path)
    started = tmp_path / 'started'
    hang = [sys.executable, '-c', f'import pathlib, time; pathlib.Path({str(started)!r}).touch(); time.sleep(60)']
    config.write_text(json.dumps(dict(json.loads(config.read_text()), model_job=dict(claude_version=hang))))
    with daemon(directory, config, tmp_path) as process:
        eventually(started.exists)
        with pytest.raises(OSError):
            S.rpc({'op': 'model_lists'}, directory, timeout=1)
        process.terminate()
        try:
            code = process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            code = 'still running after 8 s'
        assert code == 0
