from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import signal
import sys
import time

from . import command_watch, idle_nudge

ROOT = Path(__file__).resolve().parents[2]
for _directory in (ROOT / 'scripts', ROOT / 'harness/farm'):
    if str(_directory) not in sys.path:
        sys.path.append(str(_directory))
import run_records

KILL_AFTER_SECONDS = 5
STALE_SECONDS = 86400
MAX_READ_SECONDS = 30.0


def clock_time(epoch):
    return time.strftime('%H:%M:%S', time.localtime(epoch))


def one_line(command):
    text = ' '.join(str(command).split())
    return text if len(text) <= command_watch.LINE_LIMIT else text[:command_watch.LINE_LIMIT - 1] + '…'


def growth(size, told):
    last = told[-1]['size'] if told else 0
    if size is None:
        return 'not readable'
    return f'grew since the last notice ({last} to {size} bytes)' if size > last else \
        f'did not grow since the last notice ({size} bytes)'


def processor_seconds(system, pids):
    return sum(system.processor_time_with_children(pid) or 0 for pid in pids) / 1e9


def group_of(table, group):
    pids = [pid for pid, (_, pgid, zombie, _) in table.items() if pgid == group and not zombie]
    return pids + [pid for pid in command_watch.below(command_watch.children_of(table), pids) if pid not in pids]


def tree_of(table, shell):
    pids = [shell, *command_watch.below(command_watch.children_of(table), [shell])] if shell in table else []
    return [pid for pid in pids if not table[pid][2]]


