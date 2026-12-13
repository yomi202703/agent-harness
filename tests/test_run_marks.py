"""Which processes a sweep ends, and how (docs/specs/test-leftover.md Scope 1; f-ah-20261211-023547).

The sweeps over real processes here read a variable of their own, so that no other run on the machine,
which sweeps what runs that are over left, takes part."""
import contextlib
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import threading
import time
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import process_reader
import run_marks

NOBODY = 10 ** 7


class Machine:
    """A stand-in for the interface that reads processes; a signal it is sent ends the process."""

    def __init__(self, processes):
        self.held = {process.pid: process for process in processes}
        self.signalled = []
        self.ignores_term = set()

    def all(self):
        return list(self.held.values())

    def read(self, pid):
        return self.held.get(pid)

    def send(self, pid, number):
        self.signalled.append((pid, number))
        if number == signal.SIGKILL or pid not in self.ignores_term:
            del self.held[pid]


def a_world(seed):
    """Processes, and the pids of those a sweep of owners that are over is to end, known from how each
    was made."""
    chance = random.Random(seed)
    pids = iter(chance.sample(range(100, 100_000), 200))
    processes, owners = [], []
    for _ in range(chance.randint(2, 6)):
        pid, start = next(pids), float(chance.randint(1, 1000))
        state = chance.choice(('alive', 'over', 'pid taken again', 'start not read'))
        if state != 'over':
            processes.append(process_reader.Process(
                pid, {'alive': start, 'pid taken again': start + chance.choice((0.000001, 5.0)),
                      'start not read': None}[state], None, chance.random() < 0.8))
        owners.append((f'{pid}:{start!r}:{uuid.UUID(int=chance.getrandbits(128)).hex}', state in ('over', 'pid taken again')))
    ended = set()
    for _ in range(chance.randint(0, 25)):
        pid = next(pids)
        named = chance.sample(owners, chance.choice((0, 1, 1, 2, min(3, len(owners)))))
        readable = chance.random() < 0.8
        mark = run_marks.SEPARATOR.join(value for value, _ in named) or None
        command = ('python3', '-c', mark or '') if chance.random() < 0.5 else ('python3',)
        if chance.random() < 0.25:
            # The mark's text in the command line only, and in the environment nothing that names an owner.
            mark, command = chance.choice((None, 'junk', 'a:b:c', '12:1.0', '12:1.0:')), ('echo', mark or '')
            named = []
        processes.append(process_reader.Process(pid, float(chance.randint(1, 1000)), mark, readable,
                                                command=command, cwd='/', parent=1))
        if readable and any(is_over for _, is_over in named):
            ended.add(pid)
    return processes, ended


def test_a_sweep_ends_exactly_the_processes_whose_environment_names_an_owner_that_is_over():
    chosen_in_all = 0
    for seed in range(600):
        processes, expected = a_world(seed)
        machine = Machine(processes)
        machine.ignores_term = {process.pid for process in processes if process.pid % 3 == 0}
        outcome = run_marks.sweep(run_marks.of_owners_over, machine, own=NOBODY, send=machine.send,
                                  term_seconds=0, kill_seconds=0, lock=contextlib.nullcontext)
        assert {pid for pid, _ in machine.signalled} == expected, seed
        assert {process.pid for process in outcome.ended} == expected, seed
        assert outcome.stuck == [], seed
        assert {process.pid for process in outcome.unread} == \
            {process.pid for process in processes if not process.readable}, seed
        for pid in expected:
            sent = [number for each, number in machine.signalled if each == pid]
            assert sent == ([signal.SIGTERM, signal.SIGKILL] if pid % 3 == 0 else [signal.SIGTERM]), seed
        chosen_in_all += len(expected)
    assert chosen_in_all > 1000, 'the worlds made held too little to sweep'


def test_a_process_is_of_an_owner_only_by_its_whole_value_and_an_owner_started_under_another_keeps_both():
    outer, inner = '10:1.5:aaaa', '11:2.5:bbbb'
    both = run_marks.added(run_marks.added(None, outer), inner)
    assert run_marks.values(both) == [outer, inner]
    holder = process_reader.Process(5, 1.0, both, True)
    assert run_marks.of_owner(outer)(holder, None) and run_marks.of_owner(inner)(holder, None)
    for near in (outer[:-1], outer + 'a', '10:1.5'):
        assert not run_marks.of_owner(near)(holder, None)
    assert not run_marks.of_owner(outer)(holder._replace(readable=False), None)


