"""The host and its FIFO (docs/specs/agent-host.md items 2 and 3), with stand-in vendors that make no model call."""
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ECHO, ROOT, eventually, kill_hosts, serving  # noqa: E402
from harness.agent_host import agentdir, fifo  # noqa: E402


@pytest.fixture(autouse=True)
def hosts_end_with_the_test(tmp_path):
    yield
    kill_hosts(tmp_path)


def make_agent(tmp_path, name='agent', env=None, argv=None):
    agent = agentdir.AgentDir(tmp_path / 'agents' / name)
    agent.create(dict(vendor='third', cwd=str(tmp_path)))
    environment = dict(os.environ, **(env or {}))
    agent.spawn_host(argv or [sys.executable, ECHO], environment, str(tmp_path), grace=2)
    eventually(lambda: agent.host_alive() and agent.record_size() > 0)
    return agent


def outs(agent):
    return [json.loads(e['line']) for e in agent.read(0)[0] if e.get('s') == 'out']


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_record_holds_every_line_in_and_out_in_order_with_its_stream_also_while_no_supervisor_is_attached(tmp_path):
    agent = make_agent(tmp_path, env={'STAND_IN_TICK': '0.1'})
    try:
        writer = fifo.Writer(agent)
        writer.attach()
        writer.send(b'one\nerr:to-stderr\ntwo\n')
        eventually(lambda: len(outs(agent)) >= 5)
        # No Supervisor: the writer's end and its lock go.
        writer.close()
        before = len([o for o in outs(agent) if 'tick' in o])
        eventually(lambda: len([o for o in outs(agent) if 'tick' in o]) >= before + 3)
        writer = fifo.Writer(agent)
        writer.attach()
        writer.send(b'quit\n')
        eventually(lambda: agent.read(0)[0][-1].get('s') == 'exit')
        entries = agent.read(0)[0]
        ins = [e['line'] for e in entries if e['s'] == 'in']
        assert ins == ['one', 'err:to-stderr', 'two', 'quit']
        assert [e['line'] for e in entries if e['s'] == 'err'] == ['to-stderr']
        # Each answer follows the line it answers, and every entry names its stream and has its time.
        answers = [json.loads(e['line']) for e in entries if e['s'] == 'out' and 'sha' in json.loads(e['line'])]
        assert [a['sha'] for a in answers] == [sha('one'), sha('err:to-stderr'), sha('two')]
        assert all(isinstance(e['t'], float) and e['s'] in ('start', 'in', 'out', 'err', 'drop', 'exit') for e in entries)
        position = {e['at']: i for i, e in enumerate(entries)}
        first_in = next(e for e in entries if e.get('line') == 'one')
        first_out = next(e for e in entries if e['s'] == 'out' and 'sha' in e['line'])
        assert position[first_in['at']] < position[first_out['at']]
        # The record ends with the vendor's status, and the host is gone.
        assert entries[-1] == dict(entries[-1], s='exit', status=3, closing=False)
        eventually(lambda: not agent.host_alive())
    finally:
        writer.close()


def test_a_path_over_104_bytes_a_2_mb_line_and_short_lines_reach_the_vendor_whole_and_in_order(tmp_path):
    deep = tmp_path
    while len(str(deep / 'agents' / 'agent' / agentdir.FIFO)) <= 120:
        deep = deep / 'a-directory-with-a-long-name'
    agent = make_agent(deep)
    assert len(str(agent.file(agentdir.FIFO))) > 104
    try:
        writer = fifo.Writer(agent)
        writer.attach()
        big = 'x' * (2 << 20)
        shorts = [f'short-{i}' for i in range(20)]
        writer.send((shorts[0] + '\n' + big + '\n').encode())
        for line in shorts[1:]:
            writer.send(line.encode() + b'\n')
        writer.drain()
        eventually(lambda: len([o for o in outs(agent) if 'sha' in o]) == 21, 30)
        answers = [o for o in outs(agent) if 'sha' in o]
        assert [a['sha'] for a in answers] == [sha(shorts[0]), sha(big)] + [sha(s) for s in shorts[1:]]
    finally:
        writer.close()


