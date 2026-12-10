#!/usr/bin/env python3
"""Resident, local-only notice supervisor, and the farm's one actor.

`start` and `stop` run it (docs/specs/farm-rebuild.md item 6); `serve` is the
resident process; `answer` hands it the answer to an ESCALATION or LANDED item;
`wait` is the Codex session's wait for a notice; `audit` and `show KEY` inspect.
AGENT_SUPERVISOR_STATE_DIR isolates all state.
"""
from __future__ import annotations

import collections.abc
import ctypes
import asyncio
from contextlib import ExitStack, contextmanager
from datetime import datetime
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_sessions  # noqa: E402
import store as registry_store  # noqa: E402
sys.path.append(str(ROOT / 'harness/farm'))
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
import kept as kept_agent  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402
# late_tie_seconds: watched time after a wake fault during which a working
# of that binding is still tied to the attempt (item 10).
DEFAULTS = dict(reconcile_seconds=30, herdr_seconds=5, wake_seconds=60, stall_seconds=900, late_tie_seconds=60,
                history_limit=500, event_retention_seconds=30 * 86400, monitor_seconds=60, models_seconds=3600)
# Scheduled work the Supervisor owns (docs/specs/supervisor-owns.md item 1):
# monitor.py once every monitor_seconds, and these launchd jobs it replaced
# are booted out and their installed plist files removed when it starts.
RETIRED_LAUNCH_AGENTS = ('local.agent-harness.infrastructure-monitor', 'com.ivymee.explore-sweep')
MONITOR_TIMEOUT_SECONDS = 50
REQUEST_LINE_LIMIT = 256 << 20
# The home checkout's interpreter: `start` runs `serve` with it whatever Python runs `start`.
INTERPRETER = '/opt/homebrew/opt/python@3.14/bin/python3.14'
# serve.err and serve.out are each kept to about this size, in two files at most.
LOG_LIMIT = 10_000_000
# Audit-only logs: confirmation evidence lives on deliveries and attempts, so
# only their recent tail is kept (the audit shows the last 10 starts).
HISTORIES = ('fault_history', 'show_uses', 'starts', 'recoveries', 'inbox_refused', 'deferred_printed')
_CWD_LOCK = threading.Lock()


# Worker statuses after which its report, status and ledger stay as they are.
FINISHED_WORK = frozenset({'result', 'retired', 'died'})
# The fields of a queue record a notice keeps (supervisor-stall item 7).
NOTICE_FIELDS = frozenset({'id', 'type', 'recipient', 'rows', 'lane', 'session', 'runtime', 'provider',
                           'origin_writer', 'status', 'decision', 'request', 'kept'})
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
        # The Supervisor counts a request's wait from here: a request held
        # behind its loop is not yet accepted or read (supervisor-stall item 1).
        message = dict(message, sent_at=time.time())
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
    """Fail-open facts only. A message that cannot be sent over `control.sock`
    is kept as one row of the registry's request table, which the Supervisor
    serves when it runs; when that write fails too, the message and SQLite's
    error are appended to serve.err. It prints nothing and checks no lock."""
    directory = Path(directory or state_directory())
    message = dict(message, event_id=message.get('event_id') or uuid.uuid4().hex,
                   observed_at=message.get('observed_at', time.time()))
    try:
        return rpc(message, directory, timeout=timeout)
    except Refused as error:
        # Input the Supervisor already judged is not unprocessed input (item 1).
        return {'ok': False, 'reason': str(error)}
    except (OSError, ValueError):
        try:
            connection = registry_store.Store(directory)
            try:
                connection.add('requests', dict(kind='submit', message=message, taken=False, at=time.time()))
            finally:
                connection.close()
        except (OSError, sqlite3.Error) as error:
            try:
                with open(directory / 'serve.err', 'a') as stream:
                    stream.write(f'submit: report not kept ({error}): {json.dumps(message)}\n')
            except OSError:
                pass
            return {'ok': False, 'reason': 'Supervisor unavailable; input not kept'}
        try:
            registry_store.wake(directory)
        except OSError:
            pass
        return {'ok': False, 'reason': 'Supervisor unavailable; input kept as a request'}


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
    """No argv, environment, transcript, prompt or reply text is read. `ps` runs under the
    C locale, whose `lstart` is five words; a Japanese one prints four (`水 11/25 19:10:31 2026`)."""
    result = subprocess.run(['ps', '-axo', 'pid=,ppid=,lstart=,comm='],
                            capture_output=True, text=True, timeout=5, check=True,
                            env=dict(os.environ, LC_ALL='C'))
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


def bound_session(sessions, chain):
    """The confirmed session one of `chain`'s processes (pid and start) runs,
    nearest first; None when none does."""
    for process in chain:
        candidates = [s for s in sessions.values()
            if s.get('pid') == process['pid'] and s.get('start') == process['start']
            and s.get('liveness') != 'closed']
        if candidates:
            if len(candidates) != 1 or candidates[0].get('identity') != 'confirmed':
                raise ValueError('binding ambiguous or identity_pending')
            return candidates[0]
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


def take_waiter_lock(stream):
    """Raises BlockingIOError or PermissionError while another waiter holds it."""
    fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def waiter_running(directory, key):
    # A POSIX record lock read with F_GETLK, so a probe never turns an arming waiter away.
    return registry_store.locked(addressed_path(directory, key, '.lock'))


def limit_reset(read):
    resets = [w['reset_at'] for w in read.get('windows', [])
              if w.get('used_percent') == 100 and isinstance(w.get('reset_at'), (int, float))]
    return max(resets) if resets else None


# Why a kept agent's item is the main session's, by the case its record holds
# (docs/specs/notice-route.md item 6).
# Each a clause of the one sentence `agent_case` makes (docs/specs/error-text.md item 6).
AGENT_CASES = {
    'gone': '{what} did not arrive, as the agent is gone',
    'unsent': '{what} did not arrive, as it could not be sent',
    'moved': '{what} did not arrive, as the agent\'s conversation was moved to a background session',
    'unstarted': '{what} was sent and the agent was not seen to start on it (its tab shows whether it arrived)',
    'silent': 'the agent ended its turns without answering it',
    'step': 'the step carrying it to the agent failed',
}


def agent_case(notice):
    record = notice['record']
    try:
        sys.path.append(str(ROOT / 'scripts'))
        import records
        home = records.main_checkout(Path(notice['repository']))
        item = kept_agent.load(home, record['lane'])['items'][record['id']]
    except Exception:
        item = {}
    what = 'a result of its lane tests' if item.get('undelivered_result') else 'it'
    case = AGENT_CASES.get(item.get('case'))
    case = f', {case.format(what=what)},' if case else ''
    return (f'It was for the investigate agent of {record["kept"]} first{case} and this session answers it in '
            'that agent\'s place.')


def handoff(notice):
    """The one sentence every route hands a session (docs/specs/error-text.md
    item 5): a request that is not an error, and the `show` that reads it.

    It holds neither "no such file" nor "can't open": Claude Code may take a
    blocking Stop hook's stderr holding either for a missing script.
    """
    # Quoted, so a path or id with shell words stays one argument (item 14).
    command = shlex.join(['python3', f'{ROOT}/harness/supervisor/supervisor.py', 'show', notice['key']])
    return ('The agent-harness Supervisor has a request for this session that is not an error, so run '
            f'`{command}` in this turn and do what it prints.')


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


class Changes:
    """Whether the state changed since it was last stored."""
    dirty = False


def _same(old, new):
    if isinstance(old, dict) and isinstance(new, dict) or isinstance(old, list) and isinstance(new, list):
        return old == new
    return type(old) is type(new) and old == new


def tracked(value, changes):
    """The value as state holds it: every dict and list in it notes a change."""
    if isinstance(value, Tracked) and value._changes is changes:
        return value
    if isinstance(value, dict):
        result = TrackedDict()
        dict.update(result, ((k, tracked(v, changes)) for k, v in value.items()))
    elif isinstance(value, list):
        result = TrackedList(tracked(v, changes) for v in value)
    else:
        return value
    result._changes = changes
    return result


class Tracked:
    _changes = None

    def _changed(self):
        if self._changes is not None:
            self._changes.dirty = True


class TrackedDict(Tracked, dict):
    """A state dict: a write that changes a value marks the state changed, so
    a pass that changed nothing is neither serialized nor written (item 15)."""
    def __setitem__(self, key, value):
        if key in self and _same(dict.__getitem__(self, key), value):
            return
        dict.__setitem__(self, key, tracked(value, self._changes))
        self._changed()

    def __delitem__(self, key):
        dict.__delitem__(self, key)
        self._changed()

    def update(self, *args, **kwargs):
        for key, value in dict(*args, **kwargs).items():
            self[key] = value

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return dict.__getitem__(self, key)

    def pop(self, key, *default):
        if key in self:
            self._changed()
        return dict.pop(self, key, *default)

    def popitem(self):
        self._changed()
        return dict.popitem(self)

    def clear(self):
        if self:
            self._changed()
        dict.clear(self)

    def __ior__(self, other):
        self.update(other)
        return self


class TrackedList(Tracked, list):
    def _wrap(self, value):
        return tracked(value, self._changes)

    def append(self, value):
        list.append(self, self._wrap(value))
        self._changed()

    def extend(self, values):
        list.extend(self, [self._wrap(v) for v in values])
        self._changed()

    def insert(self, index, value):
        list.insert(self, index, self._wrap(value))
        self._changed()

    def __setitem__(self, index, value):
        list.__setitem__(self, index, [self._wrap(v) for v in value] if isinstance(index, slice) else self._wrap(value))
        self._changed()

    def __delitem__(self, index):
        list.__delitem__(self, index)
        self._changed()

    def __iadd__(self, values):
        self.extend(values)
        return self

    def pop(self, *index):
        self._changed()
        return list.pop(self, *index)

    def remove(self, value):
        list.remove(self, value)
        self._changed()

    def clear(self):
        list.clear(self)
        self._changed()

    def sort(self, *args, **kwargs):
        list.sort(self, *args, **kwargs)
        self._changed()

    def reverse(self):
        list.reverse(self)
        self._changed()


