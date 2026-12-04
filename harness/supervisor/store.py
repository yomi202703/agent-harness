"""The Supervisor's registry connection, shared by `serve`, every step's launch
and every command that hands a request over (docs/specs/farm-rebuild.md items 5
and 6).

The registry is one SQLite file in WAL mode with four tables: `registry`, the
one JSON row `serve` rewrites, and `steps`, `requests` and `workers` (the items
and answers of live round workers, docs/specs/worker-alive.md), each a key
(`INTEGER PRIMARY KEY AUTOINCREMENT`) and one JSON object, so a later change to
what an entry or a request holds changes no table's columns. Every connection
opens it with `synchronous=FULL` and `fullfsync=ON` and begins each write with
`BEGIN IMMEDIATE`; every connection but `serve`'s sets `wal_autocheckpoint=0`.
A write that still finds the registry held fails with SQLite's error and is not
tried again.
"""
from __future__ import annotations

import fcntl
import json
import os
import sqlite3
import struct
import sys
import time
from contextlib import contextmanager
from pathlib import Path

REGISTRY = 'registry.sqlite3'
WAKE = 'registry.wake'
SCHEMA = (
    'CREATE TABLE IF NOT EXISTS registry (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS steps (key INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS requests (key INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS workers (key INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)',
)
# struct flock (sys/fcntl.h). A lock another process holds with `flock` can be
# read with F_GETLK without taking it.
FLOCK = '@qqihh' if sys.platform == 'darwin' else '@hhqqi4x'


def state_directory() -> Path:
    return Path(os.environ.get('AGENT_SUPERVISOR_STATE_DIR',
                '~/.local/state/agent-harness/supervisor')).expanduser().resolve()


def private_directory(path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


class Store:
    """One connection. `serve` passes `serve=True` and keeps SQLite's default
    checkpointing; every other writer never checkpoints."""

    def __init__(self, directory, *, serve=False, readonly=False):
        self.directory = Path(directory)
        database = self.directory / REGISTRY
        self.depth = 0
        if readonly:
            self.db = sqlite3.connect(f'{database.as_uri()}?mode=ro', uri=True, isolation_level=None)
            return
        private_directory(self.directory)
        self.db = sqlite3.connect(database, isolation_level=None)
        os.chmod(database, 0o600)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA fullfsync=ON')
        if not serve:
            self.db.execute('PRAGMA wal_autocheckpoint=0')
        for statement in SCHEMA:
            self.db.execute(statement)

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        """One write transaction; a nested one joins the outer."""
        if self.depth:
            self.depth += 1
            try:
                yield
            finally:
                self.depth -= 1
            return
        self.db.execute('BEGIN IMMEDIATE')
        self.depth = 1
        try:
            yield
        except BaseException:
            self.depth = 0
            self.db.execute('ROLLBACK')
            raise
        else:
            self.depth = 0
            self.db.execute('COMMIT')

    # The JSON row of `serve`.

    def read_state(self):
        row = self.db.execute('SELECT data FROM registry WHERE id=1').fetchone()
        return row[0] if row else None

    def write_state(self, data):
        with self.transaction():
            self.db.execute('INSERT OR REPLACE INTO registry VALUES(1, ?)', (data,))

    # `steps`, `requests` and `workers`: a key and one JSON object each.

    def add(self, table, value) -> int:
        with self.transaction():
            return self.db.execute(f'INSERT INTO {table} (data) VALUES (?)',
                                   (json.dumps(value, sort_keys=True),)).lastrowid

    def get(self, table, key):
        row = self.db.execute(f'SELECT data FROM {table} WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self, table) -> list[tuple[int, dict]]:
        return [(key, json.loads(data)) for key, data in
                self.db.execute(f'SELECT key, data FROM {table} ORDER BY key')]

    def update(self, table, key, change):
        """Read the object inside the write transaction, give it to `change`
        and write it back with only that change; None when it is gone, which a
        drop removed, and nothing is written."""
        with self.transaction():
            current = self.get(table, key)
            if current is None:
                return None
            change(current)
            self.db.execute(f'UPDATE {table} SET data=? WHERE key=?', (json.dumps(current, sort_keys=True), key))
            return current

    def delete(self, table, key):
        with self.transaction():
            self.db.execute(f'DELETE FROM {table} WHERE key=?', (key,))


def locked(path) -> bool:
    """Whether another process holds a lock on `path`, read with F_GETLK
    without waiting and without taking it."""
    try:
        stream = Path(path).open('rb')
    except FileNotFoundError:
        return False
    with stream:
        query = (struct.pack(FLOCK, 0, 0, 0, fcntl.F_WRLCK, 0) if sys.platform == 'darwin'
                 else struct.pack(FLOCK, fcntl.F_WRLCK, 0, 0, 0, 0))
        answer = struct.unpack(FLOCK, fcntl.fcntl(stream, fcntl.F_GETLK, query))
        return (answer[3] if sys.platform == 'darwin' else answer[0]) != fcntl.F_UNLCK


def lock_held(directory) -> bool:
    """Whether a Supervisor holds `supervisor.lock`."""
    return locked(Path(directory) / 'supervisor.lock')


def wake(directory):
    """Set the times of `registry.wake`, which wakes the Supervisor; it does not
    create the file, which only `serve` does."""
    os.utime(Path(directory) / WAKE)


def serve_err_tail(directory, lines=20) -> str:
    try:
        return ''.join((Path(directory) / 'serve.err').read_text(errors='replace').splitlines(keepends=True)[-lines:])
    except OSError:
        return ''


class NotHandedOver(ValueError):
    """The request's row was not written, so the request was not handed over."""


def hand_over(directory, request) -> str:
    """Write a request as one row of the request table; once it has committed it
    counts as handed over. Then set the times of `registry.wake` and say whether
    a Supervisor holds its lock. When the write fails, NotHandedOver carries
    SQLite's error and says the request was not handed over."""
    directory = Path(directory)
    try:
        store = Store(directory)
        try:
            store.add('requests', dict(request, taken=False, at=time.time()))
        finally:
            store.close()
    except (OSError, sqlite3.Error) as error:
        raise NotHandedOver(f'The request was not handed over: {type(error).__name__}: {error}') from error
    note = ''
    try:
        wake(directory)
    except OSError as error:
        note = f' Setting the times of registry.wake failed ({error}); the request is kept all the same.'
    if lock_held(directory):
        return 'The request was handed over to the Supervisor.' + note
    tail = serve_err_tail(directory)
    return ('The Supervisor is not running; the request is kept until the next Supervisor serves it. '
            'Start it with `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py start`.' + note
            + (f'\nThe last lines of serve.err:\n{tail}' if tail else ''))
