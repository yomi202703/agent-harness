#!/usr/bin/env python3
"""Resident, local-only notice supervisor. Clients never write the registry.

Run `serve`, inspect `audit`, or use `show KEY` from the destination session.
AGENT_SUPERVISOR_STATE_DIR isolates all state, including the durable inbox.
"""
from __future__ import annotations

import argparse
import ctypes
import asyncio
from contextlib import contextmanager
import fcntl
import functools
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import signal
import shlex
import resource
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
# late_tie_seconds: watched time after a wake fault during which a working
# of that binding is still tied to the attempt (item 10).
DEFAULTS = dict(reconcile_seconds=30, herdr_seconds=5, wake_seconds=60, stall_seconds=900, late_tie_seconds=60,
                history_limit=500, event_retention_seconds=30 * 86400, monitor_seconds=60)
# Scheduled work the Supervisor owns (docs/specs/supervisor-owns.md item 1):
# monitor.py once every monitor_seconds, and these launchd jobs it replaced
# are booted out and their installed plist files removed when it starts.
RETIRED_LAUNCH_AGENTS = ('local.agent-harness.infrastructure-monitor', 'com.ivymee.explore-sweep')
MONITOR_TIMEOUT_SECONDS = 50
# A notice the Supervisor makes itself, not a queue record (item 4).
LANE_STOPPED = 'LANE_STOPPED'
# Lane states with nothing left to watch: closed, or a PR waiting for the
# owner's merge (item 4).
LANE_AT_REST = frozenset({'closed', 'landing'})
# Audit-only logs: confirmation evidence lives on deliveries and attempts, so
# only their recent tail is kept (the audit shows the last 10 starts).
HISTORIES = ('fault_history', 'show_uses', 'starts', 'recoveries', 'inbox_refused', 'deferred_printed')
_CWD_LOCK = threading.Lock()


# Worker statuses after which its report, status and ledger stay as they are.
FINISHED_WORK = frozenset({'result', 'retired', 'died'})
# Faults about one work item's files; they go when the work does.
WORK_FAULTS = frozenset({'status_file', 'report', 'status', 'process'})


def state_directory():
    return Path(os.environ.get('AGENT_SUPERVISOR_STATE_DIR',
                '~/.local/state/agent-harness/supervisor')).expanduser().resolve()


def private_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


@contextmanager
def socket_directory(path):
    # Relative AF_UNIX addresses also work with long temporary state paths on macOS.
    with _CWD_LOCK:
        previous = os.open('.', os.O_RDONLY)
        try:
            os.chdir(path)
            yield
        finally:
            os.fchdir(previous)
            os.close(previous)


def rpc(message, directory=None, timeout=4):
    directory = Path(directory or state_directory())
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout)
        with socket_directory(directory):
            connection.connect('control.sock')
        connection.sendall((json.dumps(message) + '\n').encode())
        with connection.makefile('rb') as stream:
            # A local reply from the user's own Supervisor; audit grows with the
            # registry, so a cap would cut it and read a live Supervisor as down.
            answer = stream.readline()
        if not answer:
            raise OSError('Supervisor did not answer')
        result = json.loads(answer)
        if not result.get('ok'):
            raise Refused(result.get('reason', 'Supervisor refused the request'))
        return result


class Refused(ValueError):
    """A running Supervisor answered and refused; it was not down."""


def submit(message, directory=None, timeout=4):
    """Fail-open facts only. An offline input cannot later authenticate its caller."""
    directory = Path(directory or state_directory())
    message = dict(message, event_id=message.get('event_id') or uuid.uuid4().hex,
                   observed_at=message.get('observed_at', time.time()))
    try:
        return rpc(message, directory, timeout=timeout)
    except Refused as error:
        # Input the Supervisor already judged is not unprocessed input (item 1).
        return {'ok': False, 'reason': str(error)}
    except (OSError, ValueError):
        inbox = private_directory(directory / 'inbox')
        path = inbox / (message['event_id'] + '.json')
        temporary = path.with_suffix('.tmp')
        with temporary.open('w', encoding='utf-8') as stream:
            os.chmod(temporary, 0o600)
            json.dump(message, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return {'ok': False, 'reason': 'Supervisor unavailable; input kept in durable inbox'}


def caller_identity():
    return rpc({'op': 'identity'})['identity']


def queue_home(directory):
    """The checkout whose v3 queue holds the requests seen from directory.

    The main checkout holds the queue a lane or worker worktree only copies;
    a copy is never answered or withdrawn in place (items 2 and 7)."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3 as V
    try:
        common = V.git(Path(directory), 'rev-parse', '--path-format=absolute', '--git-common-dir', check=False)
        if common.returncode:
            return None
        root = Path(common.stdout.decode().strip()).parent.resolve()
        # A queue keeps its rows and requests as record files
        # (local-main-pr-only item 2); the shared JSONL files are read by no tool.
        if (root / V.records.ROWS).is_dir():
            return str(root)
    except (OSError, UnicodeError, V.V3Error):
        pass
    return None


def runtime_name(value):
    return {'claude-code': 'claude', 'claude_code': 'claude'}.get(value, value)


def session_key(runtime, native):
    if runtime_name(runtime) not in {'claude', 'codex'} or not isinstance(native, str) or not native.strip():
        raise ValueError('runtime and native session id are required')
    return f'{runtime_name(runtime)}:{native}'


def origin_of(record):
    if record.get('session') and (record.get('runtime') or record.get('provider')):
        try:
            return session_key(record.get('runtime') or record['provider'], record['session'])
        except ValueError:
            pass
    return None


def row_origin(row):
    """A TODO row's origin. A session-only row came from the old admit, which
    read only CLAUDE_CODE_SESSION_ID, so its runtime is Claude Code (item 6)."""
    if row.get('session') and not (row.get('runtime') or row.get('provider')):
        try:
            return session_key('claude', row['session'])
        except ValueError:
            return None
    return origin_of(row)


def lane_home(work):
    """The main checkout a lane or controller record names, as queues are keyed.

    The controller registers both with its main checkout (`main_root`), which
    is the queue's home, so no git call is needed per lane and pass."""
    return str(Path(work.get('repository') or ROOT).resolve())


def precise_start(pid):
    """Kernel start identity, including subsecond precision (never ps's display time)."""
    if sys.platform == 'darwin':
        # sys/proc_info.h: PROC_PIDTBSDINFO and struct proc_bsdinfo.
        class BSDInfo(ctypes.Structure):
            _fields_ = [('prefix', ctypes.c_uint32 * 12), ('comm', ctypes.c_char * 16),
                        ('name', ctypes.c_char * 32), ('details', ctypes.c_uint32 * 6),
                        ('seconds', ctypes.c_uint64), ('microseconds', ctypes.c_uint64)]
        library = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
        library.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
        library.proc_pidinfo.restype = ctypes.c_int
        info = BSDInfo()
        if library.proc_pidinfo(pid, 3, 0, ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):
            return None
        return f'{info.seconds}.{info.microseconds:06d}'
    try:
        stat = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip() + ':' + stat[19]
    except (OSError, IndexError):
        return None


def process_table():
    """No argv, environment, transcript, prompt or reply text is read."""
    result = subprocess.run(['ps', '-axo', 'pid=,ppid=,lstart=,comm='],
                            capture_output=True, text=True, timeout=5, check=True)
    table = {}
    for line in result.stdout.splitlines():
        fields = line.split(None, 7)
        if len(fields) == 8:
            pid, parent, *rest = fields
            start = precise_start(int(pid))
            table[int(pid)] = dict(pid=int(pid), parent=int(parent),
                                  start=start, name=Path(rest[5]).name)
    return table


@functools.lru_cache(maxsize=1)
def current_boot_id():
    """The monitor's boot identifier; a pid recorded under another boot is never evidence.
    A reboot ends this process, so one read serves its lifetime."""
    try:
        return load_module('supervisor_monitor', ROOT / 'harness/infrastructure/monitor.py').boot_identifier()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError):
        return None


def ancestors(pid, table):
    seen = set()
    while pid and pid not in seen and pid in table:
        seen.add(pid)
        process = table[pid]
        yield process
        pid = process['parent']


def peer_pid(connection):
    if sys.platform == 'darwin':
        return connection.getsockopt(0, 2)  # SOL_LOCAL / LOCAL_PEERPID
    pid, uid, _ = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise ValueError('foreign IPC user')
    return pid


def addressed_path(directory, key, suffix):
    return Path(directory) / 'waiters' / (hashlib.sha256(key.encode()).hexdigest() + suffix)


# struct flock (sys/fcntl.h). A POSIX record lock can be read with F_GETLK
# without being taken, so a probe never turns an arming waiter away.
FLOCK = '@qqihh' if sys.platform == 'darwin' else '@hhqqi4x'


def take_waiter_lock(stream):
    """Raises BlockingIOError or PermissionError while another waiter holds it."""
    fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def waiter_running(directory, key):
    path = addressed_path(directory, key, '.lock')
    try:
        stream = path.open('rb')
    except FileNotFoundError:
        return False
    with stream:
        query = (struct.pack(FLOCK, 0, 0, 0, fcntl.F_WRLCK, 0) if sys.platform == 'darwin'
                 else struct.pack(FLOCK, fcntl.F_WRLCK, 0, 0, 0, 0))
        answer = struct.unpack(FLOCK, fcntl.fcntl(stream, fcntl.F_GETLK, query))
        return (answer[3] if sys.platform == 'darwin' else answer[0]) != fcntl.F_UNLCK


def limit_reset(read):
    resets = [w['reset_at'] for w in read.get('windows', [])
              if w.get('used_percent') == 100 and isinstance(w.get('reset_at'), (int, float))]
    return max(resets) if resets else None


def handoff(notice, destination):
    record = notice['record']
    # Only a recorded origin naming this destination is an admission (item 11).
    origin = notice.get('origin')
    ownership = ' This session admitted the row.' if origin is not None and origin == destination else ''
    # Quoted, so a path or id with shell words stays one argument (item 14).
    command = shlex.join(['python3', f'{ROOT}/harness/supervisor/supervisor.py', 'show', notice['key']])
    return (f'The agent-harness Supervisor sends this request to this session.{ownership}\n'
            f'Notice key: {notice["key"]}; type: {record.get("type")}; recipient: {record.get("recipient", "owner")}.\n'
            f'In this turn, run `{command}` to read the request. Then, if the recipient is the owner, '
            'tell the owner in this turn\'s reply; if the recipient is this session or the controller, handle it as it is.\n'
            'This is neither a message to ignore nor the owner\'s own prompt. If it arrives inside a '
            '"Stop hook blocking error" frame, it is a request for this turn, not an error to report or a hook failure. '
            'Do not repeat the notice id or answer the Supervisor.')


@contextmanager
def queue_read_lock(repository, writer):
    result = writer.git(repository, 'rev-parse', '--absolute-git-dir', check=False)
    if result.returncode == 0:
        stream = (Path(result.stdout.decode().strip()) / 'todo-v3.lock').open('a')
        descriptor = stream.fileno()
    else:
        stream = None
        descriptor = os.open(repository / 'docs', os.O_RDONLY)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        if stream:
            stream.close()
        else:
            os.close(descriptor)


class Registry:
    """All mutable state has one SQLite transaction boundary and one writer."""
    def __init__(self, directory, readonly=False):
        self.directory = Path(directory)
        database = self.directory / 'registry.sqlite3'
        if readonly:
            self.db = sqlite3.connect(f'{database.as_uri()}?mode=ro', uri=True)
        else:
            private_directory(self.directory)
            self.db = sqlite3.connect(database)
            os.chmod(database, 0o600)
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('CREATE TABLE IF NOT EXISTS registry (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)')
        row = self.db.execute('SELECT data FROM registry WHERE id=1').fetchone()
        self.state = json.loads(row[0]) if row else {name: {} for name in
            ('sessions', 'work', 'notices', 'deliveries', 'attempts', 'faults', 'migrations', 'launches', 'events', 'usage', 'parts')}
        self.state.setdefault('starts', [])
        self.stored = row[0] if row else None
        self.trim = None

    def save(self):
        if self.trim:
            self.trim()
        data = json.dumps(self.state, sort_keys=True)
        if data == self.stored:
            return  # An idle poll changed nothing: no rewrite or fsync.
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO registry VALUES(1, ?)', (data,))
        self.stored = data

    def close(self):
        self.db.close()


