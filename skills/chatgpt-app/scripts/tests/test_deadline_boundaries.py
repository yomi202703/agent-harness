"""Real locks and loopback HTTP peers at the send's deadline boundaries."""
import fcntl
import os
from pathlib import Path
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ask
import cdp
from test_new_conversation import PROMPT, app  # noqa: F401

REAL_SLEEP = time.sleep
REAL_GROW = ask.grow
REAL_RETIRE = ask.retire


@pytest.mark.parametrize('operation', ['grow', 'retire', 'issued'])
def test_held_send_locks_end_at_the_absolute_deadline(tmp_path, monkeypatch,
                                                       operation):
    monkeypatch.setattr(ask, 'LOCK_DIR', str(tmp_path))
    monkeypatch.setattr(ask, 'ISSUED_PATH', str(tmp_path / 'issued.jsonl'))
    # No app or process may be touched even if the old code acquires late.
    monkeypatch.setattr(ask, 'managed_ports', lambda: [9336, 9337])
    monkeypatch.setattr(ask, 'stop_instance', lambda *a, **k: None)
    path = (tmp_path / 'issued.jsonl.lock' if operation == 'issued'
            else tmp_path / '0-allocate.lock')
    held = open(path, 'a+')
    fcntl.flock(held, fcntl.LOCK_EX)
    # Release outside the deadline so the regression fails without hanging.
    def release():
        REAL_SLEEP(0.35)
        fcntl.flock(held, fcntl.LOCK_UN)
    releaser = threading.Thread(target=release)
    releaser.start()
    started = time.monotonic()
    try:
        with cdp.bounded(started + 0.10):
            with pytest.raises(TimeoutError):
                if operation == 'grow':
                    REAL_GROW()
                elif operation == 'retire':
                    REAL_RETIRE(9336)
                else:
                    with ask.issued_lock():
                        pytest.fail('a lock acquired after the deadline')
        assert time.monotonic() - started < 0.25
    finally:
        releaser.join(1)
        held.close()


class Drip:
    """One local HTTP response, deliberately longer than the whole budget."""
    def __init__(self, part):
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.closed = threading.Event()
        self.part = part
        self.thread = threading.Thread(target=self.serve)
        self.thread.start()

    def serve(self):
        try:
            with self.listener.accept()[0] as peer:
                peer.settimeout(1)
                request = b''
                while b'\r\n\r\n' not in request:
                    request += peer.recv(4096)
                head = b'HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n'
                body = b'{"ok": 1}'
                if self.part == 'fast':
                    peer.sendall(head + body)
                    return
                if self.part == 'body':
                    peer.sendall(head)
                    slow = body
                elif self.part == 'headers':
                    slow = head + body
                else:
                    peer.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n')
                    slow = b'9\r\n' + body + b'\r\n0\r\n\r\n'
                for byte in slow:
                    peer.sendall(bytes([byte]))
                    if self.closed.wait(0.04):
                        break
        except OSError:
            pass

    def close(self):
        self.closed.set()
        self.thread.join(1)
        self.listener.close()


@pytest.mark.parametrize('part', ['body', 'headers', 'chunked'])
def test_dripping_http_cannot_extend_the_absolute_deadline(part):
    server = Drip(part)
    started = time.monotonic()
    try:
        with cdp.bounded(started + 0.12):
            with pytest.raises(cdp.CDPError):
                cdp.http_json('/json/list', server.port)
        assert time.monotonic() - started < 0.28
    finally:
        server.close()


def test_success_does_not_wait_for_instance_shutdown(app, monkeypatch, capsys):
    clock = [1000.0]
    monkeypatch.setattr(ask.time, 'monotonic', lambda: clock[0])
    reapers = []
    monkeypatch.setattr(ask, 'start_reaper', lambda: reapers.append(True))
    def delayed_shutdown(port):
        clock[0] += 10
        return True
    monkeypatch.setattr(ask, 'quit_if_free', delayed_shutdown)
    assert ask.main(['--timeout', '1', PROMPT]) == 0
    assert clock[0] < 1001.0, 'shutdown delayed the successful send past --timeout'
    assert reapers and app.issued() == ['c-0001']
    assert capsys.readouterr().out == 'c-0001\n'


