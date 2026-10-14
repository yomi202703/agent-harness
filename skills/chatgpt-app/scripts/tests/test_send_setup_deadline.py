"""Round 4: no app, only sleeping command and HTTP/file stand-ins."""
import ast
import os
from pathlib import Path
import subprocess
import socket
import select
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask
import cdp
from test_deadline_boundaries import Drip, REAL_RETIRE, REAL_SLEEP
from test_new_conversation import PROMPT, app  # noqa: F401
from test_send_deadline import STAGES, _wire

REAL_RUN = subprocess.run
REAL_POPEN = subprocess.Popen
REAL_LAUNCH = ask.launch
REAL_FIND_WINDOW = ask.find_window
REAL_START_REAPER = ask.start_reaper
REAL_CREATE_CONNECTION = socket.create_connection


def _prompt_child(path, stderr=subprocess.PIPE):
    # Signal readiness after imports, immediately before real CLI parsing.
    # --timeout governs ask.py's send, not the interpreter's import startup.
    runner = (f'import sys; sys.path.insert(0, {str(Path(ask.__file__).parent)!r}); '
              'import ask; print("READY", flush=True); sys.exit(ask.run())')
    proc = REAL_POPEN([sys.executable, '-c', runner, '--timeout', '1',
                       '--prompt-file', path], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, stderr=stderr)
    try:
        assert select.select([proc.stdout], [], [], 10)[0], 'child failed to start'
        assert proc.stdout.readline() == b'READY\n'
    except BaseException:
        proc.kill()
        proc.wait(timeout=2)
        raise
    return proc


def _send(monkeypatch, capsys, *flags):
    monkeypatch.setattr(sys, 'argv', ['ask.py', '--timeout', '1', *flags, PROMPT])
    started = time.monotonic()
    rc = ask.run()
    took = time.monotonic() - started
    out = capsys.readouterr()
    assert rc == 5, out.err
    assert took < 1.25, f'--timeout 1 returned after {took:.3f}s'
    assert out.err.splitlines()[-1].startswith('NEXT: ')
    return out


@pytest.mark.parametrize('site', ['launch', 'retire'])
def test_claim_and_retirement_commands_use_remaining_budget(
        app, monkeypatch, capsys, site):
    # Replace every process command with a finite sleeper. The old run()
    # waits 1.4s; the new helper terminates its own child at the deadline.
    sleeper = [sys.executable, '-c', 'import time; time.sleep(1.4)']
    monkeypatch.setattr(ask.subprocess, 'run',
                        lambda *a, **k: REAL_RUN(sleeper, **k))
    monkeypatch.setattr(ask.subprocess, 'Popen',
                        lambda *a, **k: REAL_POPEN(sleeper, **k))
    if site == 'launch':
        monkeypatch.setattr(ask, 'port_alive', lambda p: False)
        monkeypatch.setattr(ask, 'app_running', lambda: False)
        def claim(*a, **k):
            REAL_LAUNCH(wait_s=0)
            return None, 'offline launch', None
        monkeypatch.setattr(ask, 'claim', claim)
    else:
        monkeypatch.setattr(ask, 'run_prompt', lambda *a, **k: ask.RETRY_FRESH)
        monkeypatch.setattr(ask, 'retire', REAL_RETIRE)
        # The first retirement lsof stalls; no app process is signalled.
    out = _send(monkeypatch, capsys)
    assert "in the send's claim stage" in out.err
    assert out.out == '' and app.issued() == []


def test_window_discovery_http_has_the_send_deadline(app, monkeypatch, capsys):
    server = Drip('headers')
    try:
        monkeypatch.setattr(ask, 'find_window', REAL_FIND_WINDOW)
        monkeypatch.setattr(ask, 'PORT', server.port)
        # Only a local peer, never a probe of any app or managed port.
        monkeypatch.setattr(cdp, '_http_open', ORIGINAL_HTTP_OPEN)
        def local_connection(address, *a, **k):
            assert address == ('127.0.0.1', server.port)
            return REAL_CREATE_CONNECTION(address, *a, **k)
        monkeypatch.setattr(cdp.socket, 'create_connection', local_connection)
        monkeypatch.setattr(cdp.urllib.request, 'urlopen', ORIGINAL_URLOPEN)
        monkeypatch.setattr(ask, 'port_alive', lambda p: (
            cdp.port_alive(p) if p == server.port else False))
        monkeypatch.setattr(ask, 'chat_targets', lambda p: [])
        monkeypatch.setattr(ask, 'claim', lambda *a, **k: (None, 'busy', None))
        out = _send(monkeypatch, capsys, '--window', 'W1')
        assert out.out == '' and app.issued() == []
        assert "in the send's claim stage" in out.err
    finally:
        server.close()


