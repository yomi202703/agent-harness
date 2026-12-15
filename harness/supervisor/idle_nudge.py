from __future__ import annotations

import json
import os
from pathlib import Path
import time

from . import claude_sessions

SPAN_VARIABLE = 'AGENT_HARNESS_NUDGE_SECONDS'
SPAN_SECONDS = 1800.0
GAP_SECONDS = 60.0


def span():
    value = os.environ.get(SPAN_VARIABLE)
    if value is None:
        return SPAN_SECONDS
    seconds = float(value)
    if not seconds > 0:
        raise ValueError(f'{SPAN_VARIABLE} must be a positive number of seconds, not {value!r}')
    return seconds


def how_long(seconds):
    seconds = int(seconds)
    return f'{seconds // 60} min' if seconds >= 60 else f'{seconds} s'


def text_of(seconds, background):
    sentence = (f'[agent-harness] You have sat with no change for {how_long(seconds)} since your last turn ended, '
                'so check what you wait on and write here where you stand: what runs or what you wait for, how far '
                'it got, when you expect it to end, and whether anything looks stuck.')
    return '\n'.join([sentence, *(f'{each.get("id")} {each.get("type")}' for each in background)])


def background_reading(engine, hosted, key, session):
    nudge = session.get('nudge')
    if not nudge:
        return None
    if session.get('hosted'):
        runtime = hosted.service.runtimes.get(session['hosted']) if hosted is not None else None
        return runtime.state.get('background') if runtime is not None else None
    stop = engine.s.get('stops', {}).get(key) or {}
    return stop.get('background') if stop.get('at', 0) >= nudge['at'] else None


def held(engine, hosted, key, session):
    return (session.get('response') == 'waiting' and bool(session.get('nudge'))
            and background_reading(engine, hosted, key, session) == [])


class Nudges:

    def __init__(self, resident, *, route, waiter_ready, lane_of):
        self.resident, self.engine = resident, resident.engine
        self.route, self.waiter_ready, self.lane_of = route, waiter_ready, lane_of
        self.span = span()
        self.monotonic = lambda: time.clock_gettime(time.CLOCK_MONOTONIC)
        self.windows = {}
        self.sending = set()

    def watched(self, session):
        return (session.get('runtime') == 'claude' and session.get('identity') == 'confirmed'
                and session.get('liveness') == 'open' and self.lane_of(session['key']) is None
                and (not session.get('worker') or self.investigation_agent(session))
                and self.route(session) in ('waiter', 'herdr', 'host')
                and not claude_sessions.moved_away(session))

    def investigation_agent(self, session):
        work = self.engine.s['work'].get(session['worker']) or {}
        if not work.get('ledger') or not work.get('attempt_id'):
            return False
        try:
            status = json.loads((Path(work['ledger']).parent.parent / 'status.json').read_text())
        except (OSError, ValueError):
            return False
        if not isinstance(status, dict) or status.get('agent_state') in (None, 'ended'):
            return False
        herdr = status.get('herdr') or {}
        return herdr.get('attempt_id') == work['attempt_id'] and herdr.get('ledger') == work['ledger']

    def fresh(self, session):
        return bool(session.get('hosted')) or self.engine.clock() - session.get('observed_at', 0) <= GAP_SECONDS

    def delivered_since(self, key, session, wall):
        if session.get('sent_at', 0) > wall:
            return True
        return any(a['session'] == key and (a.get('dispatched_at') or 0) > wall
                   for a in self.engine.s['attempts'].values())

    def stopped_since(self, key, at):
        return (self.engine.s.get('stops', {}).get(key) or {}).get('at', 0) >= at

    def mark(self, session):
        nudge = session.get('nudge')
        if not nudge:
            return
        response = session.get('response')
        if response == 'working' and nudge['turn'] == 'sent':
            nudge['turn'] = 'running'
        elif response == 'waiting' and (nudge['turn'] == 'running' or (
                nudge['turn'] == 'sent' and self.stopped_since(session['key'], nudge['at']))):
            nudge['turn'] = 'answered'
        elif response == 'working' and nudge['turn'] == 'answered':
            session.pop('nudge')

    def step(self):
        now, wall = self.monotonic(), self.engine.clock()
        seen = set()
        for key, session in list(self.engine.s['sessions'].items()):
            session.setdefault('key', key)
            self.mark(session)
            if not (session.get('response') == 'waiting' and self.watched(session) and self.fresh(session)):
                continue
            seen.add(key)
            epoch = session.get('response_epoch', 0)
            window = self.windows.get(key)
            if (window is None or now - window['last'] > GAP_SECONDS or window['epoch'] != epoch
                    or self.delivered_since(key, session, window['wall'])):
                window = self.windows[key] = dict(since=now, last=now, epoch=epoch, wall=wall)
            window['last'] = now
            if now - window['since'] >= self.span and key not in self.sending:
                if held(self.engine, getattr(self.resident, 'hosted', None), key, session):
                    continue
                if self.route(session) == 'waiter' and not self.waiter_ready(key):
                    continue
                self.sending.add(key)
                self.resident.spawn('nudge', self.nudge(key, now - window['since']))
        for key in [k for k in self.windows if k not in seen]:
            del self.windows[key]

    async def nudge(self, key, seconds):
        try:
            session = self.engine.s['sessions'].get(key)
            if not session:
                return
            background = (self.engine.s.get('stops', {}).get(key) or {}).get('background') or []
            work = self.engine.s['work'].get(session.get('worker'), {})
            sent_from = self.engine.clock()
            if not await self.resident.send_one(dict(session, key=key), dict(work), text_of(seconds, background)):
                return
            session = self.engine.s['sessions'].get(key)
            if session is None:
                return
            count = session.get('nudges', 0) + 1
            session.update(nudges=count, nudge=dict(at=sent_from, turn='sent'))
            window = self.windows.get(key)
            if window:
                window.update(since=self.monotonic(), wall=self.engine.clock())
            self.engine.registry.save()
        finally:
            self.sending.discard(key)