class Supervisor:
    def __init__(self, directory, *, clock=time.time, processes=process_table, settings=None):
        self.directory = Path(directory)
        private_directory(self.directory)
        self.lock = (self.directory / 'supervisor.lock').open('a')
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise ValueError('another Supervisor owns this state directory')
        self.registry = Registry(directory)
        self.s = self.registry.state
        self.clock, self.processes = clock, processes
        # One process table read off the event loop serves a whole pass, so
        # the pass costs one outside call however many sessions it observes.
        self.pass_table = None
        self.install_queues = set()
        self.settings = DEFAULTS | (settings or {})
        self.registry.trim = self.trim
        self.generation = uuid.uuid4().hex
        self.last_tick = self.clock()
        self.watching = False
        self.start = dict(pid=os.getpid(), start=processes().get(os.getpid(), {}).get('start'),
                          generation=self.generation, at=self.clock(), settings=self.settings)
        self.s['starts'].append(self.start)
        for session in self.s['sessions'].values():
            session.update(liveness='unknown', response='unknown')
        for attempt in self.s['attempts'].values():
            # Only an attempt cut short before its part answered is unknown; an
            # answered send keeps its result and its watched seconds (item 10).
            if attempt['phase'] in {'reserved', 'dispatching'} or (
                    attempt['phase'] == 'submitted' and attempt.get('result') is None):
                attempt.update(result='outcome_unknown', phase='submitted')
        self.registry.save()

    def close(self):
        self.registry.close()
        self.lock.close()

    def trim(self):
        """Bound what grows with every operation, so a save and an audit cost
        the same however long the Supervisor has run (items 1 and 2)."""
        limit = self.settings['history_limit']
        for name in HISTORIES:
            if len(self.s.get(name) or []) > limit:
                del self.s[name][:-limit]
        # A duplicate of an event comes while its inbox file or hook retry is
        # recent; an id older than the retention can no longer recur.
        # A cleared fault is in fault_history; only active ones steer anything.
        for key in [k for k, f in self.s['faults'].items() if not f.get('active')]:
            del self.s['faults'][key]
        horizon = self.clock() - self.settings['event_retention_seconds']
        events = self.s['events']
        for event in [k for k, at in events.items() if at < horizon]:
            del events[event]
        requests = self.s.get('controller_requests') or {}
        minted = self.s.setdefault('controller_minted', {})
        # The registry is stored with sorted keys, so dict order after a
        # reload is ticket order, not age: age comes from the mint sequence.
        for ticket in sorted(requests, key=lambda t: minted.get(t, 0))[:-limit]:
            del requests[ticket]
        for ticket in [t for t in minted if t not in requests]:
            del minted[ticket]
        serving = self.s.get('controller_serving') or {}
        for ticket in [t for t in serving if t not in requests]:
            del serving[ticket]

    def fault(self, target, kind, reason=None):
        key = json.dumps([target, kind])
        prior = self.s['faults'].get(key)
        if reason:
            if not prior or not prior['active']:
                self.s.setdefault('fault_history', []).append(dict(target=target, kind=kind, event='appeared', at=self.clock()))
            self.s['faults'][key] = dict(target=target, kind=kind, reason=reason,
                since=prior['since'] if prior and prior['active'] else self.clock(), at=self.clock(), active=True)
        elif prior and prior['active']:
            prior.update(active=False, cleared_at=self.clock())
            self.s.setdefault('fault_history', []).append(dict(target=target, kind=kind, event='cleared', at=self.clock()))

    def identify(self, pid):
        table = self.table()
        for process in ancestors(pid, table):
            candidates = [s for s in self.s['sessions'].values()
                if s.get('pid') == process['pid'] and s.get('start') == process['start']
                and s.get('liveness') != 'closed']
            if candidates:
                if len(candidates) != 1 or candidates[0].get('identity') != 'confirmed':
                    raise ValueError('binding ambiguous or identity_pending')
                return candidates[0]
        raise ValueError('no current runtime binding matches the caller')

    def register(self, message, pid=None):
        if message.get('agent_id'):
            return {'ignored': 'subagent SessionStart'}
        key = session_key(message['runtime'], message['session_id'])
        table = self.table()
        runtime = runtime_name(message['runtime'])
        process = next((p for p in ancestors(pid, table) if p.get('start') and
                        (p['name'] == runtime or p['name'].startswith(runtime + '-'))), None)
        prior = self.s['sessions'].get(key, {})
        if pid is None and prior.get('identity') == 'confirmed':
            known = table.get(prior.get('pid'))
            if known and known.get('start') == prior.get('start'):
                process = known
        token = message.get('token')
        if token and (self.s['launches'].get(token) or {}).get('session') == key:
            # The pane shell keeps the exported token: a resume of the session it
            # was joined to is an ordinary registration, not a second join.
            token = None
        stamp = message.get('observed_at', self.clock())
        # Ordered against earlier registrations only: a herdr fetch that found
        # the session first never makes its own SessionStart old (item 3).
        if prior.get('registered_at', 0) > stamp:
            return {'ignored': 'old registration'}
        current = dict(prior, key=key, runtime=runtime, native=message['session_id'])
        refused = None
        if token:
            launch = self.s['launches'].get(token)
            if not launch or launch.get('session') or not process:
                refused = 'missing, foreign, reused or unverifiable launch token'
            # The pane allocated by its start path is checked against herdr's
            # observation when the join completes (join_launch), never here.
            elif launch.get('runtime') != runtime:
                refused = 'foreign launch token'
            else:
                current['pending_token'] = token
        if refused:
            # Only the join is refused: the session itself still registers, so a
            # /clear in a launched pane that keeps the exported token rebinds (item 3).
            self.fault(key, 'registration', refused)
        if process:
            old = table.get(prior.get('pid'))
            if old and old.get('start') == prior.get('start') and prior.get('pid') != process['pid']:
                current.update(identity='ambiguous', liveness='open', response='unknown')
                current.setdefault('instances', []).append(process)
            else:
                changed = (prior.get('pid'), prior.get('start')) != (process['pid'], process['start'])
                if changed:
                    self.rebind_deliveries(key)
                current.update(pid=process['pid'], start=process['start'], identity='confirmed',
                               binding=prior.get('binding', 0) + int(changed or not prior),
                               liveness='open', response='unknown' if changed else prior.get('response', 'unknown'))
                current.pop('ended_instance', None)
                if changed:
                    current.pop('known_response', None)
                    current.pop('pane', None)  # herdr's next fetch binds the new instance's pane.
                    self.trigger(key, 'binding:' + str(current['binding']))
                self.end_other_bindings(key, process)
        else:
            current.update(identity='identity_pending', liveness='unknown', response='unknown')
        current.update(observed_at=stamp, registered_at=stamp, source=message.get('source', 'SessionStart'))
        self.s['sessions'][key] = current
        self.enroll(current.get('repository'))
        self.attach_workers()
        result = {'session': key, 'identity': current['identity']}
        if refused:
            result['token_refused'] = refused
        return result

    def end_other_bindings(self, key, process):
        """A runtime process holds one session at a time: when it registers a
        new session id (Claude Code /clear or /resume), every other key bound to
        that same instance has ended, so one caller is never two sessions."""
        for other in self.s['sessions'].values():
            if (other['key'] != key and other.get('pid') == process['pid']
                    and other.get('start') == process['start']):
                other.update(ended_instance=dict(pid=other['pid'], start=other['start'], by=key),
                             pid=None, start=None, identity='ended')
                self.close_session(other['key'])

    def close_session(self, key):
        session = self.s['sessions'][key]
        session.update(liveness='closed', response='unknown')
        for delivery in self.s['deliveries'].values():
            if delivery['session'] == key and delivery.get('slot'):
                delivery.update(slot=False, active=None, eligible=False, state='closed_origin', reset_at=None)
        for attempt in self.s['attempts'].values():
            if (attempt['session'] == key and attempt['binding'] == session.get('binding')
                    and attempt['phase'] in {'reserved', 'dispatching', 'submitted', 'ended', 'timed_out'}):
                attempt.update(phase='closed_origin', ended_at=self.clock())

    def enroll(self, directory):
        """Watch the queue of a registered session's or work's repository from
        then on, so a request written there is detected without waiting for a
        backup hook (items 3 and 5)."""
        root = queue_home(directory) if directory else None
        if root:
            self.s.setdefault('queues', {}).setdefault(root, dict(legacy_writer=False))

    def join_launch(self, session):
        token = session.get('pending_token')
        if not token:
            return
        launch = self.s['launches'].get(token)
        facts = session.get('observation', {})
        if (not launch or launch.get('session') or session.get('identity') != 'confirmed'
                or not facts.get('ready') or facts.get('pane') != launch.get('pane')
                or facts.get('pid') != session.get('pid') or facts.get('start') != session.get('start')):
            return
        launch['session'] = session['key']
        session.update(opener=launch['opener'], name=launch.get('name'), tab=launch.get('tab'))
        session.pop('pending_token', None)

    def attach_workers(self):
        for work in self.s['work'].values():
            if work.get('kind') != 'worker':
                continue
            matches = [s for s in self.s['sessions'].values() if s.get('pane') and s['pane'] == work.get('pane_id')
                       and s.get('runtime') == work.get('runtime') and s.get('identity') == 'confirmed']
            if len(matches) == 1:
                candidate = matches[0]
                table = self.table()
                native = work.get('agent_session') or {}
                explicit = (native.get('kind') == 'id' and native.get('source') == f'herdr:{candidate["runtime"]}'
                            and native.get('value') == candidate['native'])
                thread = candidate['runtime'] == 'codex' and work.get('codex_thread') == candidate['native']
                process = work.get('runtime_pid') == candidate.get('pid') and work.get('runtime_start') == candidate.get('start')
                # A shell pid has no start time: it is evidence only under the boot it was recorded in.
                shell = (work.get('shell_pid') and work.get('boot_id') and work['boot_id'] == current_boot_id()
                         and any(p['pid'] == work['shell_pid'] for p in ancestors(candidate.get('pid'), table)))
                if work.get('session') not in (None, candidate['key']) or not (explicit or thread or process or shell):
                    continue
                work['session'] = candidate['key']
                work['runtime_pid'], work['runtime_start'] = candidate.get('pid'), candidate.get('start')
                candidate['worker'] = work['id']

    def register_work(self, record, attach=True):
        record = dict(record)
        prior = self.s['work'].get(record['id'], {})
        if prior and prior.get('origin') != record.get('origin'):
            raise ValueError('work origin is immutable')
        if isinstance(record.get('lane'), dict):
            record['lane'] = record['lane'].get('name')
        record.setdefault('registered_at', self.clock())
        self.s['work'][record['id']] = prior | record
        if not prior and record.get('kind') == 'lane':  # A worker's origin session enrolls itself.
            self.enroll(record.get('repository'))
        if attach:  # A batch attaches once: per record it is quadratic in work.
            self.attach_workers()

    def drop_work(self, ids):
        """Drop the work records of an ended row, as finished work is dropped,
        with the faults they carry (docs/specs/work-placement.md item 2): the
        removal took their files, so none is left with a fault about them."""
        for identity in ids:
            work = self.s['work'].pop(identity, None)
            targets = {identity} | ({work['ledger']} if work and work.get('ledger') else set())
            for key, fault in list(self.s['faults'].items()):
                if fault.get('target') in targets:
                    del self.s['faults'][key]

    def table(self):
        return self.pass_table if self.pass_table is not None else self.processes()

    def observe(self, key, facts):
        session = self.s['sessions'][key]
        # An unknown read between two waitings is the same waiting fetched
        # again; only a response or blocked before it is a return (item 10).
        previous_response = session.get('known_response')
        if facts.get('binding') != session.get('binding'):
            self.fault(key, 'observation', 'older or unmatched binding generation')
            return
        table = self.table()
        process = table.get(session.get('pid'))
        if session.get('ended_instance'):
            # Its instance went on as another session id: that end is confirmed.
            session.update(liveness='closed', response='unknown')
        elif session.get('pid') is None or session.get('start') is None:
            # No running instance was ever bound, so no end can be confirmed (item 4).
            session.update(liveness='unknown', response='unknown')
        elif process is not None and process.get('start') is None:
            session.update(liveness='unknown', response='unknown')
        elif process is None or process.get('start') != session.get('start'):
            # A readable process table proving the instance ended is stronger than agent_not_found.
            session.update(liveness='closed', response='unknown')
        elif session.get('identity') != 'confirmed':
            session.update(liveness='open', response='unknown')
        else:
            session['liveness'] = 'open'
            valid = (facts.get('pane') == session.get('pane') and facts.get('pid') == session.get('pid')
                     and facts.get('start') == session.get('start') and facts.get('ready') is True)
            session['response'] = {'working': 'working', 'idle': 'waiting', 'done': 'waiting',
                                   'blocked': 'blocked'}.get(facts.get('status'), 'unknown') if valid else 'unknown'
            if valid:
                session['agent'] = facts.get('agent')
                session['binding_observed_at'] = self.clock()
        session.update(observation=facts, observed_at=self.clock(), source='herdr')
        self.fault(key, 'observation', None if session['response'] != 'unknown' else facts.get('reason', 'readiness unknown'))
        if session['liveness'] == 'closed':
            self.close_session(key)
            return
        if session['response'] != 'unknown':
            session['known_response'] = session['response']
        if session['response'] == 'waiting' and previous_response in {'working', 'blocked'}:
            session['response_epoch'] = session.get('response_epoch', 0) + 1
            self.trigger(key, 'waiting:' + str(session['response_epoch']))
        matching_attempts = [a for a in self.s['attempts'].values() if a['session'] == key
            and a['binding'] == session.get('binding') and a.get('dispatched_at')
            and a.get('result') != 'nothing_sent']
        matching_attempts.sort(key=lambda a: (a['dispatched_at'], a.get('sequence', 0), a['id']))
        if session['response'] == 'working' and matching_attempts:
            latest = matching_attempts[-1]
            # Only while it can still be tied to the attempt (item 10): a turn
            # started long after the fault, say by the owner typing, is not a
            # late reaction and never rewrites the fault as success.
            if (not latest['backup'] and latest['phase'] == 'wake_fault'
                    and latest.get('fault_watched', 0) < self.settings['late_tie_seconds']):
                latest.update(phase='submitted', working=True, late_working_at=self.clock())
                self.route_healthy(key)
                delivery = self.s['deliveries'][latest['delivery']]
                busy = any(d.get('active') for d in self.s['deliveries'].values() if d['session'] == key)
                if delivery['state'] == 'wake_fault' and not busy:
                    # The repeat's fault is cleared, so its turn settles it
                    # again: ending without show records not acted (item 9).
                    delivery.update(active=latest['id'], slot=True, eligible=False, state='attempted')
        for attempt in self.s['attempts'].values():
            # A wake call may still be returning when the woken turn starts or
            # even ends; what herdr shows meanwhile belongs to that attempt.
            if (attempt['session'] != key or attempt['binding'] != session.get('binding')
                    or attempt['phase'] not in {'dispatching', 'submitted'}):
                continue
            if session['response'] == 'working':
                attempt['working'] = True
                if not attempt['backup']:
                    self.route_healthy(key)
            elif attempt.get('working') and facts.get('status') in {'idle', 'done'} and session['response'] == 'waiting':
                if attempt['phase'] == 'submitted':
                    attempt.update(phase='ended', ended_at=self.clock())
                else:
                    attempt['turn_ended_at'] = self.clock()
        self.join_launch(session)
        self.check_waiter(session)

    def check_waiter(self, session):
        if self.route(session) != 'waiter':
            return
        running = waiter_running(self.directory, session['key'])
        previous = session.get('waiter')
        session['waiter'] = running
        if running and session.get('cannot_wake') == 'waiter not running':
            # The waiter state is read from its lock, never kept from an older read (item 11).
            session.pop('cannot_wake')
        if session.get('response') == 'waiting':
            self.fault(session['key'], 'waiter', None if running else 'waiting session has no waiter lock')
            if not running:
                session['cannot_wake'] = 'waiter not running'
            elif previous is False:
                self.trigger(session['key'], 'waiter:' + uuid.uuid4().hex)

    def rebind_deliveries(self, key):
        # A new binding of the same session (register or fetch alike): only
        # the hand-off in flight belongs to the old binding. A notice recorded
        # as not acted stays so (item 9) and one held at the usage limit keeps
        # its slot until its reset time (item 8).
        for delivery in self.s['deliveries'].values():
            if delivery['session'] != key:
                continue
            if delivery.get('active'):
                self.s['attempts'][delivery['active']]['phase'] = 'old_binding'
                delivery.update(active=None, eligible=True, slot=False)
            # Item 10: the owner resuming the same session manages it as open again.
            if delivery['state'] == 'closed_origin':
                delivery.update(state='resumed', slot=False)

    def route(self, session):
        return wake_kind(session)

    def route_healthy(self, key):
        self.s['sessions'][key].pop('cannot_wake', None)
        self.fault(key, 'wake')
        self.fault(key, 'route')

    def trigger(self, key, identity):
        for delivery in self.s['deliveries'].values():
            if delivery['session'] == key and not delivery.get('confirmed') and delivery['state'] not in {'not_acted', 'closed_origin'}:
                # A repeat that ended as a wake fault was sent, not held unsent:
                # a return to waiting is no trigger for it (items 9 and 10).
                # Nor is a waiter armed again after a turn: it is not linked to
                # that wake fault (item 10).
                if delivery['state'] == 'wake_fault' and identity.startswith(('waiting:', 'waiter:')):
                    continue
                if identity not in delivery.setdefault('triggers', []):
                    delivery['triggers'].append(identity)
                    delivery['eligible'] = True

    def read_queue(self, repository, *, legacy_writer=False, install=False):
        # Exactly the writer's lock, including when the migration set is fixed.
        sys.path.insert(0, str(ROOT / 'scripts'))
        import todo_v3 as V
        repository = str(Path(repository).resolve())
        options = self.s.setdefault('queues', {}).setdefault(repository, dict(legacy_writer=legacy_writer))
        # Whichever caller reads a queue first, an installed queue's set is the
        # records present at install, kept under its own writer rule (item 6).
        legacy_writer = options.get('legacy_writer', legacy_writer)
        install = install or repository in self.install_queues
        with queue_read_lock(Path(repository), V) as acquired:
            if not acquired:
                self.fault(repository, 'queue', 'queue writer holds migration/read lock')
                self.registry.save()
                return
            try:
                # Items with the status their answer or withdrawal records give
                # them, from the main checkout (local-main-pr-only item 2).
                records = V.input_records(Path(repository))
                if any(not isinstance(r, dict) or not r.get('id') for r in records):
                    raise ValueError('queue record has no id')
            except (OSError, ValueError, V.V3Error) as error:
                self.fault(repository, 'queue', str(error))
                self.registry.save()
                return
            if repository not in self.s['migrations']:
                # Every v3 queue has the one writer, todo_v3.py, whose old admit
                # read only CLAUDE_CODE_SESSION_ID (item 6).
                try:
                    legacy_writer = legacy_writer or (Path(repository) / V.records.ROWS).is_dir()
                except (OSError, UnicodeError, ValueError, V.V3Error):
                    pass
                # A queue first watched after install: the new writer always
                # writes a runtime beside a session, so a session-only record
                # existed at install; a session-less one cannot be shown to.
                # A record marked by the origin-copying writer was written
                # after install, even before this first read.
                unmarked = [r for r in records if not r.get('origin_writer')]
                ids = [r['id'] for r in unmarked] if install else [
                    r['id'] for r in unmarked if legacy_writer and r.get('session')
                    and not (r.get('runtime') or r.get('provider'))]
                self.s['migrations'][repository] = dict(ids=ids, legacy_writer=legacy_writer, at=self.clock())
            migration = self.s['migrations'][repository]
            try:
                # The queue writer's own stale rule, overlapping requests included.
                stale = {i['id']: i['reason'] for i in V.stale_inputs(Path(repository))}
            except (V.V3Error, OSError, ValueError, KeyError, TypeError):
                stale = {}
            try:
                rows = {r['id']: r for r in V.record_rows(Path(repository))}
            except (OSError, ValueError, KeyError, V.V3Error):
                rows = {}
            for record in records:
                key = repository + '#' + record['id']
                old = self.s['notices'].get(key)
                origin = origin_of(record)
                legacy = record['id'] in migration['ids']
                reason = None
                # Only a session with no runtime came from the old writer (item 6);
                # an invalid runtime is an invalid origin, never Claude Code.
                if (not origin and record.get('session') and not (record.get('runtime') or record.get('provider'))
                        and legacy and migration['legacy_writer']):
                    origin = session_key('claude', record['session'])
                    reason = 'legacy writer used CLAUDE_CODE_SESSION_ID'
                broadcast = legacy and not record.get('session')
                notice = dict(key=key, repository=repository, record=record, origin=origin,
                    legacy=broadcast, origin_reason=reason, detected=old['detected'] if old else self.clock(),
                    resolved=record.get('status') in {'answered', 'withdrawn'}, stale_reason=None)
                if old and old.get('origin') != origin:
                    self.fault(key, 'origin', 'queue attempted to change fixed origin')
                    # The fixed origin, not the rewritten record, is the destination (item 2).
                    origin = notice['origin'] = old['origin']
                    notice['legacy'] = broadcast = old.get('legacy', False)
                if record.get('rows') and all(rows.get(r, {}).get('status') in {'done', 'dropped'} for r in record['rows']):
                    notice['stale_reason'] = 'all rows done or dropped; request remains unresolved'
                elif record['id'] in stale:
                    notice['stale_reason'] = stale[record['id']]
                self.s['notices'][key] = notice
                if not origin and not broadcast:
                    self.fault(key, 'origin', 'new record has no valid runtime-qualified origin')
                if origin and record.get('type') in {'LANDING', 'ESCALATION', 'IRREVERSIBLE', 'RECURRENCE'}:
                    self.delivery(notice, origin)
                if notice['resolved']:
                    for delivery in self.s['deliveries'].values():
                        if delivery['notice'] == key:
                            delivery.update(slot=False, state='resolved', eligible=False, reset_at=None)
            self.fault(repository, 'queue')
            self.registry.save()

    def delivery(self, notice, destination):
        key = json.dumps([notice['key'], destination])
        return self.s['deliveries'].setdefault(key, dict(key=key, notice=notice['key'], session=destination,
            state='detected', eligible=True, slot=False, repeats=0, confirmed=False, triggers=[]))

    def reserve(self, key, *, backup_event=None, fresh=False):
        session = self.s['sessions'][key]
        if session.get('identity') != 'confirmed' or session.get('liveness') != 'open':
            return None
        if backup_event:
            event_key = json.dumps([key, backup_event])
            if event_key in self.s['events']:
                return None
        if not backup_event and session.get('response') != 'waiting':
            return None
        choices = [d for d in self.s['deliveries'].values() if d['session'] == key and not d['confirmed']
            and not self.s['notices'][d['notice']]['resolved'] and d['state'] not in {'not_acted', 'closed_origin', 'resolved'}]
        choices.sort(key=lambda d: (self.s['notices'][d['notice']]['detected'], d['notice']))
        if fresh:
            # controller.py wait waits for a new request: a notice already
            # presented to this session is not a new trigger (item 10). An
            # attempt that sent nothing, was deferred or whose wake was never
            # seen did not present it, so wait still shows it (items 10, 11).
            presented = {a['delivery'] for a in self.s['attempts'].values() if a['session'] == key
                         and (a['working'] or a['phase'] == 'confirmed'
                              or a['backup'] and a['result'] == 'submitted')}
            choices = [d for d in choices if d['key'] not in presented]
        if not backup_event:
            # A legacy record without origin is shown to a session reading the
            # queue, never woken for (item 6): routine routes serve origins only.
            choices = [d for d in choices if self.s['notices'][d['notice']].get('origin') == key]
            slots = [d for d in choices if d['slot']]
            if slots:
                choices = slots
            choices = [d for d in choices if d['eligible'] and not d.get('active')
                       and (not d.get('reset_at') or self.clock() >= d['reset_at'])]
        if not choices:
            self.registry.save()
            return None
        delivery = choices[0]
        route = 'backup' if backup_event else self.route(session)
        if route == 'unsupported':
            # Outside herdr, another runtime or no fixed target: recorded with
            # the reason and reached only by the backup path (item 8).
            session['cannot_wake'] = 'no wake route for this runtime or target'
            self.fault(key, 'route', session['cannot_wake'])
            self.registry.save()
            return None
        if route == 'waiter' and not waiter_running(self.directory, key):
            self.check_waiter(session)
            self.registry.save()
            return None
        attempt = dict(id=uuid.uuid4().hex, delivery=delivery['key'], notice=delivery['notice'], session=key,
            sequence=len(self.s['attempts']),
            binding=session['binding'], route=route, made_at=self.clock(), phase='reserved',
            before=session.get('observation'), watched=0, working=False, result=None,
            text=handoff(self.s['notices'][delivery['notice']], key), backup=bool(backup_event))
        self.s['attempts'][attempt['id']] = attempt
        if backup_event:
            # Only an input that reserved something is remembered: an idle
            # poll (controller.py wait) adds nothing to the registry.
            self.s['events'][event_key] = self.clock()
        else:
            delivery.update(slot=True, active=attempt['id'], eligible=False, state='attempted')
        self.registry.save()  # Reservation always precedes outside execution.
        return dict(attempt)

    def usage(self, runtime, read):
        read = dict(read)
        if read.get('num_turns', 0) or read.get('cost', 0):
            read.update(reason='usage part reported a model turn or cost', windows=[])
            self.fault(runtime, 'usage-part', read['reason'])
        else:
            self.fault(runtime, 'usage-part')
        self.s['usage'][runtime] = read | {'at': self.clock()}
        return limit_reset(read)

    def at_limit(self, attempt, reset):
        delivery = self.s['deliveries'][attempt['delivery']]
        if self.settled_phase(attempt):
            attempt['phase'] = 'cancelled'
            return
        attempt.update(phase='usage_limit', reset_at=reset)
        if not attempt['backup']:
            delivery.update(state='usage_limit', reset_at=reset, active=None, eligible=True, slot=True)

    def dispatching(self, attempt_id):
        attempt = self.s['attempts'][attempt_id]
        if attempt['phase'] != 'reserved':
            return False
        session = self.s['sessions'][attempt['session']]
        delivery = self.s['deliveries'][attempt['delivery']]
        if delivery['confirmed'] or self.s['notices'][attempt['notice']]['resolved']:
            attempt.update(phase='cancelled', result='nothing_sent', reason='notice already confirmed or resolved')
            if delivery.get('active') == attempt_id:
                delivery.update(active=None, slot=False, eligible=False)
            self.registry.save()
            return False
        if session.get('binding') != attempt['binding'] or session.get('liveness') == 'closed':
            self.result(attempt_id, {'result': 'nothing_sent', 'reason': 'binding changed before dispatch'})
            return False
        if session.get('liveness') != 'open' or not attempt['backup'] and session.get('response') != 'waiting':
            # A normal wait, not a broken route (item 10). nothing_sent ends
            # the hand-off and frees the slot; only an item 10 trigger, such
            # as a return to waiting after a response or blocked, tries the
            # notice again, never the same waiting fetched again (item 8).
            attempt.update(phase='deferred', result='nothing_sent', answer_at=self.clock())
            if delivery.get('active') == attempt_id:
                delivery.update(active=None, slot=False, eligible=False, state='nothing_sent')
            self.registry.save()
            return False
        attempt.update(phase='dispatching', dispatched_at=self.clock())
        self.registry.save()
        return True

    def result(self, attempt_id, result):
        attempt = self.s['attempts'][attempt_id]
        attempt.update(result=result.get('result', 'outcome_unknown'), answer_at=self.clock(), part_result=result)
        delivery = self.s['deliveries'][attempt['delivery']]
        session = self.s['sessions'][attempt['session']]
        self.s['parts'][attempt['route']] = result
        if session.get('binding') != attempt['binding']:
            attempt.update(phase='old_binding')
            if delivery.get('active') == attempt_id:
                delivery.update(active=None, slot=False, eligible=True)
        elif delivery['confirmed']:
            attempt['phase'] = 'confirmed'
        elif session.get('liveness') == 'closed':
            attempt['phase'] = 'closed_origin'
            if delivery.get('active') == attempt_id:
                delivery.update(active=None, slot=False, eligible=False, state='closed_origin')
        elif attempt['result'] == 'nothing_sent' and (
                result.get('reason') == 'agent_blocked'
                or result.get('observation') and result['observation'].get('status') not in {'idle', 'done'}):
            # A target observed busy, blocked or not ready is a normal wait,
            # not a broken route (item 10): its observed state is read as
            # herdr's, and the notice waits as when the session was not
            # waiting before dispatch. nothing_sent ends the hand-off and
            # frees the slot (item 8). A state whose readiness is unknown
            # waits for an item 10 trigger, never the same waiting fetched
            # again (item 4).
            blocked = result.get('reason') == 'agent_blocked'
            status = (result.get('observation') or {}).get('status')
            attempt['phase'] = 'deferred_blocked' if blocked else 'deferred'
            if not attempt['backup'] and delivery.get('active') == attempt_id:
                delivery.update(slot=False, active=None, eligible=blocked or status in {'working', 'blocked'},
                                state='nothing_sent')
            if result.get('observation'):
                self.observe(session['key'], dict(result['observation'], binding=attempt['binding']))
            elif blocked:
                session['response'] = 'blocked'
        elif attempt['result'] == 'nothing_sent':
            attempt['phase'] = 'nothing_sent'
            if not attempt['backup']:
                delivery.update(slot=False, active=None, state='nothing_sent')
            reason = result.get('reason', 'route sent nothing')
            session['cannot_wake'] = reason
            self.fault(session['key'], 'route', reason)
        elif attempt.get('turn_ended_at'):
            attempt.update(phase='ended', ended_at=attempt['turn_ended_at'])
        else:
            attempt['phase'] = 'submitted'
        self.registry.save()

    def settled_phase(self, attempt):
        """The phase an ended hand-off settles in with no usage read, or None.

        A confirmed or resolved notice leaves delivery (item 7), a closed
        origin's notice is only listed, and a new binding never takes the old
        binding's result (item 6). Each settles the attempt, so an ended or
        timed-out attempt is followed up once, not re-run with a usage read
        on every pass (items 10 and 11).
        """
        delivery = self.s['deliveries'][attempt['delivery']]
        session = self.s['sessions'][attempt['session']]
        if delivery['confirmed']:
            return 'confirmed'
        if self.s['notices'][attempt['notice']]['resolved']:
            return 'resolved'
        if session.get('liveness') == 'closed':
            return 'closed_origin'
        if session.get('binding') != attempt['binding']:
            return 'old_binding'
        return None

    def settle_phase(self, attempt_id):
        attempt = self.s['attempts'][attempt_id]
        phase = self.settled_phase(attempt)
        if phase:
            attempt.update(phase=phase)
            delivery = self.s['deliveries'][attempt['delivery']]
            if phase == 'old_binding' and delivery.get('active') == attempt_id:
                delivery.update(active=None, slot=False, eligible=True)
            self.registry.save()
        return bool(phase)

    def settle_without_read(self, attempt_id):
        attempt = self.s['attempts'][attempt_id]
        if self.settle_phase(attempt_id):
            return True
        if self.s['deliveries'][attempt['delivery']].get('active') != attempt['id']:
            # Only the hand-off holding the slot settles it, after a usage
            # read (items 9, 10). A backup (a separate attempt, item 8) or a
            # routine attempt superseded after recovery never takes the slot,
            # uses up item 9's one repeat or reads usage.
            attempt.update(phase='ended_without_show')
            self.registry.save()
            return True
        return False

    def finish_without_show(self, attempt_id, read):
        attempt = self.s['attempts'][attempt_id]
        delivery = self.s['deliveries'][attempt['delivery']]
        if self.settle_without_read(attempt_id):
            return
        reset = self.usage(self.s['sessions'][attempt['session']]['runtime'], read)
        if reset is not None:
            self.at_limit(attempt, reset)
        else:
            fault = attempt['phase'] == 'timed_out'
            # The notice is not acted only after its one repeat (item 9).
            attempt['phase'] = 'wake_fault' if fault else 'not_acted' if delivery['repeats'] else 'ended_without_show'
            if fault:
                self.fault(attempt['session'], 'wake', 'no show or working within watched wake deadline')
                self.s['sessions'][attempt['session']]['cannot_wake'] = 'wake fault'
            delivery['active'] = None
            if delivery['repeats'] == 0:
                delivery.update(repeats=1, eligible=True, slot=True, state='repeat_pending')
            else:
                delivery.update(state='wake_fault' if fault else 'not_acted', slot=False, eligible=False)
        self.registry.save()

    def tick(self, watched=True):
        now = self.clock()
        elapsed = max(0, now - self.last_tick)
        # A scheduling gap is unwatched, not agent inactivity.
        elapsed = elapsed if elapsed <= max(2, self.settings['herdr_seconds'] * 3) else 0
        self.last_tick = now
        for attempt in self.s['attempts'].values():
            if (attempt['phase'] == 'submitted' and not attempt['working'] and not attempt['backup']
                    and not self.s['deliveries'][attempt['delivery']]['confirmed']):
                if watched:
                    attempt['watched'] += elapsed
                if attempt['watched'] >= self.settings['wake_seconds']:
                    attempt['phase'] = 'timed_out'
            elif attempt['phase'] == 'wake_fault' and watched:
                attempt['fault_watched'] = attempt.get('fault_watched', 0) + elapsed
        self.registry.save()

    def lane_moving(self, lane, controllers):
        """A running driver of the lane, or a running pass or answer of its
        repository (item 4). A controller registered before children carried
        their command counts for its whole repository."""
        repository = lane_home(lane)
        for work in controllers:
            if lane_home(work) != repository:
                continue
            command = work.get('command')
            if command == 'drive' and work.get('lane') == lane.get('lane') or command != 'drive':
                return True
        return False

    def holding_escalation(self, lane):
        """The lane waits on the open ESCALATION its state's input names."""
        if lane.get('status') != 'waiting' or not lane.get('input'):
            return False
        notice = self.s['notices'].get(f"{lane_home(lane)}#{lane['input']}")
        return bool(notice and notice['record'].get('type') == 'ESCALATION' and not notice['resolved'])

    def watch_lanes(self):
        """Report each open lane that stopped without an escalation holding it,
        once, to its origin session (docs/specs/supervisor-owns.md item 4).

        A stop is reported only when a later pass, with a fresh process table,
        still sees it, so a registration that raced one table read is not a stop."""
        controllers = [w for w in self.s['work'].values()
                       if w.get('kind') == 'controller' and w.get('process') == 'running']
        watches = self.s.setdefault('lane_watch', {})
        self.lane_pass = getattr(self, 'lane_pass', 0) + 1
        lanes = {k: w for k, w in self.s['work'].items() if w.get('kind') == 'lane' and w.get('lane')}
        for key in [k for k in watches if k not in lanes]:
            self.resolve_stop(watches.pop(key))
        for key, lane in lanes.items():
            watch = watches.setdefault(key, {})
            if not lane.get('status_readable'):
                continue  # Its state file is gone or unreadable: nothing to judge.
            repository = lane_home(lane)
            if (self.s['faults'].get(json.dumps([repository, 'queue'])) or {}).get('active'):
                continue  # Its escalations could not be read this pass.
            stopped = (lane.get('status') not in LANE_AT_REST and not self.lane_moving(lane, controllers)
                       and not self.holding_escalation(lane))
            if not stopped:
                self.resolve_stop(watch)
                watches[key] = {}
                continue
            if watch.get('reported') or watch.get('unreported'):
                continue  # The same stop is not reported again until the lane moves.
            if not watch.get('seen_pass'):
                watch.update(seen_pass=self.lane_pass, stopped_at=self.clock())
                continue
            if watch['seen_pass'] == self.lane_pass:
                continue
            origin = lane.get('origin')
            if not origin:
                self.fault(key, 'lane-stopped', 'stopped lane has no origin session to report to')
                watch['unreported'] = True
                continue
            ident = f"lane-stopped:{lane['lane']}:{uuid.uuid4().hex[:8]}"
            notice = dict(key=repository + '#' + ident, repository=repository, origin=origin, legacy=False,
                          origin_reason=None, detected=self.clock(), resolved=False, stale_reason=None,
                          supervisor_made=True,
                          record=dict(id=ident, type=LANE_STOPPED, recipient='session', lane=lane['lane'],
                                      rows=[], decision=f"Lane {lane['lane']} has stopped."))
            self.s['notices'][notice['key']] = notice
            self.delivery(notice, origin)
            watch['reported'] = notice['key']
        self.registry.save()

    def resolve_stop(self, watch):
        key = (watch or {}).get('reported')
        notice = self.s['notices'].get(key) if key else None
        if not notice:
            return
        notice['resolved'] = True
        for delivery in self.s['deliveries'].values():
            if delivery['notice'] == key:
                delivery.update(slot=False, state='resolved', eligible=False, reset_at=None, active=None)

    def show(self, key, pid):
        notice = self.s['notices'].get(key)
        if not notice:
            raise ValueError('notice key not found')
        try:
            session = self.identify(pid) if pid else None
        except ValueError:
            session = None
        evidence = dict(at=self.clock(), session=session['key'] if session else None,
                        binding=session.get('binding') if session else None, process_chain_walked=bool(pid))
        self.s.setdefault('show_uses', []).append(dict(key=key, **evidence))
        if session:
            for delivery in self.s['deliveries'].values():
                if delivery['notice'] != key or delivery['session'] != session['key']:
                    continue
                matching = [a for a in self.s['attempts'].values() if a['delivery'] == delivery['key']
                    and a['binding'] == session['binding'] and a.get('dispatched_at') is not None
                    and a['dispatched_at'] <= self.clock() and a.get('result') != 'nothing_sent'
                    and a['phase'] not in {'deferred', 'old_binding'}]
                if matching:
                    matching.sort(key=lambda a: (a['dispatched_at'], a.get('sequence', 0), a['id']))
                    # A backup can confirm the notice while its routine route
                    # remains broken. Only a reaction to a current routine send
                    # is evidence that that route has recovered.
                    latest = matching[-1]
                    routine_reaction = not latest['backup']
                    delivery.update(confirmed=True, evidence=evidence, state='confirmed', slot=False, active=None,
                                    reset_at=None)
                    for attempt in matching:
                        attempt.update(phase='confirmed', evidence=evidence)
                    if routine_reaction:
                        self.route_healthy(session['key'])
        self.registry.save()
        return self.show_text(notice, session['key'] if session else None)

    @staticmethod
    def show_text(notice, destination):
        r = notice['record']
        return (f'key: {notice["key"]}\ntype: {r.get("type")}\nrows: {r.get("rows", [])}\n'
                f'recipient: {r.get("recipient", "owner")}\norigin: {notice.get("origin")}\n'
                f'request: {r.get("decision", r.get("request", ""))}\n'
                + (f'stale: {notice["stale_reason"]}\n' if notice.get('stale_reason') else '')
                + handoff(notice, destination))

    def whoami(self, pid):
        session = self.identify(pid)
        value = lambda v: str(v) if v is not None else 'not recorded'
        lines = [f'session: {session["key"]}']
        worker = self.s['work'].get(session.get('worker'))
        for field in (('repository', 'tab') if worker else ('repository', 'name', 'tab')):
            lines.append(f'{field}: {value(session.get(field))}')
        if worker:
            for field in ('name', 'role', 'lane', 'row', 'round', 'loop_round'):
                label = {'round': 'round (round directory)', 'loop_round': 'loop_round (finding ids)'}.get(field, field)
                lines.append(f'{label}: {value(worker.get(field))}')
        links = {'opener': [session.get('opener')],
                 'run_started_by': [worker.get('started_by') if worker else None],
                 'work_origin': ([worker.get('origin')] if worker else [w.get('origin') for w in self.s['work'].values() if w.get('session') == session['key']]),
                 'opened_session': [s['key'] for s in self.s['sessions'].values() if s.get('opener') == session['key']],
                 'started_worker': [w.get('session') for w in self.s['work'].values()
                                     if w.get('kind') == 'worker' and w.get('started_by') == session['key']]}
        for label, keys in links.items():
            for other in keys or [None]:
                lines.append(f'{label}: {value(other)}')
        return '\n'.join(lines)

    def controller_identity(self, pid, ticket=None, ticket_only=False):
        # A ticket was minted for an authenticated caller; the pass serving it
        # may run under another session's process tree. The environment value
        # alone proves nothing (item 3): the ticket is bound to the first
        # process presenting it, the serving pass (its children are held at a
        # gate until it registers them), and holds only for a caller that
        # reaches that process before any registered session runtime.
        requests = self.s.get('controller_requests', {})
        if ticket in requests:
            table = self.table()
            chain = list(ancestors(pid, table))
            serving = self.s.setdefault('controller_serving', {})
            if ticket not in serving and chain:
                serving[ticket] = dict(pid=chain[0]['pid'], start=chain[0]['start'])
                self.registry.save()
            for process in chain:
                if (process['pid'], process['start']) == (serving.get(ticket, {}).get('pid'), serving.get(ticket, {}).get('start')):
                    return requests[ticket]
                if any(s.get('pid') == process['pid'] and s.get('start') == process['start']
                       and s.get('liveness') != 'closed' for s in self.s['sessions'].values()):
                    break
        if ticket_only:
            # A row-less request's origin is its ticket's requester; the
            # session running this later step is never taken (item 3).
            raise ValueError('the ticket names no requester for this caller')
        try:
            return self.identify(pid)['key']
        except ValueError:
            table = self.table()
            for process in ancestors(pid, table):
                for work in self.s['work'].values():
                    if (work.get('kind') == 'controller' and work.get('pid') == process['pid']
                            and work.get('start') == process['start']):
                        return work['origin']
            raise ValueError('no registered controller process matches the caller')

    def handle(self, message, pid=None):
        op = message.get('op')
        if op == 'whoami':
            return dict(text=self.whoami(pid))
        if op == 'controller_identity':
            return dict(key=self.controller_identity(pid, message.get('ticket'),
                                                     bool(message.get('ticket_only'))))
        if op == 'controller_request':
            origin = self.controller_identity(pid, message.get('ticket'))
            token = uuid.uuid4().hex
            self.s.setdefault('controller_requests', {})[token] = origin
            minted = self.s.setdefault('controller_minted', {})
            minted[token] = max(minted.values(), default=0) + 1
            self.registry.save()
            return dict(ticket=token)
        if op == 'controller_child':
            origin = self.controller_identity(pid, message.get('ticket'))
            table = self.table()
            child = table.get(message['pid'])
            if not child or not any(p['pid'] == pid for p in ancestors(child['pid'], table)):
                raise ValueError('controller child is not a live descendant of the caller')
            self.register_work(dict(id='controller:' + str(child['pid']) + ':' + child['start'],
                kind='controller', pid=child['pid'], start=child['start'], origin=origin,
                repository=message['repository'], status='running', process='running',
                command=message.get('command'), lane=message.get('lane')))
            self.registry.save()
            return dict(key=origin)
        if op == 'controller_self':
            # controller.py answer, registered before it records the answer,
            # so the answer, its pass and the driver follow one another with
            # no gap (docs/specs/supervisor-owns.md item 4).
            origin = self.identify(pid)['key']
            process = self.table().get(pid)
            if not process or not process.get('start'):
                raise ValueError('controller process is not in the process table')
            self.register_work(dict(id='controller:' + str(pid) + ':' + process['start'],
                kind='controller', pid=pid, start=process['start'], origin=origin,
                repository=message['repository'], status='running', process='running',
                command=message.get('command')))
            self.registry.save()
            return dict(key=origin)
        if op == 'identity':
            s = self.identify(pid)
            return dict(identity={'runtime': s['runtime'], 'session': s['native'], 'key': s['key']})
        if op == 'audit':
            return dict(state=self.s, running=self.start, answering=True, lock_held=True, process_identity_verified=True, **audit_sections(self.s, self.directory))
        if op == 'show':
            return dict(text=self.show(message['key'], pid))
        event = message.get('event_id')
        if event and event in self.s['events']:
            return dict(duplicate=True)
        result = {}
        if op == 'register':
            result = self.register(message, pid)
        elif op == 'work':
            self.register_work(message['record'])
        elif op == 'drop_work':
            self.drop_work(message.get('ids') or [])
        elif op == 'launch':
            opener = self.identify(pid)['key']
            token = uuid.uuid4().hex
            self.s['launches'][token] = dict(opener=opener, runtime='claude', **message.get('record', {}))
            result = dict(token=token)
        elif op == 'launch_target':
            launch = self.s['launches'][message['token']]
            if self.identify(pid)['key'] != launch['opener'] or launch.get('session'):
                raise ValueError('launch does not belong to caller')
            launch.update(message['target'])
        elif op == 'backup':
            try:
                s = self.identify(pid)
            except ValueError as error:
                # An unidentified caller is answered, not refused: a refusal
                # is left to a backup that cannot be used (items 11 and 13).
                return dict(unidentified=str(error))
            repository = queue_home(message['repository']) or str(Path(message['repository']).resolve())
            self.read_queue(repository)
            for notice in self.s['notices'].values():
                if (notice['repository'] == repository and notice['legacy'] and notice['record'].get('status') == 'pending'
                        and notice['record'].get('type') in {'LANDING', 'ESCALATION', 'IRREVERSIBLE', 'RECURRENCE'}):
                    self.delivery(notice, s['key'])
            # identify just matched the caller to this binding's live runtime pid
            # and start time, so the instance is open even while herdr is
            # unreadable or not yet fetched after a restart (items 4, 10, 11).
            if s.get('liveness') == 'unknown':
                s['liveness'] = 'open'
            # The backup answered this input, so it is usable again (items 5, 13).
            self.fault('backup', 'unavailable')
            attempt = self.reserve(s['key'], backup_event=event or message['input_id'],
                                   fresh=bool(message.get('fresh')))
            if attempt and self.dispatching(attempt['id']):
                result = dict(attempt=attempt['id'], text=attempt['text'])
        elif op == 'printed':
            attempt = self.s['attempts'][message['attempt']]
            if self.identify(pid)['key'] != attempt['session']:
                raise ValueError('backup executor mismatch')
            if attempt['phase'] == 'dispatching':
                self.result(attempt['id'], dict(result='submitted'))
        elif op == 'backup_unavailable':
            self.fault('backup', 'unavailable', message.get('reason', 'backup unavailable'))
        elif op == 'watch':
            self.s.setdefault('queues', {})[str(Path(message['repository']).resolve())] = dict(
                legacy_writer=bool(message.get('legacy_writer')))
        else:
            raise ValueError('unsupported operation')
        if event and not (op == 'backup' and not result):
            self.s['events'][event] = self.clock()
        self.registry.save()
        return result


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def herdr_call(*args):
    result = subprocess.run([os.environ.get('HERDR_BIN_PATH', 'herdr'), *args],
                            capture_output=True, text=True, timeout=10)
    # An API error such as agent_blocked can come on stderr with an empty
    # stdout (herdr socket contract 0.9.0, section 5).
    data = None
    for stream in (result.stdout, result.stderr):
        try:
            data = json.loads(stream)
            break
        except ValueError:
            continue
    if not isinstance(data, dict):
        raise ValueError(f'herdr exit {result.returncode}: unparseable answer {result.stderr[:300]!r}')
    if result.returncode or data.get('error'):
        raise ValueError(str(data.get('error', 'herdr failed')))
    return data.get('result', {})