ORIGINAL_HTTP_OPEN = cdp._http_open
ORIGINAL_URLOPEN = cdp.urllib.request.urlopen


@pytest.mark.parametrize('site', ['input', 'trim', 'preflight', 'filesystem',
                                  'process-start', 'bookkeeping', 'show'])
def test_synchronous_external_work_cannot_escape_the_send_deadline(
        app, monkeypatch, capsys, tmp_path, site):
    # A structural boundary test: each hook stands for an external operation
    # with no timeout parameter, including Popen's start and file operations.
    # Run on the CLI's main thread so its OS timer covers those calls too.
    def stall(*a, **k):
        REAL_SLEEP(1.4)
        return None
    flags = []
    if site == 'input':
        monkeypatch.setattr(ask, 'read_prompt_file', stall)
        monkeypatch.setattr(sys, 'argv', ['ask.py', '--timeout', '1',
                                         '--prompt-file', '-'])
    elif site == 'trim':
        monkeypatch.setattr(ask, 'trim_prompt', stall)
    elif site == 'preflight':
        monkeypatch.setattr(ask, 'prompt_refusal', stall)
    elif site == 'filesystem':
        monkeypatch.setattr(ask, 'on_home', stall)
    elif site == 'process-start':
        monkeypatch.setattr(ask, 'start_reaper', REAL_START_REAPER)
        monkeypatch.setattr(ask.subprocess, 'Popen', stall)
    elif site == 'bookkeeping':
        # Only stall the final mark, after a window was actually claimed.
        real = ask.mark_used
        calls = []
        def mark(port):
            calls.append(port)
            return real(port) if len(calls) == 1 else stall()
        monkeypatch.setattr(ask, 'mark_used', mark)
    else:
        flags = ['--show']
        monkeypatch.setattr(ask, 'show', stall)
    if site == 'input':
        started = time.monotonic()
        assert ask.run() == 5
        assert time.monotonic() - started < 1.25
        assert capsys.readouterr().err.splitlines()[-1].startswith('NEXT: ')
    else:
        out = _send(monkeypatch, capsys, *flags)
        assert out.out == ''
        if site in ('bookkeeping', 'process-start', 'show'):
            assert 'id recorded, but no id was printed' in out.err


@pytest.mark.parametrize('source', ['stdin', 'fifo'])
def test_real_cli_prompt_reads_stop_at_the_deadline(tmp_path, source):
    # Real blocking reads: the child never gets a prompt, so it cannot reach
    # an app or its sockets. Keep stdin's writer open while waiting.
    path = tmp_path / 'prompt.fifo'
    if source == 'fifo':
        os.mkfifo(path)
    proc = _prompt_child('-' if source == 'stdin' else str(path))
    # The parent observes wait()'s polling latency under load; in-process
    # regressions keep 0.25s slack and the child has a readiness handshake.
    started = time.monotonic()
    try:
        assert proc.wait(timeout=1.6) == 5
        assert time.monotonic() - started < 1.6
        assert proc.stdout.read() == b''
        err = proc.stderr.read().decode()
        assert "in the send's input stage; nothing was sent" in err
        assert err.splitlines()[-1].startswith('NEXT: ')
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=2)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            pipe.close()


def test_metadata_fifo_cannot_delay_return_after_the_check(
        app, monkeypatch, capsys, tmp_path):
    path = tmp_path / 'metadata.fifo'
    os.mkfifo(path)
    out = _send(monkeypatch, capsys, '--meta', str(path))
    assert out.out == ''
    assert "in the send's check stage" in out.err
    assert 'id recorded, but no id was printed' in out.err
    assert app.issued() == ['c-0001']


