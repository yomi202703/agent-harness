from __future__ import annotations

import asyncio
import errno
import fcntl
import os
import signal
import time

from . import agentdir

QUEUE_LIMIT = 256 << 20


class HostGone(OSError):
    pass


class WriterHeld(OSError):
    pass


class Writer:
    def __init__(self, agent, loop=None):
        self.agent = agent
        self.loop = loop
        self.lock_fd = None
        self.fd = None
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
        try:
            self.fd = os.open(self.agent.file(agentdir.FIFO), os.O_WRONLY | os.O_NONBLOCK)
        except OSError as error:
            if error.errno == errno.ENXIO:
                raise HostGone(f'{self.agent.id}: the FIFO has no host') from None
            raise

    def reopen(self):
        if self.registered and self.loop is not None:
            self.loop.remove_writer(self.fd)
            self.registered = False
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        self.queue.clear()
        self.queued = 0
        self.gone = False
        self.open()

    def handshake_request(self):
        pid = self.agent.host_pid()
        if not pid:
            raise HostGone(f'{self.agent.id}: no host process id')
        before = self.agent.record_size()
        try:
            os.kill(pid, signal.SIGUSR1)
        except ProcessLookupError:
            raise HostGone(f'{self.agent.id}: the host ended') from None
        return before

    def answered(self, before):
        entries, _ = self.agent.read(before)
        for entry in entries:
            if entry.get('s') == 'drop':
                return entry
        return None

    async def handshake(self, timeout=10.0):
        before = self.handshake_request()
        until = time.monotonic() + timeout
        while True:
            answer = self.answered(before)
            if answer:
                return answer
            if time.monotonic() > until or not self.agent.host_alive():
                raise HostGone(f'{self.agent.id}: the host gave no answer to SIGUSR1')
            await asyncio.sleep(0.01)

    def attach(self):
        self.open()
        before = self.handshake_request()
        answer = agentdir.wait_for(lambda: self.answered(before), 10.0)
        if not answer:
            raise HostGone(f'{self.agent.id}: the host gave no answer to SIGUSR1')
        return answer


    def send(self, data):
        if self.gone:
            raise HostGone(f'{self.agent.id}: the host ended')
        if self.fd is None:
            raise HostGone(f'{self.agent.id}: the FIFO is not open')
        if self.queued + len(data) > QUEUE_LIMIT:
            raise OSError(f'{self.agent.id}: more than {QUEUE_LIMIT} bytes wait for the vendor')
        self.queue.append(data)
        self.queued += len(data)
        self.flush()

    def flush(self):
        while self.queue:
            chunk = self.queue[0]
            try:
                written = os.write(self.fd, chunk)
            except BlockingIOError:
                break
            except OSError as error:
                if error.errno == errno.EINTR:
                    continue
                self.fail()
                return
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
                select.select([], [self.fd], [], 0.1)

    def arm(self):
        if self.loop is None:
            return
        if self.queue and not self.registered:
            self.loop.add_writer(self.fd, self.flush)
            self.registered = True
        elif not self.queue and self.registered:
            self.loop.remove_writer(self.fd)
            self.registered = False

    def fail(self):
        self.gone = True
        self.queue.clear()
        self.queued = 0
        self.arm()
        if self.on_gone:
            self.on_gone()

    def close(self):
        if self.registered and self.loop is not None:
            self.loop.remove_writer(self.fd)
            self.registered = False
        for name in ('fd', 'lock_fd'):
            descriptor = getattr(self, name)
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
                setattr(self, name, None)