def herdr_snapshot():
    listing = herdr_call('agent', 'list')
    agents = listing.get('agents', [])
    table = process_table()
    observations = []
    for agent in agents:
        # Only structured session identity and process fields are extracted.
        native = agent.get('agent_session') or {}
        runtime = agent.get('agent')
        valid_native = (native.get('kind') == 'id' and native.get('agent') == runtime
                        and native.get('source') == f'herdr:{runtime}')
        facts = dict(agent=agent.get('name'), pane=agent.get('pane_id'), tab=agent.get('tab_id'),
                     runtime=runtime, native=native.get('value') if valid_native else None,
                     status=agent.get('agent_status'), ready=False, how='agent list + pane process-info')
        try:
            info = herdr_call('pane', 'process-info', '--pane', agent['pane_id']).get('process_info', {})
            processes = [table[p['pid']] for p in info.get('foreground_processes', [])
                         if p.get('pid') in table and (table[p['pid']]['name'] == runtime or table[p['pid']]['name'].startswith(str(runtime) + '-'))]
            if len(processes) == 1 and processes[0].get('start'):
                facts.update(pid=processes[0]['pid'], start=processes[0]['start'], ready=True,
                             cwd=next(p.get('cwd') for p in info['foreground_processes'] if p.get('pid') == processes[0]['pid']))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            facts['reason'] = str(error)
        observations.append(facts)
    return observations