@pytest.mark.parametrize('site', ['open', 'write-before', 'write-after',
                                  'close', 'unlock', 'metadata'])
@pytest.mark.parametrize('interruption', ['alarm', 'timeout'])
def test_issued_record_interruption_never_advises_resending(
        app, monkeypatch, capsys, tmp_path, site, interruption):
    # The CLI alarm and run_prompt's TimeoutError handler use different
    # state holders. Both must become conservative before any append I/O,
    # including when a write/close/unlock stalls after the row is visible.
    real_open, real_flock = open, ask.fcntl.flock
    writing = False
    metadata = str(tmp_path / 'metadata.json') if site == 'metadata' else None

    def interrupt():
        if interruption == 'alarm':
            REAL_SLEEP(1.4)  # interrupted by the CLI's actual one-second timer
            pytest.fail('the CLI deadline did not interrupt record I/O')
        raise TimeoutError('interrupted issued-record I/O')

    class Record:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def write(self, text):
            if site == 'write-before':
                interrupt()
            result = self.handle.write(text)
            self.handle.flush()
            if site == 'write-after':
                interrupt()
            return result

        def __exit__(self, exc_type, exc, tb):
            self.handle.close()
            if site == 'close' and exc_type is None:
                interrupt()

    def record_open(path, mode='r', *args, **kwargs):
        nonlocal writing
        if metadata is not None and path == metadata and mode == 'w':
            interrupt()
        if path == ask.ISSUED_PATH and mode == 'a':
            writing = True
            if site == 'open':
                interrupt()
            return Record(real_open(path, mode, *args, **kwargs))
        return real_open(path, mode, *args, **kwargs)

    def unlock(fd, op):
        if site == 'unlock' and writing and op == ask.fcntl.LOCK_UN:
            interrupt()
        return real_flock(fd, op)

    monkeypatch.setattr(ask, 'open', record_open, raising=False)
    monkeypatch.setattr(ask.fcntl, 'flock', unlock)
    if interruption == 'alarm':
        out = _send(monkeypatch, capsys, *(['--meta', metadata] if metadata else []))
        next_move = out.err.splitlines()[-1]
    else:
        clock = ask.SendClock(1)
        assert ask.run_prompt(app.page, {'id': 'W1', 'port': 9336},
                              PROMPT, clock=clock, meta_path=metadata) == 5
        out = capsys.readouterr()
        next_move = ask.main.next_move or ask.NEXT_MOVE[5]
    assert out.out == ''
    assert app.page.typed == [PROMPT]  # one send, never clicked again
    assert app.issued() == ([] if site in ('open', 'write-before') else ['c-0001'])
    assert "in the send's check stage" in out.err
    record_state = 'recorded' if metadata else 'may already be recorded'
    assert f'its id {record_state}, but no id was printed' in out.err
    assert 'no id was issued' not in out.err
    assert 'do not resend' in next_move
    assert 'rerun' not in next_move


def test_a_descendant_holding_command_pipes_does_not_extend_cleanup(
        monkeypatch, tmp_path):
    monkeypatch.setattr(ask.subprocess, 'Popen', REAL_POPEN)
    pidfile = tmp_path / 'descendant.pid'
    program = (
        'import os, time\n'
        'pid = os.fork()\n'
        'if pid == 0:\n'
        '    time.sleep(10)\n'
        'else:\n'
        f'    open({str(pidfile)!r}, "w").write(str(pid))\n'
    )
    started = time.monotonic()
    try:
        with cdp.bounded(started + 0.15):
            with pytest.raises(TimeoutError):
                ask.process_run([sys.executable, '-c', program],
                                capture_output=True)
        assert time.monotonic() - started < 0.35
    finally:
        if pidfile.exists():
            # Only the sleeper this test forked, never an app process.
            os.kill(int(pidfile.read_text()), ask.signal.SIGTERM)


