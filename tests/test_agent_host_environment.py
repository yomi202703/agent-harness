"""The Python environment (docs/specs/agent-host.md item 5): made from a requirements file under a key, shared by trees with
the same file, and what runs without the vendor SDK. A package of the test's own, a wheel built here, stands in for the pins so
that no network is used; `supervisor.py start` is judged on the environment this tree's real file names, found by its key."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ROOT, eventually  # noqa: E402
from harness.agent_host import environment  # noqa: E402
from harness.workers.scripts import lane_tests  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402


def wheel(directory, version):
    """A wheel of `hosttiny` at a version, written by hand."""
    directory.mkdir(parents=True, exist_ok=True)
    name = f'hosttiny-{version}-py3-none-any.whl'
    files = {'hosttiny/__init__.py': f'VERSION = {version!r}\n',
             f'hosttiny-{version}.dist-info/METADATA': f'Metadata-Version: 2.1\nName: hosttiny\nVersion: {version}\n',
             f'hosttiny-{version}.dist-info/WHEEL': 'Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n'}
    record = ''.join(f'{path},sha256={base64.urlsafe_b64encode(hashlib.sha256(body.encode()).digest()).decode().rstrip("=")},{len(body)}\n'
                     for path, body in files.items())
    files[f'hosttiny-{version}.dist-info/RECORD'] = record + f'hosttiny-{version}.dist-info/RECORD,,\n'
    with zipfile.ZipFile(directory / name, 'w') as archive:
        for path, body in files.items():
            archive.writestr(path, body)
    return directory


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_HARNESS_CACHE', str(tmp_path / 'cache'))
    houses = wheel(tmp_path / 'wheels', '1.0')
    wheel(houses, '2.0')
    monkeypatch.setenv('AGENT_HARNESS_PIP_ARGS', f'--no-index --find-links {houses}')
    return tmp_path / 'cache' / 'venv'


def requirements(tmp_path, name, text='hosttiny==1.0\n'):
    path = tmp_path / name
    path.mkdir(exist_ok=True)
    (path / 'requirements.txt').write_text(text)
    return path / 'requirements.txt'


def keys(cache):
    return sorted(p.name for p in cache.iterdir() if p.is_dir()) if cache.exists() else []


def test_a_missing_key_is_made_in_the_cache_and_its_pins_import_from_its_own_site_packages_only(tmp_path, cache):
    python = environment.ensure(requirements(tmp_path, 'a'))
    assert python.is_relative_to(cache) and len(keys(cache)) == 1
    done = subprocess.run([str(python), '-c', 'import hosttiny, sys; print(hosttiny.__file__); print(sys.path)'],
                          capture_output=True, text=True, env=environment.clean_environment())
    assert done.returncode == 0, done.stderr
    where, path = done.stdout.splitlines()
    assert Path(where).is_relative_to(cache)
    assert '/opt/homebrew/lib/python3.14/site-packages' not in path and 'dist-packages' not in path


def test_a_tree_with_the_same_requirements_file_makes_none_and_another_pin_or_python_gets_another_key(tmp_path, cache):
    first = environment.ensure(requirements(tmp_path, 'a'))
    stamp = (first.parent.parent / environment.COMPLETE).stat().st_mtime_ns
    again = environment.ensure(requirements(tmp_path, 'b'))
    assert again == first and keys(cache) == [first.parent.parent.name]
    assert (first.parent.parent / environment.COMPLETE).stat().st_mtime_ns == stamp
    other_pin = environment.ensure(requirements(tmp_path, 'c', 'hosttiny==2.0\n'))
    assert other_pin != first and len(keys(cache)) == 2
    assert subprocess.run([str(other_pin), '-c', 'import hosttiny; print(hosttiny.VERSION)'], capture_output=True, text=True,
                          env=environment.clean_environment()).stdout.strip() == '2.0'
    # Another Python version: a Python that tells another version has another key, and none is made for the first.
    stub = tmp_path / 'python-other'
    stub.write_text('#!/bin/sh\necho "3.14.99 (another build)"\n')
    stub.chmod(0o755)
    path = requirements(tmp_path, 'a')
    assert environment.key(path, stub) != environment.key(path)
    assert environment.key(path) == first.parent.parent.name


def test_two_makings_of_one_key_leave_one_and_one_whose_python_does_not_start_is_made_again_and_no_other_is_removed(tmp_path, cache):
    path = requirements(tmp_path, 'a')
    script = f'import sys; sys.path.insert(0, {str(ROOT)!r}); from harness.agent_host import environment; print(environment.ensure(sys.argv[1]))'
    runs = [subprocess.Popen([sys.executable, '-c', script, str(path)], stdout=subprocess.PIPE, text=True, env=os.environ)
            for _ in range(2)]
    pythons = {run.communicate(timeout=300)[0].strip() for run in runs}
    assert all(run.returncode == 0 for run in runs) and len(pythons) == 1 and len(keys(cache)) == 1
    python = Path(pythons.pop())
    unrelated = environment.ensure(requirements(tmp_path, 'c', 'hosttiny==2.0\n'))
    other_marker = unrelated.parent.parent / environment.COMPLETE
    stamp = other_marker.stat().st_mtime_ns
    # A python that does not start.
    python.unlink()
    python.write_text('#!/bin/sh\nexit 1\n')
    python.chmod(0o755)
    made = environment.ensure(path)
    assert made == python and subprocess.run([str(made), '-c', 'import hosttiny'], env=environment.clean_environment()).returncode == 0
    assert other_marker.stat().st_mtime_ns == stamp and len(keys(cache)) == 2


def test_show_audit_whoami_and_the_agent_command_run_without_claude_agent_sdk(tmp_path):
    bare = environment.HOMEBREW_PYTHON
    if subprocess.run([bare, '-c', 'import claude_agent_sdk'], capture_output=True).returncode == 0:
        pytest.skip('the machine Python holds claude_agent_sdk, so it cannot show the absence')
    state = tmp_path / 'state'
    environ = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'VIRTUAL_ENV')}
    environ['AGENT_HARNESS_INFRA_STATE_DIR'] = str(tmp_path / 'infrastructure')
    for command in (['show'], ['audit'], ['whoami'], ['agent', 'list']):
        done = subprocess.run([bare, str(ROOT / 'harness/supervisor/supervisor.py'), '--state-dir', str(state), *command],
                              capture_output=True, text=True, env=environ, timeout=60)
        assert 'claude_agent_sdk' not in done.stderr and 'ModuleNotFoundError' not in done.stderr, (command, done.stderr)


def test_supervisor_start_runs_serve_on_the_environment_this_trees_requirements_file_names(tmp_path):
    key = environment.key(ROOT / 'harness/requirements.txt')
    made = environment.cache_directory() / key
    if not environment.starts(made):
        pytest.skip('the real environment of this tree is not made on this machine and the test makes none from the network')
    # The test's cache names the real environment by its key: `start` finds it by that key and makes none.
    cache = tmp_path / 'cache'
    (cache / 'venv').mkdir(parents=True)
    (cache / 'venv' / key).symlink_to(made)
    (cache / 'venv' / (key + '.lock')).write_text('')
    state = tmp_path / 'state'
    environ = {k: v for k, v in os.environ.items() if k not in ('HERDR_SOCKET_PATH', 'AGENT_HARNESS_GIT_GUARD')}
    environ.update(AGENT_HARNESS_CACHE=str(cache), AGENT_HARNESS_INFRA_STATE_DIR=str(tmp_path / 'infrastructure'),
                   HOME=str(tmp_path / 'home'))
    (tmp_path / 'home').mkdir()
    done = subprocess.run([environment.HOMEBREW_PYTHON, str(ROOT / 'harness/supervisor/supervisor.py'), '--state-dir', str(state), 'start'],
                          capture_output=True, text=True, env=environ, timeout=120)
    try:
        assert done.returncode == 0, done.stderr
        pid = int(done.stdout.split('process ')[1].split('.')[0])
        # macOS tells a venv's Python the launcher it was started by, in the environment the process holds.
        held = subprocess.run(['ps', 'eww', '-p', str(pid)], capture_output=True, text=True).stdout
        assert f'__PYVENV_LAUNCHER__={made.resolve() / "bin/python"}' in held
        assert sorted(p.name for p in (cache / 'venv').iterdir()) == [key, key + '.lock']
    finally:
        if done.returncode == 0:
            try:
                os.kill(pid, 15)
            except (ProcessLookupError, UnboundLocalError):
                pass


def test_an_agent_harness_lane_runs_its_tests_on_the_environments_python_and_other_lanes_keep_their_path(tmp_path, cache):
    lane = tmp_path / 'lane'
    (lane / 'harness').mkdir(parents=True)
    shutil.copy(ROOT / 'harness/requirements.txt', lane / 'harness/requirements.txt')
    (lane / 'harness/requirements.txt').write_text('hosttiny==1.0\n')
    other = tmp_path / 'other'
    other.mkdir()
    plain = lane_tests.session_environment(other)
    assert keys(cache) == [] and not any(str(cache) in part for part in plain['PATH'].split(os.pathsep))
    found = lane_tests.session_environment(lane)
    first = found['PATH'].split(os.pathsep)
    assert Path(first[0]).is_relative_to(cache) and first[0].endswith('/bin') and len(keys(cache)) == 1
    assert first[1:] == plain['PATH'].split(os.pathsep)
    assert subprocess.run(['python3', '-c', 'import hosttiny'], env=found, capture_output=True).returncode == 0
