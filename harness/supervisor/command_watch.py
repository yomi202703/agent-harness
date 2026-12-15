from __future__ import annotations

import asyncio
from collections import deque
import os
import re
import shlex
import signal
import subprocess
import time

from harness.hooks import idle_wait_guard

from . import darwin_process

READ_SECONDS = 30
GAP_SECONDS = 60
IDLE_SECONDS = 600
IDLE_PROCESSOR = 1_000_000_000
STOP_AFTER_SECONDS = 300
KILL_AFTER_SECONDS = 5
SURVIVE_SECONDS = 1
LINE_LIMIT = 400
FORMS_SECONDS = 8
IDLE_VARIABLE = 'AGENT_HARNESS_IDLE_SECONDS'
STOP_VARIABLE = 'AGENT_HARNESS_STOP_SECONDS'

SNAPSHOT = re.compile(r'(?:^|[;&|\n]\s*)(?:source|\.)\s[^;&|\n]*shell-snapshots/')
SHELLS = ('sh', 'bash', 'zsh')
SHELL_FLAGS = re.compile(r'-[A-Za-z]*c')
RUNTIMES = ('claude', 'codex')
FORMS_RECORD = {'claude': 'command_forms', 'codex': 'codex_command_forms'}


def is_command_shell(argv):
    return bool(argv) and '-c' in argv[1:] and any(SNAPSHOT.search(word) for word in argv[argv.index('-c') + 1:])


def is_codex_command_shell(argv):
    return (len(argv) >= 3 and os.path.basename(argv[0]).lstrip('-') in SHELLS
            and any(SHELL_FLAGS.fullmatch(word) for word in argv[1:-1]))


def script_text(argv):
    script = next((word for word in argv[1:] if SNAPSHOT.search(word)), argv[-1])
    try:
        words = shlex.split(script)
        script = words[words.index('eval') + 1]
    except (ValueError, IndexError):
        pass
    return script


def command_text(argv):
    text = ' '.join(script_text(argv).split())
    return text if len(text) <= LINE_LIMIT else text[:LINE_LIMIT - 1] + '…'


def polls(command):
    try:
        return idle_wait_guard.sleeping_loop(command)
    except Exception:
        return False


def output_file(path):
    return path if path and os.path.basename(os.path.dirname(path)) == 'tasks' else None


class System:
    table = staticmethod(darwin_process.command_table)

    def start(self, pid):
        info = darwin_process.bsd_info(pid)
        return info and info['start']

    arguments = staticmethod(darwin_process.arguments)
    processor_time = staticmethod(darwin_process.processor_time)
    standard_output = staticmethod(darwin_process.standard_output)
    kill = staticmethod(os.kill)
    killpg = staticmethod(os.killpg)

    def size(self, path):
        try:
            return os.stat(path).st_size
        except OSError:
            return None

    def append(self, path, text):
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        except OSError:
            return
        try:
            os.write(descriptor, text.encode())
        except OSError:
            pass
        finally:
            os.close(descriptor)


def children_of(table):
    children = {}
    for pid, (parent, *_) in table.items():
        children.setdefault(parent, []).append(pid)
    return children


def below(children, roots):
    found, left = [], list(roots)
    while left:
        for child in children.get(left.pop(), ()):
            if child not in found:
                found.append(child)
                left.append(child)
    return found


def read_command(system, table, children, agent, shell, argv, runtime='claude'):
    start = system.start(shell)
    if start is None:
        return None
    processes, used, readable = [], 0, True
    for pid in [shell, *below(children, [shell])]:
        _, _, zombie, name = table[pid]
        if zombie:
            continue
        begun, processor = system.start(pid), system.processor_time(pid)
        if begun is None or processor is None:
            readable = False
            continue
        processes.append([pid, begun, name])
        used += processor
    if runtime == 'codex':
        return dict(agent=agent, pid=shell, start=start, line=command_text(argv), processes=processes,
                    processor=used, output=None, size=0, readable=readable, runtime=runtime, sized=False)
    output = output_file(system.standard_output(shell))
    return dict(agent=agent, pid=shell, start=start, line=command_text(argv), processes=processes, processor=used,
                output=output, size=system.size(output) if output else None, readable=readable,
                loop=polls(script_text(argv)))