@pytest.mark.parametrize('filename', ['faq.md', 'ui-contract.md'])
def test_hang_evidence_does_not_claim_the_real_send_reached_insertion(filename):
    text = (Path(__file__).parents[2] / 'reference' / filename).read_text()
    assert 'suspected cause' in text
    assert 'could not establish whether either failed send reached insertion' in text


def test_a_busy_claim_sleep_uses_only_the_remaining_budget(app, monkeypatch,
                                                           capsys):
    monkeypatch.setattr(ask.time, 'sleep', REAL_SLEEP)
    held = ask.WindowLock(9336, 'W1')
    assert held.acquire()
    monkeypatch.setattr(sys, 'argv', ['ask.py', '--timeout', '1',
                                     '--wait', '30', PROMPT])
    started = time.monotonic()
    try:
        assert ask.run() == 5
        assert time.monotonic() - started < 1.25
    finally:
        held.release()
    captured = capsys.readouterr()
    assert captured.out == '' and app.issued() == []
    assert "in the send's claim stage; nothing was sent" in captured.err
    assert captured.err.splitlines()[-1].startswith('NEXT: ')


def test_retirement_lock_timeout_is_reported_as_a_claim_timeout(app,
                                                               monkeypatch,
                                                               capsys):
    monkeypatch.setattr(ask.time, 'sleep', REAL_SLEEP)
    monkeypatch.setattr(ask, 'retire', REAL_RETIRE)
    monkeypatch.setattr(ask, 'stop_instance', lambda *a, **k: None)
    monkeypatch.setattr(ask, 'run_prompt', lambda *a, **k: ask.RETRY_FRESH)
    held = ask.WindowLock(0, 'allocate')
    assert held.acquire()
    def release():
        REAL_SLEEP(1.4)
        held.release()
    releaser = threading.Thread(target=release)
    releaser.start()
    monkeypatch.setattr(sys, 'argv', ['ask.py', '--timeout', '1', PROMPT])
    try:
        assert ask.run() == 5
    finally:
        releaser.join(2)
        held.release()
    captured = capsys.readouterr()
    assert "in the send's claim stage; nothing was sent" in captured.err
    assert captured.out == '' and app.issued() == []
    assert captured.err.splitlines()[-1].startswith('NEXT: ')


@pytest.mark.parametrize('operation', ['close', 'activate'])
def test_other_http_routes_share_the_deadline(operation):
    server = Drip('body')
    started = time.monotonic()
    try:
        with cdp.bounded(started + 0.12):
            call = cdp.close_target if operation == 'close' else cdp.activate_target
            assert call('W1', server.port) is False
        assert time.monotonic() - started < 0.28
    finally:
        server.close()


@pytest.mark.parametrize('cleanup', ['abandon', 'disarm'])
def test_an_expired_send_starts_no_cleanup_evaluation(cleanup):
    class Page:
        timed_out = False
        def evaluate(self, js):
            pytest.fail('cleanup evaluation started after the deadline')
    with cdp.bounded(time.monotonic() - 1):
        if cleanup == 'abandon':
            ask._abandon(Page(), 'token', PROMPT)
        else:
            ask.disarm_guard(Page(), 'token')


def test_a_lock_free_before_the_deadline_is_held_exclusively(tmp_path,
                                                           monkeypatch):
    monkeypatch.setattr(ask, 'LOCK_DIR', str(tmp_path))
    lock = ask.WindowLock(0, 'allocate')
    with cdp.bounded(time.monotonic() + 1):
        assert lock.acquire(block=True)
        try:
            assert ask.WindowLock.busy(0, 'allocate')
        finally:
            lock.release()
    assert not ask.WindowLock.busy(0, 'allocate')


def test_a_promptly_answering_http_peer_still_returns_json():
    server = Drip('fast')
    try:
        with cdp.bounded(time.monotonic() + 1):
            assert cdp.http_json('/json/list', server.port) == {'ok': 1}
    finally:
        server.close()
