#!/usr/bin/env python3
from __future__ import annotations

import collections.abc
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
import claude_sessions
import store as registry_store
sys.path.append(str(ROOT / 'harness/farm'))
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
import kept as kept_agent
from harness.agent_host.agentdir import socket_directory
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser
DEFAULTS = dict(reconcile_seconds=30, herdr_seconds=5, wake_seconds=60, stall_seconds=900, late_tie_seconds=60,
                history_limit=500, event_retention_seconds=30 * 86400, monitor_seconds=60, models_seconds=3600)
RETIRED_LAUNCH_AGENTS = ('local.agent-harness.infrastructure-monitor', 'com.ivymee.explore-sweep')
MONITOR_TIMEOUT_SECONDS = 50
HERDR_ANSWER_SECONDS = 10
REQUEST_LINE_LIMIT = 256 << 20
INTERPRETER = '/opt/homebrew/opt/python@3.14/bin/python3.14'
LOG_LIMIT = 10_000_000
HISTORIES = ('fault_history', 'show_uses', 'starts', 'recoveries', 'inbox_refused', 'deferred_printed')


FINISHED_WORK = frozenset({'result', 'retired', 'died'})
NOTICE_FIELDS = frozenset({'id', 'type', 'recipient', 'rows', 'lane', 'session', 'runtime', 'provider',
                           'origin_writer', 'status', 'decision', 'request', 'kept'})
NO_TABLE_OPS = frozenset({'model_lists', 'audit', 'drop_work', 'background', 'backup_unavailable'})
NOT_ON_DISK = 'the repository is not on disk'
WORK_FAULTS = frozenset({'status_file', 'report', 'status', 'process'})


def state_directory():
    return Path(os.environ.get('AGENT_SUPERVISOR_STATE_DIR',
                '~/.local/state/agent-harness/supervisor')).expanduser().resolve()


def private_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def rpc(message, directory=None, timeout=4, total=False):
    directory = Path(directory or state_directory())
    deadline = time.monotonic() + timeout

    def left():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('timed out')
        return remaining

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(left() if total else timeout)
        with socket_directory(directory):
            connection.connect('control.sock')
        message = dict(message, sent_at=time.time())
        if total:
            connection.settimeout(left())
        connection.sendall((json.dumps(message) + '\n').encode())
        if total:
            answer = b''
            while not answer.endswith(b'\n'):
                connection.settimeout(left())
                piece = connection.recv(65536)
                if not piece:
                    break
                answer += piece
        else:
            with connection.makefile('rb') as stream:
                answer = stream.readline()
        if not answer:
            raise OSError('Supervisor did not answer')
        result = json.loads(answer)
        if not result.get('ok'):
            raise Refused(result.get('reason', 'Supervisor refused the request'))
        return result


class Refused(ValueError):
    pass


def submit(message, directory=None, timeout=4):
    directory = Path(directory or state_directory())
    message = dict(message, event_id=message.get('event_id') or uuid.uuid4().hex,
                   observed_at=message.get('observed_at', time.time()))
    try:
        return rpc(message, directory, timeout=timeout)
    except Refused as error:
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
            return {'ok': False, 'reason': 'Supervisor unavailable, so the input was not kept'}
        try:
            registry_store.wake(directory)
        except OSError:
            pass
        return {'ok': False, 'reason': 'Supervisor unavailable, so the input was kept as a request'}


def caller_identity():
    return rpc({'op': 'identity'})['identity']


def queue_home(directory):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3 as V
    try:
        common = V.git(Path(directory), 'rev-parse', '--path-format=absolute', '--git-common-dir', check=False)
        if common.returncode:
            return None
        root = Path(common.stdout.decode().strip()).parent.resolve()
        if (root / V.records.ROWS).is_dir():
            return str(root)
    except (OSError, UnicodeError, V.V3Error):
        pass
    return None


def runtime_name(value):
    return {'claude-code': 'claude', 'claude_code': 'claude'}.get(value, value)


def entry_session(entry):
    from harness.supervisor import roles
    return roles.reports().entry_session(entry)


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
    if row.get('session') and not (row.get('runtime') or row.get('provider')):
        try:
            return session_key('claude', row['session'])
        except ValueError:
            return None
    return origin_of(row)


def holdings_of(repository, queues, faults, steps, requests):
    fault = json.dumps([repository, 'queue'])
    return dict(
        queue=repository in queues,
        fault=fault if fault in faults else None,
        steps=[key for key, entry in steps if entry.get('repository') == repository],
        requests=[key for key, request in requests
                  if (request.get('repository') or (request.get('message') or {}).get('repository')) == repository])


def precise_start(pid):
    if sys.platform == 'darwin':
        from harness.supervisor import darwin_process
        info = darwin_process.bsd_info(pid)
        return info and info['start']
    try:
        stat = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip() + ':' + stat[19]
    except (OSError, IndexError):
        return None


class TableUnreadable(RuntimeError):
    pass


def process_table():
    if sys.platform == 'darwin':
        from harness.supervisor import darwin_process
        return darwin_process.process_table()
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
    try:
        return load_module('supervisor_monitor', ROOT / 'harness/infrastructure/monitor.py').boot_identifier()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError):
        return None


def bound_session(sessions, chain):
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
        return connection.getsockopt(0, 2)
    pid, uid, _ = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise ValueError('foreign IPC user')
    return pid


def addressed_path(directory, key, suffix):
    return Path(directory) / 'waiters' / (hashlib.sha256(key.encode()).hexdigest() + suffix)


def restart_lock(directory):
    stream = (private_directory(directory) / 'restart.lock').open('a')
    try:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        stream.close()
        raise
    return stream


def start_restarter(directory, origins):
    try:
        lock = restart_lock(directory)
    except BlockingIOError:
        return None
    notices = [str(addressed_path(directory, key, '.notice')) if key.startswith('claude:') else key
               for key in origins if key.startswith(('claude:', 'codex:'))]
    with lock, open(Path(directory) / 'serve.err', 'ab') as log:
        return subprocess.Popen([sys.executable, '-I', str(ROOT / 'harness/supervisor/restarter.py'), str(directory),
                                 str(os.getpid()), *notices], cwd='/', stdin=subprocess.DEVNULL, stdout=log,
                                stderr=log, start_new_session=True, pass_fds=(lock.fileno(),))


def waiter_running(directory, key):
    return registry_store.locked(addressed_path(directory, key, '.lock'))


def limit_reset(read):
    resets = [w['reset_at'] for w in read.get('windows', [])
              if w.get('used_percent') == 100 and isinstance(w.get('reset_at'), (int, float))]
    return max(resets) if resets else None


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
    dirty = False


def _same(old, new):
    if isinstance(old, dict) and isinstance(new, dict) or isinstance(old, list) and isinstance(new, list):
        return old == new
    return type(old) is type(new) and old == new


