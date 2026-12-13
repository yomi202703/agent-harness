"""A test run and the four runners leave nothing running, however the command ends
(docs/specs/test-leftover.md Scope 1 to 4; f-ah-20261211-023547, f-ah-20261211-033501)."""
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import textwrap
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT / 'scripts', ROOT / 'harness/farm', ROOT / 'harness/workers/scripts'):
    sys.path.insert(0, str(directory))
import integrate
import lane_tests
import narrow_path
import run_marks
import todo_v3
from harness.supervisor import store
from run_guard import marked_environment, registry_names

TESTS = ROOT / 'tests'
# Every Python process a test below starts records its own pid and start time here, whatever starts it.
RECORDING = '''
import os
if os.environ.get('TEST_PROCESS_RECORD'):
    import psutil
    with open(os.environ['TEST_PROCESS_RECORD'], 'a') as stream:
        stream.write(f'{os.getpid()} {psutil.Process().create_time()!r}\\n')
'''


def recorded(path):
    lines = path.read_text().splitlines() if path.exists() else []
    return [(int(line.split()[0]), float(line.split()[1])) for line in lines]


def still_running(records):
    reader = run_marks.processes()
    found = [(reader.read(pid), start) for pid, start in records]
    return [now for now, start in found if now and now.start == start and not now.zombie]


def eventually(condition, seconds=60):
    until = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < until, 'the condition did not come true'
        time.sleep(0.1)


def scenario(tmp_path, body):
    """A test run of its own, guarded as the harness's test directories are."""
    directory = tmp_path / 'scenario'
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'conftest.py').write_text(
        f'import sys\nsys.path.insert(0, {str(TESTS)!r})\n'
        'from run_guard import private_machine, pytest_configure, pytest_sessionfinish\n')
    name = directory / 'test_scenario.py'
    name.write_text(f'import os, subprocess, sys, time\nfrom pathlib import Path\nsys.path.insert(0, {str(TESTS)!r})\n'
                    + textwrap.dedent(body))
    return [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '--rootdir', str(directory), str(name)]


@pytest.fixture
def recording(tmp_path):
    (tmp_path / 'record-hook').mkdir()
    (tmp_path / 'record-hook/sitecustomize.py').write_text(RECORDING)
    record = tmp_path / 'processes'
    environment = dict(os.environ, PYTHONPATH=str(tmp_path / 'record-hook'), TEST_PROCESS_RECORD=str(record))
    yield record, environment
    for process in still_running(recorded(record)):
        if process.pid != os.getpid():
            os.kill(process.pid, signal.SIGKILL)


SERVING = '''
from agent_host_fixtures import eventually, serving

def test_serves(tmp_path):
    with serving(tmp_path) as serve:
        agent = serve.start_agent('claude')
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 60)
        Path({ready!r}).write_text(str(os.getpid()))
        while {hang}:
            pass
'''