def test_a_vendor_that_reads_nothing_holds_back_no_other_agent_and_no_control_sock_answer(tmp_path):
    with serving(tmp_path, agents=dict(adapters=dict(third=dict(python=str(ROOT / 'tests/third_adapter.py'),
                                                                    **{'class': 'ThirdAdapter'})))) as serve:
        stalled = serve.start_agent('third', env={'STAND_IN_STALL': '1'})
        free = serve.start_agent('third')
        started = time.monotonic()
        # More than the FIFO, the host's wait for the vendor and the vendor's pipe can hold.
        for _ in range(8):
            serve.agent(stalled, 'send_input', text='y' * (2 << 20))
        assert time.monotonic() - started < 20
        assert serve.call('agent_list')['agents']
        calls = []
        errors = []

        def send(index):
            try:
                serve.agent(free, 'send_input', text=f'concurrent-{index}')
            except Exception as error:   # noqa: BLE001
                errors.append(error)
        threads = [threading.Thread(target=send, args=(i,)) for i in range(30)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        assert not errors, errors
        agent = serve.directory_of(free)
        eventually(lambda: len([o for o in outs(agent) if 'sha' in o]) == 30, 20)
        assert sorted(o['sha'] for o in outs(agent) if 'sha' in o) == sorted(sha(f'concurrent-{i}') for i in range(30))
        del calls


def test_with_no_host_the_open_of_the_fifo_fails_with_enxio(tmp_path):
    agent = make_agent(tmp_path)
    writer = fifo.Writer(agent)
    writer.attach()
    writer.send(b'quit\n')
    eventually(lambda: not agent.host_alive())
    writer.close()
    with pytest.raises(OSError) as raised:
        os.open(agent.file(agentdir.FIFO), os.O_WRONLY | os.O_NONBLOCK)
    assert raised.value.errno == errno.ENXIO
    with pytest.raises(fifo.HostGone):
        fifo.Writer(agent).open()


CUT = '''
import os, sys, signal
sys.path.insert(0, {root!r})
from pathlib import Path
from harness.agent_host import agentdir, fifo
agent = agentdir.AgentDir(Path({agent!r}))
writer = fifo.Writer(agent)
writer.attach()
data = ('z' * (2 << 20) + chr(10)).encode()
written = os.write(writer.fd, data[:65536])
print(written, flush=True)
os.kill(os.getpid(), signal.SIGKILL)
'''


def test_a_serve_killed_mid_line_leaves_a_part_the_next_serve_waits_the_hosts_answer_for_and_the_vendor_never_gets(tmp_path):
    agent = make_agent(tmp_path)
    cut = subprocess.run([sys.executable, '-c', CUT.format(root=str(ROOT), agent=str(agent.path))],
                         capture_output=True, text=True)
    left = int(cut.stdout.strip())
    assert 0 < left <= 65536
    assert cut.returncode == -signal.SIGKILL
    # The lock of the killed serve went with it; a second serve holding it writes nothing.
    first = fifo.Writer(agent)
    first.take_lock()
    second = fifo.Writer(agent)
    with pytest.raises(fifo.WriterHeld):
        second.open()
    assert second.fd is None
    first.close()
    size = agent.record_size()
    writer = fifo.Writer(agent)
    answer = writer.attach()
    assert answer['bytes'] == left and answer['s'] == 'drop'
    # Nothing was written before the answer, and the part never reached the vendor.
    assert all(e.get('s') != 'in' for e in agent.read(size)[0])
    writer.send(b'after\n')
    eventually(lambda: [o for o in outs(agent) if 'sha' in o])
    assert [o['sha'] for o in outs(agent) if 'sha' in o] == [sha('after')]
    assert [e['line'] for e in agent.read(0)[0] if e['s'] == 'in'] == ['after']
    writer.close()


def test_the_agents_root_and_each_directory_are_0700_and_the_fifo_0600_under_umask_000(tmp_path):
    with serving(tmp_path, umask=0, agents=dict(adapters=dict(third=dict(python=str(ROOT / 'tests/third_adapter.py'),
                                                                            **{'class': 'ThirdAdapter'})))) as serve:
        agent_id = serve.start_agent('third')
        agent = serve.directory_of(agent_id)
        assert (serve.agents_root.stat().st_mode & 0o777) == 0o700
        assert (agent.path.stat().st_mode & 0o777) == 0o700
        assert (agent.file(agentdir.FIFO).stat().st_mode & 0o777) == 0o600


def test_a_closed_agents_record_is_gzipped_and_nothing_is_removed(tmp_path):
    with serving(tmp_path, agents=dict(adapters=dict(third=dict(python=str(ROOT / 'tests/third_adapter.py'),
                                                                   **{'class': 'ThirdAdapter'})))) as serve:
        agent_id = serve.start_agent('third')
        serve.agent(agent_id, 'send_input', text='hello')
        agent = serve.directory_of(agent_id)
        eventually(lambda: [o for o in outs(agent) if 'sha' in o])
        before = {p.name for p in agent.path.iterdir()}
        serve.call('agent_close', id=agent_id)
        after = {p.name for p in agent.path.iterdir()}
        assert after == (before - {agentdir.RECORD}) | {agentdir.RECORD_GZ}
        lines = [json.loads(e) for e in __import__('gzip').open(agent.file(agentdir.RECORD_GZ), 'rt').read().splitlines()]
        assert lines[-1]['s'] == 'exit' and lines[-1]['closing'] is True
        assert [line['line'] for line in lines if line['s'] == 'in'] == ['hello']