def tracked(value, changes):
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
    def __init__(self, directory, readonly=False):
        self.directory = Path(directory)
        self.store = registry_store.Store(directory, serve=not readonly, readonly=readonly)
        self.db = self.store.db
        data = self.store.read_state()
        self.changes = Changes()
        self.state = tracked(json.loads(data) if data else {name: {} for name in
            ('sessions', 'work', 'notices', 'deliveries', 'attempts', 'faults', 'migrations', 'events', 'usage', 'parts')},
            self.changes)
        self.state.setdefault('starts', [])
        self.stored = data if data else None
        self.stored_bytes = len(data) if data else 0
        self.trim = None

    def save(self):
        if not self.changes.dirty:
            return
        if self.trim:
            self.trim()
        data = json.dumps(self.state, sort_keys=True)
        self.changes.dirty = False
        if data == self.stored:
            return
        self.store.write_state(data)
        self.stored = data
        self.stored_bytes = len(data)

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
        self.pass_table = None
        self.pass_failure = None
        self.install_queues = set()
        self.queue_seen, self.queue_closed = {}, {}
        self.model_lists = {}
        self.settings = DEFAULTS | (settings or {})
        self.registry.trim = self.trim
        self.generation = uuid.uuid4().hex
        self.last_tick = self.clock()
        self.watching = False
        self.start = dict(pid=os.getpid(), start=precise_start(os.getpid()),
                          generation=self.generation, at=self.clock(), settings=self.settings)
        self.s['starts'].append(self.start)
        for session in self.s['sessions'].values():
            session.update(liveness='unknown', response='unknown')
        for attempt in self.s['attempts'].values():
            if attempt['phase'] in {'reserved', 'dispatching'} or (
                    attempt['phase'] == 'submitted' and attempt.get('result') is None):
                attempt.update(result='outcome_unknown', phase='submitted')
        self.drop_left_workers()
        for key in [k for k, w in self.s['work'].items() if w.get('kind') == 'controller']:
            del self.s['work'][key]
        self.registry.save()

    def drop_left_workers(self):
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
        limit = self.settings['history_limit']
        for name in HISTORIES:
            if len(self.s.get(name) or []) > limit:
                del self.s[name][:-limit]
        for key in [k for k, f in self.s['faults'].items() if not f.get('active')]:
            del self.s['faults'][key]
        horizon = self.clock() - self.settings['event_retention_seconds']
        events = self.s['events']
        for event in [k for k, at in events.items() if at < horizon]:
            del events[event]
        stops = self.s.get('stops', {})
        for key in [k for k, v in stops.items() if k not in self.s['sessions'] and v['at'] < horizon]:
            del stops[key]
        for name in ('controller_requests', 'controller_minted', 'controller_serving', 'lane_watch'):
            self.s.pop(name, None)

    def fault(self, target, kind, reason=None):
        key = json.dumps([target, kind])
        prior = self.s['faults'].get(key)
        if reason:
            if prior and prior['active']:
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
            process = next((p for p in chain if p.get('start') and str(p['pid']) == str(message['claude_pid'])), None)
        process = process or next((p for p in chain if p.get('start') and
                                   (p['name'] == runtime or p['name'].startswith(runtime + '-'))), None)
        prior = self.s['sessions'].get(key, {})
        if pid is None and prior.get('identity') == 'confirmed':
            known = table.get(prior.get('pid'))
            if known and known.get('start') == prior.get('start'):
                process = known
        stamp = message.get('observed_at', self.clock())
        if prior.get('registered_at', 0) > stamp:
            return {'ignored': 'old registration'}
        current = dict(prior, key=key, runtime=runtime, native=message['session_id'])
        if runtime == 'claude' and 'config_dir' in message:
            current['config_dir'] = str(claude_sessions.directory(message['config_dir']))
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
                    current.pop('pane', None)
                    self.trigger(key, 'binding:' + str(current['binding']))
                self.end_other_bindings(key, process)
        else:
            current.update(identity='identity_pending', liveness='unknown', response='unknown')
        current.update(observed_at=stamp, registered_at=stamp, source=message.get('source', 'SessionStart'))
        self.s['sessions'][key] = current
        self.link_background(key)
        self.attach_workers()
        result = {'session': key, 'identity': current['identity']}
        return result

    def register_hosted(self, key, runtime, native, process, *, agent_id, repository, name=None, queues_input=False):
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
        self.registry.save()

    def observe_hosted(self, key, response):
        session = self.s['sessions'][key]
        if session.get('ended_instance'):
            return
        previous = session.get('known_response')
        if (session.get('liveness'), session.get('response')) == ('open', response):
            return
        session.update(liveness='open', response=response, known_response=response, observed_at=self.clock())
        if response == 'working' and previous != 'working':
            session['working_at'] = self.clock()
        if response == 'waiting' and previous in {'working', 'blocked'}:
            session['response_epoch'] = session.get('response_epoch', 0) + 1
            session.update(waiting_at=self.clock(), epoch_at=session['response_epoch'])
            self.trigger(key, 'waiting:' + str(session['response_epoch']))
        self.registry.save()

    def close_hosted(self, key):
        if self.s['sessions'][key].get('liveness') != 'closed':
            self.close_session(key)
            self.registry.save()

    def hosted_taken(self, key, identity):
        for attempt in self.s['attempts'].values():
            if (attempt['session'] == key and attempt.get('input_uuid') and identity.endswith(attempt['input_uuid'])
                    and not attempt['working'] and attempt['phase'] in {'dispatching', 'submitted', 'timed_out'}):
                attempt.update(working=True, taken_at=self.clock())
                if attempt['phase'] == 'timed_out':
                    attempt['phase'] = 'submitted'
                self.route_healthy(key)
                self.registry.save()

    def hosted_turn_ended(self, key):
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
        response = session.get('response')
        return response == 'waiting' or bool(session.get('queues_input')) and response == 'working'

    def end_other_bindings(self, key, process):
        for other in self.s['sessions'].values():
            if (other['key'] != key and other.get('pid') == process['pid']
                    and other.get('start') == process['start']):
                other.update(ended_instance=dict(pid=other['pid'], start=other['start'], by=key),
                             pid=None, start=None, identity='ended')
                self.close_session(other['key'])
                self.went_on(other['key'], key, 'process')


    def went_on(self, earlier, later, how):
        self.s.setdefault('lineage', {}).setdefault(earlier, {})[later] = dict(how=how, at=self.clock())

    def reached(self, key):
        lineage, seen, left = self.s.get('lineage') or {}, set(), [key]
        while left:
            each = left.pop()
            if each not in seen:
                seen.add(each)
                left.extend(lineage.get(each, ()))
        return seen

    def link_background(self, key=None):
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
        held = set()
        for repository in list(self.s.get('queues', {})):
            for path in (Path(repository) / '_dev/explore').glob('*/status.json'):
                try:
                    status = json.loads(path.read_text(encoding='utf-8'))
                    if status.get('agent_state') == 'ended' or not (status.get('herdr') or {}).get('ledger'):
                        continue
                    ledger = json.loads(Path(status['herdr']['ledger']).read_text(encoding='utf-8'))
                    for entry in ledger.get('created', []):
                        session = entry_session(entry) or {}
                        runtime = session.get('agent') or entry.get('kind')
                        if session.get('value') and runtime_name(runtime) in {'claude', 'codex'}:
                            held.add(session_key(runtime, session['value']))
                except FileNotFoundError:
                    continue
                except (OSError, ValueError, AttributeError, TypeError):
                    return None
        return held

    def forget_lineage(self):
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
        self.drop_work([i for i, w in self.s['work'].items() if w.get('kind') == 'worker' and w.get('session') == key])
        session.pop('worker', None)
        for delivery in self.s['deliveries'].values():
            if delivery['session'] == key and delivery.get('slot'):
                delivery.update(slot=False, active=None, eligible=False, state='closed_origin', reset_at=None)
        for attempt in self.s['attempts'].values():
            if (attempt['session'] == key and attempt['binding'] == session.get('binding')
                    and attempt['phase'] in {'reserved', 'dispatching', 'submitted', 'ended', 'timed_out'}):
                attempt.update(phase='closed_origin', ended_at=self.clock())

    def enroll(self, repository):
        root = str(Path(repository).resolve())
        self.s.setdefault('queues', {}).setdefault(root, dict(legacy_writer=False))
        if not Path(root).is_dir():
            self.fault(root, 'queue', NOT_ON_DISK)

    def attach_workers(self):
        for work in self.s['work'].values():
            if work.get('kind') != 'worker':
                continue
            matches = [s for s in self.s['sessions'].values() if s.get('pane') and s['pane'] == work.get('pane_id')
                       and s.get('runtime') == work.get('runtime') and s.get('identity') == 'confirmed']
            if len(matches) == 1:
                candidate = matches[0]
                try:
                    table = self.table()
                except TableUnreadable:
                    return
                native = work.get('agent_session') or {}
                explicit = (native.get('kind') == 'id' and native.get('source') == f'herdr:{candidate["runtime"]}'
                            and native.get('value') == candidate['native'])
                thread = candidate['runtime'] == 'codex' and work.get('codex_thread') == candidate['native']
                process = work.get('runtime_pid') == candidate.get('pid') and work.get('runtime_start') == candidate.get('start')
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
        if attach:
            self.attach_workers()

    def drop_work(self, ids):
        for identity in ids:
            work = self.s['work'].pop(identity, None)
            targets = {identity} | ({work['ledger']} if work and work.get('ledger') else set())
            for key, fault in list(self.s['faults'].items()):
                if fault.get('target') in targets:
                    del self.s['faults'][key]

    @staticmethod
    def unreadable(error):
        return str(error) if isinstance(error, TableUnreadable) else f'{type(error).__name__}: {error}'

    def table_fault(self, error=None):
        if error is None:
            self.fault('process table', 'read')
        else:
            self.fault('process table', 'read', self.unreadable(error))

    def table(self):
        if self.pass_table is not None:
            return self.pass_table
        if self.pass_failure is not None:
            raise TableUnreadable(self.pass_failure)
        try:
            table = self.processes()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.table_fault(error)
            raise TableUnreadable(self.unreadable(error)) from error
        self.table_fault()
        return table

    def process_verdict(self, facts):
        if (facts.get('runtime') != 'claude' or not facts.get('native') or not facts.get('ready')
                or not facts.get('pid') or not facts.get('start')):
            return 'plain'
        found = claude_sessions.counted(facts['pid'], facts['start'], self.s['sessions'].values())
        if not found:
            return 'unfiled'
        return 'plain' if found['sessionId'] == facts['native'] else 'contradicted'

    def unfiled_held(self, key, facts):
        session = self.s['sessions'].get(key)
        if session and session.get('pid') and (session.get('pid'), session.get('start')) != (facts.get('pid'), facts.get('start')):
            running = self.table().get(session['pid'])
            if running and running.get('start') == session.get('start'):
                return True
        return any(other['key'] != key and other.get('identity') == 'confirmed' and other.get('liveness') != 'closed'
                   and (other.get('pid'), other.get('start')) == (facts.get('pid'), facts.get('start'))
                   for other in self.s['sessions'].values())

    def observe(self, key, facts):
        session = self.s['sessions'][key]
        previous_response = session.get('known_response')
        if facts.get('binding') != session.get('binding'):
            self.fault(key, 'observation', 'older or unmatched binding generation')
            return
        table = self.table()
        process = table.get(session.get('pid'))
        if session.get('ended_instance'):
            session.update(liveness='closed', response='unknown')
        elif session.get('pid') is None or session.get('start') is None:
            session.update(liveness='unknown', response='unknown')
        elif process is not None and process.get('start') is None:
            session.update(liveness='unknown', response='unknown')
        elif process is None or process.get('start') != session.get('start'):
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
        if session['response'] == 'working' and previous_response != 'working':
            session['working_at'] = self.clock()
        if session['response'] == 'waiting' and previous_response in {'working', 'blocked'}:
            session['response_epoch'] = session.get('response_epoch', 0) + 1
            session.update(waiting_at=self.clock(), epoch_at=session['response_epoch'])
            self.trigger(key, 'waiting:' + str(session['response_epoch']))
        matching_attempts = [a for a in self.s['attempts'].values() if a['session'] == key
            and a['binding'] == session.get('binding') and a.get('dispatched_at')
            and a.get('result') != 'nothing_sent']
        matching_attempts.sort(key=lambda a: (a['dispatched_at'], a.get('sequence', 0), a['id']))
        if session['response'] == 'working' and matching_attempts:
            latest = matching_attempts[-1]
            if (not latest['backup'] and latest['phase'] == 'wake_fault'
                    and latest.get('fault_watched', 0) < self.settings['late_tie_seconds']):
                latest.update(phase='submitted', working=True, late_working_at=self.clock())
                self.route_healthy(key)
                delivery = self.s['deliveries'][latest['delivery']]
                busy = any(d.get('active') for d in self.s['deliveries'].values() if d['session'] == key)
                if delivery['state'] == 'wake_fault' and not busy:
                    delivery.update(active=latest['id'], slot=True, eligible=False, state='attempted')
        for attempt in self.s['attempts'].values():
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
        self.check_waiter(session)

    def check_waiter(self, session):
        if self.route(session) != 'waiter':
            return
        running = waiter_running(self.directory, session['key'])
        previous = session.get('waiter')
        session['waiter'] = running
        if running and session.get('cannot_wake') == 'waiter not running':
            session.pop('cannot_wake')
        if session.get('response') == 'waiting':
            self.fault(session['key'], 'waiter', None if running else 'waiting session has no waiter lock')
            if not running:
                session['cannot_wake'] = 'waiter not running'
            elif previous is False:
                self.trigger(session['key'], 'waiter:' + uuid.uuid4().hex)

    def rebind_deliveries(self, key):
        for delivery in self.s['deliveries'].values():
            if delivery['session'] != key:
                continue
            if delivery.get('active'):
                self.s['attempts'][delivery['active']]['phase'] = 'old_binding'
                delivery.update(active=None, eligible=True, slot=False)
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
                if delivery['state'] == 'wake_fault' and identity.startswith(('waiting:', 'waiter:')):
                    continue
                if identity not in delivery.setdefault('triggers', []):
                    delivery['triggers'].append(identity)
                    delivery['eligible'] = True

    def read_queue(self, repository, *, legacy_writer=False, install=False):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import todo_v3 as V
        R = V.records
        repository = str(Path(repository).resolve())
        options = self.s.setdefault('queues', {}).setdefault(repository, dict(legacy_writer=legacy_writer))
        legacy_writer = options.get('legacy_writer', legacy_writer)
        install = install or repository in self.install_queues
        if not Path(repository).is_dir():
            self.fault(repository, 'queue', NOT_ON_DISK)
            self.registry.save()
            return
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
                held = {k: v for k, v in record.items() if k in NOTICE_FIELDS}
                held['status'] = closed.get(record['id']) or record.get('status', 'pending')
                records.append(held)
            if repository not in self.s['migrations']:
                try:
                    legacy_writer = legacy_writer or (Path(repository) / R.ROWS).is_dir()
                except (OSError, UnicodeError, ValueError, V.V3Error):
                    pass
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
                    self.forget_notice(key)
                    continue
                origin = origin_of(record)
                legacy = record['id'] in migration['ids']
                reason = None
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
                    origin = notice['origin'] = old['origin']
                    notice['legacy'] = broadcast = old.get('legacy', False)
                self.s['notices'][key] = notice
                if not origin and not broadcast:
                    self.fault(key, 'origin', 'new record has no valid runtime-qualified origin')
                if (origin and record.get('type') in {'ESCALATION', 'LANDED'}
                        and not self.with_agent(R.main_checkout(Path(repository)), record)):
                    self.delivery(notice, origin)
            for directory in (R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS):
                for _, record in new[directory]:
                    self.forget_notice(repository + '#' + str(record.get('input')))
            self.fault(repository, 'queue')
            self.registry.save()

    @staticmethod
    def with_agent(home, record):
        if not record.get('kept') or not record.get('lane'):
            return False
        data = kept_agent.load(home, record['lane'])
        if not data or data.get('closed'):
            return False
        return data['items'].get(record['id'], {}).get('state') != 'main'

    def deliver_main(self, repository, identity):
        repository = str(Path(repository).resolve())
        notice = self.s['notices'].get(repository + '#' + identity)
        if notice is None:
            self.read_queue(repository)
            notice = self.s['notices'].get(repository + '#' + identity)
        if notice is None or notice.get('resolved') or not notice.get('origin'):
            return
        if notice['record'].get('type') in {'ESCALATION', 'LANDED'} and notice['record'].get('status') == 'pending':
            self.delivery(notice, notice['origin'])
            self.trigger(notice['origin'], 'deliver-main:' + identity)

    def forget_notice(self, key):
        if self.s['notices'].pop(key, None) is None:
            return
        for delivery in [k for k, d in self.s['deliveries'].items() if d['notice'] == key]:
            del self.s['deliveries'][delivery]
        for attempt in [k for k, a in self.s['attempts'].items() if a['notice'] == key]:
            del self.s['attempts'][attempt]

    def forget_closed_sessions(self):
        waited = ({d['session'] for d in self.s['deliveries'].values()}
                  | {n.get('origin') for n in self.s['notices'].values()}
                  | {w.get('origin') for w in self.s['work'].values() if w.get('kind') == 'lane'})
        for key in [k for k, s in self.s['sessions'].items() if s.get('liveness') == 'closed' and k not in waited]:
            del self.s['sessions'][key]
            self.s.get('stops', {}).pop(key, None)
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
            presented = {a['delivery'] for a in self.s['attempts'].values() if a['session'] == key
                         and (a['working'] or a['phase'] == 'confirmed'
                              or a['backup'] and a['result'] == 'submitted')}
            choices = [d for d in choices if d['key'] not in presented]
        if not backup_event:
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
            self.s['events'][event_key] = self.clock()
        else:
            delivery.update(slot=True, active=attempt['id'], eligible=False, state='attempted')
        self.registry.save()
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
            return False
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
            return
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
            blocked = result.get('reason') == 'agent_blocked'
            status = (result.get('observation') or {}).get('status')
            attempt['phase'] = 'deferred_blocked' if blocked else 'deferred'
            if not attempt['backup'] and delivery.get('active') == attempt_id:
                delivery.update(slot=False, active=None, eligible=blocked or status in {'working', 'blocked'},
                                state='nothing_sent')
            if result.get('observation'):
                try:
                    self.observe(session['key'], dict(result['observation'], binding=attempt['binding']))
                except TableUnreadable:
                    pass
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
            return True
        if self.settle_phase(attempt_id):
            return True
        if self.s['deliveries'][attempt['delivery']].get('active') != attempt['id']:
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
        elapsed = elapsed if elapsed <= max(2, self.settings['herdr_seconds'] * 3) else 0
        self.last_tick = now
        for attempt in self.s['attempts'].values():
            if (attempt['phase'] == 'submitted' and not attempt['working'] and not attempt['backup']
                    and not self.s['deliveries'][attempt['delivery']]['confirmed']):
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
        links = {'run_started_by': [worker.get('started_by') if worker else None],
                 'work_origin': ([worker.get('origin')] if worker else [w.get('origin') for w in self.s['work'].values() if w.get('session') == session['key']]),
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
        return bool(agent) and caller in self.reached(agent)

    def in_background(self, key):
        return bool(claude_sessions.background(self.s['sessions'].get(key) or {}))

    def inv_tool(self, message, pid):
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

    def refuse_agent_callers(self, pid):
        try:
            session = self.identify(pid)
        except ValueError:
            return
        caller = self.board_caller(session, session.get('repository') or str(Path.cwd()))
        if caller['kind'] in ('inv', 'worker'):
            raise ValueError('an investigate agent or a worker gives no input to a hosted agent this way: agents '
                             'reach each other with `scripts/board`')

    def board_caller(self, session, repository):
        for each in (str(ROOT / 'scripts'), str(ROOT / 'harness/workers/scripts')):
            if each not in sys.path:
                sys.path.insert(0, each)
        import investigation_tools
        import records as R
        worker = self.s['work'].get(session.get('worker'))
        if worker and worker.get('role') and worker.get('lane') and worker.get('round') is not None:
            place = worker.get('repository') or session.get('repository') or repository
            return dict(kind='worker', repository=str(R.main_checkout(Path(place)).resolve()), lane=worker['lane'],
                        round=str(worker['round']), role=worker['role'], name=worker.get('name'),
                        key=session['key'])
        roots = [repository, session.get('repository'), *self.s.get('queues', {})]
        seen = []
        for place in roots:
            try:
                root = R.main_checkout(Path(place)).resolve() if place else None
            except (OSError, ValueError, subprocess.SubprocessError, R.RecordError):
                root = None
            if root is None or root in seen:
                continue
            seen.append(root)
            for path in sorted((root / '_dev/explore').glob('*/status.json')):
                try:
                    status = json.loads(path.read_text(encoding='utf-8'))
                    agent = investigation_tools.agent_session(status)
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                if status.get('agent_state') != 'ended' and self.holds_session(agent, session['key']):
                    return dict(kind='inv', repository=str(root), name=path.parent.name, key=session['key'])
        return dict(kind='main', key=session['key'], repository=repository)

    def board_started(self, caller, work, repository):
        import investigation_states as states
        import records as R
        root = Path(repository)
        status_path = root / '_dev/explore' / work / 'status.json'
        try:
            status = json.loads(status_path.read_text(encoding='utf-8'))
            who = states.origin(root, status)
            return bool(who) and session_key(who['runtime'], who['session']) in self.reached(caller['key']) | {
                caller['key']}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            row = next(each['row_id'] for each in R.lanes(root) if each['lane'] == work)
            record = next(each for each in R.current_rows(root) if each['id'] == row)
            origin = row_origin(record)
            return bool(origin) and origin in (self.reached(caller['key']) | {caller['key']})
        except (OSError, ValueError, KeyError, StopIteration, R.RecordError):
            return False

    def board(self, message, pid):
        for each in (str(ROOT / 'scripts'), str(ROOT / 'harness/workers/scripts')):
            if each not in sys.path:
                sys.path.insert(0, each)
        import board_service as BS
        import board_store as B
        import records as R
        try:
            session = self.identify(pid)
        except ValueError as error:
            raise ValueError(f'the Supervisor cannot tell who this caller is ({error}), so nothing is done')
        place = message.get('repository') or session.get('repository') or str(Path.cwd())
        try:
            root = R.main_checkout(Path(place)).resolve()
        except (OSError, ValueError, subprocess.SubprocessError, R.RecordError) as error:
            raise ValueError(f'{place} is no repository of the harness: {error}')
        caller = self.board_caller(session, str(root))
        command = message.get('cmd')
        other = message.get('other_repository')
        if other:
            other = str(Path(other).expanduser().resolve())
        try:
            if command == 'author':
                result = dict(author='main' if caller['kind'] == 'main' else BS.caller_key(caller))
            elif command == 'post':
                result = BS.post(self.directory, caller, text=message.get('text'), to=message.get('to') or None,
                                 work=message.get('thread'), repository=other, root=root,
                                 is_main_of=lambda work: self.board_started(caller, work, other or str(root)))
            elif command == 'up':
                result = BS.up(self.directory, caller, text=message.get('text'), item=message.get('item'))
                self.registry.store.add('requests', dict(result.pop('request'), taken=False, at=time.time()))
            elif command in ('read', 'ack'):
                if caller['kind'] == 'main':
                    raise B.Refused('a main session has no place on the board to read, and it is told what concerns it')
                recipient = BS.caller_key(caller)
                if command == 'ack':
                    result = dict(read=B.acknowledge(self.directory, recipient, message['token'],
                                                     message.get('done') or []))
                elif message.get('unread'):
                    result = B.page(self.directory, recipient, message['token'],
                                    reader=[pid, precise_start(pid)] if pid else None,
                                    alive=lambda reader: precise_start(reader[0]) == reader[1])
                    result['kind'] = 'unread'
                else:
                    work = message.get('thread')
                    tid = BS.target_thread(self.directory, root, work, other) if work else BS.thread_for(
                        self.directory, caller)
                    thread = B.read_thread(self.directory, tid)
                    if recipient not in B.participant_keys(thread) + thread['former']:
                        raise B.Refused(f'you take no part in the thread of {thread["work"]}')
                    text, seen = B.shown_page(thread, recipient)
                    result = dict(kind='thread', text=text, thread=tid, seqs=seen)
            else:
                raise B.Refused(f'unknown board command {command!r}')
        except B.Refused as error:
            raise ValueError(str(error))
        try:
            registry_store.wake(self.directory)
        except OSError:
            pass
        return result

    def backup_for(self, s, repository, event, fresh=False):
        repository = queue_home(repository) or str(Path(repository).resolve())
        if repository in self.s.get('queues', {}):
            self.read_queue(repository)
            for notice in self.s['notices'].values():
                if (notice['repository'] == repository and notice['legacy']
                        and notice['record'].get('status') == 'pending'
                        and notice['record'].get('type') in {'ESCALATION', 'LANDED'}):
                    self.delivery(notice, s['key'])
        if s.get('liveness') == 'unknown':
            s['liveness'] = 'open'
        self.fault('backup', 'unavailable')
        attempt = self.reserve(s['key'], backup_event=event, fresh=fresh)
        if attempt and self.dispatching(attempt['id']):
            return dict(attempt=attempt['id'], text=attempt['text'])
        return {}

    def report_background(self, message):
        key = session_key('claude', message.get('session_id'))
        at = message.get('observed_at', self.clock())
        stops = self.s.setdefault('stops', {})
        if (stops.get(key) or {}).get('at', 0) > at:
            return
        stops[key] = dict(at=at, background=[dict(id=t.get('id'), type=t.get('type'))
                                             for t in message.get('background') or []])

    def unenroll(self, repository):
        root = str(Path(repository).resolve())
        named = root in self.install_queues
        store = self.registry.store
        with store.transaction():
            held = holdings_of(root, self.s.get('queues', {}), self.s['faults'], store.all('steps'),
                               store.all('requests'))
            for table in ('steps', 'requests'):
                for key in held[table]:
                    store.delete(table, key)
            if held['queue'] and not named:
                del self.s['queues'][root]
            if held['fault'] and not named:
                del self.s['faults'][held['fault']]
            self.registry.save()
        if not named:
            for seen in (self.queue_seen, self.queue_closed):
                seen.pop(root, None)
        for key in held['steps']:
            for suffix in ('', '.err'):
                (self.directory / f'step-{key}{suffix}').unlink(missing_ok=True)

    def handle(self, message, pid=None):
        op = message.get('op')
        if op == 'whoami':
            return dict(text=self.whoami(pid))
        if op == 'inv_tool':
            return self.inv_tool(message, pid)
        if op == 'board':
            return self.board(message, pid)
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
        elif op == 'background':
            self.report_background(message)
        elif op == 'work':
            self.register_work(message['record'])
        elif op == 'drop_work':
            self.drop_work(message.get('ids') or [])
        elif op == 'deliver_main':
            self.deliver_main(message['repository'], message['id'])
        elif op == 'backup':
            try:
                s = self.identify(pid)
            except ValueError as error:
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
        else:
            raise ValueError('unsupported operation')
        if event and op != 'background' and not (op == 'backup' and not result):
            self.s['events'][event] = self.clock()
        self.registry.save()
        return result


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def herdr_command():
    return os.environ.get('HERDR_BIN_PATH', 'herdr')


def herdr_call(*args):
    result = subprocess.run([herdr_command(), *args],
                            capture_output=True, text=True, timeout=HERDR_ANSWER_SECONDS)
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


def pane_process(info, table, runtime):
    processes = [table[p['pid']] for p in info.get('foreground_processes') or []
                 if p.get('pid') in table and ((table[p['pid']]['name'] or '') == runtime
                     or (table[p['pid']]['name'] or '').startswith(str(runtime) + '-'))]
    return processes[0] if len(processes) == 1 and processes[0].get('start') else None


def herdr_snapshot():
    listing = herdr_call('agent', 'list')
    agents = listing.get('agents', [])
    try:
        table = process_table()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise TableUnreadable(f'{type(error).__name__}: {error}') from error
    observations = []
    for agent in agents:
        native = agent.get('agent_session') or {}
        runtime = agent.get('agent')
        valid_native = (native.get('kind') == 'id' and native.get('agent') == runtime
                        and native.get('source') == f'herdr:{runtime}')
        facts = dict(agent=agent.get('name'), pane=agent.get('pane_id'), tab=agent.get('tab_id'),
                     runtime=runtime, native=native.get('value') if valid_native else None,
                     status=agent.get('agent_status'), ready=False, how='agent list + pane process-info')
        try:
            info = herdr_call('pane', 'process-info', '--pane', agent['pane_id']).get('process_info', {})
            process = pane_process(info, table, runtime)
            if process:
                facts.update(pid=process['pid'], start=process['start'], ready=True,
                             cwd=next(p.get('cwd') for p in info['foreground_processes'] if p.get('pid') == process['pid']))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            facts['reason'] = str(error)
        observations.append(facts)
    return observations


class FileNotifications:
    def __init__(self, callback):
        self.callback, self.closed = callback, False
        self.paths, self.descriptors = set(), {}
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
            self.arm()
            try:
                events = self.kqueue.control([], 128, .25)
                if events:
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


STALL_SECONDS = 1.0
STALL_RECORDS = 500


def local_time(epoch):
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec='milliseconds')


