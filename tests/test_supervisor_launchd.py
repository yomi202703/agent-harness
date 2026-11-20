"""Isolated macOS launchd lifecycle, with no production label or AI runtime."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import uuid

import pytest
# Sibling guards are imported by name, also under --import-mode=importlib.
# Sibling guards are imported by name, also under --import-mode=importlib.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_supervisor_integration import ROOT, environment, eventually
from harness.supervisor import supervisor as S


def test_launch_agent_bootstrap_restart_and_audit(tmp_path):
    if sys.platform != 'darwin':
        pytest.skip('cannot run the resident launchd check off macOS')
    if os.environ.get('RUN_SUPERVISOR_LAUNCHD_TEST') != '1':
        pytest.skip('set RUN_SUPERVISOR_LAUNCHD_TEST=1 for the isolated resident check')
    directory, repo, facts, calls, config = environment(tmp_path)
    label = 'local.agent-harness.supervisor-test-' + uuid.uuid4().hex
    template = (ROOT / 'harness/config/agent-supervisor.plist').read_text()
    for key, value in {'@PYTHON@': sys.executable, '@REPO_ROOT@': str(ROOT), '@HOME@': str(Path.home()),
                       '@HERDR_SOCKET_PATH@': str(tmp_path / 'no-herdr.sock')}.items():
        template = template.replace(key, value)
    job = plistlib.loads(template.encode())
    assert job['RunAtLoad'] is True
    assert job['KeepAlive'] == {'SuccessfulExit': False}
    job['Label'] = label
    # No state directory of its own: the resident uses the default the hooks use.
    assert job['ProgramArguments'] == [sys.executable, str(ROOT / 'harness/supervisor/supervisor.py'), 'serve']
    assert 'AGENT_SUPERVISOR_STATE_DIR' not in job['EnvironmentVariables']
    job['ProgramArguments'] += ['--config', str(config)]
    # Isolated from the real store the way the hooks would be, by environment.
    # launchd starts the process outside pytest's environment.
    job['EnvironmentVariables'].update({key: value for key, value in os.environ.items() if key.startswith('GIT_')})
    job['EnvironmentVariables']['AGENT_SUPERVISOR_STATE_DIR'] = str(directory)
    job['EnvironmentVariables']['AGENT_HARNESS_INFRA_STATE_DIR'] = str(tmp_path / 'infrastructure')
    job['StandardOutPath'] = str(tmp_path / 'launchd.stdout')
    job['StandardErrorPath'] = str(tmp_path / 'launchd.stderr')
    placement = tmp_path / 'Library/LaunchAgents'
    placement.mkdir(parents=True)
    path = placement / (label + '.plist')
    path.write_bytes(plistlib.dumps(job))
    assert path.parent.name == 'LaunchAgents' and job['EnvironmentVariables']['AGENT_SUPERVISOR_STATE_DIR'] == str(directory)
    domain = f'gui/{os.getuid()}'
    target = domain + '/' + label
    loaded = False
    try:
        result = subprocess.run(['launchctl', 'bootstrap', domain, str(path)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        loaded = True
        first = eventually(lambda: S.rpc(dict(op='audit'), directory)['running'])
        assert first['pid'] and first['start']
        # Kill only the unique job created by this test. KeepAlive must restart it.
        subprocess.run(['launchctl', 'kill', 'SIGKILL', target], check=True, capture_output=True)
        second = eventually(lambda: (a if (a := S.rpc(dict(op='audit'), directory)['running'])['generation']
                                     != first['generation'] else None), timeout=25)
        assert second['pid'] != first['pid'] and second['start'] != first['start']
        state = S.rpc(dict(op='audit'), directory)['state']
        assert len(state['starts']) >= 2
    finally:
        if loaded:
            removed = subprocess.run(['launchctl', 'bootout', target], capture_output=True, text=True)
            assert removed.returncode == 0, removed.stderr