class Registry:
    """The JSON row `serve` rewrites, on the registry's connection (store.py)."""
    def __init__(self, directory, readonly=False):
        self.directory = Path(directory)
        self.store = registry_store.Store(directory, serve=not readonly, readonly=readonly)
        self.db = self.store.db
        data = self.store.read_state()
        self.changes = Changes()
        self.state = tracked(json.loads(data) if data else {name: {} for name in
            ('sessions', 'work', 'notices', 'deliveries', 'attempts', 'faults', 'migrations', 'launches', 'events', 'usage', 'parts')},
            self.changes)
        self.state.setdefault('starts', [])
        self.stored = data if data else None
        self.stored_bytes = len(data) if data else 0
        self.trim = None

    def save(self):
        if not self.changes.dirty:
            return  # Nothing changed: no serialization, rewrite or fsync (item 15).
        if self.trim:
            self.trim()
        data = json.dumps(self.state, sort_keys=True)
        self.changes.dirty = False
        if data == self.stored:
            return
        self.store.write_state(data)
        self.stored = data
        self.stored_bytes = len(data)  # json.dumps escapes to ASCII: characters are bytes.

    def close(self):
        self.store.close()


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
        # Per queue, in this process's memory only: the record files read
        # since it started, and the requests their answers or withdrawals
        # name. A record file is written once and never rewritten (item 6).
        self.queue_seen, self.queue_closed = {}, {}
        # Per provider, in this process's memory only: the last read of what it
        # offers, or only why that read was unreadable (model-choice item 1).
        self.model_lists = {}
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
        self.drop_left_workers()
        # The controller's records leave with it (docs/specs/farm-rebuild.md item 5).
        for key in [k for k, w in self.s['work'].items() if w.get('kind') == 'controller']:
            del self.s['work'][key]
        self.registry.save()

    def drop_left_workers(self):
        """Once, on the first start that reads no ledger: drop the worker
        records no session is attached to whose ledger is gone or lies under
        pytest's temporary directories, with their faults; only each path and
        whether it exists is checked (supervisor-stall item 11)."""
        done = self.s.setdefault('cleanups', {})
        if 'supervisor-stall' in done:
            return
        left = []
        for identity, work in self.s['work'].items():
            if work.get('kind') != 'worker' or work.get('session'):
                continue
            ledger = work.get('ledger')
            if (not ledger or any(part.startswith('pytest-of-') for part in Path(ledger).parts)
                    or not Path(ledger).exists()):
                left.append(identity)
        self.drop_work(left)
        for work in self.s['work'].values():
            if work.get('kind') == 'worker':
                # What the ledger read used to keep about a worker (item 10).
                for field in ('heartbeat', 'progress_at', 'meaning', 'meaning_parts', 'progress_observable',
                              'extraction', 'stalled_suspect', 'infrastructure_hold', 'worker_verdict_source'):
                    work.pop(field, None)
        for key in [k for k, f in self.s['faults'].items() if f.get('kind') in {'ledger', 'worker-state'}]:
            del self.s['faults'][key]
        done['supervisor-stall'] = dict(at=self.clock(), dropped=len(left))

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
        for name in ('controller_requests', 'controller_minted', 'controller_serving', 'lane_watch'):
            self.s.pop(name, None)

    def fault(self, target, kind, reason=None):
        key = json.dumps([target, kind])
        prior = self.s['faults'].get(key)
        if reason:
            if prior and prior['active']:
                # A continuing fault changes only with its reason (item 14).
                if prior.get('reason') != reason:
                    prior.update(reason=reason, at=self.clock())
                return
            self.s.setdefault('fault_history', []).append(dict(target=target, kind=kind, event='appeared', at=self.clock()))
            self.s['faults'][key] = dict(target=target, kind=kind, reason=reason,
                since=self.clock(), at=self.clock(), active=True)
        elif prior and prior['active']:
            prior.update(active=False, cleared_at=self.clock())
            self.s.setdefault('fault_history', []).append(dict(target=target, kind=kind, event='cleared', at=self.clock()))

    def identify(self, pid):
        table = self.table()
        chain = [dict(pid=p['pid'], start=p['start']) for p in ancestors(pid, table)]
        found = self.bound(chain)
        if found:
            return found
        # A step of an adoption (`adopt.py admit` running `todo_v3.py admit`)
        # runs under its launch, in a session of its own: it is named as the
        # session the request names, the one that started the investigation
        # (docs/specs/keep-investigate.md item 2), or else as the session whose
        # process handed the adoption over, from the ancestry recorded in the
        # request (item 3). Only an
        # adoption's own steps: a round or landing entry carries the same
        # request while its lane is held, and a run it starts records
        # `started_by` as null (item 2).
        steps = {(e.get('pid'), e.get('start')): e for _, e in self.registry.store.all('steps')}
        for process in chain:
            entry = steps.get((process['pid'], process['start']))
            if (entry and entry.get('request') and process['start'] is not None
                    and str(entry.get('name', '')).startswith('adopt-')):
                request = self.registry.store.get('requests', entry['request']) or {}
                if request.get('kind') == 'adopt':
                    if request.get('session') and (origin := origin_of(request)):
                        runtime, native = origin.split(':', 1)
                        return dict(self.s['sessions'].get(origin) or dict(runtime=runtime, native=native),
                                    key=origin)
                    found = self.bound(request.get('caller') or [])
                    if found:
                        return found
        raise ValueError('no current runtime binding matches the caller')

    def bound(self, chain):
        return bound_session(self.s['sessions'], chain)

    def register(self, message, pid=None):
        if message.get('agent_id'):
            return {'ignored': 'subagent SessionStart'}
        key = session_key(message['runtime'], message['session_id'])
        table = self.table()
        runtime = runtime_name(message['runtime'])
        chain = list(ancestors(pid, table))
        process = None
        if runtime == 'claude' and message.get('claude_pid'):
            # Claude Code's own pid, used only when the hook's ancestry holds it: a
            # session it runs under its daemon is bound to its own process, whose
            # name `ps` gives as no `claude`, never to the daemon
            # (docs/specs/session-carry.md item 3).
            process = next((p for p in chain if p.get('start') and str(p['pid']) == str(message['claude_pid'])), None)
        process = process or next((p for p in chain if p.get('start') and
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
        if runtime == 'claude' and 'config_dir' in message:
            current['config_dir'] = str(claude_sessions.directory(message['config_dir']))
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
        self.link_background(key)
        self.enroll(current.get('repository'))
        self.attach_workers()
        result = {'session': key, 'identity': current['identity']}
        if refused:
            result['token_refused'] = refused
        return result

    def register_hosted(self, key, runtime, native, process, *, agent_id, repository, name=None, queues_input=False):
        """A session of an agent the host runs, registered by the Supervisor itself when the vendor names it,
        bound to the vendor's process (docs/specs/leave-herdr.md item 8)."""
        prior = self.s['sessions'].get(key, {})
        changed = (prior.get('pid'), prior.get('start')) != (process['pid'], process['start'])
        if changed and prior:
            self.rebind_deliveries(key)
        current = dict(prior, key=key, runtime=runtime, native=native, pid=process['pid'], start=process['start'],
                       identity='confirmed', binding=prior.get('binding', 0) + int(changed or not prior),
                       liveness='open', response='unknown', hosted=agent_id, queues_input=bool(queues_input),
                       repository=repository, registered_at=self.clock(), observed_at=self.clock(), source='host')
        current.pop('ended_instance', None)
        current.pop('known_response', None)
        current.pop('pane', None)
        current.pop('cannot_wake', None)
        if name:
            current['name'] = name
        self.s['sessions'][key] = current
        self.trigger(key, 'binding:' + str(current['binding']))
        self.end_other_bindings(key, process)
        self.enroll(repository)
        self.registry.save()

    def observe_hosted(self, key, response):
        """What the agent's own record says it is doing, where herdr says it of a session in a pane."""
        session = self.s['sessions'][key]
        if session.get('ended_instance'):
            return
        previous = session.get('known_response')
        if (session.get('liveness'), session.get('response')) == ('open', response):
            return
        session.update(liveness='open', response=response, known_response=response, observed_at=self.clock())
        if response == 'waiting' and previous in {'working', 'blocked'}:
            session['response_epoch'] = session.get('response_epoch', 0) + 1
            self.trigger(key, 'waiting:' + str(session['response_epoch']))
        self.registry.save()

    def close_hosted(self, key):
        if self.s['sessions'][key].get('liveness') != 'closed':
            self.close_session(key)
            self.registry.save()

    def hosted_taken(self, key, identity):
        """The record shows an input taken: for the notice sent with it, that is the hand-off, and the time to
        `show` counts from here (docs/specs/leave-herdr.md item 8)."""
        for attempt in self.s['attempts'].values():
            if (attempt['session'] == key and attempt.get('input_uuid') and identity.endswith(attempt['input_uuid'])
                    and not attempt['working'] and attempt['phase'] in {'dispatching', 'submitted', 'timed_out'}):
                attempt.update(working=True, taken_at=self.clock())
                if attempt['phase'] == 'timed_out':
                    attempt['phase'] = 'submitted'
                self.route_healthy(key)
                self.registry.save()

    def hosted_turn_ended(self, key):
        """The turn that took a notice ends at the vendor's `result` or `turn/completed`."""
        for attempt in self.s['attempts'].values():
            if (attempt['session'] == key and attempt.get('input_uuid') and attempt.get('working')
                    and attempt['phase'] in {'dispatching', 'submitted'}):
                if attempt['phase'] == 'submitted':
                    attempt.update(phase='ended', ended_at=self.clock())
                else:
                    attempt['turn_ended_at'] = self.clock()
                self.registry.save()

    @staticmethod
    def takes_now(session):
        """Whether a notice can go to the session as it is: it waits, or its vendor holds a message until the
        running turn ends."""
        response = session.get('response')
        return response == 'waiting' or bool(session.get('queues_input')) and response == 'working'

    def end_other_bindings(self, key, process):
        """A runtime process holds one session at a time: when it registers a
        new session id (Claude Code /clear or /resume), every other key bound to
        that same instance has ended, so one caller is never two sessions. Each
        went on as `key`, which the lineage keeps."""
        for other in self.s['sessions'].values():
            if (other['key'] != key and other.get('pid') == process['pid']
                    and other.get('start') == process['start']):
                other.update(ended_instance=dict(pid=other['pid'], start=other['start'], by=key),
                             pid=None, start=None, identity='ended')
                self.close_session(other['key'])
                self.went_on(other['key'], key, 'process')

    # ---- the lineage (docs/specs/session-carry.md item 1)
    #
    # {session: {session it went on as: {how, at}}}, kept in the registry apart
    # from the sessions it forgets. The key is made with its first entry, so a
    # pass that adds and deletes none writes nothing.

    def went_on(self, earlier, later, how):
        self.s.setdefault('lineage', {}).setdefault(earlier, {})[later] = dict(how=how, at=self.clock())

    def reached(self, key):
        """`key` and every session the lineage reaches from it, at any remove."""
        lineage, seen, left = self.s.get('lineage') or {}, set(), [key]
        while left:
            each = left.pop()
            if each not in seen:
                seen.add(each)
                left.extend(lineage.get(each, ()))
        return seen

    def link_background(self, key=None):
        """Link each open Claude session Claude Code runs in the background, or
        the one `key` names, to the session whose conversation was moved to it
        (docs/specs/session-carry.md item 3): the one registered Claude session
        bound to the process whose `sessions/PID.json` has `parkedJobId` equal
        to its own `jobId`. With none or several, nothing is written."""
        sessions = self.s['sessions']
        linked = {later for ends in (self.s.get('lineage') or {}).values()
                  for later, entry in ends.items() if entry['how'] == 'background'}
        for session in [sessions[key]] if key else list(sessions.values()):
            if (session['key'] in linked or session.get('liveness') == 'closed' or session.get('identity') != 'confirmed'
                    or 'config_dir' not in session):
                continue
            job = (claude_sessions.background(session) or {}).get('jobId')
            if not job:
                continue
            found = [other['key'] for file in claude_sessions.parked(session['config_dir'], job)
                     for other in sessions.values()
                     if other['key'] != session['key'] and other.get('runtime') == 'claude'
                     and claude_sessions.same_process(file, other.get('pid'), other.get('start'))]
            if len(found) == 1:
                self.went_on(found[0], session['key'], 'background')

    def open_investigation_sessions(self):
        """The sessions the herdr ledgers of the investigations not ended name,
        in the repositories this Supervisor watches; None when one of those
        files is there and cannot be read."""
        held = set()
        for repository in list(self.s.get('queues', {})):
            for path in (Path(repository) / '_dev/explore').glob('*/status.json'):
                try:
                    status = json.loads(path.read_text(encoding='utf-8'))
                    if status.get('agent_state') == 'ended' or not (status.get('herdr') or {}).get('ledger'):
                        continue
                    ledger = json.loads(Path(status['herdr']['ledger']).read_text(encoding='utf-8'))
                    for entry in ledger.get('created', []):
                        session = entry.get('agent_session') or {}
                        runtime = session.get('agent') or entry.get('kind')
                        if session.get('value') and runtime_name(runtime) in {'claude', 'codex'}:
                            held.add(session_key(runtime, session['value']))
                except FileNotFoundError:
                    continue  # Removed with its investigation, or not yet written.
                except (OSError, ValueError, AttributeError, TypeError):
                    return None
        return held

    def forget_lineage(self):
        """Delete each chain of lineage entries once every session it names has
        left `sessions` and no investigation still going on names one of them: a
        background session Claude Code stopped and started again is still
        reached from the agent's."""
        lineage = self.s.get('lineage')
        if not lineage:
            return
        chain_of = {}
        for earlier, ends in lineage.items():
            for later in ends:
                one = chain_of.setdefault(earlier, {earlier})
                other = chain_of.setdefault(later, {later})
                if one is not other:
                    one |= other
                    for each in other:
                        chain_of[each] = one
        chains = {id(chain): chain for chain in chain_of.values()}.values()
        left = [chain for chain in chains if not any(each in self.s['sessions'] for each in chain)]
        if not left:
            return
        held = self.open_investigation_sessions()
        if held is None:
            return
        for chain in left:
            if not chain & held:
                for each in chain:
                    lineage.pop(each, None)

    def close_session(self, key):
        session = self.s['sessions'][key]
        session.update(liveness='closed', response='unknown')
        # A worker's record leaves with its session (supervisor-stall item 11);
        # round.py registers a worker it restores after a reboot again.
        self.drop_work([i for i, w in self.s['work'].items() if w.get('kind') == 'worker' and w.get('session') == key])
        session.pop('worker', None)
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
        """Read the queue's record files this process has not read yet (item 6).

        The first read after a start reads every file; later ones list the
        record directories and read only names not read before, since a
        request, answer or withdrawal file is written once and never
        rewritten. Exactly the writer's lock, including when the migration
        set is fixed."""
        sys.path.insert(0, str(ROOT / 'scripts'))
        import todo_v3 as V
        R = V.records
        repository = str(Path(repository).resolve())
        options = self.s.setdefault('queues', {}).setdefault(repository, dict(legacy_writer=legacy_writer))
        # Whichever caller reads a queue first, an installed queue's set is the
        # records present at install, kept under its own writer rule (item 6).
        legacy_writer = options.get('legacy_writer', legacy_writer)
        install = install or repository in self.install_queues
        with ExitStack() as lock:
            try:
                acquired = lock.enter_context(queue_read_lock(Path(repository), V))
            except OSError as error:
                self.fault(repository, 'queue', str(error))
                self.registry.save()
                return
            if not acquired:
                self.fault(repository, 'queue', 'queue writer holds migration/read lock')
                self.registry.save()
                return
            seen = self.queue_seen.get(repository, set())
            try:
                # Items, answers and withdrawals of the main checkout
                # (local-main-pr-only item 2).
                home = R.main_checkout(Path(repository))
                new = {directory: [(path.name, R.read(path)) for path in R.files(home, directory)
                                   if (directory, path.name) not in seen]
                       for directory in (R.INPUT_ITEMS, R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS)}
                if any(not record.get('id') for _, record in new[R.INPUT_ITEMS]):
                    raise ValueError('queue record has no id')
            except (OSError, ValueError, R.RecordError, V.V3Error) as error:
                self.fault(repository, 'queue', str(error))
                self.registry.save()
                return
            seen = self.queue_seen.setdefault(repository, set())
            closed = self.queue_closed.setdefault(repository, {})
            for directory, status in ((R.INPUT_ANSWERS, 'answered'), (R.INPUT_WITHDRAWALS, 'withdrawn')):
                for name, record in new[directory]:
                    seen.add((directory, name))
                    closed.setdefault(record.get('input'), status)
            records = []
            for name, record in new[R.INPUT_ITEMS]:
                seen.add((R.INPUT_ITEMS, name))
                # A notice keeps only what the Supervisor uses (item 7).
                held = {k: v for k, v in record.items() if k in NOTICE_FIELDS}
                held['status'] = closed.get(record['id']) or record.get('status', 'pending')
                records.append(held)
            if repository not in self.s['migrations']:
                # Every v3 queue has the one writer, todo_v3.py, whose old admit
                # read only CLAUDE_CODE_SESSION_ID (item 6).
                try:
                    legacy_writer = legacy_writer or (Path(repository) / R.ROWS).is_dir()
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
            for record in records:
                key = repository + '#' + record['id']
                old = self.s['notices'].get(key)
                if record['status'] in {'answered', 'withdrawn'}:
                    # Answered or withdrawn before this read: no notice (item 6),
                    # and a stored one is resolved and leaves (item 16).
                    self.forget_notice(key)
                    continue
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
                    resolved=False)
                if old and old.get('origin') != origin:
                    self.fault(key, 'origin', 'queue attempted to change fixed origin')
                    # The fixed origin, not the rewritten record, is the destination (item 2).
                    origin = notice['origin'] = old['origin']
                    notice['legacy'] = broadcast = old.get('legacy', False)
                self.s['notices'][key] = notice
                if not origin and not broadcast:
                    self.fault(key, 'origin', 'new record has no valid runtime-qualified origin')
                if (origin and record.get('type') in {'ESCALATION', 'LANDED'}
                        and not self.with_agent(R.main_checkout(Path(repository)), record)):
                    self.delivery(notice, origin)
            # A new answer or withdrawal resolves the notice it names (item 16).
            for directory in (R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS):
                for _, record in new[directory]:
                    self.forget_notice(repository + '#' + str(record.get('input')))
            self.fault(repository, 'queue')
            self.registry.save()

    @staticmethod
    def with_agent(home, record):
        """Whether an item is still the kept agent's to answer, so no session
        is woken for it (docs/specs/keep-investigate.md item 2)."""
        if not record.get('kept') or not record.get('lane'):
            return False
        data = kept_agent.load(home, record['lane'])
        if not data or data.get('closed'):
            return False
        return data['items'].get(record['id'], {}).get('state') != 'main'

    def kept_main(self, repository, identity):
        """The kept agent does not answer the item: it goes to the session it
        was raised for. One not yet read is delivered when it is."""
        for notice in list(self.s['notices'].values()):
            if (notice['record'].get('id') == identity and notice.get('origin')
                    and notice['record'].get('type') in {'ESCALATION', 'LANDED'}):
                self.delivery(notice, notice['origin'])
        self.registry.save()

    def forget_notice(self, key):
        """A resolved notice leaves the registry with its deliveries and their
        attempts (supervisor-stall item 16)."""
        if self.s['notices'].pop(key, None) is None:
            return
        for delivery in [k for k, d in self.s['deliveries'].items() if d['notice'] == key]:
            del self.s['deliveries'][delivery]
        for attempt in [k for k, a in self.s['attempts'].items() if a['notice'] == key]:
            del self.s['attempts'][attempt]

    def forget_closed_sessions(self):
        """A closed session leaves once no unresolved notice is addressed to it
        and no lane names it as its origin (supervisor-stall item 17). Its key
        stays in the lineage until `forget_lineage` deletes its chain."""
        waited = ({d['session'] for d in self.s['deliveries'].values()}
                  | {n.get('origin') for n in self.s['notices'].values()}
                  | {w.get('origin') for w in self.s['work'].values() if w.get('kind') == 'lane'})
        for key in [k for k, s in self.s['sessions'].items() if s.get('liveness') == 'closed' and k not in waited]:
            del self.s['sessions'][key]
            for fault in [f for f, v in self.s['faults'].items() if v.get('target') == key]:
                del self.s['faults'][fault]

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
        if not backup_event and not self.takes_now(session):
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
            text=handoff(self.s['notices'][delivery['notice']]), backup=bool(backup_event))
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
        attempt = self.s['attempts'].get(attempt_id)
        if attempt is None:
            return False  # Its notice was resolved and left with its attempts.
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
        if session.get('liveness') != 'open' or not attempt['backup'] and not self.takes_now(session):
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
        attempt = self.s['attempts'].get(attempt_id)
        if attempt is None:
            return  # Its notice was resolved and left with its attempts.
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
        attempt = self.s['attempts'].get(attempt_id)
        if attempt is None:
            return True  # Its notice was resolved and left with its attempts.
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
        if self.settle_without_read(attempt_id):
            return
        attempt = self.s['attempts'][attempt_id]
        delivery = self.s['deliveries'][attempt['delivery']]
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
                # A hosted session that is in a turn holds the message in its own queue: that time is no
                # wake that failed.
                session = self.s['sessions'].get(attempt['session']) or {}
                held = attempt['route'] == 'host' and session.get('response') != 'waiting'
                if watched or attempt['route'] == 'host':
                    attempt['watched'] += 0 if held else elapsed
                if attempt['watched'] >= self.settings['wake_seconds']:
                    attempt['phase'] = 'timed_out'
            elif attempt['phase'] == 'wake_fault' and watched:
                attempt['fault_watched'] = attempt.get('fault_watched', 0) + elapsed
        self.registry.save()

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
        return self.show_text(notice)

    @staticmethod
    def show_text(notice):
        r = notice['record']
        recipient = r.get("recipient", "owner")
        text = (f'key: {notice["key"]}\ntype: {r.get("type")}\nrows: {r.get("rows", [])}\n'
                f'recipient: {recipient}\norigin: {notice.get("origin")}\n'
                f'request: {r.get("decision", r.get("request", ""))}\n')
        # One sentence each, after the fields (docs/specs/error-text.md item 6).
        if recipient == 'owner':
            text += 'Tell the owner the request in this turn\'s reply.\n'
        if r.get('kept'):
            text += agent_case(notice) + '\n'
        return text.rstrip('\n')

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
        entries = sorted((entry['at'], earlier, later, entry['how'])
                         for earlier, ends in (self.s.get('lineage') or {}).items() for later, entry in ends.items()
                         if session['key'] in (earlier, later))
        lines += [f'lineage: {earlier} went on as {later} ({how}, {local_time(at)})'
                  for at, earlier, later, how in entries] or [f'lineage: {value(None)}']
        return '\n'.join(lines)

    def holds_session(self, agent, caller):
        """Whether CALLER is the agent's session AGENT, in whatever process now
        holds it, or a session the lineage reaches from AGENT at any remove,
        whether or not the sessions between are still registered
        (docs/specs/inv-toolkit.md item 2, docs/specs/session-carry.md item 2):
        one the process that held it moved to within that process (Claude Code
        `/clear`, `/branch`, `/resume`, a Codex chat switch), or the background
        session its conversation was moved to."""
        return bool(agent) and caller in self.reached(agent)

    def in_background(self, key):
        """Whether Claude Code runs the session in the background."""
        return bool(claude_sessions.background(self.s['sessions'].get(key) or {}))

    def inv_tool(self, message, pid):
        """`scripts/inv NAME tool WORDS`: answered only for the agent's session of
        investigation NAME, told by the asker's ancestry; no record of a
        conversation is read (docs/specs/inv-toolkit.md items 2 and 3)."""
        if str(ROOT / 'scripts') not in sys.path:
            sys.path.insert(0, str(ROOT / 'scripts'))
        import investigation_tools
        try:
            caller, why = self.identify(pid)['key'], None
        except ValueError as error:
            caller, why = None, str(error)
        words = message.get('words') or []
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError('words must be a list of strings')
        return investigation_tools.answer(Path(message['repository']), message['investigation'], words, caller,
                                          self.holds_session, why, self.in_background)

    def backup_for(self, s, repository, event, fresh=False):
        """The next notice for the session S as the backup path hands it: {attempt, text}, or {} when there is
        none. The session is the caller `human_input_stale.py` runs in, or a hosted one."""
        repository = queue_home(repository) or str(Path(repository).resolve())
        self.read_queue(repository)
        for notice in self.s['notices'].values():
            if (notice['repository'] == repository and notice['legacy'] and notice['record'].get('status') == 'pending'
                    and notice['record'].get('type') in {'ESCALATION', 'LANDED'}):
                self.delivery(notice, s['key'])
        # identify just matched the caller to this binding's live runtime pid
        # and start time, so the instance is open even while herdr is
        # unreadable or not yet fetched after a restart (items 4, 10, 11).
        if s.get('liveness') == 'unknown':
            s['liveness'] = 'open'
        # The backup answered this input, so it is usable again (items 5, 13).
        self.fault('backup', 'unavailable')
        attempt = self.reserve(s['key'], backup_event=event, fresh=fresh)
        if attempt and self.dispatching(attempt['id']):
            return dict(attempt=attempt['id'], text=attempt['text'])
        return {}

    def handle(self, message, pid=None):
        op = message.get('op')
        if op == 'whoami':
            return dict(text=self.whoami(pid))
        if op == 'inv_tool':
            return self.inv_tool(message, pid)
        if op == 'identity':
            s = self.identify(pid)
            return dict(identity={'runtime': s['runtime'], 'session': s['native'], 'key': s['key']})
        if op == 'audit':
            return dict(state=self.s, running=self.start, answering=True, lock_held=True, process_identity_verified=True, **audit_sections(self.s, self.directory))
        if op == 'show':
            return dict(text=self.show(message['key'], pid))
        if op == 'model_lists':
            if not self.model_lists:
                raise ValueError('this Supervisor has read no list of what the providers offer')
            return dict(lists=self.model_lists)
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
            result = self.backup_for(s, message['repository'], event or message['input_id'],
                                     bool(message.get('fresh')))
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
        # The watched paths that fired since take_fired last ran.
        self.fired = set()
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
                    idents = {event.ident for event in events}
                    with self.lock:
                        self.fired |= {path for path, fd in self.descriptors.items() if fd in idents}
                        for path, fd in list(self.descriptors.items()):
                            if fd in replaced:
                                self.descriptors.pop(path)
                                os.close(fd)
                    self.callback()
            except (OSError, ValueError):
                break

    def take_fired(self):
        with self.lock:
            fired, self.fired = self.fired, set()
        return fired

    def close(self):
        self.closed = True
        self.thread.join(timeout=1)
        if self.kqueue:
            self.kqueue.close()
        for fd in self.descriptors.values():
            os.close(fd)