class Stalls:
    def __init__(self, directory, state_bytes=lambda: None, pending=lambda: []):
        self.path = Path(directory) / 'stalls.jsonl'
        self.state_bytes, self.pending = state_bytes, pending
        self.active = None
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
            pass

    @contextmanager
    def part(self, name):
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
    def __init__(self, stalls, task, coroutine):
        self.stalls, self.task, self.coroutine = stalls, task, coroutine
        self.part, self.part_since, self.op = None, 0., None
        self.current = None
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
        self.subscribed = None
        self.queue_due, self.queue_of = set(), {}
        self.pending, self.fired_paths = [], set()
        self.stalls = Stalls(supervisor.directory, state_bytes=lambda: supervisor.registry.stored_bytes,
                             pending=lambda: self.pending)
        self.farm = self.farm_thread = None
        self.held_submits, self.serve_submit = {}, None
        self.lock_watch = self.watch_error = None
        self.failed = False
        self.stopped = False
        self.last_rotation = 0
        self.models = self.models_task = None
        self.last_models = 0
        self.lists_ready = asyncio.Event()
        self.agents = None
        self.hosted = None
        self.page = None
        self.command_watch = None
        self.patrol = None

    @property
    def lists(self):
        return self.engine.model_lists

    def start_models(self):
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
            self.lists_ready.set()
        with self.stalls.part('save'):
            self.engine.registry.save()
        self.mark('models')

    def schedule_models(self, now):
        if not self.models or (self.models_task and not self.models_task.done()):
            return
        if now - self.last_models >= self.engine.settings['models_seconds']:
            self.last_models = now
            self.models_task = self.spawn('run_models', self.run_models())

    def mark(self, cause, op=None):
        entry = dict(cause=cause, op=op) if op else dict(cause=cause)
        if entry not in self.pending:
            self.pending.append(entry)
        self.changed.set()

    def notified(self):
        fired = self.files.take_fired() if self.files else set()
        self.fired_paths |= fired
        self.queue_due.update(self.queue_of[path] for path in fired if path in self.queue_of)
        self.mark('notification')

    def spawn(self, task, coroutine):
        return asyncio.create_task(Timed(self.stalls, task, coroutine))

    def begin_pass(self, *chose):
        entry = dict(causes=None, chose=list(chose), paths=[])
        task = self.stalls.active
        if task is not None and task.task == 'run':
            task.current = entry
            task.hold['woke'].append(entry)
        return entry


    def farm_checkout(self):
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

        def unenroll(repository):
            self.engine.unenroll(repository)
            self.mark('farm')

        def submit_message(message, key):
            registry = self.engine.registry
            try:
                self.engine.handle(message)
            except TableUnreadable:
                self.held_submits[key] = message
                return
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

        self.serve_submit = submit_message

        def fault(target, kind, reason):
            self.engine.fault(target, kind, reason)
            self.engine.registry.save()

        def identify(chain):
            data = self.farm.store.read_state()
            found = bound_session((json.loads(data) if data else {}).get('sessions', {}), chain)
            return dict(runtime=found['runtime'], native=found['native']) if found else None

        checkout = self.farm_checkout()
        restart = functools.partial(start_restarter, directory) if checkout == ROOT.resolve() else None
        self.farm = farm_module.Farm(directory, checkout, notify=on_loop(notice), enroll=on_loop(enroll),
                                     unenroll=on_loop(unenroll), submit=on_loop(submit_message),
                                     fault=on_loop(fault), precise_start=precise_start, row_origin=row_origin,
                                     identify=identify, restart=restart, python=sys.executable)

        def run_farm():
            try:
                self.farm.run()
            except BaseException:
                import traceback
                error('farm thread ended:\n' + traceback.format_exc())
                loop.call_soon_threadsafe(self.fail)

        self.farm_thread = threading.Thread(target=run_farm, name='farm')
        self.farm_thread.start()

    async def send_one(self, session, work, text, while_working=False, kind='notice'):
        try:
            if session.get('hosted') and self.hosted is not None:
                await self.hosted.send_once(session['hosted'], text, while_working)
            else:
                await asyncio.to_thread(send_notice, self.engine.directory, session, work, text, while_working)
        except Exception as exc:
            self.serve_error(f'notice to {session["key"]} failed: {type(exc).__name__}: {exc}')
            return False
        sent = self.engine.s['sessions'].get(session['key'])
        if sent is not None:
            sent['sent_at'] = self.engine.clock()
            sent['last_delivery'] = dict(at=sent['sent_at'], kind=kind)
        return True

    def hosted_harness(self, session):
        hosted = self.hosted
        runtime = hosted and hosted.service.runtimes.get(session.get('hosted'))
        return (runtime.agent.start.get('harness') or {}) if runtime else {}

    def lane_of_session(self, key):
        session = self.engine.s['sessions'].get(key) or {}
        work = self.engine.s['work'].get(session.get('worker'))
        if work and (work.get('role') in ('writer', 'reviewer') or work.get('lane')):
            return {field: work.get(field) for field in ('name', 'lane', 'role', 'origin', 'repository')}
        harness = self.hosted_harness(session) if session.get('hosted') else {}
        if harness.get('role') in ('writer', 'reviewer'):
            return dict(name=harness.get('name'), lane=harness.get('lane'), role=harness['role'], origin=None,
                        repository=harness.get('repository'))
        return None

    def waiter_ready(self, key):
        directory = self.engine.directory
        return waiter_running(directory, key) and not addressed_path(directory, key, '.notice').exists()

    def start_patrol(self):
        spec = self.scheduled('patrol', {})
        if spec is None:
            return
        from harness.supervisor import patrol
        self.patrol = patrol.Patrol(self, route=wake_kind, waiter_ready=self.waiter_ready,
                                    lane_of=self.lane_of_session)

    async def patrol_op(self, message, pid):
        if self.patrol is None:
            raise ValueError('this Supervisor does not patrol')
        await self.hold_table()
        try:
            try:
                by = self.engine.identify(pid)['key']
            except ValueError:
                by = 'a caller the Supervisor could not identify'
        finally:
            self.release_table()
        identifier = str(message.get('id') or '')
        if message.get('op') == 'record_stop':
            return self.patrol.record(identifier, message.get('ground'), by)
        return await self.patrol.wake(identifier, message.get('text'), by)

    async def stop_run(self, message, pid):
        if self.command_watch is None:
            raise ValueError('this Supervisor does not watch runs')
        await self.hold_table()
        try:
            try:
                by = self.engine.identify(pid)['key']
            except ValueError:
                by = 'a caller the Supervisor could not identify'
        finally:
            self.release_table()
        return self.command_watch.runs.stop(str(message.get('id') or ''), by)

    def start_command_watch(self):
        spec = self.scheduled('command_watch', {})
        if spec is None or sys.platform != 'darwin':
            return
        from harness.supervisor import command_watch

        self.command_watch = command_watch.Driver(
            self, command_watch.System(), route=wake_kind, waiter_ready=self.waiter_ready,
            home=lambda path: queue_home(path) or str(Path(path).resolve()))

    def stop_farm(self):
        if self.farm:
            self.farm.stop()
        if self.farm_thread:
            self.farm_thread.join(10)

    def start_lock_watch(self):
        if self.watch_error is not None:
            self.spawn('watch_ended', self.tell_watch_ended(f'the watch could not be started: {self.watch_error}'))
        elif self.lock_watch is not None:
            self.spawn('watch_wait', self.wait_watch())

    async def wait_watch(self):
        loop = asyncio.get_running_loop()
        ended = loop.create_future()

        def wait():
            code = self.lock_watch.wait()
            try:
                loop.call_soon_threadsafe(lambda: ended.done() or ended.set_result(code))
            except RuntimeError:
                pass
        threading.Thread(target=wait, name='lock-watch-wait', daemon=True).start()
        code = await ended
        if not self.stopping.is_set():
            await self.tell_watch_ended(f'the watch of supervisor.lock ended with exit status {code}')

    async def tell_watch_ended(self, reason):
        import lock_watch
        text = (f'The agent-harness Supervisor goes on without its watch of supervisor.lock: {reason}, so a later end of '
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
        self.failed = True
        self.stopping.set()

    def stop(self):
        self.stopped = True
        self.stopping.set()

    def end_lock_watch(self):
        if not self.stopped or self.failed:
            return
        if self.lock_watch and self.lock_watch.poll() is None:
            self.lock_watch.terminate()

    def rotate_logs(self):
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
        e = self.engine
        try:
            e.pass_table = await asyncio.to_thread(e.processes)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            e.pass_table, e.pass_failure = None, e.unreadable(error)
            e.table_fault(error)
        else:
            e.pass_failure = None
            e.table_fault()

    def release_table(self):
        self.engine.pass_table = None
        self.engine.pass_failure = None

    def queue_paths(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import records as R
        paths = [(p, Path(p) / place / directory) for p in self.engine.s.get('queues', {})
                 for place in ('.', R.STORE)
                 for directory in (R.INPUT_ITEMS, R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS)]
        self.queue_of = {str(q): repository for repository, path in paths for q in (path, path.parent)}
        return [path for _, path in paths]

    def read_files(self, interval=False):
        e = self.engine
        due, self.queue_due = self.queue_due, set()
        for repository, options in list(e.s.get('queues', {}).items()):
            faulted = (e.s['faults'].get(json.dumps([repository, 'queue'])) or {}).get('active')
            if (repository in due or (repository not in e.queue_seen and not faulted) or (interval and faulted)
                    or (not faulted and not Path(repository).is_dir())):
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
                    if message.get('event_id') in e.s['events']:
                        path.unlink()
                        continue
                    if message.get('op') == 'show':
                        e.s.setdefault('show_uses', []).append(dict(key=message['key'],
                            at=message.get('observed_at'), process_chain_walked=False, session=None))
                        e.s['events'][message['event_id']] = e.clock()
                        e.registry.save()
                    elif message.get('op') == 'printed':
                        e.s.setdefault('deferred_printed', []).append(dict(attempt=message.get('attempt'),
                            at=message.get('observed_at'), executor_verified=False))
                        e.s['events'][message['event_id']] = e.clock()
                        e.registry.save()
                    else:
                        try:
                            e.handle(message, None)
                        except TableUnreadable:
                            continue
                        except (ValueError, KeyError, TypeError) as error:
                            e.s.setdefault('inbox_refused', []).append(dict(event=message.get('event_id'),
                                op=message.get('op'), reason=str(error), at=e.clock()))
                            if message.get('event_id'):
                                e.s['events'][message['event_id']] = e.clock()
                    path.unlink()
                    e.fault(str(path), 'inbox')
                except (OSError, ValueError, KeyError, TypeError) as error:
                    e.fault(str(path), 'inbox', str(error))
        held, self.held_submits = self.held_submits, {}
        for key, message in held.items():
            self.serve_submit(message, key)
        e.link_background()
        e.forget_closed_sessions()
        e.forget_lineage()
        e.registry.save()

    def lane_closed_on_main(self, work):
        if not work.get('lane') or not work.get('repository') or not Path(work['repository']).is_dir():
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
            e.drop_work([work['id']])
            return
        meanings = dict(work.get('meaning_parts', {}))
        for field in ('status_file', 'report'):
            if not work.get(field):
                continue
            try:
                text = Path(work[field]).read_text()
                if field == 'status_file':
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
                    e.drop_work([work['id']])
                    return
                if work.get('kind') == 'lane':
                    work['input'] = status.get('input')
                    work['status_readable'] = True
                work['heartbeat'] = status.get('heartbeat', work.get('heartbeat'))
                meanings['status'] = hashlib.sha256(json.dumps({k: v for k, v in status.items() if k not in {'heartbeat', 'updated_at', 'pid'}}, sort_keys=True).encode()).hexdigest()
                e.fault(work['id'], 'status')
            except FileNotFoundError as error:
                if work.get('kind') == 'lane':
                    e.drop_work([work['id']])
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
            try:
                process = e.table().get(work['pid'])
            except TableUnreadable:
                pass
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
        except Exception as error:
            return dict(runtime=runtime, windows=[], reason=str(error), how='usage part unavailable')

    def target(self, attempt):
        e = self.engine
        session = dict(e.s['sessions'][attempt['session']])
        work = e.s['work'].get(session.get('worker'), {})
        return dict(session, attempt=attempt['id'], text=attempt['text'], directory=str(e.directory),
                    thread=wake_thread(session, work), binding=attempt['binding'])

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
                return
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
            with part('result'):
                e.result(attempt['id'], dict(result='outcome_unknown', reason=f'{type(error).__name__}: {error}'))
        finally:
            self.tasks.pop(attempt['session'], None)
            self.mark('dispatch')

    async def reset_delivery(self, delivery):
        e, part = self.engine, self.stalls.part
        try:
            if delivery['key'] not in e.s['deliveries']:
                return
            if delivery['confirmed'] or delivery['state'] == 'closed_origin':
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
            if e.pass_failure is not None:
                raise TableUnreadable(e.pass_failure)
            seen = set()
            verdicts = {}

            def set_aside(facts):
                if id(facts) not in verdicts:
                    verdicts[id(facts)] = e.process_verdict(facts)
                verdict = verdicts[id(facts)]
                if verdict == 'unfiled':
                    return e.unfiled_held(session_key(facts['runtime'], facts['native']), facts)
                return verdict == 'contradicted'

            for facts in observations:
                runtime, native = facts.get('runtime'), facts.get('native')
                pending = self.engine.s.setdefault('unidentified_agents', {})
                if not native:
                    pending[str(facts.get('pane'))] = dict(facts, identity='identity_pending')
                else:
                    pending.pop(str(facts.get('pane')), None)
                if runtime in {'claude', 'codex'} and native and not set_aside(facts):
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
                            pass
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
                        session['repository'] = facts['cwd']
                    e.observe(key, dict(facts, binding=session['binding']))
            for key, session in e.s['sessions'].items():
                if key not in seen and not session.get('hosted'):
                    e.observe(key, dict(binding=session.get('binding'), reason='agent_not_found or unobservable'))
            e.attach_workers()
            for key, session in e.s['sessions'].items():
                native_matches = [f for f in observations if f.get('runtime') == session.get('runtime')
                                  and f.get('native') == session.get('native') and f.get('ready')
                                  and not set_aside(f)]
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
        except TableUnreadable as error:
            e.table_fault(error)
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
            e.fault('herdr', 'subscription')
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
                self.engine.fault('herdr', 'subscription')
                await self.hold_table()
                try:
                    with self.stalls.part('status_event'):
                        self.status_event(message)
                finally:
                    self.release_table()
                self.last_herdr = 0
                self.mark('herdr_subscription')
        except asyncio.CancelledError:
            ended = False
            raise
        except (OSError, ValueError) as error:
            self.engine.fault('herdr', 'subscription', str(error))
        finally:
            if self.subscription:
                self.subscription.close()
                self.subscription = None
            if ended:
                self.engine.watching = False
                self.subscribed = None

    def status_event(self, message):
        data = message.get('data') if message.get('event') == 'pane.agent_status_changed' else None
        if not isinstance(data, dict) or data.get('agent_status') is None:
            return
        e = self.engine
        for key, session in list(e.s['sessions'].items()):
            last = session.get('observation') or {}
            if (data.get('pane_id') and data['pane_id'] == session.get('pane') == last.get('pane')
                    and last.get('ready') and last.get('binding') == session.get('binding')):
                try:
                    e.observe(key, dict(last, status=data['agent_status'], how='pane.agent_status_changed event'))
                except TableUnreadable:
                    break
        e.registry.save()

    async def reconcile(self):
        e = self.engine
        self.recovery_generation = uuid.uuid4().hex
        e.s.setdefault('recoveries', []).append(dict(generation=self.recovery_generation, at=e.clock()))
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
                await self.lists_ready.wait()
            began = time.perf_counter()
            try:
                if str(message.get('op', '')).startswith('agent_'):
                    if self.hosted is None:
                        raise ValueError('this Supervisor runs no agent hosts')
                    if message.get('op') == 'agent_op':
                        await self.hold_table()
                        try:
                            self.engine.refuse_agent_callers(pid)
                        finally:
                            self.release_table()
                    result = await self.hosted.handle(message)
                elif str(message.get('op', '')).startswith('page_'):
                    result = await self.page_request(message)
                elif message.get('op') == 'stop_run':
                    result = await self.stop_run(message, pid)
                elif message.get('op') in ('record_stop', 'wake_stop'):
                    result = await self.patrol_op(message, pid)
                elif message.get('op') in NO_TABLE_OPS:
                    with self.stalls.part('handle'):
                        result = self.engine.handle(message, pid)
                else:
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
                                         'agent_events', 'agent_info', 'page_view', 'page_session',
                                         'background'}:
                self.mark('request', message.get('op'))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, asyncio.TimeoutError,
                subprocess.SubprocessError) as error:
            response = dict(ok=False, reason=str(error))
        caller_left = False
        try:
            writer.write((json.dumps(response) + '\n').encode())
            await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            caller_left = True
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
        paths = self.queue_paths() + [Path(w[f]) for w in e.s['work'].values()
                    if w.get('kind') != 'worker' and w.get('status') not in FINISHED_WORK
                    for f in ('report', 'status_file', 'status_path') if w.get(f)]
        paths += [e.directory / 'inbox' / 'event.json']
        self.files.watch(paths if self.config.get('file_notifications', True) else [])

    def start_page(self):
        from harness.supervisor import page_process
        try:
            self.page = page_process.PageProcess.of(self.config, self.engine.directory,
                                                    None if self.config else main_root(ROOT))
        except ValueError as error:
            self.serve_error(f'page: {error}')

    async def page_request(self, message):
        if message['op'] == 'page_url':
            if self.page is None:
                raise ValueError('this Supervisor serves no page')
            return dict(url=await asyncio.to_thread(self.page.url))
        if message['op'] == 'page_view':
            from harness.supervisor import page_view
            return page_view.view(self)
        if message['op'] == 'page_session':
            from harness.supervisor import page_view
            return dict(session=page_view.session_in_herdr(self.engine, message.get('slot')))
        if message['op'] == 'page_prompt':
            from harness.supervisor import page_view
            session = page_view.session_in_herdr(self.engine, message.get('slot'))
            wake = load_module('wake_herdr', Path(__file__).resolve().parent / 'wake_herdr.py')
            answer = await asyncio.to_thread(wake.wake, dict(session, text=message['text'], while_working=True))
            if answer.get('result') != 'submitted':
                raise ValueError(f"herdr へ届けられませんでした（{answer.get('reason')}）")
            sent = self.engine.s['sessions'].get(message.get('slot'))
            if sent is not None:
                sent['sent_at'] = self.engine.clock()
                sent['last_delivery'] = dict(at=sent['sent_at'], kind="owner's text")
            return {}
        raise ValueError('unsupported operation')

    def start_agents(self, loop):
        settings = self.config.get('agents', None if self.config else {})
        if settings is None:
            return
        from harness.agent_host import agentdir, guards, service as agent_service
        main = main_root(ROOT)
        root = agentdir.agents_root(main, settings.get('directory'))
        self.agents = agent_service.AgentService(
            root, agent_service.default_factories(settings),
            guards=guards.Host(checkout=Path(main), state=self.engine.directory),
            grace=settings.get('grace'), loop=loop)
        from harness.supervisor.hosted import Hosted
        self.hosted = Hosted(self, self.agents)
        self.spawn('agents', self.hosted.recover())

    async def run(self):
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
        self.start_models()
        server = await asyncio.start_unix_server(
            lambda reader, writer: Timed(self.stalls, 'connection', self.connection(reader, writer)), sock=sock,
            limit=REQUEST_LINE_LIMIT)
        loop = asyncio.get_running_loop()
        self.files = FileNotifications(lambda: loop.call_soon_threadsafe(self.notified))
        self.start_agents(loop)
        self.start_page()
        self.start_command_watch()
        self.start_patrol()
        try:
            self.start_lock_watch()
            self.begin_pass('start')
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
                with part('watch_files'):
                    self.watch_files()
                now = e.clock()
                gap = now - e.last_tick > max(2, e.settings['herdr_seconds'] * 3)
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
                    if self.last_herdr:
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
                if self.command_watch is not None:
                    with part('command_watch'):
                        self.command_watch.step()
                if self.patrol is not None:
                    with part('patrol'):
                        self.patrol.step()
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
    if session.get('hosted'):
        return 'host'
    if session.get('worker'):
        return {'claude': 'herdr', 'codex': 'codex'}.get(session['runtime'], 'unsupported')
    in_herdr = session.get('agent') or session.get('pane')
    return {'claude': 'waiter', 'codex': 'codex'}.get(session['runtime'], 'unsupported') if in_herdr else 'unsupported'


