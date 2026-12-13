"""docs/specs/stuck-cmd.md item 4: which Bash command of a Claude Code agent is
judged idle, who is told, and which one is stopped."""
import asyncio
from pathlib import Path
import random
import signal
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'harness/supervisor'))
from harness.supervisor import command_watch as W
from harness.supervisor import supervisor as S
import models_job

AGENT, SHELL, CHILD, GRANDCHILD = 100, 200, 201, 202
KEY = 'claude:one'
LANE = dict(name='w-1', lane='abc-1', role='writer', origin='claude:main', repository='/repo')
OUTPUT = '/private/tmp/claude-501/project/session/tasks/b1.output'
SECOND = 1_000_000_000


class Machine:
    """One agent's `claude` with one Bash command three processes deep; the
    grandchild leads a process group of its own."""

    def __init__(self):
        self.processes = {}
        self.add(AGENT, 1, AGENT, 'claude', ['claude'])
        self.add(SHELL, AGENT, SHELL, 'zsh', ['/bin/zsh', '-c', "source /home/.claude/shell-snapshots/s.sh 2>/dev/null"
                                                              " || true && eval 'sleep 9 | cat' < /dev/null"])
        self.add(CHILD, SHELL, SHELL, 'python', ['python'])
        self.add(GRANDCHILD, CHILD, GRANDCHILD, 'cat', ['cat'])
        self.output, self.written = OUTPUT, 0
        self.signals, self.lines = [], []
        self.ignores_term, self.unkillable = set(), set()

    def add(self, pid, parent, group, name, argv, start=None):
        self.processes[pid] = dict(parent=parent, group=group, name=name, argv=argv, start=start or f'{pid}.1',
                                   used=0, zombie=False, readable=True)

    def table(self):
        return {pid: (p['parent'], p['group'], p['zombie'], p['name']) for pid, p in self.processes.items()}

    def seen(self, pid):
        found = self.processes.get(pid)
        return found if found and found['readable'] else None

    def start(self, pid):
        return self.seen(pid) and self.seen(pid)['start']

    def arguments(self, pid):
        return self.seen(pid) and self.seen(pid)['argv']

    def processor_time(self, pid):
        return self.seen(pid) and self.seen(pid)['used'] if self.seen(pid) else None

    def standard_output(self, pid):
        return self.output

    def size(self, path):
        return self.written

    def append(self, path, text):
        self.lines.append((path, text))

    def kill(self, pid, number):
        self.signals.append(('kill', pid, number))
        self.deliver(pid, number)

    def killpg(self, group, number):
        self.signals.append(('killpg', group, number))
        for pid in [pid for pid, p in self.processes.items() if p['group'] == group]:
            self.deliver(pid, number)

    def deliver(self, pid, number):
        if pid not in self.processes or pid in self.unkillable:
            return
        if number == signal.SIGTERM and pid in self.ignores_term:
            return
        del self.processes[pid]