# What held up a reply (docs/specs/supervisor-stall.md items 2 to 5): a reply
# written more than this long after its request was sent, and a run of one
# task that holds the event loop longer, is recorded.
STALL_SECONDS = 1.0
STALL_RECORDS = 500


def local_time(epoch):
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec='milliseconds')


class Stalls:
    """`stalls.jsonl` in the state directory: the newest STALL_RECORDS records
    of slow replies and long holds of the loop, outside the registry. Only
    names, times, durations, paths, flags and sizes are kept (item 5)."""
    def __init__(self, directory, state_bytes=lambda: None, pending=lambda: []):
        self.path = Path(directory) / 'stalls.jsonl'
        self.state_bytes, self.pending = state_bytes, pending
        self.active = None  # The Timed task the loop is running now.
        try:
            self.count = len(self.path.read_bytes().splitlines())
        except OSError:
            self.count = 0

    def append(self, record):
        try:
            descriptor = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(descriptor, 'a', encoding='utf-8') as stream:
                stream.write(json.dumps(record) + '\n')
            self.count += 1
            if self.count > STALL_RECORDS:
                kept = self.path.read_text(encoding='utf-8').splitlines(keepends=True)[-STALL_RECORDS:]
                temporary = self.path.with_suffix('.tmp')
                temporary.write_text(''.join(kept), encoding='utf-8')
                os.chmod(temporary, 0o600)
                os.replace(temporary, self.path)
                self.count = len(kept)
        except OSError:
            pass  # A record that cannot be kept never stops the Supervisor.

    @contextmanager
    def part(self, name):
        """One Supervisor function the running task calls; only its time
        inside each hold counts toward that hold (item 4)."""
        task = self.active
        if task is None or task.part is not None:
            yield
            return
        task.part, task.part_since = name, time.perf_counter()
        try:
            yield
        finally:
            task.hold['parts'].append(dict(part=name, seconds=round(time.perf_counter() - task.part_since, 3)))
            task.part = None

    def describe(self, entry):
        causes = entry['causes'] if entry['causes'] is not None else list(self.pending())
        return dict(causes=causes, chose=list(entry['chose']))

    def held(self, task, at, seconds):
        woke = task.hold['woke'] if task.task == 'run' else []
        notified = [e for e in woke if any(c.get('cause') == 'notification' for c in e['causes'] or self.pending())]
        self.append(dict(kind='hold', at=local_time(at), seconds=round(seconds, 3), task=task.task,
                         parts=task.hold['parts'], op=task.op if task.task == 'connection' else None,
                         woke=[self.describe(e) for e in woke],
                         paths=sorted({p for e in notified for p in e['paths']}), state_bytes=self.state_bytes()))

    def replied(self, op, sent_at, accepted, read_at, handled, written, caller_left):
        start = sent_at if isinstance(sent_at, (int, float)) and not isinstance(sent_at, bool) else accepted
        if written - start <= STALL_SECONDS and not caller_left:
            return
        self.append(dict(kind='reply', at=local_time(start), seconds=round(written - start, 3), op=op,
                         read=round(read_at - start, 3) if read_at is not None else None,
                         handled=round(handled, 3), caller_left=caller_left))