def wake_thread(session, work):
    thread = (work or {}).get('codex_thread')
    if not thread and session.get('runtime') == 'codex' and isinstance(session.get('native'), str):
        thread = session['native']
    return thread or None


def send_notice(directory, session, work, text, while_working=False):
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
    answer = module.wake(dict(session, text=text, directory=str(directory), thread=wake_thread(session, work),
                              while_working=while_working))
    if answer.get('result') != 'submitted':
        raise ValueError(f'wake route {route} did not submit: {answer}')


def audit_sections(state, directory):
    sessions = state.get('sessions', {})
    notices = state.get('notices', {})
    deliveries = state.get('deliveries', {})
    closed = {k for k, s in sessions.items() if s.get('liveness') == 'closed'}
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
        cannot_wake={k: s['cannot_wake'] for k, s in sessions.items() if s.get('cannot_wake')},
        usage_limit_holds=[dict(session=d['session'], notice=d['notice'], reset_at=d.get('reset_at'))
            for d in deliveries.values() if d.get('reset_at') and not d['confirmed']],
        usage_reads=state.get('usage', {}),
        model_tries=list(state.get('model_tries', {}).values()),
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


SERVING_SECONDS = 30
START_ENV = ('HERDR_SOCKET_PATH', 'HERDR_BIN_PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'SSH_AUTH_SOCK',
             '__CF_USER_TEXT_ENCODING', 'AGENT_SUPERVISOR_STATE_DIR')