@pytest.mark.parametrize('end', ('finishes', 'runner stops it at its limit', 'its pytest process is killed'))
def test_a_run_with_a_supervisor_and_an_agent_host_leaves_none_of_them(tmp_path, recording, end):
    record, environment = recording
    ready = tmp_path / 'ready'
    command = scenario(tmp_path, SERVING.format(ready=str(ready), hang=end != 'finishes'))
    worktree = tmp_path / 'worktree'
    worktree.mkdir()
    subprocess.run(['git', 'init', '-q', str(worktree)], check=True)

    if end == 'finishes':
        done = subprocess.run(command, cwd=worktree, env=environment, capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stdout + done.stderr
    elif end == 'runner stops it at its limit':
        result = lane_tests.run_one(dict(id='one', ground='g', expected='e', command=shlex.join(command),
                                         limit_seconds=45), worktree, environment)
        assert not result['passed'] and 'time limit' in result['output'], result['output']
    else:
        with (tmp_path / 'killed.log').open('w') as log:
            run = subprocess.Popen(command, cwd=worktree, env=environment, stdout=log, stderr=log)
        eventually(ready.exists)
        run.kill()
        run.wait()
        assert still_running(recorded(record)), 'nothing was left to sweep'
        after = subprocess.run(scenario(tmp_path / 'next', 'def test_nothing():\n    pass\n'), env=environment,
                               capture_output=True, text=True, timeout=120)
        assert after.returncode == 0, after.stdout + after.stderr
        assert 'processes left by runs that are over' in after.stdout, after.stdout

    assert ready.exists(), 'the run never came to hold a Supervisor and an agent host'
    records = recorded(record)
    assert len(records) >= 4, 'pytest, the Supervisor, a host and its command each record themselves'
    assert [run_marks.describe(p) for p in still_running(records)] == []


def test_a_run_fails_on_a_process_it_left_and_on_a_live_registry_entry_naming_its_temporary_root(tmp_path, recording):
    record, environment = recording
    live = tmp_path / 'live-state'
    leaves = scenario(tmp_path / 'leaves', '''
        def test_leaves(tmp_path):
            assert Path(os.environ['HOME']).is_relative_to(tmp_path)
            assert Path(os.environ['CODEX_HOME']).is_relative_to(tmp_path)
            subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', 'left-behind'],
                             start_new_session=True, cwd=tmp_path)
            time.sleep(1)
    ''')
    done = subprocess.run(leaves, env=dict(environment, AGENT_SUPERVISOR_STATE_DIR=str(live)),
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 1 and '1 passed' in done.stdout, done.stdout + done.stderr
    assert 'still running at its end' in done.stdout and 'left-behind (working directory ' in done.stdout
    assert still_running(recorded(record)) == []

    registers = scenario(tmp_path / 'registers', f'''
        sys.path.insert(0, {str(ROOT)!r})
        from harness.supervisor import store

        def test_registers(tmp_path):
            registry = store.Store({str(live)!r})
            registry.write_state('{{"queues": {{"/elsewhere": {{}}, "%s": {{}}}}}}' % (tmp_path / 'a'))
            registry.add('steps', dict(repository=str(tmp_path / 'b')))
            registry.add('requests', dict(kind='submit', message=dict(repository=str(tmp_path / 'c'))))
            registry.close()
    ''')
    done = subprocess.run(registers, env=dict(environment, AGENT_SUPERVISOR_STATE_DIR=str(live)),
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 1 and '1 passed' in done.stdout, done.stdout + done.stderr
    for entry in ('queue /', 'step 1 of /', 'request 1 of /'):
        assert entry in done.stdout, done.stdout
    assert 'queue /elsewhere' not in done.stdout


def test_looking_at_the_live_registry_adds_nothing_to_it_and_reads_what_a_supervisor_holds(tmp_path):
    state = tmp_path / 'state'

    def files():
        return {path.name: path.read_bytes() for path in state.iterdir()}

    registry = store.Store(state)
    registry.add('steps', dict(repository=str(tmp_path / 'run/held')))
    named = [f'step 1 of {tmp_path / "run/held"}']
    assert registry_names(state, tmp_path / 'run') == named, 'while a writer holds it'
    registry.close()
    before = files()
    assert registry_names(state, tmp_path / 'run') == named and files() == before, 'when no one holds it'


# The check command of a repository: it leaves a process of its own that keeps its output open.
LEAVES = '''
import subprocess, sys, time
subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)', 'left-by-the-check'],
                 start_new_session=True)
time.sleep(1)
print('the check says this', flush=True)
if sys.argv[1] == 'hang':
    while True:
        pass
sys.exit(int(sys.argv[1]))
'''


def a_repository(tmp_path, command):
    repository = tmp_path / 'repository'
    repository.mkdir()
    subprocess.run(['git', 'init', '-qb', 'main', str(repository)], check=True)
    (repository / '.agent-harness-check').write_text(command + '\n')
    subprocess.run(['git', '-C', str(repository), 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(repository), 'commit', '-qm', 'check'], check=True)
    return repository


def run_by(runner, repository, command, monkeypatch, tmp_path, limit):
    """The check's result as the runner gives it."""
    if runner == 'common check':
        try:
            integrate.run_common_check(repository, 'main', repository, 'HEAD')
        except ValueError as error:
            assert 'the check says this' in str(error)
            return 1
        return 0
    if runner == 'narrow-path check':
        code, _ = narrow_path.run_group(command, cwd=repository, env=run_marks.mark_command(dict(os.environ)),
                                        seconds=limit, log=tmp_path / 'check.log', shell=True, by_cpu=True,
                                        marked=dict(repository=repository, runner=runner, session=None))
        assert 'the check says this' in (tmp_path / 'check.log').read_text()
        return code
    if runner == 'lane test runner':
        monkeypatch.setattr(lane_tests, 'dirty', lambda worktree: '')
        result = lane_tests.run_one(dict(id='one', ground='g', expected='e', command=command, limit_seconds=limit),
                                    repository, dict(os.environ))
        assert 'the check says this' in result['output']
        return result['exit']
    monkeypatch.setattr(todo_v3, 'acceptance_command', lambda root, row: command)
    code, detail = todo_v3.run_acceptance(repository, dict(id='row'))
    assert 'the check says this' in detail
    return code


def notices():
    from harness.supervisor import store
    held = store.Store(store.state_directory())
    try:
        return [request for _, request in held.all('requests') if request['kind'] == 'notice']
    finally:
        held.close()


RUNS = [(runner, ending) for runner in ('common check', 'narrow-path check', 'lane test runner', 'acceptance run')
        for ending in ('passes', 'fails')]
RUNS += [('narrow-path check', 'stopped at the limit'), ('lane test runner', 'stopped at the limit')]


@pytest.mark.parametrize('runner,ending', RUNS)
def test_each_runner_returns_and_ends_and_names_what_its_command_left(tmp_path, monkeypatch, capsys, recording,
                                                                      runner, ending):
    record, environment = recording
    for name in ('PYTHONPATH', 'TEST_PROCESS_RECORD'):
        monkeypatch.setenv(name, environment[name])
    monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', 'the-main-session')
    (tmp_path / 'leaves.py').write_text(LEAVES)
    argument = {'passes': '0', 'fails': '1', 'stopped at the limit': 'hang'}[ending]
    command = shlex.join([sys.executable, str(tmp_path / 'leaves.py'), argument])
    repository = a_repository(tmp_path, command)
    # Another runner's command is still going at the same time.
    another = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'],
                               env=run_marks.mark_command(dict(os.environ)), start_new_session=True)
    try:
        code = run_by(runner, repository, command, monkeypatch, tmp_path, 8 if ending == 'stopped at the limit' else 90)
        assert another.poll() is None
    finally:
        another.kill()
        another.wait()

    assert code == {'passes': 0, 'fails': 1, 'stopped at the limit': None}[ending]
    records = recorded(record)
    assert len(records) >= 3, 'the other runner, the command and what it left each record themselves'
    assert [run_marks.describe(p) for p in still_running(records)] == []
    said = capsys.readouterr().err
    assert f'The {runner} of the repository {repository}' in said, said
    assert 'ended: pid' in said and f'left-by-the-check (working directory {repository}' in said, said
    [notice] = notices()
    assert notice['session'] == 'the-main-session' and notice['repository'] == str(repository)
    assert notice['text'] in said


def test_a_process_of_a_test_run_under_a_runner_carries_both_marks_and_the_runner_finds_what_the_run_cannot_end(
        tmp_path, capsys, recording):
    record, environment = recording
    marks = tmp_path / 'marks'
    command = scenario(tmp_path, f'''
        import signal

        def test_leaves_and_is_killed(tmp_path):
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)', 'of-a-killed-run'],
                                     start_new_session=True)
            Path({str(marks)!r}).write_text(os.environ['AGENT_HARNESS_RUN_OWNERS'])
            time.sleep(1)
            os.kill(os.getpid(), signal.SIGKILL)
    ''')
    repository = a_repository(tmp_path, shlex.join(command))
    env = run_marks.mark_command(dict(environment))
    mine = run_marks.values(env[run_marks.MARK])[-1]
    log = tmp_path / 'run.log'
    narrow_path.run_group(shlex.join(command), cwd=repository, env=env, seconds=90, log=log, shell=True,
                          marked=dict(repository=repository, runner='narrow-path check', session=None))
    held = run_marks.values(marks.read_text())
    assert mine in held and held.index(mine) < len(held) - 1, held
    assert 'of-a-killed-run' in capsys.readouterr().err
    assert still_running(recorded(record)) == []


def test_what_cannot_be_told_to_a_main_session_stays_in_the_runners_log(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    monkeypatch.delenv('CODEX_THREAD_ID', raising=False)
    run_marks.tell_main(str(tmp_path), 'the text', None)
    assert 'kept in this log only' in capsys.readouterr().err and notices() == []
    run_marks.tell_main(str(tmp_path), 'the text', dict(session='row-session', runtime='codex'))
    assert [(n['session'], n['runtime'], n['text']) for n in notices()] == [('row-session', 'codex', 'the text')]


def test_the_environment_a_test_is_given_marks_a_python_whose_environment_was_rebuilt(tmp_path):
    from harness.agent_host import environment
    marked_environment(tmp_path / 'cache')
    python = environment.python_in(tmp_path / 'cache/venv' / environment.key(ROOT / 'harness/requirements.txt'))
    if not python.exists():
        pytest.skip('the real environment of this tree is not made on this machine')
    done = subprocess.run([str(python), '-c', 'import os, psutil; print(os.environ["AGENT_HARNESS_RUN_OWNERS"])'],
                          env=dict(PATH='/usr/bin:/bin'), capture_output=True, text=True, check=True)
    assert done.stdout.strip() == os.environ[run_marks.MARK]