class Timed(collections.abc.Coroutine):
    """A task's coroutine, timed from each resumption by the loop to the moment
    it actually suspends or ends: one hold of the loop (item 3). An `await`
    that returns without suspending stays inside the hold."""
    def __init__(self, stalls, task, coroutine):
        self.stalls, self.task, self.coroutine = stalls, task, coroutine
        self.part, self.part_since, self.op = None, 0., None
        self.current = None  # The main pass this run task is in.
        self.hold = dict(parts=[], woke=[])

    def step(self, function, *args):
        outer, self.stalls.active = self.stalls.active, self
        began, at = time.perf_counter(), time.time()
        self.hold = dict(parts=[], woke=[self.current] if self.current is not None else [])
        if self.part:
            self.part_since = began
        try:
            return function(*args)
        finally:
            ended = time.perf_counter()
            if self.part:
                self.hold['parts'].append(dict(part=self.part, seconds=round(ended - self.part_since, 3)))
            self.stalls.active = outer
            if ended - began > STALL_SECONDS:
                self.stalls.held(self, at, ended - began)

    def send(self, value):
        return self.step(self.coroutine.send, value)

    def throw(self, kind, value=None, traceback=None):
        if value is None and traceback is None:
            return self.step(self.coroutine.throw, kind)
        return self.step(self.coroutine.throw, kind, value, traceback)

    def close(self):
        return self.coroutine.close()

    def __await__(self):
        return self

    def __iter__(self):
        return self

    def __next__(self):
        return self.send(None)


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
        # The panes the status subscription names; None asks for a new one (item 19).
        self.subscribed = None
        # Queues to list at the next file read, and the queue each watched
        # record directory belongs to (item 6).
        self.queue_due, self.queue_of = set(), {}
        # What set `changed` since the main pass last read it (item 4).
        self.pending, self.fired_paths = [], set()
        self.stalls = Stalls(supervisor.directory, state_bytes=lambda: supervisor.registry.stored_bytes,
                             pending=lambda: self.pending)
        # The farm thread (harness/supervisor/farm.py) and the watch of the lock.
        self.farm = self.farm_thread = None
        self.lock_watch = self.watch_error = None
        self.failed = False
        # Set only by SIGTERM or SIGINT, the stop that tells nobody (item 6).
        self.stopped = False
        self.last_rotation = 0
        # The hourly model job (harness/supervisor/models_job.py) and the end of
        # its first list read, which a model_lists request waits for.
        self.models = self.models_task = None
        self.last_models = 0
        self.lists_ready = asyncio.Event()
        # The agents started through hosts (harness/agent_host, docs/specs/agent-host.md).
        self.agents = None
        self.hosted = None
        self.page = None

    @property
    def lists(self):
        return self.engine.model_lists

    def start_models(self):
        """The job is scheduled as monitor.py is: its production commands without
        --config, else only the commands the file names (`model_job`)."""
        commands = self.scheduled('model_job', 'production')
        if not commands:
            self.lists_ready.set()
            return
        import models_job
        if commands == 'production':
            commands = models_job.default_commands()
        self.models = models_job.Job(self, commands, checkout=self.farm_checkout(),
                                     limits=self.config.get('model_job_limits'))

    async def run_models(self):
        try:
            await self.models.run()
            self.engine.fault('models', 'pass')
        except Exception as error:
            self.engine.fault('models', 'pass', f'{type(error).__name__}: {error}')
            self.serve_error(f'model job: {type(error).__name__}: {error}')
        finally:
            # A pass that ended without a read leaves no request waiting.
            self.lists_ready.set()
        with self.stalls.part('save'):
            self.engine.registry.save()
        self.mark('models')

    def schedule_models(self, now):
        # One pass at a time; the next starts an interval after the previous one
        # started, or as soon as it ends when that is later.
        if not self.models or (self.models_task and not self.models_task.done()):
            return
        if now - self.last_models >= self.engine.settings['models_seconds']:
            self.last_models = now
            self.models_task = self.spawn('run_models', self.run_models())

    def mark(self, cause, op=None):
        """Set `changed`, keeping what set it for the pass that reads it."""
        entry = dict(cause=cause, op=op) if op else dict(cause=cause)
        if entry not in self.pending:
            self.pending.append(entry)
        self.changed.set()

    def notified(self):
        """A file notification: the queues whose record directories fired are
        listed at the next file read (item 6)."""
        fired = self.files.take_fired() if self.files else set()
        self.fired_paths |= fired
        self.queue_due.update(self.queue_of[path] for path in fired if path in self.queue_of)
        self.mark('notification')

    def spawn(self, task, coroutine):
        return asyncio.create_task(Timed(self.stalls, task, coroutine))

    def begin_pass(self, *chose):
        """A main pass, from watch_files() to its wait; every hold of the run
        task within it carries what it woke for (item 4)."""
        entry = dict(causes=None, chose=list(chose), paths=[])
        task = self.stalls.active
        if task is not None and task.task == 'run':
            task.current = entry
            task.hold['woke'].append(entry)
        return entry

    # ---- the farm (docs/specs/farm-rebuild.md)

    def farm_checkout(self):
        """The checkout whose repositories the farm drives: this checkout by
        default; a run with a config drives only the checkout the config names,
        and none without one, while still serving the request table (item 6)."""
        if not self.config:
            return ROOT.resolve()
        named = self.config.get('farm_checkout')
        return Path(named).resolve() if named else None

    def serve_error(self, text):
        with open(self.engine.directory / 'serve.err', 'a') as stream:
            stream.write(text if text.endswith('\n') else text + '\n')

    def start_farm(self):
        import farm as farm_module
        loop = asyncio.get_running_loop()
        directory = self.engine.directory
        error = self.serve_error

        def on_loop(function):
            def run(*args):
                def call():
                    try:
                        function(*args)
                    except Exception as exc:
                        error(f'farm callback {function.__name__}: {type(exc).__name__}: {exc}')
                loop.call_soon_threadsafe(call)
            return run

        def notice(origin, repository, text):
            session = self.engine.s['sessions'].get(origin)
            if not session:
                error(f'farm: no registered session {origin} for a notice about {repository}')
                return
            work = self.engine.s['work'].get(session.get('worker'), {})
            self.spawn('notice', self.send_one(dict(session, key=origin), dict(work), text))

        def enroll(repository):
            self.engine.enroll(repository)
            self.mark('farm')

        def submit_message(message, key):
            # A row whose serving raises is a fault naming that request, as an inbox file's is (item 6).
            # The row is removed in the write that records the message handled.
            registry = self.engine.registry
            try:
                self.engine.handle(message)
            except Exception as exc:
                error(f'farm: submit request {key}: {type(exc).__name__}: {exc}')
                self.engine.fault(f'request {key}', 'request', f'{type(exc).__name__}: {exc}')
                with registry.store.transaction():
                    registry.save()
                    registry.store.delete('requests', key)
                return
            with registry.store.transaction():
                registry.save()
                registry.store.delete('requests', key)
            self.mark('request', message.get('op'))

        def fault(target, kind, reason):
            self.engine.fault(target, kind, reason)
            self.engine.registry.save()

        def kept_main(repository, identity):
            self.engine.kept_main(repository, identity)
            self.mark('farm')

        def identify(chain):
            # Read in the farm thread from the JSON row `serve` commits, on the
            # farm's own registry connection.
            data = self.farm.store.read_state()
            found = bound_session((json.loads(data) if data else {}).get('sessions', {}), chain)
            return dict(runtime=found['runtime'], native=found['native']) if found else None

        self.farm = farm_module.Farm(directory, self.farm_checkout(), notify=on_loop(notice), enroll=on_loop(enroll),
                                     submit=on_loop(submit_message), fault=on_loop(fault),
                                     precise_start=precise_start, row_origin=row_origin, identify=identify,
                                     kept_main=on_loop(kept_main), python=sys.executable)

        def run_farm():
            # An exception outside one piece of the farm's work ends `serve` with exit 1 (item 5).
            try:
                self.farm.run()
            except BaseException:
                import traceback
                error('farm thread ended:\n' + traceback.format_exc())
                loop.call_soon_threadsafe(self.fail)

        self.farm_thread = threading.Thread(target=run_farm, name='farm')
        self.farm_thread.start()

    async def send_one(self, session, work, text):
        """Whether the notice was sent."""
        try:
            if session.get('hosted') and self.hosted is not None:
                await self.hosted.send_once(session['hosted'], text)
            else:
                await asyncio.to_thread(send_notice, self.engine.directory, session, work, text)
        except Exception as exc:
            self.serve_error(f'notice to {session["key"]} failed: {type(exc).__name__}: {exc}')
            return False
        return True

    def stop_farm(self):
        if self.farm:
            self.farm.stop()
        if self.farm_thread:
            self.farm_thread.join(10)

    def start_lock_watch(self):
        """The watch that tells the sessions of a `serve` that ends other than by a stop: its
        process is started by `main` as soon as `serve` holds supervisor.lock; here it is waited on."""
        if self.watch_error is not None:
            self.spawn('watch_ended', self.tell_watch_ended(f'the watch could not be started: {self.watch_error}'))
        elif self.lock_watch is not None:
            self.spawn('watch_wait', self.wait_watch())

    async def wait_watch(self):
        # A daemon thread, not the default executor: on an end other than a stop the watch
        # runs on until supervisor.lock is released, which asyncio.run's executor shutdown
        # would otherwise wait for (up to 5 minutes) before `serve` can release it.
        loop = asyncio.get_running_loop()
        ended = loop.create_future()

        def wait():
            code = self.lock_watch.wait()
            try:
                loop.call_soon_threadsafe(lambda: ended.done() or ended.set_result(code))
            except RuntimeError:  # the loop has closed: `serve` is ending
                pass
        threading.Thread(target=wait, name='lock-watch-wait', daemon=True).start()
        code = await ended
        if not self.stopping.is_set():
            await self.tell_watch_ended(f'the watch of supervisor.lock ended with exit status {code}')

    async def tell_watch_ended(self, reason):
        """Told once, to the origins of the work held, without a watch from then on."""
        import lock_watch
        text = (f'The agent-harness Supervisor goes on without its watch of supervisor.lock: {reason}. A later end of '
                'the Supervisor is seen at the next command of the farm, not by a notice.')
        self.serve_error('watch: ' + reason)
        try:
            found, _, state = await asyncio.to_thread(lock_watch.origins, self.engine.directory)
        except Exception as exc:
            self.serve_error(f'watch: its origins were not read: {type(exc).__name__}: {exc}')
            return
        for origin, repository, row in found:
            session = self.engine.s['sessions'].get(origin)
            if session:
                work = self.engine.s['work'].get(session.get('worker'), {})
                await self.send_one(dict(session, key=origin), dict(work), f'Row {row} of {repository}: ' + text)

    def fail(self):
        """`serve` ends with exit 1, its watch left to tell the end."""
        self.failed = True
        self.stopping.set()

    def stop(self):
        """SIGTERM or SIGINT: `serve` ends with exit 0, its watch ended first."""
        self.stopped = True
        self.stopping.set()

    def end_lock_watch(self):
        """SIGTERM to the watch before `serve` ends on a stop, so a stop tells nobody; any other
        end (an exception included) leaves the watch to tell it."""
        if not self.stopped or self.failed:
            return
        if self.lock_watch and self.lock_watch.poll() is None:
            self.lock_watch.terminate()

    def rotate_logs(self):
        """serve.err and serve.out are each kept to about LOG_LIMIT bytes, in two files at most: the
        file is copied to `.1` and emptied, as its writer holds it open in append mode."""
        import shutil
        for name in ('serve.err', 'serve.out'):
            path = self.engine.directory / name
            try:
                if path.stat().st_size > LOG_LIMIT:
                    shutil.copyfile(path, path.with_name(name + '.1'))
                    os.truncate(path, 0)
            except FileNotFoundError:
                pass
            except OSError as exc:
                self.serve_error(f'rotating {name} failed: {exc}')

    async def hold_table(self):
        """Read the process table in a thread for the await-free pass that follows;
        release_table ends it. A failed read leaves each call to read its own."""
        e = self.engine
        try:
            e.pass_table = await asyncio.to_thread(e.processes)
        except (OSError, ValueError, subprocess.SubprocessError):
            e.pass_table = None

    def release_table(self):
        self.engine.pass_table = None

    def queue_paths(self):
        # A new item, answer or withdrawal is a new file in one of these; a
        # configured main checkout keeps them under records.STORE
        # (docs/specs/controller-no-main.md item 3).
        sys.path.insert(0, str(ROOT / 'scripts'))
        import records as R
        paths = [(p, Path(p) / place / directory) for p in self.engine.s.get('queues', {})
                 for place in ('.', R.STORE)
                 for directory in (R.INPUT_ITEMS, R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS)]
        self.queue_of = {str(q): repository for repository, path in paths for q in (path, path.parent)}
        return [path for _, path in paths]

    def read_files(self, interval=False):
        """A queue is listed when a notification from its record directories
        or a recovery asked for it, when it was not read since the start, and
        at the file-read interval while its read keeps failing (item 6). No
        run root, ledger or worker file is read (items 9 and 10)."""
        e = self.engine
        due, self.queue_due = self.queue_due, set()
        for repository, options in list(e.s.get('queues', {}).items()):
            faulted = (e.s['faults'].get(json.dumps([repository, 'queue'])) or {}).get('active')
            if repository in due or (repository not in e.queue_seen and not faulted) or (interval and faulted):
                e.read_queue(repository, **options)
        for identity in [k for k, w in e.s['work'].items() if w.get('status') in FINISHED_WORK]:
            del e.s['work'][identity]
        for key, fault in list(e.s['faults'].items()):
            if fault['kind'] in WORK_FAULTS and fault['target'] not in e.s['work']:
                del e.s['faults'][key]
        e.attach_workers()
        for work in list(e.s['work'].values()):
            if work.get('kind') != 'worker':
                self.read_work(work)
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
        e.link_background()
        e.forget_closed_sessions()
        e.forget_lineage()
        e.registry.save()

    def lane_closed_on_main(self, work):
        """Whether a lane work entry's lane has its close record on its
        repository's local main (`records.py lanes`)."""
        if not work.get('lane') or not work.get('repository'):
            return False
        sys.path.insert(0, str(ROOT / 'scripts'))
        import records as R
        try:
            return any(r.get('lane') == work['lane'] and r.get('closed_at')
                       for r in R.lanes(R.main_checkout(Path(work['repository']))))
        except (OSError, ValueError, R.RecordError):
            return False

    def read_work(self, work):
        e = self.engine
        if work.get('kind') == 'lane' and self.lane_closed_on_main(work):
            # A closed lane is let go whatever its state file reads; the watch
            # of that file closes at the next arming (docs/specs/landing-guard.md item 12).
            e.drop_work([work['id']])
            return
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
                if work.get('kind') == 'lane' and work['status'] == 'closed':
                    e.drop_work([work['id']])  # The lane has ended (supervisor-stall item 18).
                    return
                if work.get('kind') == 'lane':
                    # The item a waiting lane's state names (item 4).
                    work['input'] = status.get('input')
                    work['status_readable'] = True
                work['heartbeat'] = status.get('heartbeat', work.get('heartbeat'))
                meanings['status'] = hashlib.sha256(json.dumps({k: v for k, v in status.items() if k not in {'heartbeat', 'updated_at', 'pid'}}, sort_keys=True).encode()).hexdigest()
                e.fault(work['id'], 'status')
            except FileNotFoundError as error:
                if work.get('kind') == 'lane':
                    e.drop_work([work['id']])  # Its state file was removed: ended (item 18).
                    return
                e.fault(work['id'], 'status', str(error))
                work['status_readable'] = False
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
        stall = (bool(meanings) and work.get('status') == 'running' and
                 e.clock() - work.get('progress_at', e.clock()) >= e.settings['stall_seconds'])
        work['stalled_suspect'] = stall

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
        if attempt['route'] == 'host':
            if self.hosted is None:
                return dict(result='nothing_sent', reason='this Supervisor runs no agent hosts')
            return await self.hosted.wake(attempt)
        if attempt['route'] not in {'herdr', 'codex'}:
            return dict(result='nothing_sent', reason='unsupported runtime or target')
        module = load_module('wake_' + attempt['route'], ROOT / f'harness/supervisor/wake_{attempt["route"]}.py')
        return await asyncio.to_thread(module.wake, target)

    async def dispatch(self, attempt):
        e, part = self.engine, self.stalls.part
        try:
            runtime = e.s['sessions'][attempt['session']]['runtime']
            read = await self.usage(runtime)
            if attempt['id'] not in e.s['attempts']:
                return  # Its notice was resolved meanwhile and left (item 16).
            with part('usage'):
                reset = e.usage(runtime, read)
            if reset is not None:
                with part('at_limit'):
                    e.at_limit(e.s['attempts'][attempt['id']], reset)
                    e.registry.save()
                return
            with part('dispatching'):
                if not e.dispatching(attempt['id']):
                    return
            result = await self.wake(attempt)
            if not isinstance(result, dict) or result.get('result') not in {'nothing_sent', 'submitted', 'outcome_unknown'}:
                result = dict(result='outcome_unknown', reason='unexpected wake part format')
            with part('result'):
                e.result(attempt['id'], result)
        except Exception as error:
            # Any failure of an outside part may follow an entered text, so it
            # is outcome_unknown and never leaves the slot dispatching (item 11).
            with part('result'):
                e.result(attempt['id'], dict(result='outcome_unknown', reason=f'{type(error).__name__}: {error}'))
        finally:
            self.tasks.pop(attempt['session'], None)
            self.mark('dispatch')

    async def reset_delivery(self, delivery):
        e, part = self.engine, self.stalls.part
        try:
            if delivery['key'] not in e.s['deliveries']:
                return  # Its notice was resolved and left with it (item 16).
            if delivery['confirmed'] or delivery['state'] == 'closed_origin':
                # A reset time is only a trigger to try again (item 10); a
                # settled notice has nothing left to try, and a closed
                # origin's notice is only listed.
                delivery.update(reset_at=None)
                e.registry.save()
                return
            runtime = e.s['sessions'][delivery['session']]['runtime']
            read = await self.usage(runtime)
            if delivery['key'] not in e.s['deliveries']:
                return
            with part('usage'):
                reset = e.usage(runtime, read)
            if reset is not None:
                delivery.update(reset_at=reset)
            else:
                delivery.update(reset_at=None, eligible=True, state='reset_ready')
            e.registry.save()
        finally:
            self.resetting.discard(delivery['key'])
            self.mark('reset_delivery')

    async def finish(self, attempt):
        part = self.stalls.part
        try:
            with part('settle_without_read'):
                if self.engine.settle_without_read(attempt['id']):
                    return
            read = await self.usage(self.engine.s['sessions'][attempt['session']]['runtime'])
            with part('finish_without_show'):
                self.engine.finish_without_show(attempt['id'], read)
        finally:
            self.followups.discard(attempt['id'])
            self.mark('finish')

    async def fetch(self, recovery=False):
        e = self.engine
        read = None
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
                if key not in seen and not session.get('hosted'):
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
            read = observations
        except (OSError, ValueError, subprocess.SubprocessError, asyncio.TimeoutError) as error:
            for session in e.s['sessions'].values():
                if not session.get('hosted'):
                    session.update(liveness='unknown', response='unknown')
            e.fault('herdr', 'watch', str(error))
            e.watching = False
        finally:
            self.release_table()
        e.link_background()
        e.forget_closed_sessions()
        e.forget_lineage()
        e.registry.save()
        if read is not None:
            await self.follow_panes(read)

    async def follow_panes(self, observations):
        """Subscribe to the status of each pane the herdr read reported that an
        open registered session is bound to, again only when that set changed
        (supervisor-stall item 19): herdr refuses a request naming no pane, and
        a whole request when one named pane does not exist."""
        e = self.engine
        reported = {f.get('pane') for f in observations if isinstance(f, dict) and f.get('pane')}
        panes = {s['pane'] for s in e.s['sessions'].values()
                 if s.get('liveness') == 'open' and s.get('pane') in reported}
        running = self.subscription_task is not None and not self.subscription_task.done()
        if panes == self.subscribed and (running or not panes):
            return
        if self.subscription_task:
            self.subscription_task.cancel()
            await asyncio.gather(self.subscription_task, return_exceptions=True)
            self.subscription_task = None
        self.subscribed = panes
        if panes:
            self.subscription_task = self.spawn('subscribe', self.subscribe(panes))
        else:
            e.fault('herdr', 'subscription')  # No pane to follow is no fault.
            e.registry.save()

    async def subscribe(self, panes):
        path = os.environ.get('HERDR_SOCKET_PATH')
        if not path:
            self.engine.fault('herdr', 'subscription', 'HERDR_SOCKET_PATH not configured')
            self.subscribed = None
            return
        ended = True
        try:
            reader, writer = await asyncio.open_unix_connection(path)
            self.subscription = writer
            writer.write((json.dumps(dict(id='supervisor-status', method='events.subscribe',
                params={'subscriptions': [{'type': 'pane.agent_status_changed', 'pane_id': pane}
                                          for pane in sorted(panes)]})) + '\n').encode())
            await writer.drain()
            while not self.stopping.is_set():
                line = await reader.readline()
                if not line:
                    break
                message = json.loads(line)
                if message.get('error'):
                    raise ValueError(str(message['error']))
                self.engine.fault('herdr', 'subscription')  # herdr accepted it.
                await self.hold_table()
                try:
                    with self.stalls.part('status_event'):
                        self.status_event(message)
                finally:
                    self.release_table()
                # A status event, and the reply that accepts the subscription,
                # also trigger a fresh structured read.
                self.last_herdr = 0
                self.mark('herdr_subscription')
        except asyncio.CancelledError:
            ended = False  # Replaced by a subscription naming other panes.
            raise
        except (OSError, ValueError) as error:
            self.engine.fault('herdr', 'subscription', str(error))
        finally:
            if self.subscription:
                self.subscription.close()
                self.subscription = None
            if ended:
                self.engine.watching = False
                self.subscribed = None  # The next herdr read subscribes again.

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
        # Every watched queue is listed again (item 6). Resolve queue answers
        # first, then read herdr afresh and subscribe to the panes that read
        # reported (item 19).
        self.queue_due.update(e.s.get('queues', {}))
        await self.hold_table()
        try:
            self.read_files()
        finally:
            self.release_table()
        if self.subscription_task:
            self.subscription_task.cancel()
            await asyncio.gather(self.subscription_task, return_exceptions=True)
            self.subscription_task = None
        self.subscribed = None
        await self.fetch(recovery=True)
        for d in e.s['deliveries'].values():
            active = e.s['attempts'].get(d.get('active'), {})
            if active and active.get('result') == 'outcome_unknown':
                d.update(active=None, eligible=True)
        e.registry.save()

    async def connection(self, reader, writer):
        accepted, read_at, handled, message = time.time(), None, 0., {}
        try:
            pid = peer_pid(writer.get_extra_info('socket'))
            raw = await asyncio.wait_for(reader.readline(), 4)
            read_at = time.time()
            message = json.loads(raw)
            if self.stalls.active is not None:
                self.stalls.active.op = message.get('op')
            if message.get('op') == 'model_lists':
                # Answered once the first read since this start has ended.
                await self.lists_ready.wait()
            began = time.perf_counter()
            try:
                if str(message.get('op', '')).startswith('agent_'):
                    # Only `serve` writes a host's FIFO: every other caller hands its input over here. An agent's
                    # start takes seconds, so no process table is held for it.
                    if self.hosted is None:
                        raise ValueError('this Supervisor runs no agent hosts')
                    result = await self.hosted.handle(message)
                elif str(message.get('op', '')).startswith('page_'):
                    result = await self.page_request(message)
                else:
                    # The caller waits for this reply, so its chain is in the table.
                    await self.hold_table()
                    try:
                        with self.stalls.part('handle'):
                            result = self.engine.handle(message, pid)
                    finally:
                        self.release_table()
            finally:
                handled = time.perf_counter() - began
            response = dict(ok=True, **result)
            if message.get('op') not in {'audit', 'identity', 'whoami', 'model_lists', 'inv_tool', 'agent_list',
                                         'agent_events', 'agent_info', 'page_view'}:
                self.mark('request', message.get('op'))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, asyncio.TimeoutError,
                subprocess.SubprocessError) as error:
            response = dict(ok=False, reason=str(error))
        caller_left = False
        try:
            writer.write((json.dumps(response) + '\n').encode())
            await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            caller_left = True  # Recorded below, not a traceback (item 2).
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, BrokenPipeError):
                caller_left = True
        message = message if isinstance(message, dict) else {}
        self.stalls.replied(message.get('op'), message.get('sent_at'), accepted, read_at, handled,
                            time.time(), caller_left)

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
        with self.stalls.part('save'):
            e.registry.save()
        self.mark('monitor')

    def schedule_monitor(self, now):
        if now - self.last_rotation >= self.engine.settings['monitor_seconds']:
            self.last_rotation = now
            self.rotate_logs()
        argv = self.scheduled('monitor_argv', [sys.executable, str(ROOT / 'harness/infrastructure/monitor.py'), 'once'])
        if not argv or (self.monitor_task and not self.monitor_task.done()):
            return
        if now - self.last_monitor >= self.engine.settings['monitor_seconds']:
            self.last_monitor = now
            self.monitor_task = self.spawn('run_monitor', self.run_monitor(argv))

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
        # No worker file is watched (supervisor-stall item 10); a lane's or
        # registered background work's files are, as before.
        paths = self.queue_paths() + [Path(w[f]) for w in e.s['work'].values()
                    if w.get('kind') != 'worker' and w.get('status') not in FINISHED_WORK
                    for f in ('report', 'status_file', 'status_path') if w.get(f)]
        paths += [e.directory / 'inbox' / 'event.json']
        self.files.watch(paths if self.config.get('file_notifications', True) else [])

    def start_page(self):
        """The chat page's own process (docs/specs/leave-herdr.md item 2): started when `serve` runs without
        --config, and otherwise only when the config names a page of its own."""
        from harness.supervisor import page_process
        try:
            self.page = page_process.PageProcess.of(self.config, self.engine.directory,
                                                    None if self.config else main_root(ROOT))
        except ValueError as error:
            self.serve_error(f'page: {error}')

    async def page_request(self, message):
        """`page_url`, a URL with a one-use code that opens the page; `page_view`, what the page lists."""
        if message['op'] == 'page_url':
            if self.page is None:
                raise ValueError('this Supervisor serves no page')
            return dict(url=await asyncio.to_thread(self.page.url))
        if message['op'] == 'page_view':
            from harness.supervisor import page_view
            return page_view.view(self)
        raise ValueError('unsupported operation')

    def start_agents(self, loop):
        """The agents the hosts hold, taken back after this start (docs/specs/agent-host.md item 7). Like a
        scheduled job, they run by default when `serve` runs without --config, and otherwise only when the
        config names them, so an isolated check never touches the real machine."""
        settings = self.config.get('agents', None if self.config else {})
        if settings is None:
            return
        from harness.agent_host import agentdir, guards, service as agent_service
        main = main_root(ROOT)
        root = agentdir.agents_root(main, settings.get('directory'))
        # The guards an agent runs are the main checkout's scripts (docs/specs/tool-approval.md item 2).
        self.agents = agent_service.AgentService(
            root, agent_service.default_factories(settings),
            guards=guards.Host(checkout=Path(main), state=self.engine.directory),
            grace=settings.get('grace'), loop=loop)
        from harness.supervisor.hosted import Hosted
        self.hosted = Hosted(self, self.agents)
        self.spawn('agents', self.hosted.recover())

    async def run(self):
        """The main pass task, timed hold by hold (supervisor-stall item 3)."""
        await Timed(self.stalls, 'run', self.passes())

    async def passes(self):
        e, part = self.engine, self.stalls.part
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
        # Before the socket answers, so no model_lists request finds no job yet.
        self.start_models()
        # A request line holds a whole input line for an agent, which may be megabytes
        # (docs/specs/agent-host.md item 2), so the reader's limit is the local socket's, not 64 KB.
        server = await asyncio.start_unix_server(
            lambda reader, writer: Timed(self.stalls, 'connection', self.connection(reader, writer)), sock=sock,
            limit=REQUEST_LINE_LIMIT)
        loop = asyncio.get_running_loop()
        self.files = FileNotifications(lambda: loop.call_soon_threadsafe(self.notified))
        self.start_agents(loop)
        self.start_page()
        try:
            self.start_lock_watch()
            self.begin_pass('start')
            # Its first pass starts before anything else is read: starts wait on its lists.
            self.schedule_models(e.clock())
            with part('watch_files'):
                self.watch_files()
            with part('reconcile'):
                await self.reconcile()
            with part('retire_launch_agents'):
                await self.retire_launch_agents()
            self.start_farm()
            while not self.stopping.is_set():
                entry = self.begin_pass()
                # Armed before this pass reads, so no write falls between them.
                with part('watch_files'):
                    self.watch_files()
                now = e.clock()
                gap = now - e.last_tick > max(2, e.settings['herdr_seconds'] * 3)
                # Sleep and network return come from monitor.py state (item 12).
                # A gap alone is unwatched time: herdr is read afresh before the
                # count resumes, and no recovery generation is started (item 10).
                with part('infrastructure'):
                    returned = self.infrastructure()
                if returned:
                    entry['chose'].append('sleep_or_network_return')
                    with part('reconcile'):
                        await self.reconcile()
                elif gap:
                    entry['chose'].append('gap')
                    with part('fetch'):
                        await self.fetch()
                    self.last_herdr = now
                # Taken before this pass reads anything: a notification that
                # arrives during the pass stays set and starts the next one.
                changed = self.changed.is_set()
                self.changed.clear()
                entry['causes'] = self.pending if changed else [dict(cause='timeout')]
                entry['paths'] = sorted(self.fired_paths)
                self.pending, self.fired_paths = [], set()
                interval = now - self.last_files >= e.settings['reconcile_seconds']
                if changed or interval:
                    if not changed:
                        entry['chose'].append('file_interval')
                    with part('read_files'):
                        await self.hold_table()
                        try:
                            self.read_files(interval=interval)
                        finally:
                            self.release_table()
                    if interval:
                        self.last_files = now
                if now - self.last_herdr >= e.settings['herdr_seconds']:
                    if self.last_herdr:  # Not forced by a subscription line.
                        entry['chose'].append('herdr_interval')
                    with part('fetch'):
                        await self.fetch()
                    self.last_herdr = now
                if self.hosted is not None:
                    with part('hosted'):
                        self.hosted.sync()
                if self.page is not None:
                    with part('page'):
                        self.page.keep(now)
                with part('tick'):
                    e.tick(e.watching and not gap)
                with part('schedule_monitor'):
                    self.schedule_monitor(now)
                    self.schedule_models(now)
                with part('reserve'):
                    for attempt in list(e.s['attempts'].values()):
                        if attempt['phase'] in {'ended', 'timed_out'} and attempt['id'] not in self.followups:
                            self.followups.add(attempt['id'])
                            self.spawn('finish', self.finish(attempt))
                    for delivery in list(e.s['deliveries'].values()):
                        if delivery.get('reset_at') and now >= delivery['reset_at'] and delivery['key'] not in self.resetting:
                            self.resetting.add(delivery['key'])
                            self.spawn('reset_delivery', self.reset_delivery(delivery))
                    for key in list(e.s['sessions']):
                        if key not in self.tasks and not any(d['key'] in self.resetting for d in e.s['deliveries'].values() if d['session'] == key):
                            attempt = e.reserve(key)
                            if attempt:
                                self.tasks[key] = self.spawn('dispatch', self.dispatch(attempt))
                try:
                    await asyncio.wait_for(self.changed.wait(), min(.5, e.settings['herdr_seconds']))
                except asyncio.TimeoutError:
                    pass
        finally:
            if self.agents is not None:
                await self.agents.stop()
            self.end_lock_watch()
            await asyncio.to_thread(self.stop_farm)
            self.files.close()
            server.close()
            # Before the connections are waited for: a model_lists request waits on this job's first read.
            if self.models_task:
                self.models_task.cancel()
                await asyncio.gather(self.models_task, return_exceptions=True)
            self.lists_ready.set()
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
    """The route of item 8, from the session's registered runtime and kind.

    Every Claude Code session in herdr that is not a worker takes the waiter
    route, whether or not herdr names an agent in its pane: a session in a
    herdr pane counts as in herdr (docs/specs/escalation.md item 8). A
    session of an agent the host runs takes its host (leave-herdr item 8)."""
    if session.get('hosted'):
        return 'host'
    if session.get('worker'):
        return {'claude': 'herdr', 'codex': 'codex'}.get(session['runtime'], 'unsupported')
    in_herdr = session.get('agent') or session.get('pane')
    return 'waiter' if session['runtime'] == 'claude' and in_herdr else 'unsupported'