class World:
    def __init__(self, lane=None):
        self.machine = Machine()
        self.wall, self.mono = 1_000_000.0, 500.0
        self.entries = {}
        self.lane = lane
        self.watch = self.new_watch()

    def new_watch(self):
        return W.Watch(self.machine, self.entries, lambda key: self.lane,
                       clock=lambda: self.wall, monotonic=lambda: self.mono, environ={})

    def restart(self):
        self.watch = self.new_watch()

    def pass_time(self, seconds):
        self.wall += seconds
        self.mono += seconds

    def read(self):
        self.watch.observe(W.read(self.machine, {KEY: (AGENT, f'{AGENT}.1')}))
        self.watch.act(survivors=True)

    def run(self, seconds, step=30):
        for _ in range(int(seconds // step)):
            self.pass_time(step)
            self.read()

    def noticed(self):
        return list(self.entries.values())


def test_a_command_is_idle_after_10_minutes_of_readings_and_not_before():
    world = World()
    world.read()
    world.run(570)
    assert not world.noticed()
    world.run(30)
    [entry] = world.noticed()
    assert entry['session'] == KEY and entry['command'] == 'sleep 9 | cat'
    assert sorted(name for _, _, name in entry['processes']) == ['cat', 'python', 'zsh']
    assert entry['deadline'] is None and world.wall - entry['since'] == 600


@pytest.mark.parametrize('used, idle', [(SECOND - 3, True), (SECOND, False), (SECOND + 3, False)])
def test_processor_time_is_taken_together_over_the_processes(used, idle):
    world = World()
    world.read()
    world.run(300)
    for pid in (SHELL, CHILD, GRANDCHILD):
        world.machine.processes[pid]['used'] += used // 3
    world.machine.processes[SHELL]['used'] += used - 3 * (used // 3)
    world.run(300)
    assert bool(world.noticed()) is idle


def reused_pid(machine):
    machine.processes[CHILD]['start'] = f'{CHILD}.2'


def unreadable_process(machine):
    machine.processes[CHILD]['readable'] = False


def growing_output(machine):
    machine.written += 1


@pytest.mark.parametrize('change', [reused_pid, unreadable_process, growing_output])
def test_a_change_within_the_10_minutes_starts_them_again(change):
    world = World()
    world.read()
    world.run(270)
    change(world.machine)
    world.run(30)
    world.machine.processes[CHILD]['readable'] = True
    world.run(300)
    assert not world.noticed()
    world.run(360)
    assert world.noticed()


def test_a_process_that_cannot_be_read_is_no_evidence_of_idleness():
    world = World()
    world.machine.processes[CHILD]['readable'] = False
    world.read()
    world.run(1800)
    assert not world.noticed()


def test_a_zombie_is_no_live_process():
    world = World()
    world.machine.add(203, SHELL, SHELL, 'gone', None)
    world.machine.processes[203].update(zombie=True, readable=False)
    world.read()
    world.run(600)
    [entry] = world.noticed()
    assert 203 not in [pid for pid, _, _ in entry['processes']]


@pytest.mark.parametrize('gap, idle_at_600', [(60, True), (61, False)])
def test_a_gap_over_60_seconds_between_readings_starts_the_10_minutes_again(gap, idle_at_600):
    world = World()
    world.read()
    world.run(300)
    world.pass_time(gap)
    world.read()
    world.run(300 - gap // 30 * 30)
    assert bool(world.noticed()) is idle_at_600


def test_a_restart_of_the_supervisor_within_the_10_minutes_starts_them_again():
    world = World(lane=LANE)
    world.read()
    world.run(300)
    world.restart()
    world.run(600)
    assert not world.noticed()
    world.run(30)
    assert world.noticed()


def test_a_restart_within_the_5_minutes_keeps_the_notice_time_and_the_deadline():
    world = World(lane=LANE)
    world.read()
    world.run(600)
    [entry] = world.noticed()
    noticed, deadline = entry['noticed'], entry['deadline']
    assert deadline == noticed + 300
    world.run(120)
    world.restart()
    world.run(150)
    assert world.machine.signals == []
    assert (entry['noticed'], entry['deadline']) == (noticed, deadline)
    world.run(30)
    assert ('killpg', SHELL, signal.SIGTERM) in world.machine.signals


def test_only_a_lane_workers_command_is_stopped():
    other = World()
    other.read()
    other.run(3600)
    assert other.noticed() and other.machine.signals == []


def test_stopping_writes_the_line_then_terms_the_group_and_what_left_it_and_kills_after_5_seconds():
    world = World(lane=LANE)
    machine = world.machine
    machine.ignores_term = {CHILD, GRANDCHILD}
    world.read()
    world.run(600)
    world.run(270)
    assert machine.signals == [] and machine.lines == []
    world.run(30)
    [(path, line)] = machine.lines
    assert path == OUTPUT and 'harness stopped this command' in line and '15 min' in line
    assert machine.signals == [('killpg', SHELL, signal.SIGTERM), ('kill', GRANDCHILD, signal.SIGTERM)]
    world.pass_time(4)
    world.watch.act()
    assert len(machine.signals) == 2
    world.pass_time(1)
    world.watch.act()
    assert machine.signals[2:] == [('kill', CHILD, signal.SIGKILL), ('kill', GRANDCHILD, signal.SIGKILL)]
    world.pass_time(1)
    world.watch.act()
    assert not world.noticed() and set(machine.processes) == {AGENT}


def test_a_process_that_outlives_sigkill_stays_shown():
    world = World(lane=LANE)
    world.machine.unkillable = {GRANDCHILD}
    world.read()
    world.run(900)
    for _ in range(3):
        world.pass_time(5)
        world.watch.act()
    [entry] = world.noticed()
    assert entry['survivors'] == [GRANDCHILD]
    assert world.watch.act() is False


def test_a_pid_taken_by_another_process_gets_no_signal():
    world = World(lane=LANE)
    world.read()
    world.run(600)
    world.run(270)
    for pid in (CHILD, GRANDCHILD):
        world.machine.processes[pid].update(start=f'{pid}.9', parent=1, group=pid)
    world.run(30)
    assert [target for _, target, _ in world.machine.signals] == [SHELL]
    assert CHILD in world.machine.processes


def expected_stop(steps, lane):
    """The reading at which the command is stopped, told from the readings alone."""
    taken, deadline = [], None
    for index, step in enumerate(steps):
        if step['ended']:
            return None
        if step['restart']:
            taken = []
        if deadline is not None and step['time'] >= deadline:
            return index
        taken.append(step)
        # The latest reading 10 minutes or more back opens the 10 minutes.
        opening = [n for n, each in enumerate(taken) if each['time'] <= step['time'] - 600]
        if not opening or deadline is not None:
            continue
        span = taken[opening[-1]:]
        idle = (all(later['time'] - earlier['time'] <= 60 and later['processes'] == earlier['processes']
                    and later['size'] == earlier['size'] for earlier, later in zip(span, span[1:]))
                and all(each['readable'] for each in span)
                and span[-1]['used'] - span[0]['used'] < SECOND)
        if idle and lane:
            deadline = step['time'] + 300
    return None


def sequence(seed):
    choose = random.Random(seed)
    calm = choose.choice([.97, .99, 1.0])
    time_, used, size, generation, steps = 0, 0, 0, 1, []

    def rare():
        return choose.random() > calm

    for _ in range(80):
        time_ += 30 if not rare() else choose.choice([45, 60, 61, 90])
        used += choose.choice([0, 0, 0, 1000]) if not rare() else choose.choice([SECOND // 2, SECOND, 2 * SECOND])
        size += 1 if rare() else 0
        generation += 1 if rare() else 0
        steps.append(dict(time=time_, used=used, size=size, processes=generation, readable=not rare(),
                          restart=rare(), ended=False))
    if choose.random() < .25:
        end = choose.randrange(10, 80)
        for step in steps[end:]:
            step['ended'] = True
    return steps


@pytest.mark.parametrize('seed', range(300))
def test_over_generated_readings_exactly_the_lane_commands_idle_10_then_alive_5_minutes_are_stopped(seed):
    steps, lane = sequence(seed), seed % 3 != 0
    world = World(lane=LANE if lane else None)
    machine = world.machine
    at, stopped = 0, None
    for index, step in enumerate(steps):
        world.pass_time(step['time'] - at)
        at = step['time']
        if step['ended']:
            for pid in (SHELL, CHILD, GRANDCHILD):
                machine.processes.pop(pid, None)
        elif stopped is None:
            machine.processes[SHELL]['used'] = step['used']
            machine.processes[CHILD].update(start=f'{CHILD}.{step["processes"]}', readable=step['readable'])
            machine.written = step['size']
        if step['restart']:
            world.restart()
        # The deadline is met by a pass of the loop, before the reading of that time.
        world.watch.act()
        if machine.signals and stopped is None:
            stopped = index
        world.read()
        if machine.signals and stopped is None:
            stopped = index
    assert stopped == expected_stop(steps, lane)


def resident_over(tmp_path, sessions, works=()):
    engine = S.Supervisor(tmp_path / 'state', clock=lambda: 1_000_000.0, processes=lambda: {})
    for key, fields in sessions.items():
        engine.s['sessions'][key] = dict(dict(key=key, runtime='claude', identity='confirmed', liveness='open',
                                              repository='/repo'), **fields)
    for work in works:
        engine.s['work'][work['id']] = work
    sent = []

    async def send_one(session, work, text, while_working=False):
        sent.append((session['key'], text, while_working))
        return True

    resident = types.SimpleNamespace(engine=engine, hosted=None, send_one=send_one, serve_error=sent.append)
    return resident, sent


def driver(resident, system, route='herdr'):
    return W.Driver(resident, system, route=lambda session: route, waiter_ready=lambda key: True,
                    home=lambda path: path)


def noticed(session, lane):
    return dict(session=session, pid=SHELL, start=f'{SHELL}.1', command='cat pipe',
                processes=[[SHELL, f'{SHELL}.1', 'zsh']],
                since=999_400.0, deadline=1_000_300.0 if lane else None, lane=lane, told=False, stop=None,
                survivors=[])


def test_a_lane_workers_command_is_told_to_the_main_session_and_any_other_to_its_own_agent_once(tmp_path):
    lane = dict(LANE, origin='claude:main')
    resident, sent = resident_over(tmp_path, {'claude:main': {}, 'claude:later': dict(registered_at=9),
                                              'claude:worker': dict(worker='w'), 'claude:inv': dict(worker='i')},
                                   [dict(id='w', kind='worker', role='writer', lane='abc-1')])
    watching = driver(resident, Machine())
    watching.watch.entries['a'] = noticed('claude:worker', lane)
    watching.watch.entries['b'] = noticed('claude:inv', None)
    asyncio.run(watching.tell())
    asyncio.run(watching.tell())
    assert [(key, working) for key, _, working in sent] == [('claude:main', True), ('claude:inv', True)]
    assert 'writer w-1 of lane abc-1' in sent[0][1] and 'cat pipe' in sent[0][1]
    assert 'stop it, to let it wait, or to take it to the main session' in sent[1][1]
    resident.engine.close()


def test_a_lane_that_names_no_main_session_is_told_to_the_latest_of_its_repository(tmp_path):
    resident, sent = resident_over(tmp_path, {'claude:first': dict(registered_at=1),
                                              'claude:last': dict(registered_at=2),
                                              'claude:other': dict(registered_at=3, repository='/elsewhere')})
    watching = driver(resident, Machine())
    watching.watch.entries['a'] = noticed('claude:worker', dict(LANE, origin=None))
    asyncio.run(watching.tell())
    assert [key for key, _, _ in sent] == ['claude:last']
    resident.engine.close()


FORMS_STAND_IN = """
import os, shlex, subprocess, sys
form, command = sys.argv[1], sys.argv[2]
root = os.getcwd()
folder = os.path.join(root, 'shell-snapshots' if form != 'no snapshot' else 'snapshots')
output = os.path.join(root, 'tasks' if form != 'no tasks' else 'logs')
os.makedirs(folder)
os.makedirs(output)
open(os.path.join(folder, 's.sh'), 'w').close()
script = 'source ' + shlex.quote(os.path.join(folder, 's.sh')) + ' && eval ' + shlex.quote(command) + '; true'
with open(os.path.join(output, 'b1.output'), 'w') as stream:
    subprocess.run(['/bin/zsh', '-c', script], stdout=stream, stderr=stream)
"""


@pytest.mark.skipif(sys.platform != 'darwin', reason='the watch reads commands on macOS alone')
@pytest.mark.parametrize('form, passed', [('both', True), ('no snapshot', False), ('no tasks', False)])
def test_a_new_version_whose_commands_look_different_has_none_judged_and_tells_the_main_session(
        tmp_path, monkeypatch, form, passed):
    monkeypatch.setattr(W, 'FORMS_SECONDS', 2)
    stand_in = tmp_path / 'stand_in.py'
    stand_in.write_text(FORMS_STAND_IN)
    checkout = tmp_path / 'checkout'
    checkout.mkdir()
    resident, sent = resident_over(tmp_path, {'claude:main': dict(repository=str(checkout))})
    job = models_job.Job(resident, dict(claude_forms=[sys.executable, str(stand_in), form, '{command}']),
                         checkout=checkout)

    async def check():
        await job.check_forms('9.9.9')
        await job.flush()

    asyncio.run(check())
    assert resident.engine.s['command_forms']['passed'] is passed
    assert [key for key, _, _ in sent] == ([] if passed else ['claude:main'])
    watching = driver(resident, Machine())
    watching.watch.entries['a'] = noticed('claude:inv', None)
    asyncio.run(watching.read_once())
    assert bool(watching.watch.entries) is passed
    resident.engine.close()
