#!/usr/bin/env python3
"""The host: one process per agent that owns one vendor process
(docs/specs/agent-host.md item 2).

    host.py --dir AGENT_DIRECTORY [--grace SECONDS] -- VENDOR_ARGV...

The Supervisor starts it as the leader of a session of its own, with the
working directory and environment the vendor is to have, so ending or
restarting the Supervisor leaves it running. The host

- starts the vendor with that argv, working directory and environment;
- reads the vendor's standard output and error at all times and appends each
  line to `record.jsonl`;
- takes lines from `in.fifo`, appends each to the record and writes it to the
  vendor's standard input unchanged; it holds a write end of the FIFO itself,
  so it never reads an end of input while no Supervisor writes;
- on the vendor's exit appends its status and exits;
- on SIGTERM closes the vendor's standard input, waits a bounded time and then
  ends it;
- on SIGUSR1 relays each whole line the FIFO holds, drops the bytes after its
  last newline and records how many it dropped.

It judges nothing and knows no vendor. It imports nothing outside the standard
library.
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from one_line_parser import OneLineParser  # noqa: E402

RECORD = 'record.jsonl'
FIFO = 'in.fifo'
PID_FILE = 'host.pid'
# While the vendor has not read this much of what is waiting for it, the host
# reads no more from the FIFO, so a vendor that reads nothing fills the FIFO and
# holds back only its own agent's lines.
PENDING_LIMIT = 4 << 20
CHUNK = 1 << 16
DEFAULT_GRACE = 30.0
KILL_WAIT = 5.0
DRAIN_WAIT = 2.0
LOCK_WAIT = 2.0


def set_nonblocking(fd):
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)


class Host:
    def __init__(self, directory, argv, grace=DEFAULT_GRACE):
        self.directory = Path(directory)
        self.argv = argv
        self.grace = grace
        self.record_fd = os.open(self.directory / RECORD, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        self.selector = selectors.DefaultSelector()
        self.process = None
        self.fifo_fd = None
        self.stdin_fd = None
        self.pending = bytearray()      # lines taken from the FIFO, not yet written to the vendor
        self.partial = bytearray()      # bytes after the last newline read from the FIFO
        self.buffers = {'out': bytearray(), 'err': bytearray()}
        self.open_streams = set()
        self.closing = False
        self.close_at = None            # when the grace ends
        self.kill_at = None
        self.relay_requested = False
        self.exited_at = None
        self.wake_read, self.wake_write = os.pipe()
        set_nonblocking(self.wake_read)
        set_nonblocking(self.wake_write)
        self.fifo_reading = False

    # --- the record -----------------------------------------------------------------------------

    def append(self, stream, **fields):
        line = json.dumps(dict(t=time.time(), s=stream, **fields), ensure_ascii=False) + '\n'
        data = line.encode('utf-8', 'replace')
        view = memoryview(data)
        while view:
            written = os.write(self.record_fd, view)
            view = view[written:]

    # --- signals --------------------------------------------------------------------------------

    def signalled(self, number, frame):
        if number == signal.SIGTERM and not self.closing:
            self.closing = True
            self.close_at = time.monotonic()
        elif number == signal.SIGUSR1:
            self.relay_requested = True
        try:
            os.write(self.wake_write, b'x')
        except OSError:
            pass

    # --- lines in -------------------------------------------------------------------------------

    def take_lines(self, data):
        """Whole lines of `data` after the bytes held over; the rest is held over."""
        self.partial += data
        end = self.partial.rfind(b'\n')
        if end < 0:
            return
        whole, rest = bytes(self.partial[:end + 1]), bytes(self.partial[end + 1:])
        self.partial = bytearray(rest)
        for line in whole.split(b'\n')[:-1]:
            self.append('in', line=line.decode('utf-8', 'replace'))
            self.pending += line + b'\n'

    def read_fifo(self, everything=False):
        while True:
            if not everything and len(self.pending) >= PENDING_LIMIT:
                return
            try:
                data = os.read(self.fifo_fd, CHUNK)
            except BlockingIOError:
                return
            except OSError as error:
                if error.errno == errno.EINTR:
                    continue
                raise
            if not data:
                return
            self.take_lines(data)

    def relay(self):
        """The answer to SIGUSR1: the lines the FIFO holds go on, the cut part of a line does not."""
        self.read_fifo(everything=True)
        dropped = len(self.partial)
        self.partial = bytearray()
        self.append('drop', bytes=dropped)
        self.update_registration()

    def write_stdin(self):
        if self.stdin_fd is None or not self.pending:
            return
        try:
            written = os.write(self.stdin_fd, memoryview(self.pending)[:CHUNK])
        except BlockingIOError:
            return
        except OSError:
            # The vendor closed its input or ended: what waits for it has no reader.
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

    # --- lines out ------------------------------------------------------------------------------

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

    # --- registration ---------------------------------------------------------------------------

    def update_registration(self):
        wants_fifo = self.fifo_fd is not None and not self.closing and len(self.pending) < PENDING_LIMIT
        if wants_fifo and not self.fifo_reading:
            self.selector.register(self.fifo_fd, selectors.EVENT_READ, 'fifo')
            self.fifo_reading = True
        elif not wants_fifo and self.fifo_reading:
            self.selector.unregister(self.fifo_fd)
            self.fifo_reading = False
        if self.stdin_fd is not None:
            try:
                key = self.selector.get_key(self.stdin_fd)
            except KeyError:
                key = None
            if self.pending and key is None:
                self.selector.register(self.stdin_fd, selectors.EVENT_WRITE, 'stdin')
            elif not self.pending and key is not None:
                self.selector.unregister(self.stdin_fd)

    # --- the run --------------------------------------------------------------------------------

    def run(self):
        for number in (signal.SIGTERM, signal.SIGUSR1):
            signal.signal(number, self.signalled)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
        # Read and write end in one open: no reader's end of input while no Supervisor writes.
        self.fifo_fd = os.open(self.directory / FIFO, os.O_RDWR | os.O_NONBLOCK)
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
                elif tag == 'fifo':
                    self.read_fifo()
                elif tag == 'stdin':
                    self.write_stdin()
                else:
                    self.read_stream(tag, key.fd)
            if self.relay_requested:
                self.relay_requested = False
                self.relay()
            self.write_stdin()
            self.step_closing()
            self.update_registration()
            if self.process.poll() is not None:
                # What the vendor wrote before it ended is read to its end, but a
                # child that kept the pipes open does not hold the host.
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
        """SIGTERM is the word to close: close the vendor's input, wait, then end it."""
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
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dir', required=True, type=Path)
    parser.add_argument('--grace', type=float, default=DEFAULT_GRACE)
    parser.add_argument('vendor', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    vendor = args.vendor[1:] if args.vendor[:1] == ['--'] else args.vendor
    if not vendor:
        print('host: no vendor argv', file=sys.stderr)
        return 2
    pid_file = os.open(args.dir / PID_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    # A Supervisor's look at whether a host runs holds a shared lock for a moment; only a lock still held after
    # LOCK_WAIT is another host's.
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
