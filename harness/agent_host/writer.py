from __future__ import annotations

import asyncio
import fcntl
import os
import socket
import time

from . import agentdir

QUEUE_LIMIT = 256 << 20
# The bytes written in one turn of the loop, and the socket's send buffer.
TURN_LIMIT = 1 << 18


class HostGone(OSError):
    pass


class WriterHeld(OSError):
    pass


class Writer:
    def __init__(self, agent, loop=None):
        self.agent = agent
        self.loop = loop
        self.lock_fd = None
        self.sock = None
        self.taken = False
        self.queue = []
        self.queued = 0
        self.registered = False
        self.on_gone = None
        self.gone = False


    def take_lock(self):
        if self.lock_fd is not None:
            return
        descriptor = os.open(self.agent.file(agentdir.WRITER_LOCK), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(descriptor)
            raise WriterHeld(f'{self.agent.id}: another serve holds writer.lock') from None
        self.lock_fd = descriptor

    def open(self):
        self.take_lock()
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.setblocking(False)
        try:
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, TURN_LIMIT)
            with agentdir.socket_directory(self.agent.path):
                connection.connect(agentdir.SOCKET)
        except (FileNotFoundError, ConnectionRefusedError, BlockingIOError):
            connection.close()
            raise HostGone(f'{self.agent.id}: the socket has no host') from None
        except OSError:
            connection.close()
            raise
        self.sock = connection

    def disconnect(self):
        if self.registered and self.loop is not None:
            self.loop.remove_writer(self.sock.fileno())
            self.registered = False
        if self.sock is not None:
            self.sock.close()
            self.sock = None
        self.taken = False

    def reopen(self):
        self.disconnect()
        self.queue.clear()
        self.queued = 0
        self.gone = False
        self.open()

    def take_answer(self):
        """Whether the host has recorded taking this connection, after which
        lines are sent on it."""
        if not self.taken:
            try:
                answer = self.sock.recv(1)
            except BlockingIOError:
                return False
            except OSError:
                answer = b''
            if not answer:
                raise HostGone(f'{self.agent.id}: the host ended')
            self.taken = True
            self.flush()
        return True

    async def handshake(self, timeout=10.0):
        until = time.monotonic() + timeout
        while not self.take_answer():
            if time.monotonic() > until or not self.agent.host_alive():
                raise HostGone(f'{self.agent.id}: the host did not take the connection')
            await asyncio.sleep(0.01)

    def attach(self):
        self.open()
        if not agentdir.wait_for(self.take_answer, 10.0):
            raise HostGone(f'{self.agent.id}: the host did not take the connection')


    def send(self, data):
        if self.gone:
            raise HostGone(f'{self.agent.id}: the host ended')
        if self.sock is None:
            raise HostGone(f'{self.agent.id}: the socket is not open')
        if self.queued + len(data) > QUEUE_LIMIT:
            raise OSError(f'{self.agent.id}: more than {QUEUE_LIMIT} bytes wait for the vendor')
        self.queue.append(memoryview(data))
        self.queued += len(data)
        # While the loop watches the socket, it alone writes: one bounded amount per turn.
        if not self.registered:
            self.flush()

    def flush(self):
        if not self.taken:
            return
        left = TURN_LIMIT
        while self.queue and left > 0:
            chunk = self.queue[0]
            try:
                written = self.sock.send(chunk[:left])
            except BlockingIOError:
                break
            except OSError:
                self.fail()
                return
            left -= written
            self.queued -= written
            if written == len(chunk):
                self.queue.pop(0)
            else:
                self.queue[0] = chunk[written:]
        self.arm()

    def drain(self, timeout=30.0):
        import select
        until = time.monotonic() + timeout
        while self.queue and not self.gone:
            self.flush()
            if self.queue:
                if time.monotonic() > until:
                    raise TimeoutError(f'{self.agent.id}: the vendor did not read what waits for it')
                select.select([], [self.sock], [], 0.1)

    def arm(self):
        if self.loop is None:
            return
        if self.queue and not self.registered:
            self.loop.add_writer(self.sock.fileno(), self.flush)
            self.registered = True
        elif not self.queue and self.registered:
            self.loop.remove_writer(self.sock.fileno())
            self.registered = False

    def fail(self):
        self.gone = True
        self.queue.clear()
        self.queued = 0
        self.arm()
        if self.on_gone:
            self.on_gone()

    def close(self):
        self.disconnect()
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None