START_PATH = ':'.join(['/opt/homebrew/opt/python@3.14/libexec/bin', '/opt/homebrew/opt/python@3.14/bin',
                       '{home}/.local/bin', '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin',
                       '/usr/sbin', '/sbin'])


def herdr_socket(search_path):
    asked = 'herdr status server --json'
    try:
        result = subprocess.run([herdr_command(), 'status', 'server', '--json'], cwd='/',
                                env=dict(os.environ, PATH=search_path), stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=HERDR_ANSWER_SECONDS)
        if result.returncode:
            said = ' '.join(result.stderr.split())[:300]
            return None, f'{asked} exited {result.returncode}: {said}'
        answer = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return None, f'{asked} gave no answer within {HERDR_ANSWER_SECONDS} seconds'
    except OSError as error:
        return None, f'{asked} could not be run: {error}'
    except ValueError:
        return None, f'the answer of {asked} was not JSON'
    path = answer.get('socket') if isinstance(answer, dict) else None
    if not isinstance(path, str):
        return None, f'the answer of {asked} holds no socket string'
    return path, None


def serve_environment():
    environment = {name: os.environ[name] for name in START_ENV if name in os.environ}
    environment['PATH'] = START_PATH.format(home=os.environ.get('HOME', str(Path.home())))
    if 'HERDR_SOCKET_PATH' in environment:
        return environment, f'{environment["HERDR_SOCKET_PATH"]} (from the calling environment)'
    path, why = herdr_socket(environment['PATH'])
    if path is None:
        return environment, f'missing (not set in the calling environment, and {why})'
    environment['HERDR_SOCKET_PATH'] = path
    return environment, f'{path} (from herdr status server --json)'


