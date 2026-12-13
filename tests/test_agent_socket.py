"""docs/specs/stuck-cmd.md item 3: an agent host takes its input through a socket,
so that no entry of its directory holds a command that reads it."""
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import eventually, serving
from test_agent_host_supervisor import kill_host, user_messages, wait_attached_again

OLD_HOST = """
import fcntl, os, sys, time
held = open(os.path.join(sys.argv[1], 'host.pid'), 'r+')
fcntl.flock(held, fcntl.LOCK_EX)
held.truncate(0)
held.write(str(os.getpid()))
held.flush()
os.mkfifo(os.path.join(sys.argv[1], 'in.fifo'), 0o600)
reader = os.open(os.path.join(sys.argv[1], 'in.fifo'), os.O_RDWR)
print('ready', flush=True)
time.sleep(600)
"""


def read_every_entry(agent):
    """`head` on each entry ends, with an error at most."""
    for entry in sorted(agent.path.iterdir()):
        subprocess.run(['head', '-c', '1', str(entry)], capture_output=True, timeout=10)


def starts(agent):
    return len([e for e in agent.read(0)[0] if e['s'] == 'start'])


def sent_and_answered(serve, vendor, agent_id, text):
    turns = serve.kinds(agent_id).count('turn_ended')
    serve.agent(agent_id, 'send_input', text=text)
    eventually(lambda: any(m['text'] == text for m in user_messages(serve, vendor)), 30)
    eventually(lambda: serve.kinds(agent_id).count('turn_ended') > turns, 30)


@pytest.mark.parametrize('vendor', ['claude', 'codex'])
def test_no_entry_of_an_agents_directory_holds_a_reader_and_its_input_stays_open(tmp_path, vendor):
    deep = tmp_path / ('long-' * 16)
    deep.mkdir()
    with serving(deep) as serve:
        agent_id = serve.start_agent(vendor, role='worker')
        agent = serve.directory_of(agent_id)
        assert len(os.fsencode(agent.file('in.sock'))) > 104
        read_every_entry(agent)
        sent_and_answered(serve, vendor, agent_id, 'before the restart')
        serve.kill()
        serve.start()
        eventually(lambda: serve.listing(agent_id)['status'] == 'attached', 40)
        sent_and_answered(serve, vendor, agent_id, 'after the restart')
        assert starts(agent) == 1
        read_every_entry(agent)
        before = starts(agent)
        kill_host(agent)
        wait_attached_again(serve, agent_id, before)
        sent_and_answered(serve, vendor, agent_id, 'after the resume')
        read_every_entry(agent)
        serve.call('agent_close', id=agent_id)
        eventually(lambda: not agent.host_alive(), 30)
        read_every_entry(agent)


def test_a_live_host_with_a_pipe_is_left_running_and_shown_and_a_closed_directory_loses_the_pipe_alone(tmp_path):
    old = None
    with serving(tmp_path) as serve:
        try:
            closed, live = (serve.start_agent('claude', role='worker') for _ in range(2))
            serve.call('agent_close', id=closed)
            closed, live_agent = serve.directory_of(closed), serve.directory_of(live)
            eventually(lambda: not closed.host_alive(), 30)
            serve.kill()
            kill_host(live_agent)
            eventually(lambda: not live_agent.host_alive(), 30)
            live_agent.file('in.sock').unlink(missing_ok=True)
            live_agent.file('in.fifo').unlink(missing_ok=True)
            old = subprocess.Popen([sys.executable, '-c', OLD_HOST, str(live_agent.path)], stdout=subprocess.PIPE,
                                   text=True, start_new_session=True)
            assert old.stdout.readline() == 'ready\n'
            closed.file('in.sock').unlink(missing_ok=True)
            closed.file('in.fifo').unlink(missing_ok=True)
            os.mkfifo(closed.file('in.fifo'))
            kept = {p.name for p in closed.path.iterdir()} - {'in.fifo'}
            serve.start()

            def shown():
                return [n for n in serve.call('page_view')['notices']
                        if n.get('agent') == live and 'must be resumed' in str(n.get('text'))]

            eventually(shown, 40)
            assert old.poll() is None and live_agent.file('in.fifo').is_fifo()
            assert serve.listing(live)['status'] == 'unattached'
            eventually(lambda: not closed.file('in.fifo').exists(), 30)
            assert {p.name for p in closed.path.iterdir()} == kept
            serve.call('agent_close', id=live)
            eventually(lambda: old.poll() is not None and not live_agent.file('in.fifo').exists(), 30)
        finally:
            if old and old.poll() is None:
                os.killpg(old.pid, signal.SIGKILL)
                old.wait()