def test_all_command_and_sleep_sites_share_the_deadline_boundary():
    # A future direct run()/sleep()/wait() must not silently bypass the
    # deadline. The detached reaper's *startup* uses the CLI's OS timer;
    # neither it nor process_run starts an unbounded wait/join in cleanup.
    tree = ast.parse(Path(ask.__file__).read_text())
    for function in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        for call in (n for n in ast.walk(function) if isinstance(n, ast.Call)):
            if not isinstance(call.func, ast.Attribute):
                continue
            obj, name = call.func.value, call.func.attr
            if isinstance(obj, ast.Name) and obj.id == 'subprocess':
                if name == 'run':
                    assert function.name == 'process_run'
                if name == 'Popen':
                    assert function.name in ('process_run', 'start_reaper')
            if isinstance(obj, ast.Name) and obj.id == 'time' and name == 'sleep':
                assert function.name == 'pause'
            assert name != 'wait'
            if name == 'join' and isinstance(obj, ast.Name):
                assert obj.id not in ('proc', 'thread')


def _full_pipe():
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    try:
        while True:
            os.write(writer, b'x' * 4096)
    except BlockingIOError:
        pass
    os.set_blocking(writer, True)
    return reader, writer


def test_a_stopped_stdout_reader_cannot_delay_a_send(app, monkeypatch, capsys):
    reader, writer = _full_pipe()
    output = os.fdopen(writer, 'w')
    try:
        monkeypatch.setattr(sys, 'stdout', output)
        out = _send(monkeypatch, capsys)
        assert 'id recorded, but no id was printed' in out.err
    finally:
        output.close()
        os.close(reader)


def test_timeout_and_next_do_not_wait_for_a_stopped_stderr_reader():
    reader, writer = _full_pipe()
    proc = _prompt_child('-', stderr=writer)
    try:
        assert proc.wait(timeout=1.6) == 5
        assert proc.stdout.read() == b''
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=2)
        proc.stdin.close()
        proc.stdout.close()
        os.close(reader)
        os.close(writer)


def test_send_restores_the_timer_handler_and_transport_bound(app, capsys):
    previous = ask.signal.getsignal(ask.signal.SIGALRM)
    timer = ask.signal.getitimer(ask.signal.ITIMER_REAL)
    started = time.monotonic()
    assert ask.main([PROMPT]) == 0
    assert ask.signal.getsignal(ask.signal.SIGALRM) == previous
    restored = ask.signal.getitimer(ask.signal.ITIMER_REAL)
    assert restored[1] == timer[1]
    if timer[0]:
        assert max(timer[0] - (time.monotonic() - started) - 0.1, 0) \
            <= restored[0] <= timer[0]
    else:
        assert restored == (0.0, 0.0)
    assert cdp._bound is None


@pytest.mark.parametrize('stage', ['insert', 'click'])
def test_cli_timer_drops_the_interrupted_connection_without_cleanup(
        app, monkeypatch, capsys, stage):
    peers = _wire(app, monkeypatch, STAGES[stage][0])
    out = _send(monkeypatch, capsys)
    assert f"in the send's {stage} stage" in out.err
    assert sum(line.startswith('TIMEOUT') for line in out.err.splitlines()) == 1
    assert out.out == ''
    hung = [peer for peer in peers if peer.hung]
    assert len(hung) == 1 and hung[0].after == []
    assert sum('send_guard_send: true' in js for js in hung[0].seen) <= 1


@pytest.mark.parametrize('result', ['refusal', 'connection-error'])
def test_diagnostic_backpressure_at_return_is_also_a_timeout(monkeypatch, result):
    reader, writer = _full_pipe()
    output = os.fdopen(writer, 'w')
    def refused():
        refused.clock = ask.SendClock(0.1)
        refused.clock.stage = 'claim'
        refused.next_move = 'retry'
        if result == 'connection-error':
            raise cdp.CDPError('offline peer')
        return 2
    monkeypatch.setattr(ask, 'main', refused)
    monkeypatch.setattr(sys, 'stderr', output)
    started = time.monotonic()
    try:
        assert ask.run() == 5
        assert time.monotonic() - started < 0.25
    finally:
        output.close()
        os.close(reader)

