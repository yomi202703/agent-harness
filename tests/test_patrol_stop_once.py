import asyncio
import json
from types import SimpleNamespace

from harness.supervisor import patrol as patrol_module
from harness.supervisor.supervisor import wake_kind

AGENT = 'claude:agent-1'
STARTER = 'claude:starter-1'


class Clock:

    def __init__(self):
        self.wall = 1_800_000_000.0
        self.mono = 1000.0

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def stand_in(tmp_path):
    repository = tmp_path / 'repo'
    (repository / '_dev/explore/score').mkdir(parents=True)
    (repository / '_dev/explore/score/status.json').write_text(json.dumps(dict(
        agent_state='discussing', session='starter-1', runtime='claude', provider='claude',
        started_at='2026-12-17T00:00:00+00:00', herdr=dict(host_agent='host-1'))))
    clock = Clock()
    sessions = {
        AGENT: dict(key=AGENT, runtime='claude', identity='confirmed', liveness='open', response='waiting',
                    hosted='host-1', response_epoch=1, epoch_at=1, waiting_at=clock.wall, working_at=clock.wall - 60,
                    observed_at=clock.wall),
        STARTER: dict(key=STARTER, runtime='claude', identity='confirmed', liveness='open', response='waiting',
                      hosted='host-2', observed_at=clock.wall),
    }
    engine = SimpleNamespace(clock=lambda: clock.wall, registry=SimpleNamespace(save=lambda: None), s=dict(
        sessions=sessions, work={}, attempts={}, queues={str(repository): {}},
        stops={AGENT: dict(at=clock.wall, background=[])}))
    sent = []

    async def send_one(session, work, text, while_working=False, kind='notice'):
        sent.append((session['key'], text))
        engine.s['sessions'][session['key']]['sent_at'] = clock.wall
        return True

    resident = SimpleNamespace(engine=engine, send_one=send_one, hosted=None,
                               spawn=lambda name, coroutine: asyncio.run(coroutine))
    found = patrol_module.Patrol(resident, route=wake_kind, waiter_ready=lambda key: True, lane_of=lambda key: None)
    found.monotonic = lambda: clock.mono
    return clock, engine, found, sent


def run(clock, patrol, seconds, every=5):
    for _ in range(int(seconds // every)):
        patrol.step()
        clock.advance(every)


def test_a_stop_is_told_once_though_a_gap_in_readings_or_a_new_supervisor_follows_it(tmp_path):
    clock, _, patrol, sent = stand_in(tmp_path)
    run(clock, patrol, 11 * 60)
    assert [key for key, _ in sent] == [STARTER]
    clock.advance(120)
    run(clock, patrol, 2 * 3600)
    assert [key for key, _ in sent] == [STARTER]
    patrol.record(next(iter(patrol.stops)), 'waits on the owner', STARTER)
    again = patrol_module.Patrol(patrol.resident, route=wake_kind, waiter_ready=lambda key: True,
                                 lane_of=lambda key: None)
    again.monotonic = lambda: clock.mono
    run(clock, again, 2 * 3600)
    assert [key for key, _ in sent] == [STARTER]
