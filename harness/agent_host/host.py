#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from one_line_parser import OneLineParser
from harness.agent_host.agentdir import SOCKET, socket_directory

RECORD = 'record.jsonl'
PID_FILE = 'host.pid'
PENDING_LIMIT = 4 << 20
CHUNK = 1 << 16
DEFAULT_GRACE = 30.0
KILL_WAIT = 5.0
DRAIN_WAIT = 2.0
LOCK_WAIT = 2.0


def set_nonblocking(fd):
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)


def listen(directory):
    """The socket the Supervisor's lines come in through. The caller holds
    host.pid, so a socket already there is an earlier host's."""
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    with socket_directory(directory):
        Path(SOCKET).unlink(missing_ok=True)
        listener.bind(SOCKET)
        os.chmod(SOCKET, 0o600)
    listener.listen(8)
    listener.setblocking(False)
    return listener


class Host:
    def __init__(self, directory, argv, grace=DEFAULT_GRACE):
        self.directory = Path(directory)
        self.argv = argv
        self.grace = grace
        self.record_fd = os.open(self.directory / RECORD, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        self.selector = selectors.DefaultSelector()
        self.process = None
        self.listener = None
        self.connection = None
        self.taken = 0
        # Another connection waits, so the one in hand is read to its end however much the vendor still has to read.
        self.draining = False
        self.stdin_fd = None
        self.pending = bytearray()
        self.partial = bytearray()
        self.buffers = {'out': bytearray(), 'err': bytearray()}
        self.open_streams = set()
        self.closing = False
        self.close_at = None
        self.kill_at = None
        self.exited_at = None
        self.wake_read, self.wake_write = os.pipe()
        set_nonblocking(self.wake_read)
        set_nonblocking(self.wake_write)
        self.listening = False
        self.reading = False


    def append(self, stream, **fields):
        line = json.dumps(dict(t=time.time(), s=stream, **fields), ensure_ascii=False) + '\n'
        data = line.encode('utf-8', 'replace')
        view = memoryview(data)
        while view:
            written = os.write(self.record_fd, view)
            view = view[written:]


    def signalled(self, number, frame):
        if number == signal.SIGTERM and not self.closing:
            self.closing = True
            self.close_at = time.monotonic()
        try:
            os.write(self.wake_write, b'x')
        except OSError:
            pass


    def take_lines(self, data):
        self.partial += data
        end = self.partial.rfind(b'\n')
        if end < 0:
            return
        whole, rest = bytes(self.partial[:end + 1]), bytes(self.partial[end + 1:])
        self.partial = bytearray(rest)
        for line in whole.split(b'\n')[:-1]:
            self.append('in', line=line.decode('utf-8', 'replace'))
            self.pending += line + b'\n'

    def take_connection(self):
        """A new connection is taken only after the one before it was read to its
        end, so that its lines come after all of those."""
        if self.connection is not None:
            self.draining = True
            self.read_connection()
            if self.connection is not None:
                return
        try:
            connection, _ = self.listener.accept()
        except (BlockingIOError, ConnectionAbortedError):
            return
        connection.setblocking(False)
        self.connection = connection
        self.taken += 1
        self.append('take', conn=self.taken)
        try:
            connection.send(b'\x01')
        except OSError:
            pass

    def read_connection(self):
        while self.connection is not None:
            if not self.draining and len(self.pending) >= PENDING_LIMIT:
                return
            try:
                data = self.connection.recv(CHUNK)
            except BlockingIOError:
                return
            except OSError:
                data = b''
            if not data:
                self.end_connection()
                return
            self.take_lines(data)

    def end_connection(self):
        """The end of a connection is not the end of the vendor's input."""
        if self.reading:
            self.selector.unregister(self.connection)
            self.reading = False
        self.connection.close()
        self.connection = None
        self.draining = False
        self.append('drop', bytes=len(self.partial), conn=self.taken)
        self.partial = bytearray()

    def write_stdin(self):
        if self.stdin_fd is None or not self.pending:
            return
        try:
            written = os.write(self.stdin_fd, memoryview(self.pending)[:CHUNK])
        except BlockingIOError:
            return
        except OSError:
            self.pending.clear()
            self.close_stdin()
            return
        del self.pending[:written]

    def close_stdin(self):
        if self.stdin_fd is None:
            return
        try:
            self.selector.unregister(self.stdin_fd)
        except (KeyError, ValueError):
            pass
        try:
            self.process.stdin.close()
        except OSError:
            pass
        self.stdin_fd = None


    def read_stream(self, name, fd):
        try:
            data = os.read(fd, CHUNK)
        except BlockingIOError:
            return
        except OSError:
            data = b''
        buffer = self.buffers[name]
        if data:
            buffer += data
            while True:
                end = buffer.find(b'\n')
                if end < 0:
                    break
                line = bytes(buffer[:end])
                del buffer[:end + 1]
                self.append(name, line=line.decode('utf-8', 'replace'))
            return
        if buffer:
            self.append(name, line=bytes(buffer).decode('utf-8', 'replace'))
            buffer.clear()
        self.selector.unregister(fd)
        self.open_streams.discard(name)


    def update_registration(self):
        wants_listener = self.listener is not None and not self.draining
        if wants_listener and not self.listening:
            self.selector.register(self.listener, selectors.EVENT_READ, 'listener')
            self.listening = True
        elif not wants_listener and self.listening:
            self.selector.unregister(self.listener)
            self.listening = False
        wants_lines = self.connection is not None and (
            self.draining or not self.closing and len(self.pending) < PENDING_LIMIT)
        if wants_lines and not self.reading:
            self.selector.register(self.connection, selectors.EVENT_READ, 'connection')
            self.reading = True
        elif not wants_lines and self.reading:
            self.selector.unregister(self.connection)
            self.reading = False
        if self.stdin_fd is not None:
            try:
                key = self.selector.get_key(self.stdin_fd)
            except KeyError:
                key = None
            if self.pending and key is None:
                self.selector.register(self.stdin_fd, selectors.EVENT_WRITE, 'stdin')
            elif not self.pending and key is not None:
                self.selector.unregister(self.stdin_fd)


    def run(self):
        signal.signal(signal.SIGTERM, self.signalled)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
        self.listener = listen(self.directory)
        try:
            self.process = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, close_fds=True)
        except OSError as error:
            self.append('exit', status=127, closing=False, error=str(error))
            return 127
        self.append('start', pid=self.process.pid)
        self.stdin_fd = self.process.stdin.fileno()
        set_nonblocking(self.stdin_fd)
        for name, stream in (('out', self.process.stdout), ('err', self.process.stderr)):
            set_nonblocking(stream.fileno())
            self.selector.register(stream.fileno(), selectors.EVENT_READ, name)
            self.open_streams.add(name)
        self.selector.register(self.wake_read, selectors.EVENT_READ, 'wake')
        self.update_registration()
        while True:
            for key, _ in self.selector.select(timeout=self.timeout()):
                tag = key.data
                if tag == 'wake':
                    try:
                        os.read(self.wake_read, 4096)
                    except BlockingIOError:
                        pass
                elif tag == 'listener':
                    self.take_connection()
                elif tag == 'connection':
                    self.read_connection()
                elif tag == 'stdin':
                    self.write_stdin()
                else:
                    self.read_stream(tag, key.fd)
            self.write_stdin()
            self.step_closing()
            self.update_registration()
            if self.process.poll() is not None:
                if self.exited_at is None:
                    self.exited_at = time.monotonic()
                if not self.open_streams or time.monotonic() - self.exited_at > DRAIN_WAIT:
                    break
        status = self.process.wait()
        self.close_stdin()
        self.append('exit', status=status, closing=self.closing)
        return 0

    def timeout(self):
        if self.closing:
            return 0.05
        return 1.0

    def step_closing(self):
        if not self.closing or self.process.poll() is not None:
            return
        now = time.monotonic()
        if self.stdin_fd is not None and not self.pending:
            self.close_stdin()
        if now - self.close_at >= self.grace and self.kill_at is None:
            self.close_stdin()
            self.process.terminate()
            self.kill_at = now + KILL_WAIT
        elif self.kill_at is not None and now >= self.kill_at:
            self.process.kill()


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument('--dir', required=True, type=Path)
    parser.add_argument('--grace', type=float, default=DEFAULT_GRACE)
    parser.add_argument('vendor', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    vendor = args.vendor[1:] if args.vendor[:1] == ['--'] else args.vendor
    if not vendor:
        print('host: no vendor argv', file=sys.stderr)
        return 2
    pid_file = os.open(args.dir / PID_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    until = time.monotonic() + LOCK_WAIT
    while True:
        try:
            fcntl.flock(pid_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= until:
                print('host: another host holds this agent', file=sys.stderr)
                return 3
            time.sleep(0.01)
    os.ftruncate(pid_file, 0)
    os.write(pid_file, f'{os.getpid()}\n'.encode())
    return Host(args.dir, vendor, args.grace).run()


if __name__ == '__main__':
    raise SystemExit(main())