def send_notice(directory, session, work, text):
    """One notice, sent once and not kept, to a registered session through the
    wake route its registry entry records: the waiter's addressed `.notice` file,
    or `wake_herdr` or `wake_codex`, with the notice's whole text."""
    directory = Path(directory)
    route = wake_kind(session)
    if route == 'waiter':
        path = addressed_path(directory, session['key'], '.notice')
        private_directory(path.parent)
        temporary = path.with_suffix('.tmp')
        temporary.write_text(text)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        return
    if route not in ('herdr', 'codex'):
        raise ValueError(f"no wake route for {session['key']}")
    module = load_module('wake_' + route, Path(__file__).resolve().parent / f'wake_{route}.py')
    answer = module.wake(dict(session, text=text, directory=str(directory), thread=(work or {}).get('codex_thread')))
    if answer.get('result') != 'submitted':
        raise ValueError(f'wake route {route} did not submit: {answer}')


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
        model_tries=list(state.get('model_tries', {}).values()),
        # Each fault of the model job with the reason last met (model-choice item 6).
        model_faults=[dict(command=k, **v) for k, v in state.get('model_reports', {}).items()],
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


START_ENV = ('HERDR_SOCKET_PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'SSH_AUTH_SOCK',
             '__CF_USER_TEXT_ENCODING', 'AGENT_SUPERVISOR_STATE_DIR')