def agent_of(engine, status):
    from harness.supervisor.supervisor import entry_session, session_key
    if not isinstance(status, dict) or status.get('agent_state') in (None, 'ended'):
        return None
    herdr = status.get('herdr') or {}
    sessions = engine.s['sessions']
    if herdr.get('host_agent'):
        return next((key for key, s in sessions.items() if s.get('hosted') == herdr['host_agent']
                     and s.get('liveness') != 'closed'), None)
    try:
        ledger = json.loads(Path(herdr['ledger']).read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for entry in ledger.get('created', []):
        recorded = entry_session(entry) or {}
        if entry.get('attempt_id') == herdr.get('attempt_id') and recorded.get('value'):
            try:
                key = session_key(recorded.get('agent') or entry.get('kind'), recorded['value'])
            except ValueError:
                continue
            if key in sessions and sessions[key].get('liveness') != 'closed':
                return key
    return None


class Runs:

    def __init__(self, driver):
        self.driver, self.resident, self.engine = driver, driver.resident, driver.engine
        self.system = driver.system
        self.span = idle_nudge.span()
        self.every = min(MAX_READ_SECONDS, max(0.2, self.span / 4))
        self.commands = {}
        self.last, self.task = None, None

    def repositories(self):
        return [Path(each) for each in self.engine.s.get('queues', {}) if Path(each).is_dir()]

    def step(self):
        now = time.monotonic()
        if (self.task is None or self.task.done()) and (self.last is None or now - self.last >= self.every):
            self.last = now
            self.task = self.resident.spawn('tell_runs', self.tell_once())

    def observe_commands(self, readings):
        seen = set()
        patrol = getattr(self.resident, 'patrol', None)
        for reading in readings:
            lane = self.driver.lane_of(reading['agent'])
            if lane is None and not (patrol is not None and patrol.watched_agent(reading['agent'])):
                continue
            key = f'command-{reading["pid"]}-{reading["start"]}'
            seen.add(key)
            entry = self.commands.setdefault(key, dict(told=[]))
            entry.update(id=key, pid=reading['pid'], start=reading['start'], lane=lane, agent=reading['agent'],
                         command=reading['line'],
                         output=reading['output'], size=reading['size'] if reading.get('sized', True) else None, started_at=float(reading['start']))
        for key in [k for k in self.commands if k not in seen]:
            del self.commands[key]

    def scan(self):
        table = self.system.table()
        now = time.time()
        due = []
        commands = {key: processor_seconds(self.system, tree_of(table, entry['pid']))
                    for key, entry in list(self.commands.items())}
        for repository in self.repositories():
            for path in sorted(run_records.directory(repository).glob('*.json')):
                data = run_records.read(path)
                if not data or not isinstance(data.get('told'), list):
                    continue
                alive = data['pid'] in table and not table[data['pid']][2] and (
                    data.get('start') is None or self.system.start(data['pid']) == data['start'])
                if not alive:
                    if now - path.stat().st_mtime > STALE_SECONDS:
                        run_records.forget(data)
                    continue
                if data['stopped'] or now - (data['told'][-1]['at'] if data['told'] else data['started_at']) < self.span:
                    continue
                output = Path(data['output']) if data.get('output') else None
                size = self.system.size(str(output)) if output else None
                due.append(dict(data, path=str(path), cpu=processor_seconds(self.system, group_of(table, data['pid'])),
                                size=size))
        return due, commands

    def investigation_agent(self, repository, name):
        try:
            status = json.loads((Path(repository) / '_dev/explore' / name / 'status.json').read_text())
        except (OSError, ValueError, TypeError):
            return None
        return agent_of(self.engine, status)

    def recipients(self, data):
        import kept
        repository = data['repository']
        agent = None
        if data['kind'] == 'lane-test' and data.get('role') == 'round':
            kept_lane = kept.load(Path(repository), data['lane']) if data.get('lane') else None
            if kept_lane and not kept_lane.get('closed'):
                agent = self.investigation_agent(repository, data['investigation'])
        elif data.get('investigation'):
            agent = self.investigation_agent(repository, data['investigation'])
        return [agent] if agent else self.driver.mains(dict(repository=repository, lane=data.get('lane'), origin=None))

    def what(self, data):
        if data['kind'] == 'lane-test':
            where = f'lane {data["lane"]}' if data.get('lane') else f'investigation {data["investigation"]}'
            return f'A lane test ({data["test"]}) of {where}'
        if data['kind'] == 'narrow-script':
            return f'The script of item {data["item"]} of the narrow path of investigation {data["investigation"]}'
        return f'The gate run of the narrow path of investigation {data["investigation"]}'

    def text(self, data, started, cpu, size, told, command, who):
        minutes = idle_nudge.how_long(time.time() - started)
        return (f'[agent-harness] {who} has run {minutes}, so judge whether to stop it or let it run on.\n'
                f'Run: {data["id"]}\nCommand: `{one_line(command)}`\nStarted: {clock_time(started)}\n'
                f'CPU time so far: {cpu:.0f} s\nOutput: {growth(size, told)}\n'
                f'To stop it: {run_records.stop_command(data["id"])}')

    async def tell_once(self):
        try:
            due, commands = await asyncio.to_thread(self.scan)
            for data in due:
                text = self.text(data, data['started_at'], data['cpu'], data['size'], data['told'],
                                 data.get('command') or data['kind'], self.what(data))
                sent = False
                for key in self.recipients(data):
                    sent = await self.driver.deliver(key, text) or sent
                if sent:
                    told = data['told'] + [dict(at=time.time(), size=data['size'] or 0)]
                    await asyncio.to_thread(self.record_told, data, told)
            await self.tell_commands(commands)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.resident.serve_error(f'run watch: {type(error).__name__}: {error}')

    @staticmethod
    def record_told(data, told):
        current = run_records.read(data['path'])
        if current is not None and not current.get('stopped'):
            current['told'] = told
            run_records.write(Path(data['path']), current)

    def running(self, entry):
        table = self.system.table()
        return (entry['pid'] in table and not table[entry['pid']][2]
                and self.system.start(entry['pid']) == entry['start'])

    def investigation_name(self, key):
        patrol = getattr(self.resident, 'patrol', None)
        found = patrol.investigation_of(key) if patrol is not None else None
        return found['name'] if found else None

    async def tell_commands(self, processor):
        now = time.time()
        patrol = getattr(self.resident, 'patrol', None)
        for entry in list(self.commands.values()):
            told = entry['told']
            if entry['id'] not in processor or now - (told[-1]['at'] if told else entry['started_at']) < self.span:
                continue
            lane = entry['lane']
            if lane is None:
                recipients = [patrol.recipient_of_agent(entry['agent'])] if patrol is not None else []
                what = f'A Bash command of the agent of investigation {self.investigation_name(entry["agent"])}'
            else:
                who = ' '.join(str(each) for each in (lane.get('role'), lane.get('name')) if each)
                what = f'A command of lane worker {who} of lane {lane.get("lane")}'
                recipients = self.driver.mains(lane)
            if lane is None and not (any(recipients) and await asyncio.to_thread(self.running, entry)):
                continue
            text = self.text(entry, entry['started_at'], processor[entry['id']], entry['size'], told,
                             entry['command'], what)
            sent = False
            for key in recipients:
                if key:
                    sent = await self.driver.deliver(key, text) or sent
            if sent:
                told.append(dict(at=time.time(), size=entry['size'] or 0))

    def kill_later(self, group, pids, leader):
        def kill():
            if self.system.start(leader[0]) != leader[1]:
                return
            for pid in pids:
                self.signal(os.kill, pid, signal.SIGKILL)
            if group:
                self.signal(os.killpg, group, signal.SIGKILL)
        asyncio.get_running_loop().call_later(KILL_AFTER_SECONDS, kill)

    @staticmethod
    def signal(send, target, number):
        try:
            send(target, number)
        except (ProcessLookupError, PermissionError):
            pass

    def stop(self, identity, by):
        now = time.time()
        command = run_records.stop_command(identity)
        for repository in self.repositories():
            path = run_records.record_path(repository, identity)
            data = run_records.read(path)
            if data is None:
                continue
            table = self.system.table()
            if (data['pid'] not in table or table[data['pid']][2] or (
                    data.get('start') is not None and self.system.start(data['pid']) != data['start'])):
                raise ValueError(f'the run {identity} has ended already')
            marked = run_records.mark_stopped(path, by=by, at=now, command=command)
            if marked is None:
                raise ValueError(f'the run {identity} has ended already')
            self.signal(os.killpg, data['pid'], signal.SIGTERM)
            self.kill_later(data['pid'], [], (data['pid'], data.get('start')))
            return dict(stopped=identity, after_seconds=marked['stopped']['after_seconds'])
        entry = self.commands.get(identity)
        if entry is None:
            raise ValueError(f'no run has the id {identity}')
        table = self.system.table()
        if entry['pid'] not in table or table[entry['pid']][2] or self.system.start(entry['pid']) != entry['start']:
            raise ValueError(f'the run {identity} has ended already')
        after = max(0, round(now - entry['started_at']))
        if entry['output']:
            self.system.append(entry['output'], f'\n[agent-harness] This command was stopped on `{command}` by '
                               f'session {by}, {after} seconds after it began.\n')
        children = command_watch.children_of(table)
        shell = entry['pid']
        group = shell if table[shell][1] == shell else None
        below = [pid for pid in command_watch.below(children, [shell]) if not (group and table[pid][1] == shell)]
        if group:
            self.signal(os.killpg, shell, signal.SIGTERM)
        for pid in [shell, *below] if not group else below:
            self.signal(os.kill, pid, signal.SIGTERM)
        self.kill_later(group, [shell, *below], (shell, entry['start']))
        return dict(stopped=identity, after_seconds=after)