def read(system, agents):
    table = system.table()
    children = children_of(table)
    readings = []
    for agent, (pid, start, *rest) in agents.items():
        if pid not in table or system.start(pid) != start:
            continue
        runtime = rest[0] if rest else 'claude'
        for child in children.get(pid, ()):
            if table[child][2]:
                continue
            argv = system.arguments(child)
            if (is_codex_command_shell if runtime == 'codex' else is_command_shell)(argv):
                reading = read_command(system, table, children, agent, child, argv, runtime)
                if reading:
                    readings.append(reading)
    return readings


def forms_command(marker):
    return f"perl -e 'sleep {FORMS_SECONDS}' {marker}"


def look_for_codex_forms(system, codex, marker):
    table = system.table()
    children = children_of(table)
    own = system.arguments(codex)
    wrong = None
    for pid in below(children, [codex]):
        argv = system.arguments(pid)
        if (not argv or argv == own or not any(marker in word for word in argv)
                or argv == system.arguments(table[pid][0])):
            continue
        if pid in children.get(codex, ()) and is_codex_command_shell(argv):
            if any(marker in word for each in below(children, [pid])
                   if (words := system.arguments(each)) and words != argv for word in words):
                return True, None
            continue
        wrong = wrong or ("a Codex shell command is not run by a shell that is a child of codex and runs the "
                          "command with `-c`")
    return False, wrong


def look_for_forms(system, claude, marker):
    table = system.table()
    children = children_of(table)
    own = system.arguments(claude)
    wrong = None
    for pid in below(children, [claude]):
        argv = system.arguments(pid)
        if not argv or argv == own or not any(marker in word for word in argv):
            continue
        if pid in children.get(claude, ()) and is_command_shell(argv):
            if output_file(system.standard_output(pid)):
                return True, None
            return False, 'the output of a Bash command is no longer a file under tasks/'
        wrong = wrong or "a Bash command's shell is no longer a child of claude that sources a file under shell-snapshots/"
    return False, wrong


def span(environ, name, default):
    value = environ.get(name)
    if value is None:
        return default
    seconds = float(value)
    if not seconds > 0:
        raise ValueError(f'{name} must be a positive number of seconds, not {value!r}')
    return seconds