def start(directory):
    directory = Path(directory)
    if registry_store.lock_held(directory):
        print('A Supervisor holds supervisor.lock, so nothing was started.')
        return 0
    private_directory(directory)
    from harness.agent_host import environment as python_environment
    try:
        interpreter = python_environment.ensure(ROOT / 'harness/requirements.txt', INTERPRETER)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'the Python environment could not be made: {error}', file=sys.stderr)
        return 1
    environment, herdr_socket_said = serve_environment()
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
    ready, _, _ = select.select([read_end], [], [], SERVING_SECONDS)
    line = os.read(read_end, 64) if ready else None
    os.close(read_end)
    if line:
        print(f'Supervisor started: process {process.pid}.')
        print(f'HERDR_SOCKET_PATH: {herdr_socket_said}')
        print(f'SSH_AUTH_SOCK: {environment.get("SSH_AUTH_SOCK", "missing (not set in the calling environment)")}')
        return 0
    if line is None:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    ended = ('ended before it served' if line is not None
             else f'did not serve within {SERVING_SECONDS} seconds, so it was ended')
    print(f'the Supervisor {ended}, and the last 20 lines of serve.err are: '
          + ' '.join(registry_store.serve_err_tail(directory).split()), file=sys.stderr)
    return 1


def stop(directory):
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
    print('No Supervisor was found, so nothing was signalled.')
    return 0