def test_a_sweep_leaves_itself_and_the_processes_above_it():
    over = '99:1.0:gone'
    chain = [process_reader.Process(pid, 1.0, over, True, parent=parent)
             for pid, parent in ((50, 40), (40, 30), (30, 1), (20, 1))]
    machine = Machine(chain)
    run_marks.sweep(run_marks.of_owners_over, machine, own=50, send=machine.send, term_seconds=0,
                    kill_seconds=0, lock=contextlib.nullcontext)
    assert sorted(machine.held) == [30, 40, 50]


@pytest.fixture
def real():
    """Real processes marked in a variable only this test's sweeps read, ended again after it."""
    variable = f'TEST_RUN_OWNERS_{uuid.uuid4().hex}'
    reader = process_reader.Processes(variable)
    started = []

    def start(code='import time; time.sleep(120)', mark=None, *, argv=None, cwd=None, arguments=()):
        environment = dict(os.environ, **({variable: mark} if mark else {}))
        process = subprocess.Popen(argv or [sys.executable, '-c', code, *arguments], env=environment,
                                   start_new_session=True, cwd=cwd, stdout=subprocess.PIPE, text=True)
        started.append(process)
        return process

    def owner_that_is_over():
        process = start()
        value = run_marks.new_value(reader, process.pid)
        process.kill()
        process.wait()
        return value

    yield type('Real', (), dict(reader=reader, start=staticmethod(start), variable=variable,
                                over=staticmethod(owner_that_is_over)))
    for process in started:
        process.kill()
        process.wait()


def running(process):
    return process.poll() is None


def test_no_sweep_ends_what_it_must_not(real, tmp_path):
    over = real.over()
    root = tmp_path / 'root of the run that is over'
    root.mkdir()
    victim = real.start()
    reused = f'{victim.pid}:{real.reader.read(victim.pid).start - 100!r}:taken'
    other_run = real.start(mark=run_marks.new_value(real.reader))
    by_path = real.start(cwd=root, arguments=[str(root)])
    by_text = real.start(arguments=[f'{real.variable}={over}'])
    unreadable = real.start(mark=over, argv=['/bin/sleep', '120'])
    supervisor_like = real.start(arguments=['harness/supervisor/supervisor.py', 'serve'])
    ended = [real.start(mark=over), real.start(mark=reused)]

    outcome = run_marks.sweep(run_marks.of_owners_over, real.reader)

    assert sorted(p.pid for p in outcome.ended) == sorted(p.pid for p in ended)
    assert all(p.wait(timeout=5) is not None for p in ended)
    assert all(map(running, (victim, other_run, by_path, by_text, unreadable, supervisor_like)))
    if real.reader.read(unreadable.pid).readable:
        pytest.skip('this system lets the environment of /bin/sleep be read')
    assert unreadable.pid in {p.pid for p in outcome.unread}


STUBBORN = 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print("ready", flush=True); time.sleep(120)'
FERTILE = '''
import signal, subprocess, sys, time
def breed(*_):
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], start_new_session=True,
                             stdout=subprocess.DEVNULL)
    print(child.pid, flush=True)
    time.sleep(0.3)
    sys.exit(0)
signal.signal(signal.SIGTERM, breed)
print("ready", flush=True)
time.sleep(120)
'''