START_PATH = ':'.join(['/opt/homebrew/opt/python@3.14/libexec/bin', '/opt/homebrew/opt/python@3.14/bin',
                       '{home}/.local/bin', '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin',
                       '/usr/sbin', '/sbin'])


def start(directory):
    """Start this checkout's `serve` in a session of its own and wait for the one line it writes
    once it holds supervisor.lock and has opened its registry."""
    directory = Path(directory)
    if registry_store.lock_held(directory):
        print('A Supervisor holds supervisor.lock; nothing was started.')
        return 0
    private_directory(directory)
    environment = {name: os.environ[name] for name in START_ENV if name in os.environ}
    environment['PATH'] = START_PATH.format(home=os.environ.get('HOME', str(Path.home())))
    # `serve` runs on the environment this tree's requirements file gives, made first when missing
    # (docs/specs/agent-host.md item 5).
    from harness.agent_host import environment as python_environment
    try:
        interpreter = python_environment.ensure(ROOT / 'harness/requirements.txt', INTERPRETER)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'the Python environment could not be made: {error}', file=sys.stderr)
        return 1
    read_end, write_end = os.pipe()
    os.set_inheritable(write_end, True)
    try:
        with open(directory / 'serve.out', 'ab') as out, open(directory / 'serve.err', 'ab') as err:
            process = subprocess.Popen(
                [str(interpreter), str(Path(__file__).resolve()), '--state-dir', str(directory), 'serve',
                 '--ready-fd', str(write_end)],
                cwd='/', stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=environment, close_fds=True,
                pass_fds=(write_end,), start_new_session=True)
    finally:
        os.close(write_end)
    with os.fdopen(read_end) as pipe:
        line = pipe.readline()
    if line:
        print(f'Supervisor started: process {process.pid}.')
        for name in ('HERDR_SOCKET_PATH', 'SSH_AUTH_SOCK'):
            print(f'{name}: {environment.get(name, "missing (not set in the calling environment)")}')
        return 0
    print('the Supervisor ended before it served, and the last 20 lines of serve.err are: '
          + ' '.join(registry_store.serve_err_tail(directory).split()), file=sys.stderr)
    return 1