def main_root(cwd):
    common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=cwd,
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common).parent


def answer(directory, identity, words):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3 as V
    root = main_root(Path.cwd())
    item = next((i for i in V.input_records(root) if i.get('id') == identity), None)
    if item and item.get('status') == 'withdrawn':
        print(f'{identity}: refused, as the item was withdrawn, and nothing was sent', file=sys.stderr)
        return 1
    if item and item.get('type') in ('ESCALATION', 'LANDED') and item.get('status') == 'answered':
        import board_service
        if not board_service.correctable(directory, root, item):
            print(f'{identity}: refused, as the item is answered and its thread is closed or gone, so a correction '
                  'has no thread to be written to', file=sys.stderr)
            return 1
    elif not item or item.get('type') not in ('ESCALATION', 'LANDED') or item.get('status') != 'pending':
        print(f'{identity}: no pending ESCALATION or LANDED item of the repository {root}', file=sys.stderr)
        return 1
    if item.get('status') == 'pending' and kept_agent.holds_answer(root, item):
        print(f'{identity}: refused, as a run of the lane tests goes on, so answer when the run has ended', file=sys.stderr)
        return 1
    request = dict(kind='answer', repository=str(root), id=identity, text=words)
    try:
        author = rpc(dict(op='board', cmd='author', repository=str(root)), directory)['author']
    except (OSError, ValueError, KeyError, TypeError):
        author = None
    if author:
        request['author'] = author
    try:
        told = registry_store.hand_over(directory, request)
    except registry_store.NotHandedOver as error:
        print(error, file=sys.stderr)
        return 1
    print(told)
    return 0