def test_two_sweeps_together_end_a_stubborn_process_and_a_late_child_and_signal_each_once(real):
    over = real.over()
    stubborn, fertile = real.start(STUBBORN, over), real.start(FERTILE, over)
    assert stubborn.stdout.readline() == fertile.stdout.readline() == 'ready\n'
    sent, reports = [], []

    def send(pid, number):
        sent.append((pid, number))
        os.kill(pid, number)

    def sweep():
        reports.append(run_marks.sweep(run_marks.of_owners_over, real.reader, send=send, term_seconds=2))

    sweeps = [threading.Thread(target=sweep) for _ in range(2)]
    for each in sweeps:
        each.start()
    for each in sweeps:
        each.join(60)

    child = int(fertile.stdout.readline())
    assert stubborn.wait(timeout=5) is not None and fertile.wait(timeout=5) is not None
    assert real.reader.read(child) is None or real.reader.read(child).zombie
    assert sorted(sent) == sorted([(stubborn.pid, signal.SIGTERM), (fertile.pid, signal.SIGTERM),
                                   (stubborn.pid, signal.SIGKILL), (child, signal.SIGKILL)])
    assert sorted(len(report.ended) for report in reports) == [0, 3]
    assert all(report.stuck == [] for report in reports)


def test_a_process_that_cannot_be_ended_is_reported_and_not_counted_as_ended():
    over = '99:1.0:gone'
    machine = Machine([process_reader.Process(7, 1.0, over, True, command=('held',), parent=1)])

    def refuse(pid, number):
        raise PermissionError

    outcome = run_marks.sweep(run_marks.of_owners_over, machine, own=NOBODY, send=refuse, term_seconds=0,
                              kill_seconds=0, lock=contextlib.nullcontext)
    assert outcome.ended == [] and [p.pid for p in outcome.stuck] == [7]
    assert run_marks.report_lines(outcome, [])[0].startswith('  could not be ended: pid 7: held')


def test_the_lock_of_a_sweep_writes_nothing_and_a_second_one_waits_for_the_first():
    order = []

    def second():
        with run_marks.one_sweep_at_a_time():
            order.append('second')

    with run_marks.one_sweep_at_a_time():
        waiting = threading.Thread(target=second)
        waiting.start()
        time.sleep(0.3)
        order.append('first')
    waiting.join(30)
    assert order == ['first', 'second']


def test_what_is_named_of_the_unread_is_left_by_the_run_and_never_chooses_what_ends(tmp_path):
    base = process_reader.Process(1000, 50.0, None, False, cwd=str(tmp_path), parent=1, group=3)
    named = run_marks.left_unread(
        [base, base._replace(pid=2, start=10.0), base._replace(pid=3, parent=77), base._replace(pid=4, cwd='/'),
         base._replace(pid=5, parent=77, cwd='/', group=9), base._replace(pid=6, zombie=True)],
        since=20.0, under=[tmp_path], group=9)
    assert [p.pid for p in named] == [1000, 5]


class Command:
    """A stand-in for the process of a runner's command."""

    def __init__(self, ended):
        self.pid, self.ended = 77, ended

    def poll(self):
        return 0 if self.ended else None


def test_a_runner_sweeps_only_the_mark_it_gave_and_never_that_of_an_owner_above_it(monkeypatch, tmp_path):
    swept, told = [], []
    monkeypatch.setattr(run_marks, 'sweep', lambda select, **options:
                        swept.append(select) or run_marks.Outcome([], [], []))
    monkeypatch.setattr(run_marks, 'tell_main', lambda *arguments: told.append(arguments))
    above = f'{os.getppid()}:1.0:above'
    for env in (None, {}, {run_marks.MARK: above}, {run_marks.MARK: 'junk'}):
        assert run_marks.after_command(env, repository=tmp_path, runner='r', cwd=tmp_path) is None
    assert swept == []

    mine = f'{os.getpid()}:1.0:mine'
    run_marks.after_command({run_marks.MARK: run_marks.added(above, mine)}, repository=tmp_path, runner='r',
                            cwd=tmp_path)
    [select] = swept
    assert select(process_reader.Process(5, 1.0, mine, True), None)
    assert not select(process_reader.Process(6, 1.0, above, True), None)
    assert told == [], 'nothing was found, so nothing is told'


@pytest.mark.parametrize('ended', (True, False))
def test_a_runner_names_what_a_command_that_ended_left_before_it_ends_the_group_and_stops_a_running_one_first(
        monkeypatch, ended):
    order = []
    monkeypatch.setattr(run_marks, 'after_command', lambda env, **told: order.append(('sweep', told['group'])))
    run_marks.end_command({}, Command(ended), lambda: order.append('group'))
    assert order == ([('sweep', 77), 'group'] if ended else ['group', ('sweep', 77)])


