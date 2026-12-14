import asyncio
import copy
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import shutil
import pytest
from harness.supervisor import supervisor as S
from git_fixtures import MARK, reached_without_mark
from supervisor_support import (ROOT, engine, notice, observe, session)


def test_handoff_show_command_keeps_path_and_key_as_single_shell_words(monkeypatch):
    import re, shlex
    monkeypatch.setattr(S, 'ROOT', Path('/tmp/a b/agent-harness'))
    key = '/tmp/my repo;touch x#abc'
    text = S.handoff(dict(key=key, record=dict(type='ESCALATION'), origin=None))
    command = re.search(r'run `([^`]*)`', text).group(1)
    assert shlex.split(command) == ['python3', '/tmp/a b/agent-harness/harness/supervisor/supervisor.py',
                                    'show', key]


def test_a_wait_found_at_dispatch_frees_the_slot_and_is_not_a_route_fault(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    a = engine.reserve(key)
    observe(engine, key, 'weird')
    assert not engine.dispatching(a['id'])
    assert not engine.s['deliveries'][a['delivery']]['slot']
    observe(engine, key, 'idle')
    assert engine.reserve(key) is None
    other = session(engine, 'claude', 'two', 10, 'pane-2')
    notice(engine, tmp_path, other, 'B')
    b = engine.reserve(other)
    engine.s['sessions'][other]['liveness'] = 'unknown'
    assert not engine.dispatching(b['id'])
    assert 'cannot_wake' not in engine.s['sessions'][other]


def test_a_worker_not_ready_in_an_unknown_state_is_a_wait_not_a_route_fault(engine, tmp_path):
    key = session(engine)
    notice(engine, tmp_path, key)
    a = engine.reserve(key)
    assert engine.dispatching(a['id'])
    s = engine.s['sessions'][key]
    seen = dict(agent='agent-one', pane=s['pane'], pid=s['pid'], start=s['start'], ready=True, status='unknown')
    engine.result(a['id'], dict(result='nothing_sent', accepted=False, reason='worker not ready', observation=seen))
    assert 'cannot_wake' not in engine.s['sessions'][key]
    assert not [f for f in engine.s['faults'].values() if f['kind'] == 'route' and f['active']]
    assert not engine.s['deliveries'][a['delivery']]['slot']
    observe(engine, key, 'idle')
    assert engine.reserve(key) is None
