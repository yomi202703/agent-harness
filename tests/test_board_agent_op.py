import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from supervisor_support import S, engine as engine


class Hosted:
    def __init__(self):
        self.handled = []

    async def handle(self, message):
        self.handled.append(message)
        return dict(result={})


class Reader:
    def __init__(self, message):
        self.line = (json.dumps(message) + '\n').encode()

    async def readline(self):
        return self.line


class Writer:
    def __init__(self):
        self.written = b''

    def get_extra_info(self, name):
        return None

    def write(self, data):
        self.written += data

    async def drain(self):
        pass

    def close(self):
        pass

    async def wait_closed(self):
        pass


def test_an_agent_op_from_a_caller_bound_to_no_session_reaches_the_hosted_agent(engine, monkeypatch):
    resident = S.Resident(engine, dict(queues=[], file_notifications=False))
    resident.hosted = Hosted()
    monkeypatch.setattr(S, 'peer_pid', lambda connection: 12)
    writer = Writer()

    asyncio.run(resident.connection(Reader(dict(op='agent_op', id='a', name='send_input', arguments={})), writer))

    assert json.loads(writer.written) == dict(ok=True, result={})
    assert [each['name'] for each in resident.hosted.handled] == ['send_input']