def wait(directory):
    def call(request):
        try:
            return request()
        except (OSError, ValueError) as error:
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
    parser = OneLineParser()
    parser.add_argument('--state-dir', type=Path, default=state_directory())
    commands = parser.add_subparsers(dest='op', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--config', type=Path)
    serve.add_argument('--ready-fd', type=int)
    commands.add_parser('start')
    commands.add_parser('stop')
    reply = commands.add_parser('answer')
    reply.add_argument('--id', required=True)
    reply.add_argument('--text', required=True)
    commands.add_parser('wait')
    stop_run = commands.add_parser('stop-run')
    stop_run.add_argument('id')
    record = commands.add_parser('record-stop')
    record.add_argument('id')
    record.add_argument('--ground', required=True)
    wake = commands.add_parser('wake-stop')
    wake.add_argument('id')
    wake.add_argument('--text', required=True)
    commands.add_parser('audit')
    commands.add_parser('whoami')
    show = commands.add_parser('show')
    show.add_argument('key')
    commands.add_parser('page')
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
    if args.op == 'stop-run':
        try:
            done = rpc(dict(op='stop_run', id=args.id), directory, timeout=20)
            print(f'{args.id}: stopped, {done["after_seconds"]} seconds after it began')
            return 0
        except Refused as error:
            print(f'Supervisor refused: {error}', file=sys.stderr)
            return 1
        except (OSError, ValueError) as error:
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
    if args.op in ('record-stop', 'wake-stop'):
        message = dict(op=args.op.replace('-', '_'), id=args.id)
        if args.op == 'record-stop':
            message['ground'] = args.ground
        else:
            message['text'] = args.text
        try:
            done = rpc(message, directory, timeout=60)
            print(f'{args.id}: ' + ('recorded' if 'recorded' in done else 'the agent was woken'))
            return 0
        except Refused as error:
            print(f'Supervisor refused: {error}', file=sys.stderr)
            return 1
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
            print(f'Supervisor refused: {error}', file=sys.stderr)
            return 1
        except (OSError, ValueError) as error:
            if args.op == 'show':
                try:
                    registry = Registry(directory, readonly=True)
                    notice = registry.state['notices'][args.key]
                    registry.close()
                    print('Supervisor unavailable, so this state is as last stored and does not confirm delivery.\n' +
                          Supervisor.show_text(notice))
                    submit(message, directory)
                except (OSError, KeyError, sqlite3.Error):
                    pass
            print(f'Supervisor: {error}', file=sys.stderr)
            return 1
    config = json.loads(args.config.read_text()) if args.config else {}
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    wanted = 65536 if hard == resource.RLIM_INFINITY else min(hard, 65536)
    if soft != resource.RLIM_INFINITY and soft < wanted:
        resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard))
    try:
        engine = Supervisor(directory, settings=config.get('settings'))
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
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