@pytest.mark.parametrize('change', ('gone', 'pid taken again', 'mark gone', 'environment no longer read', 'zombie'))
def test_a_process_that_is_no_longer_what_was_listed_is_not_signalled(change):
    listed = process_reader.Process(7, 1.0, '99:1.0:gone', True, parent=1)
    now = {'gone': None, 'pid taken again': listed._replace(start=2.0, mark=None),
           'mark gone': listed._replace(mark=None), 'environment no longer read': listed._replace(readable=False),
           'zombie': listed._replace(zombie=True)}[change]

    class Changed(Machine):
        def read(self, pid):
            return now if pid == 7 else None

    machine, sent = Changed([listed]), []
    run_marks.sweep(run_marks.of_owners_over, machine, own=NOBODY, send=lambda *a: sent.append(a),
                    term_seconds=0, kill_seconds=0, lock=contextlib.nullcontext)
    assert sent == []


def test_a_sweep_spares_the_process_that_runs_it_without_being_told_which_that_is():
    over = '99:1.0:gone'
    machine = Machine([process_reader.Process(os.getpid(), 1.0, over, True, parent=1),
                       process_reader.Process(NOBODY, 1.0, over, True, parent=1)])
    run_marks.sweep(run_marks.of_owners_over, machine, send=machine.send, term_seconds=0, kill_seconds=0,
                    lock=contextlib.nullcontext)
    assert sorted(machine.held) == [os.getpid()]


def test_a_command_is_marked_with_this_process_as_one_more_owner(monkeypatch, capsys):
    monkeypatch.setattr(run_marks, 'new_value', lambda: 'mine')
    env = run_marks.mark_command({'PATH': 'p', run_marks.MARK: 'above'})
    assert env == {'PATH': 'p', run_marks.MARK: f'above{run_marks.SEPARATOR}mine'}

    def unreadable():
        raise OSError('no reader')

    monkeypatch.setattr(run_marks, 'new_value', unreadable)
    assert run_marks.mark_command({'PATH': 'p'}) == {'PATH': 'p'}
    assert 'was not marked' in capsys.readouterr().err


def test_a_sweep_that_fails_does_not_reach_the_check_and_is_said(monkeypatch, capsys, tmp_path):
    def broken(select, **options):
        raise OSError('the processes could not be listed')

    env = {run_marks.MARK: f'{os.getpid()}:1.0:mine'}
    monkeypatch.setattr(run_marks, 'sweep', broken)
    assert run_marks.after_command(env, repository=tmp_path, runner='r', cwd=tmp_path) is None
    assert 'were not swept' in capsys.readouterr().err

    found = run_marks.Outcome([process_reader.Process(5, 1.0, None, True, command=('left',))], [], [])
    told = []
    monkeypatch.setattr(run_marks, 'sweep', lambda select, **options: found)
    monkeypatch.setattr(run_marks, 'tell_main', lambda *arguments: told.append(arguments))
    assert run_marks.after_command(env, repository=tmp_path, runner='r', cwd=tmp_path) == found
    [(repository, text, session)] = told
    assert repository == str(tmp_path) and 'ended: pid 5: left' in text and session is None


def test_a_process_is_given_its_time_to_end_before_it_is_killed():
    class Slow(Machine):
        """A process that is gone only some looks after it was told to end."""
        looks = None

        def send(self, pid, number):
            self.signalled.append((pid, number))
            self.looks = 4

        def read(self, pid):
            if self.looks is not None:
                self.looks -= 1
                if self.looks < 0:
                    self.held.pop(pid, None)
            return self.held.get(pid)

        def all(self):
            return [process for process in list(self.held.values()) if self.read(process.pid)]

    machine = Slow([process_reader.Process(7, 1.0, '99:1.0:gone', True, parent=1)])
    outcome = run_marks.sweep(run_marks.of_owners_over, machine, own=NOBODY, send=machine.send,
                              term_seconds=5, kill_seconds=5, lock=contextlib.nullcontext)
    assert machine.signalled == [(7, signal.SIGTERM)] and [p.pid for p in outcome.ended] == [7]