class FileNotifications:
    """Content and directory vnode notifications, with watches rearmed on replacement.

    `watch` arms its paths before it returns, so a write after it always
    notifies and a write before it is found by the read that follows."""
    def __init__(self, callback):
        self.callback, self.closed = callback, False
        self.paths, self.descriptors = set(), {}
        self.lock = threading.Lock()
        self.kqueue = select.kqueue() if hasattr(select, 'kqueue') else None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def watch(self, paths):
        self.paths = {str(q) for p in paths for q in (Path(p), Path(p).parent)}
        self.arm()

    def arm(self):
        if not self.kqueue:
            return
        with self.lock:
            for path in set(self.descriptors) - self.paths:
                os.close(self.descriptors.pop(path))
            for path in self.paths - self.descriptors.keys():
                try:
                    fd = os.open(path, os.O_RDONLY)
                except OSError:
                    continue
                try:
                    event = select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                        flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                        fflags=select.KQ_NOTE_WRITE | select.KQ_NOTE_RENAME | select.KQ_NOTE_DELETE)
                    self.kqueue.control([event], 0, 0)
                    self.descriptors[path] = fd
                except OSError:
                    os.close(fd)

    def run(self):
        while not self.closed:
            if not self.kqueue:
                time.sleep(.2)
                continue
            # Reopen a replaced file between passes as well.
            self.arm()
            try:
                events = self.kqueue.control([], 128, .25)
                if events:
                    # A vnode watch follows the old inode after rename/unlink.
                    # Drop it so the next arm opens the replacement.
                    replaced = {event.ident for event in events
                        if event.fflags & (select.KQ_NOTE_RENAME | select.KQ_NOTE_DELETE)}
                    with self.lock:
                        for path, fd in list(self.descriptors.items()):
                            if fd in replaced:
                                self.descriptors.pop(path)
                                os.close(fd)
                    self.callback()
            except (OSError, ValueError):
                break

    def close(self):
        self.closed = True
        self.thread.join(timeout=1)
        if self.kqueue:
            self.kqueue.close()
        for fd in self.descriptors.values():
            os.close(fd)