def stop(directory):
    """SIGTERM to the process the registry's last start record names, when it still runs."""
    try:
        registry = Registry(directory, readonly=True)
        last = (registry.state.get('starts') or [{}])[-1]
        registry.close()
    except (OSError, sqlite3.Error):
        last = {}
    pid = last.get('pid')
    if pid and precise_start(pid) == last.get('start'):
        os.kill(pid, signal.SIGTERM)
        print(f'Sent SIGTERM to the Supervisor, process {pid} started {last["start"]}.')
        return 0
    print('No Supervisor was found; nothing was signalled.')
    return 0


def main_root(cwd):
    common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=cwd,
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common).parent


def answer(directory, identity, words):
    """Hand the answer to an ESCALATION or LANDED item over; an id that names no pending one is told here,
    a withdrawn item as withdrawn (docs/specs/worker-alive.md item 4)."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3 as V
    root = main_root(Path.cwd())
    item = next((i for i in V.input_records(root) if i.get('id') == identity), None)
    if item and item.get('status') == 'withdrawn':
        print(f'{identity}: refused, as the item was withdrawn, and nothing was sent', file=sys.stderr)
        return 1
    if not item or item.get('type') not in ('ESCALATION', 'LANDED') or item.get('status') != 'pending':
        print(f'{identity}: no pending ESCALATION or LANDED item of the repository {root}', file=sys.stderr)
        return 1
    if kept_agent.holds_answer(root, item):
        print(f'{identity}: refused, as a run of the lane tests goes on, so answer when the run has ended', file=sys.stderr)
        return 1
    try:
        told = registry_store.hand_over(directory, dict(kind='answer', repository=str(root), id=identity, text=words))
    except registry_store.NotHandedOver as error:
        print(error, file=sys.stderr)
        return 1
    print(told)
    return 0


def wait(directory):
    """Ask the Supervisor's `backup` operation once a second until a notice comes."""
    def call(request):
        try:
            return request()
        except (OSError, ValueError) as error:
            # Told over control.sock only: `wait` hands over no request, so a
            # Supervisor that cannot be reached is given no registry row (item 10).
            try:
                rpc(dict(op='backup_unavailable', reason=f'supervisor wait: {error}', event_id=uuid.uuid4().hex,
                         observed_at=time.time()), directory)
            except (OSError, ValueError):
                pass
            raise
    call(caller_identity)
    root = main_root(Path.cwd())
    while True:
        result = call(lambda: rpc(dict(op='backup', repository=str(root), event_id=uuid.uuid4().hex, fresh=True),
                                  directory))
        if result.get('unidentified'):
            raise ValueError(f"wait has no identified session: {result['unidentified']}")
        if result.get('text'):
            print(result['text'], flush=True)
            call(lambda: rpc(dict(op='printed', attempt=result['attempt']), directory))
            return 0
        time.sleep(1)


