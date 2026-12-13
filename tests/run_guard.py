"""What keeps a test run from leaving anything behind (docs/specs/test-leftover.md Scope 1 to 3).

The conftest of each test directory imports the two hooks and the fixture below. A run marks what it
starts, sweeps what runs that are over left, points every place the harness finds from the machine into
temporary directories, and at its end fails on a process it left or on a registry entry of the live
Supervisor that names its temporary root."""
from functools import lru_cache
import json
import os
from pathlib import Path
import shlex
import site
import sqlite3
import sys
import tempfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _directory in (ROOT, ROOT / 'scripts'):
    if str(_directory) not in sys.path:
        sys.path.append(str(_directory))
import run_marks
from harness.agent_host import environment
from harness.supervisor import store

LOGIN = ('HOME', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME')
PLACES = dict(HOME='home', AGENT_SUPERVISOR_STATE_DIR='supervisor', CLAUDE_CONFIG_DIR='claude',
              CLAUDE_CODE_TMPDIR='claude-tmp', CLAUDE_RL_CACHE='rate-limits.json', CODEX_HOME='codex',
              CODEX_OPS_STATE='codex-ops', HERDR_OPS_RUNS_ROOT='herdr-runs',
              HERDR_OPS_WORKTREE_ROOT='herdr-worktrees', AGENT_HARNESS_STATE='harness-state',
              AGENT_HARNESS_CACHE='cache', AGENT_HARNESS_INFRA_STATE_DIR='infrastructure',
              XDG_CONFIG_HOME='config', XDG_STATE_HOME='xdg-state', XDG_CACHE_HOME='xdg-cache',
              HERDR_SOCKET_PATH='herdr.sock', TMPDIR='tmp')
UNSET = ('HERDR_BIN_PATH', 'HERDR_SESSION', 'HERDR_ENV', 'HERDR_TAB_ID', 'HERDR_PANE_ID', 'HERDR_WORKSPACE_ID',
         'CLAUDE_CODE_SESSION_ID', 'CLAUDE_PROJECT_DIR', 'CLAUDE_PID', 'CODEX_THREAD_ID',
         'AGENT_SUPERVISOR_LAUNCH_TOKEN')
EXIT_GRACE_S = 5.0
RUN = pytest.StashKey()
_run = {}


@lru_cache(maxsize=None)
def environment_key() -> str | None:
    try:
        return environment.key(ROOT / 'harness/requirements.txt')
    except (OSError, environment.subprocess.SubprocessError):
        return None


def marked_environment(cache: Path) -> None:
    """Put under CACHE the harness's environment as already made, so that nothing a test starts installs
    it from the network, and so that its Python gets this run's mark even where its environment was
    rebuilt, as `supervisor.py start` rebuilds the Supervisor's."""
    made = _run.get('made')
    key = environment_key()
    if made is None or key is None:
        return
    directory = Path(cache) / 'venv' / key
    if directory.exists() or directory.is_symlink():
        return
    (directory / 'bin').mkdir(parents=True)
    export = f'export {run_marks.MARK}={shlex.quote(os.environ.get(run_marks.MARK, ""))}\n'
    for entry in (made / 'bin').iterdir():
        if entry.name.startswith('python'):
            wrapper = directory / 'bin' / entry.name
            wrapper.write_text(f'#!/bin/sh\n{export}exec {shlex.quote(str(made / "bin" / entry.name))} "$@"\n')
            wrapper.chmod(0o755)
        else:
            (directory / 'bin' / entry.name).symlink_to(entry)
    (directory / environment.COMPLETE).write_text('made by the test run\n')


def real_environment() -> Path | None:
    """The harness's environment on this machine, when it was made before this run began."""
    return _run.get('made')


def redirect(setenv, delenv, base: Path, *, keep_login: bool = False) -> None:
    base.mkdir(parents=True, exist_ok=True)
    (base / '.gitignore').write_text('*\n')
    for name in ('home', 'tmp', 'claude', 'codex'):
        (base / name).mkdir(exist_ok=True)
    for variable in UNSET:
        delenv(variable)
    for variable, name in PLACES.items():
        if keep_login and variable in LOGIN:
            original = _run['login'][variable]
            if original is None:
                delenv(variable)
            else:
                setenv(variable, original)
        else:
            setenv(variable, str(base / name))
    setenv('PYTHONUSERBASE', _run['user_base'])
    marked_environment(base / 'cache')


def registry_names(state: Path, root: Path) -> list[str]:
    """The queues, steps and requests of the registry under STATE whose repository lies under ROOT, read
    in one short read through a connection that cannot create the database."""
    database = Path(state) / store.REGISTRY
    if not database.exists():
        return []
    root = Path(root).resolve()

    def inside(repository) -> bool:
        return isinstance(repository, str) and Path(repository).resolve().is_relative_to(root)

    # With no write-ahead log there is no writer, and a plain read-only open would still add the log's
    # files beside the database.
    how = 'mode=ro' if database.with_name(database.name + '-wal').exists() else 'mode=ro&immutable=1'
    connection = sqlite3.connect(f'{database.as_uri()}?{how}', uri=True, isolation_level=None, timeout=10)
    try:
        connection.execute('BEGIN')
        held = connection.execute('SELECT data FROM registry WHERE id=1').fetchone()
        rows = {table: connection.execute(f'SELECT key, data FROM {table} ORDER BY key').fetchall()
                for table in ('steps', 'requests')}
        connection.execute('ROLLBACK')
    finally:
        connection.close()
    found = [f'queue {repository}' for repository in (json.loads(held[0]) if held else {}).get('queues', {})
             if inside(repository)]
    for table, entries in rows.items():
        for key, data in entries:
            entry = json.loads(data)
            repository = entry.get('repository') or (entry.get('message') or {}).get('repository')
            if inside(repository):
                found.append(f'{table[:-1]} {key} of {repository}')
    return found


def _say(config, lines) -> None:
    reporter = config.pluginmanager.get_plugin('terminalreporter')
    for line in lines:
        if reporter is not None:
            reporter.write_line(line)
        else:
            print(line, file=sys.stderr)


def _named_unread(outcome, run) -> list:
    return run_marks.left_unread(outcome.unread, since=run['since'], under=[run['root']])


@pytest.hookimpl(trylast=True)
def pytest_configure(config):
    config.addinivalue_line('markers', 'owner_login: a live test that keeps the variables naming the '
                                       "owner's Claude and Codex login")
    if _run:
        return
    reader = run_marks.processes()
    value = run_marks.new_value(reader)
    state = store.state_directory()
    made = environment.cache_directory() / environment_key() if environment_key() else None
    _run.update(value=value, state=state, login={name: os.environ.get(name) for name in LOGIN},
                user_base=os.environ.get('PYTHONUSERBASE') or site.getuserbase(),
                made=made if made and environment.starts(made) else None,
                since=run_marks.owner_of(value)[1], root=Path(config._tmp_path_factory.getbasetemp()))
    config.stash[RUN] = _run
    os.environ[run_marks.MARK] = run_marks.added(os.environ.get(run_marks.MARK), value)
    left = run_marks.sweep(run_marks.of_owners_over, reader)
    # What runs that are over left is named and does not fail this run.
    orphaned = run_marks.left_unread(left.unread, since=0, under=[_run['root'].parent])
    lines = run_marks.report_lines(left, orphaned)
    if lines:
        _say(config, ['processes left by runs that are over:', *lines])
    # Constants read from the machine while modules are imported get temporary places too.
    redirect(os.environ.__setitem__, lambda name: os.environ.pop(name, None), _run['root'] / 'machine')
    tempfile.tempdir = None


@pytest.fixture(autouse=True)
def private_machine(request, tmp_path, monkeypatch):
    redirect(monkeypatch.setenv, lambda name: monkeypatch.delenv(name, raising=False), tmp_path / 'machine',
             keep_login=request.node.get_closest_marker('owner_login') is not None)
    monkeypatch.setattr(tempfile, 'tempdir', None)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    run = session.config.stash.get(RUN, None)
    if run is None or run.get('finished'):
        return
    run['finished'] = True
    reader = run_marks.processes()
    chosen = run_marks.of_owner(run['value'])
    until = time.monotonic() + EXIT_GRACE_S
    listed = reader.all()
    # A process that was told to end just before may still be on its way out.
    while run_marks.choose(listed, chosen, reader.read, os.getpid()) and time.monotonic() < until:
        time.sleep(0.1)
        listed = reader.all()
    left = run_marks.sweep(chosen, reader, listed=listed)
    failures = []
    lines = run_marks.report_lines(left, _named_unread(left, run))
    if left.ended or left.stuck:
        failures += ['processes this run started were still running at its end:', *lines]
    elif lines:
        _say(session.config, ['processes a report names and does not end:', *lines])
    try:
        entries = registry_names(run['state'], run['root'])
    except (OSError, ValueError, sqlite3.Error) as error:
        entries = [f'the registry under {run["state"]} could not be read: {type(error).__name__}: {error}']
    if entries:
        failures += [f"the live Supervisor's registry under {run['state']} names this run's temporary root:",
                     *(f'  {entry}' for entry in entries)]
    if failures:
        _say(session.config, ['FAILED test-leftover check', *failures])
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
