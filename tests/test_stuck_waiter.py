"""docs/specs/stuck-cmd.md item 1: the Stop waiter returns at once under a
`claude` in print mode, which a waiter still running keeps from ending."""
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S

WAITER = ROOT / 'harness/hooks/supervisor_waiter.py'
STAND_IN = ROOT / 'tests/stand_in_parent.py'


def under_claude(tmp_path, arguments, terminal):
    """Runs the waiter under a stand-in `claude` with these arguments, a notice
    already waiting for its session."""
    state = tmp_path / 'state'
    notice = S.addressed_path(state, S.session_key('claude', 'one'), '.notice')
    notice.parent.mkdir(parents=True, mode=0o700)
    notice.write_text('a waiting notice')
    env = dict(os.environ, AGENT_SUPERVISOR_STATE_DIR=str(state), STAND_IN_RUN=str(WAITER),
               STAND_IN_TERMINAL='1' if terminal else '0')
    env.pop('AGENT_SUPERVISOR_USAGE_READ', None)
    done = subprocess.run([sys.executable, str(STAND_IN), *arguments], input=json.dumps(dict(session_id='one')),
                          capture_output=True, text=True, env=env, timeout=30, start_new_session=True)
    return done, notice


@pytest.mark.skipif(sys.platform != 'darwin', reason='print mode is told on macOS alone')
@pytest.mark.parametrize('arguments, terminal, prints', [
    ([], False, True), (['-p', 'say ok'], True, True), (['--print', 'say ok'], True, True),
    (['--print=say ok'], True, True), (['-cp', 'say ok'], True, True), (['what does -p do'], True, False),
    (['--', '-p'], True, False), (['--permission-mode', 'plan'], True, False)])
def test_in_print_mode_alone_the_waiter_returns_at_once_and_reports_nothing(tmp_path, arguments, terminal, prints):
    done, notice = under_claude(tmp_path, arguments, terminal)
    if prints:
        assert (done.returncode, done.stdout, done.stderr) == (0, '', '')
        assert notice.read_text() == 'a waiting notice'
    else:
        assert (done.returncode, done.stderr.strip()) == (2, 'a waiting notice')
        assert not notice.exists()


def waiter_module():
    spec = importlib.util.spec_from_file_location('waiter_under_test', WAITER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def vector(seed):
    """Arguments built from parts whose meaning is known, and whether they ask for print mode."""
    choose = random.Random(seed)
    plain = ''.join(choose.sample('chv', choose.randint(0, 2)))
    prompt = choose.choice(['run mkdir -p x', 'what does --print do', 'ls --print=0', 'a -p b'])
    parts = [
        ([choose.choice(['-p', '--print', '--print=json'])], True),
        ([f'-{plain}p{choose.choice(["", "c", "n", "w"])}'], True),
        ([f'-{plain}{choose.choice("dnrw")}p'], False),
        ([f'-{plain}c'], False),
        ([prompt], False),
        ([choose.choice(['-n', '-w', '-r', '-d']), 'name'], False),
        (['--model', 'opus'], False),
        ([choose.choice(['--permission-mode', '--plugin-dir', '--print-width'])], False),
        ([f'--append-system-prompt={prompt}'], False),
    ]
    argv, asks, ended = ['claude'], False, False
    for _ in range(choose.randint(0, 7)):
        if choose.random() < .15:
            argv.append('--')
            ended = True
        words, prints = choose.choices(parts, weights=[1, 1, 2, 2, 3, 2, 2, 2, 2])[0]
        argv.extend(words)
        asks = asks or prints and not ended
    return argv, asks


def test_over_generated_arguments_print_mode_is_found_exactly():
    waiter, outcomes = waiter_module(), set()
    for seed in range(5000):
        argv, asks = vector(seed)
        assert waiter.print_arguments(argv) is asks, (seed, argv)
        outcomes.add(asks)
    assert outcomes == {True, False}
