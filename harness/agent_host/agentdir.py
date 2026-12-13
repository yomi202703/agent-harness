from __future__ import annotations

from contextlib import contextmanager
import fcntl
import gzip
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid

START = 'start.json'
RECORD = 'record.jsonl'
RECORD_GZ = 'record.jsonl.gz'
SOCKET = 'in.sock'
# The named pipe an earlier host took its input through; only its removal is left.
OLD_PIPE = 'in.fifo'
PID_FILE = 'host.pid'
WRITER_LOCK = 'writer.lock'
CURSOR = 'cursor.json'
HOST = Path(__file__).resolve().with_name('host.py')
_CWD_LOCK = threading.Lock()


@contextmanager
def socket_directory(path):
    """Inside `path`, so that a unix socket there is bound or connected by its
    short name, whatever the path's length. The caller awaits nothing meanwhile."""
    with _CWD_LOCK:
        previous = os.open('.', os.O_RDONLY)
        try:
            os.chdir(path)
            yield
        finally:
            os.fchdir(previous)
            os.close(previous)


def private_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def new_agent_id():
    return 'a-' + uuid.uuid4().hex[:12]


def write_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + f'.{os.getpid()}.tmp')
    temporary.write_text(json.dumps(value, indent=1, sort_keys=True))
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


class AgentDir:
    def __init__(self, path):
        self.path = Path(path)
        self.id = self.path.name


    def file(self, name):
        return self.path / name

    @property
    def start(self):
        return read_json(self.file(START), {})

    def save_start(self, value):
        write_json(self.file(START), value)

    @property
    def cursor(self):
        return read_json(self.file(CURSOR), {})

    def save_cursor(self, value):
        write_json(self.file(CURSOR), value)

    def create(self, start):
        private_directory(self.path.parent)
        private_directory(self.path)
        self.save_start(start)
        self.file(RECORD).touch(mode=0o600)
        os.chmod(self.file(RECORD), 0o600)


    def host_pid(self):
        try:
            return int(self.file(PID_FILE).read_text().strip())
        except (OSError, ValueError):
            return None

    def host_alive(self):
        try:
            descriptor = os.open(self.file(PID_FILE), os.O_RDWR)
        except OSError:
            return False
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            return False
        finally:
            os.close(descriptor)

    def takes_only_a_pipe(self):
        """A live host started before the input was a socket."""
        return self.file(OLD_PIPE).exists() and not self.file(SOCKET).exists() and self.host_alive()

    def drop_old_pipe(self):
        """Removes the pipe of a host that is not alive, and nothing else, holding
        the lock a host of this directory holds."""
        pipe = self.file(OLD_PIPE)
        try:
            if not stat.S_ISFIFO(os.lstat(pipe).st_mode):
                return False
            descriptor = os.open(self.file(PID_FILE), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return False
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
            pipe.unlink(missing_ok=True)
            return True
        finally:
            os.close(descriptor)

    def spawn_host(self, argv, env, cwd, grace=None, log=None):
        command = [sys.executable, str(HOST), '--dir', str(self.path)]
        if grace is not None:
            command += ['--grace', str(grace)]
        command += ['--', *argv]
        err = open(self.path / 'host.err', 'ab') if log is None else log
        try:
            return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=err, stderr=err,
                                    close_fds=True, start_new_session=True)
        finally:
            if log is None:
                err.close()


    def record_size(self):
        try:
            return self.file(RECORD).stat().st_size
        except OSError:
            return 0

    def read(self, offset=0):
        entries = []
        try:
            with open(self.file(RECORD), 'rb') as stream:
                stream.seek(offset)
                data = stream.read()
        except OSError:
            return entries, offset
        position = offset
        while True:
            end = data.find(b'\n')
            if end < 0:
                break
            raw, data = data[:end], data[end + 1:]
            try:
                entry = json.loads(raw)
            except ValueError:
                entry = dict(s='bad', line=raw.decode('utf-8', 'replace'))
            if isinstance(entry, dict):
                entry['at'], entry['end'] = position, position + end + 1
                entries.append(entry)
            position += end + 1
        return entries, position

    def gzip_record(self):
        source, target = self.file(RECORD), self.file(RECORD_GZ)
        if not source.exists():
            return False
        temporary = target.with_name(target.name + '.tmp')
        with open(source, 'rb') as plain, gzip.open(temporary, 'wb') as packed:
            shutil.copyfileobj(plain, packed)
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
        source.unlink()
        return True


def agents_root(main_checkout, configured=None):
    return Path(configured) if configured else Path(main_checkout) / 'outputs' / 'agents'


def list_agents(root):
    root = Path(root)
    if not root.is_dir():
        return []
    return [AgentDir(p) for p in sorted(root.iterdir()) if (p / START).exists()]


def last_control(entries):
    for entry in reversed(entries):
        if entry.get('s') in ('start', 'exit'):
            return entry
    return None


def wait_for(function, timeout, interval=0.02):
    until = time.monotonic() + timeout
    while True:
        value = function()
        if value:
            return value
        if time.monotonic() >= until:
            return value
        time.sleep(interval)