class Watch:

    def __init__(self, system, entries, lane_of, *, clock=time.time, monotonic=None, environ=None):
        self.system = system
        environ = os.environ if environ is None else environ
        self.idle_seconds = span(environ, IDLE_VARIABLE, IDLE_SECONDS)
        self.stop_seconds = span(environ, STOP_VARIABLE, STOP_AFTER_SECONDS)
        self.entries = entries
        self.lane_of = lane_of
        self.clock = clock
        self.monotonic = monotonic or (lambda: time.clock_gettime(time.CLOCK_MONOTONIC))
        self.windows = {}

    @staticmethod
    def polling(reading):
        return bool(reading.get('loop'))

    def judge_loop(self, key, reading, now):
        window = self.windows.get(key)
        size = reading['size']
        if size is None:
            self.windows.pop(key, None)
            return False, False
        sample = (now, 0, size)
        working = False
        if window and (not window.get('loop') or now - window['samples'][-1][0] > GAP_SECONDS):
            window = None
        elif window and size > window['samples'][-1][2]:
            window, working = None, True
        if window is None:
            self.windows[key] = dict(processes=[], samples=deque([sample]), runtime='claude', loop=True)
            return False, working
        samples = window['samples']
        if len(samples) > 1:
            samples.pop()
        samples.append(sample)
        return now - samples[0][0] >= self.idle_seconds, False

    def judge(self, key, reading, now):
        if self.polling(reading):
            return self.judge_loop(key, reading, now)
        window = self.windows.get(key)
        sized = reading.get('sized', True)
        if not reading['readable'] or (sized and reading['size'] is None):
            self.windows.pop(key, None)
            return False, False
        processes = sorted((pid, start) for pid, start, _ in reading['processes'])
        size = reading['size'] if sized else 0
        sample = (now, reading['processor'], size)
        working = False
        if window and now - window['samples'][-1][0] > GAP_SECONDS:
            window = None
        elif window and (window['processes'] != processes or size > window['samples'][-1][2]):
            window, working = None, True
        if window is None:
            self.windows[key] = dict(processes=processes, samples=deque([sample]),
                                     runtime=reading.get('runtime', 'claude'))
            return False, working
        samples = window['samples']
        samples.append(sample)
        while sample[1] - samples[0][1] >= IDLE_PROCESSOR:
            samples.popleft()
            working = True
        while len(samples) > 1 and samples[1][0] <= now - self.idle_seconds:
            samples.popleft()
        return now - samples[0][0] >= self.idle_seconds, working

    @classmethod
    def moved(cls, entry, reading):
        sized = reading.get('sized', True)
        if cls.polling(reading):
            return reading['size'] is not None and reading['size'] > entry['size']
        if not reading['readable'] or (sized and reading['size'] is None):
            return False
        return (sorted((p, s) for p, s, _ in reading['processes']) != sorted((p, s) for p, s, _ in entry['processes'])
                or (sized and reading['size'] > entry['size'])
                or reading['processor'] - entry['processor'] >= IDLE_PROCESSOR)

    def observe(self, readings):
        now, wall = self.monotonic(), self.clock()
        seen = set()
        for reading in readings:
            key = f'{reading["pid"]}:{reading["start"]}'
            seen.add(key)
            idle, working = self.judge(key, reading, now)
            entry = self.entries.get(key)
            if entry is not None:
                for pid, start, _ in reading['processes']:
                    if [pid, start] not in entry['seen']:
                        entry['seen'].append([pid, start])
                if entry['lane'] is None and (working or self.moved(entry, reading)):
                    del self.entries[key]
                    entry = None
            if not idle:
                continue
            found = dict(processes=reading['processes'], processor=reading['processor'], size=reading['size'])
            polling = self.polling(reading)
            if entry is not None:
                if entry['stop'] is None:
                    entry.update(found)
                continue
            lane = self.lane_of(reading['agent'])
            self.entries[key] = dict(
                found, session=reading['agent'], pid=reading['pid'], start=reading['start'],
                command=reading['line'], output=reading['output'], runtime=reading.get('runtime', 'claude'),
                loop=polling,
                seen=[[pid, start] for pid, start, _ in reading['processes']],
                since=wall - (now - self.windows[key]['samples'][0][0]), noticed=wall,
                deadline=wall + self.stop_seconds if lane is not None else None,
                lane=lane, told=False, stop=None, survivors=[])
        for key in [k for k in self.windows if k not in seen]:
            del self.windows[key]
        unread = [key for key, entry in self.entries.items() if key not in seen and entry['stop'] is None]
        if unread:
            table = self.system.table()
            for key in unread:
                entry = self.entries[key]
                if self.check(table, entry['pid'], entry['start']) is False:
                    del self.entries[key]

    def disable(self, runtime=None):
        for key in [k for k, w in self.windows.items() if runtime in (None, w.get('runtime', 'claude'))]:
            del self.windows[key]
        for key in [k for k, e in self.entries.items()
                    if e['stop'] is None and runtime in (None, e.get('runtime', 'claude'))]:
            del self.entries[key]

    def check(self, table, pid, start):
        if pid not in table or table[pid][2]:
            return False
        found = self.system.start(pid)
        return None if found is None else found == start

    def signal(self, send, target, number):
        try:
            send(target, number)
        except (ProcessLookupError, PermissionError):
            pass

    def act(self, survivors=False):
        now = self.clock()
        due = [key for key, entry in self.entries.items()
               if (entry['stop'] is not None and (survivors or not entry['survivors']))
               or (entry['stop'] is None and entry['deadline'] is not None and now >= entry['deadline'])]
        if not due:
            return False
        table = self.system.table()
        children = children_of(table)
        for key in due:
            entry = self.entries[key]
            if entry['stop'] is None:
                self.terminate(key, entry, table, children, now)
            else:
                self.finish(key, entry, table, children, now)
        return True

    def living(self, table, children, known):
        alive = [[pid, start] for pid, start in known
                 if pid > 1 and pid != os.getpid() and self.check(table, pid, start)]
        for pid in below(children, [pid for pid, _ in alive]):
            start = self.system.start(pid)
            if start and not table[pid][2] and [pid, start] not in alive and pid != os.getpid():
                alive.append([pid, start])
        return alive

    def terminate(self, key, entry, table, children, now):
        state = self.check(table, entry['pid'], entry['start'])
        if state is False:
            del self.entries[key]
            return
        if state is None:
            return
        shell = entry['pid']
        processes = self.living(table, children, [list(each) for each in entry['seen']])
        minutes = int((now - entry['since']) // 60)
        if entry['output']:
            idle = ('polling in a while or until loop with no new output' if entry.get('loop')
                    else 'idle (no processor time, no new output)')
            self.system.append(entry['output'], f'\n[agent-harness] The harness stopped this command: it had been '
                               f'{idle} for {minutes} min.\n')
        group = table[shell][1] == shell
        if group:
            self.signal(self.system.killpg, shell, signal.SIGTERM)
        for pid, _ in processes:
            if not (group and table[pid][1] == shell):
                self.signal(self.system.kill, pid, signal.SIGTERM)
        entry['stop'] = dict(at=now, processes=processes, group=shell if group else None, killed=None)

    def finish(self, key, entry, table, children, now):
        stop = entry['stop']
        alive = self.living(table, children, [list(each) for each in stop['processes']])
        if stop['group'] is not None and any(table[pid][1] == stop['group'] for pid, _ in alive):
            for pid, (_, group, zombie, _) in table.items():
                if group == stop['group'] and not zombie and pid not in [p for p, _ in alive]:
                    start = self.system.start(pid)
                    if start:
                        alive.append([pid, start])
        unread = [[pid, start] for pid, start in stop['processes'] if self.check(table, pid, start) is None]
        if not alive and not unread:
            del self.entries[key]
            self.windows.pop(key, None)
            return
        stop['processes'] = alive + unread
        if stop['killed'] is None:
            if now >= stop['at'] + KILL_AFTER_SECONDS:
                for pid, _ in alive:
                    self.signal(self.system.kill, pid, signal.SIGKILL)
                stop['killed'] = now
        elif now >= stop['killed'] + SURVIVE_SECONDS:
            entry['survivors'] = [pid for pid, _ in stop['processes']]


class Driver:

    def __init__(self, resident, system, *, route, waiter_ready, home):
        self.resident = resident
        self.engine = resident.engine
        self.system = system
        self.route, self.waiter_ready, self.home = route, waiter_ready, home
        self.watch = Watch(system, self.engine.s.setdefault('idle_commands', {}), self.lane_of,
                           clock=self.engine.clock)
        self.task = None
        self.last = None

    def step(self):
        for runtime in RUNTIMES:
            if self.disabled(runtime):
                self.watch.disable(runtime)
        try:
            if self.watch.act():
                self.engine.registry.save()
                self.engine.fault('command watch', 'read')
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.engine.fault('command watch', 'read', f'{type(error).__name__}: {error}')
        now = time.monotonic()
        if (self.task is None or self.task.done()) and (self.last is None or now - self.last >= READ_SECONDS):
            self.last = now
            self.task = self.resident.spawn('read_commands', self.read_once())

    def disabled(self, runtime='claude'):
        forms = self.engine.s.get(FORMS_RECORD[runtime])
        return bool(forms and not forms.get('passed'))

    def agents(self):
        return {key: (s['pid'], s['start'], s['runtime']) for key, s in self.engine.s['sessions'].items()
                if s.get('runtime') in RUNTIMES and not self.disabled(s['runtime'])
                and s.get('identity') == 'confirmed'
                and s.get('liveness') != 'closed' and s.get('pid') and s.get('start')}

    async def read_once(self):
        try:
            for runtime in RUNTIMES:
                if self.disabled(runtime):
                    self.watch.disable(runtime)
            readings = await asyncio.to_thread(read, self.system, self.agents())
            readings = [each for each in readings if not self.disabled(each.get('runtime', 'claude'))]
            self.watch.observe(readings)
            self.watch.act(survivors=True)
            await self.tell()
            self.engine.fault('command watch', 'read')
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            self.engine.fault('command watch', 'read', f'{type(error).__name__}: {error}')
            self.resident.serve_error(f'command watch: {type(error).__name__}: {error}')
        self.engine.registry.save()

    def hosted_harness(self, session):
        hosted = self.resident.hosted
        runtime = hosted and hosted.service.runtimes.get(session.get('hosted'))
        return (runtime.agent.start.get('harness') or {}) if runtime else {}

    def lane_of(self, key):
        session = self.engine.s['sessions'].get(key) or {}
        work = self.engine.s['work'].get(session.get('worker'))
        if work and (work.get('role') in ('writer', 'reviewer') or work.get('lane')):
            return {field: work.get(field) for field in ('name', 'lane', 'role', 'origin', 'repository')}
        harness = self.hosted_harness(session) if session.get('hosted') else {}
        if harness.get('role') in ('writer', 'reviewer'):
            return dict(name=harness.get('name'), lane=harness.get('lane'), role=harness['role'], origin=None,
                        repository=harness.get('repository'))
        return None

    def main_session(self, key):
        session = self.engine.s['sessions'].get(key)
        return bool(session and session.get('identity') == 'confirmed' and session.get('liveness') != 'closed'
                    and not session.get('worker')
                    and (not session.get('hosted') or self.hosted_harness(session).get('role') in (None, 'main')))

    def mains(self, lane):
        origin = lane.get('origin') or next(
            (w.get('origin') for w in self.engine.s['work'].values()
             if w.get('kind') == 'lane' and w.get('lane') == lane.get('lane') and w.get('origin')), None)
        found = [key for key in self.engine.reached(origin) if self.main_session(key)] if origin else []
        if not found and lane.get('repository'):
            repository = self.home(lane['repository'])
            found = [key for key, session in self.engine.s['sessions'].items()
                     if self.main_session(key) and session.get('repository')
                     and self.home(session['repository']) == repository]
        found.sort(key=lambda key: self.engine.s['sessions'][key].get('registered_at', 0))
        return found[-1:]

    def text(self, entry):
        minutes = int((self.engine.clock() - entry['since']) // 60)
        processes = ', '.join(f'{name} {pid}' for pid, _, name in entry['processes'])
        what = 'no new process' if entry.get('runtime') == 'codex' else 'no new output'
        seen = f'has been idle for {minutes} min (under 1 s of processor time, {what})'
        if entry.get('loop'):
            seen = (f'has been polling in a while or until loop for {minutes} min with no new output (a loop '
                    'this quiet may be waiting for what will not come)')
        data = f'\nCommand: `{entry["command"]}`\nProcesses: {processes}'
        lane = entry['lane']
        if lane is None:
            return ('[agent-harness] A Bash command of yours ' + seen + ', so judge whether to stop it, to let it '
                    'wait, or to take it to the main session.' + data)
        when = time.strftime('%H:%M:%S', time.localtime(entry['deadline']))
        who = ' '.join(str(each) for each in (lane.get('role'), lane.get('name')) if each)
        return (f'[agent-harness] A command of lane worker {who} of lane {lane.get("lane")} ' + seen
                + f', and the harness stops it at {when} unless it has ended by then, as the worker reads no '
                'message while it waits.' + data)

    async def deliver(self, key, text):
        session = self.engine.s['sessions'].get(key)
        if not session or session.get('liveness') == 'closed':
            return False
        if self.route(session) == 'waiter' and not self.waiter_ready(key):
            return False
        work = self.engine.s['work'].get(session.get('worker'), {})
        return await self.resident.send_one(dict(session, key=key), dict(work), text, while_working=True)

    async def tell(self):
        for key, entry in list(self.watch.entries.items()):
            if entry['told'] or entry['stop'] is not None:
                continue
            targets = self.mains(entry['lane']) if entry['lane'] is not None else [entry['session']]
            for target in targets:
                sent = await self.deliver(target, self.text(entry))
                if sent and self.watch.entries.get(key) is entry:
                    entry['told'] = True