class Resident:
    def __init__(self, supervisor, config=None):
        self.engine = supervisor
        self.config = config or {}
        supervisor.install_queues = {str(Path(q).resolve()) for q in self.config.get('queues', [str(ROOT)])}
        self.tasks = {}
        self.followups = set()
        self.resetting = set()
        self.changed = asyncio.Event()
        self.stopping = asyncio.Event()
        self.subscription = None
        self.subscription_task = None
        self.files = None
        self.last_files = self.last_herdr = self.last_monitor = 0
        self.monitor_task = None
        self.recovery_generation = uuid.uuid4().hex

    async def hold_table(self):
        """Read the process table in a thread for the await-free pass that follows;
        release_table ends it. A failed read leaves each call to read its own."""
        try:
            self.engine.pass_table = await asyncio.to_thread(self.engine.processes)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.engine.pass_table = None

    def release_table(self):
        self.engine.pass_table = None

    def queue_paths(self):
        # A new item, answer or withdrawal is a new file in one of these; a
        # configured main checkout keeps them under records.STORE
        # (docs/specs/controller-no-main.md item 3).
        sys.path.insert(0, str(ROOT / 'scripts'))
        import records as R
        return [Path(p) / place / directory for p in self.engine.s.get('queues', {})
                for place in ('.', R.STORE)
                for directory in (R.INPUT_ITEMS, R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS)]

    def read_files(self):
        e = self.engine
        for repository, options in list(e.s.get('queues', {}).items()):
            e.read_queue(repository, **options)
        # Rebuild workers from every registered ledger, including ledgers found under known run roots.
        roots = self.config.get('run_roots', [os.environ.get('HERDR_OPS_RUNS_ROOT',
                    str(Path.home() / '.local/state/herdr-ops/runs')), str(ROOT / '_dev/farm/rounds')])
        paths = set(self.config.get('ledgers', []))
        for root in roots:
            # A ledger sits at <run>/ (herdr-ops runs root) or <lane>/round-N/
            # (farm rounds). A deeper walk reaches copied repositories, whose
            # fixtures are not ledgers, and held the loop for tens of seconds.
            path = Path(root)
            if path.exists():
                paths.update(str(p) for depth in ('*', '*/*') for name in ('created.json', 'created.jsonl', 'ledger.json')
                             for p in path.glob(f'{depth}/{name}'))
        for work in list(e.s['work'].values()):
            if work.get('ledger'):
                paths.add(work['ledger'])
        for path in paths:
            try:
                ledger = json.loads(Path(path).read_text())
                wait_path = Path(path).parent / 'wait-state.json'
                try:
                    wait_state = json.loads(wait_path.read_text()) if wait_path.exists() else {}
                except (OSError, ValueError) as error:
                    e.fault(str(wait_path), 'worker-state', str(error))
                    wait_state = {}
                for entry in ledger['created']:
                    identity = entry.get('attempt_id') or entry['worker_id']
                    prior = e.s['work'].get(identity, {})
                    record = dict(prior, **entry)
                    record.update(id=identity, kind='worker', runtime=entry.get('kind'),
                        row=entry.get('task_id'), ledger=path, repository=entry.get('repository', entry.get('cwd')),
                        origin=entry.get('origin'), started_by=entry.get('started_by'))
                    verdict = wait_state.get('workers', {}).get(identity, {})
                    if verdict.get('terminal', verdict.get('pane_status')) in FINISHED_WORK:
                        # Its ledger and run directory keep the result; the
                        # registry holds only work that can still change.
                        e.s['work'].pop(identity, None)
                        continue
                    if verdict:
                        record.update(stalled_suspect=bool(verdict.get('stall_sent')),
                            infrastructure_hold=bool(verdict.get('infra_held') or verdict.get('reboot_held')),
                            status=verdict.get('terminal', verdict.get('pane_status', 'unknown')),
                            worker_verdict_source=str(wait_path))
                    e.register_work(record, attach=False)
                e.fault(path, 'ledger')
            except (OSError, ValueError, KeyError, TypeError) as error:
                e.fault(path, 'ledger', str(error))
        for identity in [k for k, w in e.s['work'].items() if w.get('status') in FINISHED_WORK]:
            del e.s['work'][identity]
        ledgers = paths | {w['ledger'] for w in e.s['work'].values() if w.get('ledger')}
        for key, fault in list(e.s['faults'].items()):
            if ((fault['kind'] in WORK_FAULTS and fault['target'] not in e.s['work'])
                    or (fault['kind'] == 'ledger' and fault['target'] not in ledgers)):
                del e.s['faults'][key]
        e.attach_workers()
        for work in e.s['work'].values():
            self.read_work(work)
        if e.pass_table is not None:
            # Process facts from one table read only (item 4).
            e.watch_lanes()
        inbox = e.directory / 'inbox'
        if inbox.exists():
            for path in sorted(inbox.glob('*.json')):
                try:
                    message = json.loads(path.read_text())
                    # A deferred show has no live peer to authenticate. Keep its audit fact only.
                    if message.get('event_id') in e.s['events']:
                        path.unlink()
                        continue
                    if message.get('op') == 'show':
                        e.s.setdefault('show_uses', []).append(dict(key=message['key'],
                            at=message.get('observed_at'), process_chain_walked=False, session=None))
                        e.s['events'][message['event_id']] = e.clock()
                        e.registry.save()
                    elif message.get('op') == 'printed':
                        # Its executor cannot be authenticated afterwards; the
                        # attempt is settled by recovery as outcome_unknown.
                        e.s.setdefault('deferred_printed', []).append(dict(attempt=message.get('attempt'),
                            at=message.get('observed_at'), executor_verified=False))
                        e.s['events'][message['event_id']] = e.clock()
                        e.registry.save()
                    else:
                        try:
                            e.handle(message, None)
                        except (ValueError, KeyError, TypeError) as error:
                            # A judged refusal is settled, not unprocessed input (item 1):
                            # an unjoined launch stays incomplete (item 3).
                            e.s.setdefault('inbox_refused', []).append(dict(event=message.get('event_id'),
                                op=message.get('op'), reason=str(error), at=e.clock()))
                            if message.get('event_id'):
                                e.s['events'][message['event_id']] = e.clock()
                    path.unlink()
                    e.fault(str(path), 'inbox')
                except (OSError, ValueError, KeyError, TypeError) as error:
                    e.fault(str(path), 'inbox', str(error))
        e.registry.save()

    def read_work(self, work):
        e = self.engine
        meanings = dict(work.get('meaning_parts', {}))
        for field in ('status_file', 'report'):
            if not work.get(field):
                continue
            try:
                text = Path(work[field]).read_text()
                if field == 'status_file':
                    # Status is append-only: activity is progress, heartbeat is liveness only.
                    lines = text.splitlines()
                    meanings[field] = hashlib.sha256(json.dumps([line for line in lines if not line.startswith('heartbeat:')]).encode()).hexdigest()
                    heartbeat = [line for line in lines if line.startswith('heartbeat:')]
                    if heartbeat:
                        work['heartbeat'] = heartbeat[-1]
                else:
                    meanings[field] = hashlib.sha256(text.encode()).hexdigest()
                e.fault(work['id'], field)
            except (OSError, UnicodeError) as error:
                e.fault(work['id'], field, str(error))
        if work.get('status_path'):
            try:
                status = json.loads(Path(work['status_path']).read_text())
                work['status'] = status.get('state', status.get('status', 'unknown'))
                if work.get('kind') == 'lane':
                    # The item a waiting lane's state names (item 4).
                    work['input'] = status.get('input')
                    work['status_readable'] = True
                work['heartbeat'] = status.get('heartbeat', work.get('heartbeat'))
                meanings['status'] = hashlib.sha256(json.dumps({k: v for k, v in status.items() if k not in {'heartbeat', 'updated_at', 'pid'}}, sort_keys=True).encode()).hexdigest()
                e.fault(work['id'], 'status')
            except (OSError, ValueError) as error:
                e.fault(work['id'], 'status', str(error))
                work['status_readable'] = False
        if meanings:
            digest = hashlib.sha256(json.dumps(meanings, sort_keys=True).encode()).hexdigest()
            if digest != work.get('meaning'):
                work.update(meaning=digest, progress_at=e.clock(), extraction='status semantic fields; non-heartbeat lines; report content')
        work['meaning_parts'] = meanings
        work['progress_observable'] = bool(meanings)
        if work.get('kind') != 'worker' and work.get('pid') is not None and work.get('start'):
            # A registered process identity is followed (item 5). Its end is
            # recorded, never taken for finished work (item 4): a status the
            # registration itself claimed becomes unknown, not done.
            try:
                process = e.table().get(work['pid'])
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                e.fault(work['id'], 'process', f'process table unreadable: {error}')
            else:
                if process and process.get('start') == work['start']:
                    work['process'] = 'running'
                    e.fault(work['id'], 'process')
                elif work.get('process') != 'vanished':
                    work.update(process='vanished', process_vanished_at=e.clock())
                    if not work.get('status_path'):
                        work['status'] = 'unknown'
                    e.fault(work['id'], 'process', 'registered process vanished')
        if work.get('kind') != 'worker':
            stall = (bool(meanings) and work.get('status') == 'running' and
                     e.clock() - work.get('progress_at', e.clock()) >= e.settings['stall_seconds'])
            work['stalled_suspect'] = stall
        # Worker stalled_suspect/infrastructure_hold are retained from wait_any's ledger.

    async def snapshot(self):
        if self.config.get('herdr_argv'):
            return await self.command(self.config['herdr_argv'], {})
        return await asyncio.to_thread(herdr_snapshot)

    async def command(self, argv, data):
        process = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(process.communicate(json.dumps(data).encode()),
                                             self.config.get('part_timeout', 30))
            if process.returncode:
                raise ValueError(f'part exit {process.returncode}: {err.decode()[:500]}')
            return json.loads(out)
        finally:
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 2)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()

    async def usage(self, runtime):
        try:
            argv = self.config.get('usage_argv', {}).get(runtime)
            if argv:
                read = await self.command(argv, {'runtime': runtime})
            else:
                module = load_module('usage_' + runtime, ROOT / f'harness/supervisor/usage_{runtime}.py')
                read = await asyncio.to_thread(module.read)
            if (not isinstance(read, dict) or not isinstance(read.get('windows'), list)
                    or not all(isinstance(w, dict) for w in read['windows'])):
                raise ValueError('unexpected usage format')
            return read
        except Exception as error:  # Any part failure is an unreadable usage (item 11).
            return dict(runtime=runtime, windows=[], reason=str(error), how='usage part unavailable')

    def target(self, attempt):
        e = self.engine
        session = dict(e.s['sessions'][attempt['session']])
        work = e.s['work'].get(session.get('worker'), {})
        return dict(session, attempt=attempt['id'], text=attempt['text'], directory=str(e.directory),
                    thread=work.get('codex_thread'), binding=attempt['binding'])

    async def wake(self, attempt):
        target = self.target(attempt)
        argv = self.config.get('wake_argv', {}).get(attempt['route'])
        if argv:
            return await self.command(argv, target)
        if attempt['route'] == 'waiter':
            if not waiter_running(self.engine.directory, attempt['session']):
                return dict(result='nothing_sent', reason='waiter not running')
            path = addressed_path(self.engine.directory, attempt['session'], '.notice')
            private_directory(path.parent)
            temporary = path.with_suffix('.tmp')
            temporary.write_text(attempt['text'])
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            return dict(result='submitted', accepted=True)
        if attempt['route'] not in {'herdr', 'codex'}:
            return dict(result='nothing_sent', reason='unsupported runtime or target')
        module = load_module('wake_' + attempt['route'], ROOT / f'harness/supervisor/wake_{attempt["route"]}.py')
        return await asyncio.to_thread(module.wake, target)

    async def dispatch(self, attempt):
        e = self.engine
        try:
            read = await self.usage(e.s['sessions'][attempt['session']]['runtime'])
            reset = e.usage(e.s['sessions'][attempt['session']]['runtime'], read)
            if reset is not None:
                e.at_limit(e.s['attempts'][attempt['id']], reset)
                e.registry.save()
                return
            if not e.dispatching(attempt['id']):
                return
            result = await self.wake(attempt)
            if not isinstance(result, dict) or result.get('result') not in {'nothing_sent', 'submitted', 'outcome_unknown'}:
                result = dict(result='outcome_unknown', reason='unexpected wake part format')
            e.result(attempt['id'], result)
        except Exception as error:
            # Any failure of an outside part may follow an entered text, so it
            # is outcome_unknown and never leaves the slot dispatching (item 11).
            e.result(attempt['id'], dict(result='outcome_unknown', reason=f'{type(error).__name__}: {error}'))
        finally:
            self.tasks.pop(attempt['session'], None)
            self.changed.set()

    async def reset_delivery(self, delivery):
        e = self.engine
        try:
            if (delivery['confirmed'] or e.s['notices'][delivery['notice']]['resolved']
                    or delivery['state'] == 'closed_origin'):
                # A reset time is only a trigger to try again (item 10); a
                # settled notice has nothing left to try, and a closed
                # origin's notice is only listed.
                delivery.update(reset_at=None)
                e.registry.save()
                return
            runtime = e.s['sessions'][delivery['session']]['runtime']
            reset = e.usage(runtime, await self.usage(runtime))
            if reset is not None:
                delivery.update(reset_at=reset)
            else:
                delivery.update(reset_at=None, eligible=True, state='reset_ready')
            e.registry.save()
        finally:
            self.resetting.discard(delivery['key'])
            self.changed.set()

    async def finish(self, attempt):
        try:
            if self.engine.settle_without_read(attempt['id']):
                return
            read = await self.usage(self.engine.s['sessions'][attempt['session']]['runtime'])
            self.engine.finish_without_show(attempt['id'], read)
        finally:
            self.followups.discard(attempt['id'])
            self.changed.set()

    async def fetch(self, recovery=False):
        e = self.engine
        try:
            observations = await self.snapshot()
            if not isinstance(observations, list):
                raise ValueError('unexpected herdr snapshot')
            await self.hold_table()
            seen = set()
            for facts in observations:
                runtime, native = facts.get('runtime'), facts.get('native')
                pending = self.engine.s.setdefault('unidentified_agents', {})
                if not native:
                    pending[str(facts.get('pane'))] = dict(facts, identity='identity_pending')
                else:
                    pending.pop(str(facts.get('pane')), None)
                if runtime in {'claude', 'codex'} and native:
                    key = session_key(runtime, native)
                    if key not in e.s['sessions']:
                        e.s['sessions'][key] = dict(key=key, runtime=runtime, native=native, binding=1,
                            pid=facts.get('pid'), start=facts.get('start'), pane=facts.get('pane'),
                            identity='confirmed' if facts.get('pid') and facts.get('start') else 'identity_pending')
                        if facts.get('ready') and e.s['sessions'][key]['identity'] == 'confirmed':
                            e.end_other_bindings(key, facts)
                    elif facts.get('ready'):
                        current = e.s['sessions'][key]
                        ended = current.get('ended_instance') or {}
                        if (ended.get('pid'), ended.get('start')) == (facts.get('pid'), facts.get('start')):
                            pass  # A stale herdr session id never revives a key its process left.
                        elif (current.get('pid'), current.get('start')) != (facts.get('pid'), facts.get('start')):
                            table = e.table()
                            old_process = table.get(current.get('pid'))
                            if old_process and old_process.get('start') == current.get('start'):
                                current.update(identity='ambiguous', response='unknown')
                            else:
                                current.update(pid=facts['pid'], start=facts['start'], pane=facts['pane'],
                                    binding=current.get('binding', 0) + 1, identity='confirmed', response='unknown')
                                e.rebind_deliveries(key)
                                e.trigger(key, 'binding:' + str(current['binding']))
                matches = [s for s in e.s['sessions'].values() if s.get('pid') == facts.get('pid')
                           and s.get('start') == facts.get('start') and facts.get('pid')]
                for session in matches:
                    key = session['key']
                    seen.add(key)
                    if not session.get('pane'):
                        session['pane'] = facts.get('pane')
                    if facts.get('cwd') and session.get('repository') != facts['cwd']:
                        # The runtime's directory as herdr reports it (item 2).
                        session['repository'] = facts['cwd']
                        e.enroll(facts['cwd'])
                    e.observe(key, dict(facts, binding=session['binding']))
            for key, session in e.s['sessions'].items():
                if key not in seen:
                    e.observe(key, dict(binding=session.get('binding'), reason='agent_not_found or unobservable'))
            e.attach_workers()
            for key, session in e.s['sessions'].items():
                native_matches = [f for f in observations if f.get('runtime') == session.get('runtime')
                                  and f.get('native') == session.get('native') and f.get('ready')]
                identities = {(f.get('pid'), f.get('start')) for f in native_matches}
                if len(identities) > 1:
                    session.update(identity='ambiguous', response='unknown')
                elif len(identities) == 1 and session.get('identity') == 'ambiguous':
                    facts = native_matches[0]
                    session.update(identity='confirmed', pid=facts['pid'], start=facts['start'],
                                   pane=facts['pane'], binding=session['binding'] + 1)
                    e.observe(key, dict(facts, binding=session['binding']))
            if recovery:
                for key in e.s['sessions']:
                    e.trigger(key, 'recovery:' + self.recovery_generation)
            e.fault('herdr', 'watch')
            e.watching = True
        except (OSError, ValueError, subprocess.SubprocessError, asyncio.TimeoutError) as error:
            for session in e.s['sessions'].values():
                session.update(liveness='unknown', response='unknown')
            e.fault('herdr', 'watch', str(error))
            e.watching = False
        finally:
            self.release_table()
        e.registry.save()

    async def subscribe(self):
        path = os.environ.get('HERDR_SOCKET_PATH')
        if not path:
            self.engine.fault('herdr', 'subscription', 'HERDR_SOCKET_PATH not configured')
            return
        try:
            reader, writer = await asyncio.open_unix_connection(path)
            self.subscription = writer
            writer.write((json.dumps(dict(id='supervisor-status', method='events.subscribe',
                params={'subscriptions': [{'type': 'pane.agent_status_changed'}]})) + '\n').encode())
            await writer.drain()
            while not self.stopping.is_set():
                line = await reader.readline()
                if not line:
                    break
                message = json.loads(line)
                if message.get('error'):
                    raise ValueError(str(message['error']))
                await self.hold_table()
                try:
                    self.status_event(message)
                finally:
                    self.release_table()
                # A status event also triggers a fresh structured read.
                self.last_herdr = 0
                self.changed.set()
        except (OSError, ValueError) as error:
            self.engine.fault('herdr', 'subscription', str(error))
        finally:
            if self.subscription:
                self.subscription.close()
                self.subscription = None
            self.engine.watching = False

    def status_event(self, message):
        """A pushed status is an observation of the binding its pane was last
        confirmed for; no text fields or screens are consumed."""
        data = message.get('data') if message.get('event') == 'pane.agent_status_changed' else None
        if not isinstance(data, dict) or data.get('agent_status') is None:
            return
        e = self.engine
        for key, session in list(e.s['sessions'].items()):
            last = session.get('observation') or {}
            if (data.get('pane_id') and data['pane_id'] == session.get('pane') == last.get('pane')
                    and last.get('ready') and last.get('binding') == session.get('binding')):
                e.observe(key, dict(last, status=data['agent_status'], how='pane.agent_status_changed event'))
        e.registry.save()

    async def reconcile(self):
        e = self.engine
        self.recovery_generation = uuid.uuid4().hex
        e.s.setdefault('recoveries', []).append(dict(generation=self.recovery_generation, at=e.clock()))
        # Resolve queue answers first, then subscribe before the fresh herdr read.
        await self.hold_table()
        try:
            self.read_files()
        finally:
            self.release_table()
        if self.subscription_task:
            self.subscription_task.cancel()
            await asyncio.gather(self.subscription_task, return_exceptions=True)
        self.subscription_task = asyncio.create_task(self.subscribe())
        await asyncio.sleep(0)
        await self.fetch(recovery=True)
        for d in e.s['deliveries'].values():
            active = e.s['attempts'].get(d.get('active'), {})
            if active and active.get('result') == 'outcome_unknown':
                d.update(active=None, eligible=True)
        e.registry.save()

    async def connection(self, reader, writer):
        try:
            pid = peer_pid(writer.get_extra_info('socket'))
            raw = await asyncio.wait_for(reader.readline(), 4)
            message = json.loads(raw)
            # The caller waits for this reply, so its chain is in the table.
            await self.hold_table()
            try:
                result = self.engine.handle(message, pid)
            finally:
                self.release_table()
            response = dict(ok=True, **result)
            if message.get('op') not in {'audit', 'identity', 'whoami', 'controller_identity'}:
                self.changed.set()
        except (OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError,
                subprocess.SubprocessError) as error:
            response = dict(ok=False, reason=str(error))
        writer.write((json.dumps(response) + '\n').encode())
        try:
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def infrastructure(self):
        path = Path(os.environ.get('AGENT_HARNESS_INFRA_STATE_DIR',
                    '~/.local/state/agent-harness/infrastructure')).expanduser() / 'state.json'
        try:
            state = json.loads(path.read_text())
        except (OSError, ValueError):
            return False
        previous = self.engine.s.get('infrastructure')
        self.engine.s['infrastructure'] = state
        slept = bool(previous and all(isinstance(d.get(k), (int, float)) for d in (state, previous) for k in ('continuous', 'awake')) and (state['continuous'] - previous['continuous']) - (state['awake'] - previous['awake']) > .01)
        return bool(previous and (slept or state.get('boot_id') != previous.get('boot_id') or
                    (previous.get('network') != 'ONLINE' and state.get('network') == 'ONLINE') or
                    state.get('last_sleep') != previous.get('last_sleep')))

    def scheduled(self, name, default):
        """A scheduled job's argv or settings: the production default when
        `serve` runs without --config (the launchd agent), else only what the
        config names, so an isolated check never touches the real machine."""
        if name in self.config:
            return self.config[name]
        return None if self.config else default

    async def run_monitor(self, argv):
        e = self.engine
        try:
            process = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            try:
                _, err = await asyncio.wait_for(process.communicate(), MONITOR_TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise ValueError(f'monitor did not finish in {MONITOR_TIMEOUT_SECONDS} seconds')
            if process.returncode:
                raise ValueError(f'monitor exit {process.returncode}: {err.decode(errors="replace")[:300]}')
            e.fault('monitor', 'schedule')
        except (OSError, ValueError) as error:
            e.fault('monitor', 'schedule', str(error))
        e.s['monitor_ran_at'] = e.clock()
        e.registry.save()
        self.changed.set()

    def schedule_monitor(self, now):
        argv = self.scheduled('monitor_argv', [sys.executable, str(ROOT / 'harness/infrastructure/monitor.py'), 'once'])
        if not argv or (self.monitor_task and not self.monitor_task.done()):
            return
        if now - self.last_monitor >= self.engine.settings['monitor_seconds']:
            self.last_monitor = now
            self.monitor_task = asyncio.create_task(self.run_monitor(argv))

    async def retire_launch_agents(self):
        """Boot out the launchd jobs the Supervisor replaced and remove their
        installed plist files (item 1); a job not loaded is left as it is."""
        default = (dict(directory=str(Path.home() / 'Library/LaunchAgents'), labels=list(RETIRED_LAUNCH_AGENTS),
                        launchctl=['launchctl']) if sys.platform == 'darwin' else None)
        spec = self.scheduled('retired_launch_agents', default)
        if not spec:
            return
        e = self.engine
        for label in spec.get('labels', []):
            try:
                await asyncio.to_thread(subprocess.run, [*spec.get('launchctl', ['launchctl']), 'bootout',
                                        f'gui/{os.getuid()}/{label}'], capture_output=True, timeout=15)
                Path(spec['directory'], label + '.plist').unlink(missing_ok=True)
                e.fault(label, 'retire')
            except (OSError, subprocess.SubprocessError) as error:
                e.fault(label, 'retire', str(error))
        e.s['launch_agents_retired_at'] = e.clock()
        e.registry.save()

    def watch_files(self):
        e = self.engine
        # A finished worker's files never change again; watching every past
        # round held thousands of descriptors and slowed every answer.
        paths = self.queue_paths() + [Path(w[f]) for w in e.s['work'].values()
                    if w.get('status') not in FINISHED_WORK
                    for f in ('report', 'status_file', 'status_path', 'ledger') if w.get(f)]
        paths += [e.directory / 'inbox' / 'event.json']
        self.files.watch(paths if self.config.get('file_notifications', True) else [])

    async def run(self):
        e = self.engine
        queues = self.config.get('queues', [str(ROOT)])
        for repository in queues:
            e.s.setdefault('queues', {}).setdefault(str(Path(repository).resolve()), dict(legacy_writer=repository == str(ROOT)))
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        with socket_directory(e.directory):
            Path('control.sock').unlink(missing_ok=True)
            sock.bind('control.sock')
            os.chmod('control.sock', 0o600)
        sock.listen(128)
        sock.setblocking(False)
        server = await asyncio.start_unix_server(self.connection, sock=sock)
        loop = asyncio.get_running_loop()
        self.files = FileNotifications(lambda: loop.call_soon_threadsafe(self.changed.set))
        try:
            self.watch_files()
            await self.reconcile()
            await self.retire_launch_agents()
            while not self.stopping.is_set():
                # Armed before this pass reads, so no write falls between them.
                self.watch_files()
                now = e.clock()
                gap = now - e.last_tick > max(2, e.settings['herdr_seconds'] * 3)
                # Sleep and network return come from monitor.py state (item 12).
                # A gap alone is unwatched time: herdr is read afresh before the
                # count resumes, and no recovery generation is started (item 10).
                if self.infrastructure():
                    await self.reconcile()
                elif gap:
                    await self.fetch()
                    self.last_herdr = now
                # Taken before this pass reads anything: a notification that
                # arrives during the pass stays set and starts the next one.
                changed = self.changed.is_set()
                self.changed.clear()
                if changed or now - self.last_files >= e.settings['reconcile_seconds']:
                    await self.hold_table()
                    try:
                        self.read_files()
                    finally:
                        self.release_table()
                    self.last_files = now
                if now - self.last_herdr >= e.settings['herdr_seconds']:
                    await self.fetch()
                    self.last_herdr = now
                e.tick(e.watching and not gap)
                self.schedule_monitor(now)
                for attempt in list(e.s['attempts'].values()):
                    if attempt['phase'] in {'ended', 'timed_out'} and attempt['id'] not in self.followups:
                        self.followups.add(attempt['id'])
                        asyncio.create_task(self.finish(attempt))
                for delivery in list(e.s['deliveries'].values()):
                    if delivery.get('reset_at') and now >= delivery['reset_at'] and delivery['key'] not in self.resetting:
                        self.resetting.add(delivery['key'])
                        asyncio.create_task(self.reset_delivery(delivery))
                for key in list(e.s['sessions']):
                    if key not in self.tasks and not any(d['key'] in self.resetting for d in e.s['deliveries'].values() if d['session'] == key):
                        attempt = e.reserve(key)
                        if attempt:
                            self.tasks[key] = asyncio.create_task(self.dispatch(attempt))
                try:
                    await asyncio.wait_for(self.changed.wait(), min(.5, e.settings['herdr_seconds']))
                except asyncio.TimeoutError:
                    pass
        finally:
            self.files.close()
            server.close()
            await server.wait_closed()
            if self.subscription_task:
                self.subscription_task.cancel()
            if self.monitor_task:
                self.monitor_task.cancel()
                await asyncio.gather(self.monitor_task, return_exceptions=True)
            for task in self.tasks.values():
                task.cancel()
            await asyncio.gather(*self.tasks.values(), return_exceptions=True)
            e.registry.save()


def wake_kind(session):
    """The route of item 8, from the session's registered runtime and kind."""
    if session.get('worker'):
        return {'claude': 'herdr', 'codex': 'codex'}.get(session['runtime'], 'unsupported')
    return 'waiter' if session['runtime'] == 'claude' and session.get('agent') else 'unsupported'


def audit_sections(state, directory):
    sessions = state.get('sessions', {})
    notices = state.get('notices', {})
    deliveries = state.get('deliveries', {})
    closed = {k for k, s in sessions.items() if s.get('liveness') == 'closed'}
    # An answered or withdrawn notice is resolved (item 7) and no longer orphaned.
    unresolved = {k: n for k, n in notices.items() if not n.get('resolved')}
    return dict(last_ten_starts=state.get('starts', [])[-10:],
        wake_kinds={k: wake_kind(s) for k, s in sessions.items()},
        closed_origins=[d for d in deliveries.values() if d['session'] in closed and not d['confirmed']
            and d['notice'] in unresolved],
        orphaned_lanes=[dict(w, notices=[n['key'] for n in unresolved.values() if n['record'].get('lane') == w.get('lane')
            or (w.get('row') and w['row'] in n['record'].get('rows', []))])
            for w in state.get('work', {}).values() if w.get('kind') == 'lane' and w.get('origin') in closed
            and w.get('status') not in {'closed', 'done', 'stopped'}],
        invalid_origins=[n['key'] for n in notices.values() if not n.get('origin') and not n.get('legacy')],
        incomplete_launches={k: v for k, v in state.get('launches', {}).items() if not v.get('session')},
        cannot_wake={k: s['cannot_wake'] for k, s in sessions.items() if s.get('cannot_wake')},
        usage_limit_holds=[dict(session=d['session'], notice=d['notice'], reset_at=d.get('reset_at'))
            for d in deliveries.values() if d.get('reset_at') and not d['confirmed']],
        usage_reads=state.get('usage', {}),
        unprocessed_inbox=[p.name for p in (Path(directory) / 'inbox').glob('*.json')],
        refused_inbox=state.get('inbox_refused', [])[-10:])


def audit(directory):
    try:
        return rpc({'op': 'audit'}, directory)
    except (OSError, ValueError) as error:
        status = 'stopped'
        directory = Path(directory)
        try:
            with (directory / 'supervisor.lock').open('a') as stream:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    status = 'running but not answering'
            registry = Registry(directory, readonly=True)
            state = registry.state
            registry.close()
        except (OSError, sqlite3.Error):
            state = {}
        last_start = (state.get('starts') or [{}])[-1]
        try:
            process = process_table().get(last_start.get('pid'))
        except (OSError, ValueError, subprocess.SubprocessError):
            process = None
        verified = bool(process and process.get('start') == last_start.get('start'))
        return dict(status=status, process_identity_verified=verified, reason=str(error), state_as_last_stored=True, state=state,
                    **audit_sections(state, directory))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-dir', type=Path, default=state_directory())
    commands = parser.add_subparsers(dest='op', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--config', type=Path, help='local JSON settings, queues and stand-in argv for isolated tests')
    commands.add_parser('audit')
    commands.add_parser('whoami')
    show = commands.add_parser('show')
    show.add_argument('key')
    args = parser.parse_args(argv)
    directory = args.state_dir.resolve()
    if args.op == 'audit':
        print(json.dumps(audit(directory), indent=2))
        return 0
    if args.op in {'whoami', 'show'}:
        message = {'op': args.op}
        if args.op == 'show':
            message['key'] = args.key
        try:
            print(rpc(message, directory)['text'])
            return 0
        except Refused as error:
            # A running Supervisor answered: it is not down (item 11).
            print(f'Supervisor refused: {error}', file=sys.stderr)
            return 1
        except (OSError, ValueError) as error:
            if args.op == 'show':
                try:
                    registry = Registry(directory, readonly=True)
                    notice = registry.state['notices'][args.key]
                    registry.close()
                    print('Supervisor unavailable; state as last stored. This use does not confirm delivery.\n' +
                          Supervisor.show_text(notice, None))
                    submit(message, directory)
                except (OSError, KeyError, sqlite3.Error):
                    pass
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
    config = json.loads(args.config.read_text()) if args.config else {}
    # launchd starts a job with a soft limit of 256 open files, which a
    # reconcile pass exceeds; a shell's start never showed it.
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    wanted = 65536 if hard == resource.RLIM_INFINITY else min(hard, 65536)
    if soft != resource.RLIM_INFINITY and soft < wanted:
        resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard))
    try:
        engine = Supervisor(directory, settings=config.get('settings'))
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    async def run():
        resident = Resident(engine, config)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, resident.stopping.set)
        await resident.run()
    try:
        asyncio.run(run())
    finally:
        engine.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