def main(argv=None):
    parser = OneLineParser(description=__doc__)
    parser.add_argument('--state-dir', type=Path, default=state_directory())
    commands = parser.add_subparsers(dest='op', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--config', type=Path, help='local JSON settings, queues and stand-in argv for isolated tests')
    serve.add_argument('--ready-fd', type=int, help='the pipe `start` reads its one line from')
    commands.add_parser('start')
    commands.add_parser('stop')
    reply = commands.add_parser('answer')
    reply.add_argument('--id', required=True)
    reply.add_argument('--text', required=True)
    commands.add_parser('wait')
    commands.add_parser('audit')
    commands.add_parser('whoami')
    show = commands.add_parser('show')
    show.add_argument('key')
    commands.add_parser('page', help='print a URL, good for one use, that opens the chat page')
    from harness.agent_host import cli as agent_cli
    agent_cli.add_parser(commands)
    args = parser.parse_args(argv)
    directory = args.state_dir.resolve()
    if args.op == 'agent':
        try:
            return agent_cli.run(args, directory, rpc)
        except (OSError, ValueError) as error:
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
    if args.op == 'start':
        return start(directory)
    if args.op == 'stop':
        return stop(directory)
    if args.op == 'answer':
        return answer(directory, args.id, args.text)
    if args.op == 'wait':
        try:
            return wait(directory)
        except (OSError, ValueError) as error:
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
    if args.op == 'audit':
        print(json.dumps(audit(directory), indent=2))
        return 0
    if args.op == 'page':
        try:
            print(rpc({'op': 'page_url'}, directory, timeout=20)['url'])
            return 0
        except (OSError, ValueError) as error:
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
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
                          Supervisor.show_text(notice))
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
    # The watch of supervisor.lock, started as soon as `serve` holds it (item 6).
    try:
        with open(directory / 'serve.err', 'ab') as err:
            watch, watch_error = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve().parent / 'lock_watch.py'), '--state-dir', str(directory),
                 '--pid', str(os.getpid()), '--start', str(engine.start['start'])],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, start_new_session=True,
                close_fds=True), None
    except OSError as exc:
        watch, watch_error = None, exc
    (directory / registry_store.WAKE).touch()
    if args.ready_fd is not None:
        os.write(args.ready_fd, b'serving\n')
        os.close(args.ready_fd)
    async def run():
        resident = Resident(engine, config)
        resident.lock_watch, resident.watch_error = watch, watch_error
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, resident.stop)
        await resident.run()
        return 1 if resident.failed else 0
    try:
        code = asyncio.run(run())
    finally:
        engine.close()
    return code


if __name__ == '__main__':
    raise SystemExit(main())
