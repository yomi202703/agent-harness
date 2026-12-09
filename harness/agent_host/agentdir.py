"""An agent's directory, its record and the Supervisor's side of the host
(docs/specs/agent-host.md items 2 and 3).

    <agents root>/<agent id>/
        start.json     what the agent was first started with
        record.jsonl   every line in and out, with the host's own notes (record.jsonl.gz once closed)
        in.fifo        the host's input, written only by the Supervisor's `serve`
        host.pid       the host's process id; the host holds a lock on this file while it runs
        writer.lock    held by the `serve` that writes the FIFO
        cursor.json    what the Supervisor has handled of the record

The Supervisor makes the agents root and each directory with mode 0700 and the
FIFO with mode 0600, whatever the umask.
"""
from __future__ import annotations

import fcntl
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

START = 'start.json'
RECORD = 'record.jsonl'
RECORD_GZ = 'record.jsonl.gz'
FIFO = 'in.fifo'
PID_FILE = 'host.pid'
WRITER_LOCK = 'writer.lock'
CURSOR = 'cursor.json'
HOST = Path(__file__).resolve().with_name('host.py')


def private_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def new_agent_id():
    return 'a-' + uuid.uuid4().hex[:12]


def write_json(path, value):
    """Replace a small file whole: a reader sees the old or the new, never a part."""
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

    # --- files ----------------------------------------------------------------------------------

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
        """Make the directory, the FIFO and `start.json`, with their modes whatever the umask."""
        private_directory(self.path.parent)
        private_directory(self.path)
        fifo = self.file(FIFO)
        if not fifo.exists():
            os.mkfifo(fifo, 0o600)
        os.chmod(fifo, 0o600)
        self.save_start(start)
        self.file(RECORD).touch(mode=0o600)
        os.chmod(self.file(RECORD), 0o600)

    # --- the host -------------------------------------------------------------------------------

    def host_pid(self):
        try:
            return int(self.file(PID_FILE).read_text().strip())
        except (OSError, ValueError):
            return None

    def host_alive(self):
        """A host holds an exclusive lock on its pid file for as long as it runs, so the lock tells a
        live host from a process that took its number, and a vendor that inherited nothing from one."""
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

    def spawn_host(self, argv, env, cwd, grace=None, log=None):
        """Start the host as the leader of a session and process group of its own."""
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

    # --- the record -----------------------------------------------------------------------------

    def record_size(self):
        try:
            return self.file(RECORD).stat().st_size
        except OSError:
            return 0

    def read(self, offset=0):
        """The whole lines of the record from `offset`: ([entry], offset after them). An entry is its
        line's object with `at`, its offset, and `end`, the offset after it. A part of a line is not read."""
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
        """Compress the record when the agent is closed; nothing else is removed."""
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
    """The last host note of the record about its vendor: start or exit."""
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
