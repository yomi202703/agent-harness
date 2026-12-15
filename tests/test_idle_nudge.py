import asyncio
import json
from types import SimpleNamespace

from harness.supervisor import idle_nudge
from harness.supervisor.supervisor import wake_kind


class Clock:
    CLOCK_MONOTONIC = 1

    def __init__(self):
        self.now = 1000.0

    def clock_gettime(self, _):
        return self.now


def stand_in(tmp_path, monkeypatch):
    ledger = tmp_path / '_dev/explore/score/herdr/ledger.json'
    ledger.parent.mkdir(parents=True)
    ledger.write_text('{"created": []}')
    (tmp_path / '_dev/explore/score/status.json').write_text(json.dumps(
        {'agent_state': 'running', 'herdr': {'ledger': str(ledger), 'attempt_id': 'a1', 'pane_id': 'p1'}}))
    clock = Clock()
    monkeypatch.setattr(idle_nudge, 'time', clock)
    monkeypatch.setenv(idle_nudge.SPAN_VARIABLE, '10')
    engine = SimpleNamespace(clock=lambda: clock.now, registry=SimpleNamespace(save=lambda: None), s=dict(
        sessions={'claude:agent': dict(runtime='claude', identity='confirmed', liveness='open', response='waiting',
                                       worker='a1', pane='p1', agent='claude', observed_at=clock.now)},
        work={'a1': dict(id='a1', kind='worker', attempt_id='a1', name='score', ledger=str(ledger),
                         repository=str(tmp_path))},
        attempts={}, stops={}))
    sent, spawned = [], []

    async def send_one(session, work, text):
        sent.append((session['key'], text))
        return True

    resident = SimpleNamespace(engine=engine, send_one=send_one,
                               spawn=lambda name, coroutine: spawned.append(coroutine))
    nudges = idle_nudge.Nudges(resident, route=wake_kind, waiter_ready=lambda key: True, lane_of=lambda key: None)
    return clock, engine, nudges, sent, spawned


def test_an_investigation_agent_that_sits_waiting_is_nudged(tmp_path, monkeypatch):
    clock, engine, nudges, sent, spawned = stand_in(tmp_path, monkeypatch)
    for _ in range(3):
        nudges.step()
        clock.now += 6
        engine.s['sessions']['claude:agent']['observed_at'] = clock.now
    for coroutine in spawned:
        asyncio.run(coroutine)
    assert [key for key, _ in sent] == ['claude:agent']
    assert sent[0][1].startswith('[agent-harness] ')


def test_a_wait_whose_nudge_turn_was_not_seen_working_still_gets_its_first_nudge(tmp_path, monkeypatch):
    clock, engine, nudges, sent, spawned = stand_in(tmp_path, monkeypatch)
    session = engine.s['sessions']['claude:agent']
    engine.s['stops']['claude:agent'] = dict(at=clock.now, background=[])

    def run(steps):
        for _ in range(steps):
            nudges.step()
            clock.now += 6
            session['observed_at'] = clock.now
            while spawned:
                asyncio.run(spawned.pop())

    run(3)
    assert len(sent) == 1
    engine.s['stops']['claude:agent'] = dict(at=clock.now, background=[])
    run(1)
    session.update(response='working')
    run(1)
    session.update(response='waiting', response_epoch=session.get('response_epoch', 0) + 1)
    engine.s['stops']['claude:agent'] = dict(at=clock.now, background=[])
    run(3)
    assert len(sent) == 2
