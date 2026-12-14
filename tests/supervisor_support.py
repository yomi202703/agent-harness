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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S
from git_fixtures import MARK, reached_without_mark


class Clock:
    def __init__(self):
        self.now = 1000.
    def __call__(self):
        return self.now
    def advance(self, seconds=1):
        self.now += seconds


@pytest.fixture
def engine(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    clock = Clock()
    table = {10: dict(pid=10, parent=1, start='runtime-1', name='claude'),
             11: dict(pid=11, parent=10, start='shell-1', name='sh'),
             12: dict(pid=12, parent=11, start='show-1', name='python'),
             20: dict(pid=20, parent=1, start='runtime-2', name='codex')}
    e = S.Supervisor(tmp_path / 'state', clock=clock, processes=lambda: table)
    e.test_clock, e.test_table = clock, table
    yield e
    e.close()


def session(e, runtime='claude', native='one', pid=10, pane='pane-1', worker=True):
    key = S.session_key(runtime, native)
    e.register(dict(runtime=runtime, session_id=native), pid)
    bind_pane(e, key, pane)
    if worker:
        e.register_work(dict(id=('worker-' + native if runtime == 'claude' else 'worker-codex-' + native), kind='worker', runtime=runtime,
            origin=key, pane_id=pane, runtime_pid=pid, runtime_start=e.test_table[pid]['start'], name='worker-' + native, row='row', codex_thread=native))
    observe(e, key, 'idle')
    return key


def bind_pane(e, key, pane):
    e.s['sessions'][key].setdefault('pane', pane)


def observe(e, key, status, **override):
    s = e.s['sessions'][key]
    e.observe(key, dict(binding=s['binding'], pane=s.get('pane'), pid=s.get('pid'),
        start=s.get('start'), agent='agent-' + s['native'], ready=True, status=status, **override))


INPUTS = 'docs/human-input'


def queue_records(repo):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import records as R
    return R.input_items(repo) if (repo / INPUTS).is_dir() else []


def resolve(repo, identity, status):
    kind = dict(answered='answers', withdrawn='withdrawals')[status]
    directory = repo / INPUTS / kind
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f'{kind}-{identity}.json').write_text(json.dumps(dict(input=identity)))


def queue(tmp_path, records=()):
    repo = tmp_path / 'queue'
    (repo / 'docs/rows').mkdir(parents=True, exist_ok=True)
    shutil.rmtree(repo / INPUTS, ignore_errors=True)
    (repo / INPUTS / 'items').mkdir(parents=True)
    for record in records:
        record = dict(record)
        status = record.pop('status', 'pending')
        (repo / INPUTS / 'items' / f'item-{record["id"]}.json').write_text(json.dumps(record))
        if status in {'answered', 'withdrawn'}:
            resolve(repo, record['id'], status)
    return repo


def notice(e, tmp_path, key, identity='A', recipient='owner', **extra):
    repo = tmp_path / 'queue'
    records = queue_records(repo)
    runtime, native = key.split(':', 1)
    record = dict(id=identity, type='ESCALATION', recipient=recipient, status='pending',
                  runtime=runtime, session=native, rows=['row'], decision='Please inspect the result', **extra)
    records.append(record)
    queue(tmp_path, records)
    e.read_queue(repo)
    return str(repo) + '#' + identity


def send(e, key, result='submitted'):
    a = e.reserve(key)
    assert a
    assert e.dispatching(a['id'])
    e.result(a['id'], dict(result=result))
    return e.s['attempts'][a['id']]


UNREADABLE = dict(windows=[], reason='cannot read')
















































































def registry_bytes(directory):
    return {p.name: p.read_bytes() for p in Path(directory).glob('registry.sqlite3*')}


class FakeFacts:
    def __init__(self, facts, prompt_error=None):
        self.facts, self.prompt_error, self.calls = facts, prompt_error, []
    def herdr_snapshot(self):
        return self.facts
    def herdr_call(self, *args):
        self.calls.append(args)
        if self.prompt_error:
            raise ValueError(self.prompt_error)
        return {}


def herdr_wake(monkeypatch, fake, target):
    from harness.supervisor import wake_herdr
    class Loader:
        def exec_module(self, module):
            pass
    class Spec:
        loader = Loader()
    monkeypatch.setattr(wake_herdr.importlib.util, 'spec_from_file_location', lambda *a, **k: Spec())
    monkeypatch.setattr(wake_herdr.importlib.util, 'module_from_spec', lambda spec: fake)
    try:
        return wake_herdr.wake(target)
    finally:
        monkeypatch.undo()












HERDR_PIN_STATUS = dict(
    client=dict(version='0.9.0', protocol=22, endpoint_protocol_generation=1),
    server=dict(running=True, version='0.9.0', protocol=22, compatible=True,
                endpoint_compatible=True, restart_needed=False))


@pytest.fixture
def herdr_pin(monkeypatch, tmp_path):
    import socket
    import threading
    monkeypatch.chdir(tmp_path)
    path = 'herdr.sock'
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(path)
    server.listen()
    pong = dict(result=dict(version='0.9.0', protocol=22, capabilities=dict(endpoint_protocol_generation=1)))
    def answer():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection, connection.makefile('rb') as stream:
                stream.readline()
                connection.sendall((json.dumps(pong) + '\n').encode())
    threading.Thread(target=answer, daemon=True).start()
    monkeypatch.setenv('HERDR_SOCKET_PATH', path)
    try:
        yield
    finally:
        server.close()
        (tmp_path / path).unlink()
