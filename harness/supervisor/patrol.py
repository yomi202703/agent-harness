from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

from . import claude_sessions
from .idle_nudge import how_long

ROOT = Path(__file__).resolve().parents[2]
for _directory in (ROOT / 'scripts', ROOT / 'harness/workers/scripts'):
    if str(_directory) not in sys.path:
        sys.path.append(str(_directory))

SPAN_VARIABLE = 'AGENT_HARNESS_PATROL_SECONDS'
STOP_SECONDS = 600.0
GAP_SECONDS = 60.0
LIST_SECONDS = 5.0
RETRY_SECONDS = 30.0
READ_AFTER_SECONDS = 15.0
LOG_SECONDS = 86400
LOG_LIMIT = 200
INTERRUPT_LIMIT = 100
ACCOUNT_ERRORS = ('authentication_failed', 'billing_error', 'account_on_hold', 'oauth_org_not_allowed')
FAMILIES = ('opus', 'sonnet', 'haiku', 'fable')
WEEKDAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
RESET = re.compile(
    r'resets\s+(?:(?P<weekday>' + '|'.join(WEEKDAYS) + r')[a-z]*\.?,?\s+(?:at\s+)?'
    r'|(?P<month>' + '|'.join(MONTHS) + r')[a-z]*\.?\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?:at\s+)?)?'
    r'(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<meridiem>am|pm)\b', re.IGNORECASE)


def span():
    value = os.environ.get(SPAN_VARIABLE)
    if value is None:
        return STOP_SECONDS
    seconds = float(value)
    if not seconds > 0:
        raise ValueError(f'{SPAN_VARIABLE} must be a positive number of seconds, not {value!r}')
    return seconds


def clock_time(epoch):
    return time.strftime('%H:%M:%S', time.localtime(epoch))


def family_of(model):
    if not isinstance(model, str):
        return None
    words = re.findall(r'[a-z]+', model.lower())
    return next((word for word in words if word in FAMILIES), None)


def reset_time(text, after):
    found = RESET.search(text or '')
    if not found:
        return None
    hour, minute = int(found['hour']) % 12, int(found['minute'] or 0)
    hour += 12 if found['meridiem'].lower() == 'pm' else 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    start = datetime.datetime.fromtimestamp(after)
    for ahead in range(0, 370):
        day = start.date() + datetime.timedelta(days=ahead)
        if found['weekday'] and WEEKDAYS[day.weekday()] != found['weekday'].lower():
            continue
        if found['month'] and (MONTHS[day.month - 1] != found['month'].lower() or day.day != int(found['day'])):
            continue
        moment = datetime.datetime.combine(day, datetime.time(hour, minute)).timestamp()
        if moment > after:
            return moment
    return None


def limit_kind(text):
    words = (text or '').lower()
    family = next((name for name in FAMILIES if re.search(rf'\b{name}\b', words)), None)
    if family:
        return family
    return 'weekly' if 'weekly' in words else 'session'


def stop_commands(identifier):
    supervisor = ROOT / 'harness/supervisor/supervisor.py'
    return (f'python3 {supervisor} record-stop {identifier} --ground TEXT',
            f'python3 {supervisor} wake-stop {identifier} --text TEXT')


class Patrol:

    def __init__(self, resident, *, route, waiter_ready, lane_of, monotonic=None):
        self.resident, self.engine = resident, resident.engine
        self.route, self.waiter_ready, self.lane_of = route, waiter_ready, lane_of
        self.span = span()
        self.monotonic = monotonic or (lambda: time.clock_gettime(time.CLOCK_MONOTONIC))
        self.windows = {}
        self.sending = set()
        self.retry_at = {}
        self.listed_at = None
        self.listed = []
        self.epochs = {}
        self.log = []
        self.state = self.engine.s.setdefault('patrol', {})
        self.state.setdefault('stops', {})
        self.state.setdefault('interrupts', [])

    @property
    def stops(self):
        return self.state['stops']

    def now(self):
        return self.engine.clock()

    def sessions(self):
        return self.engine.s['sessions']

    def hosted(self):
        return getattr(self.resident, 'hosted', None)

    def runtime_of(self, session):
        hosted = self.hosted()
        return hosted.service.runtimes.get(session.get('hosted')) if hosted is not None and session.get('hosted') else None

    def read_investigations(self):
        from harness.supervisor.supervisor import row_origin
        from harness.supervisor import run_watch
        found = []
        for repository in list(self.engine.s.get('queues', {})):
            root = Path(repository)
            for path in sorted((root / '_dev/explore').glob('*/status.json')):
                try:
                    status = json.loads(path.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    continue
                if not isinstance(status, dict) or status.get('agent_state') in (None, 'ended'):
                    continue
                name = path.parent.name
                found.append(dict(
                    repository=str(root), name=name, status=status, starter=row_origin(status),
                    started_at=self.started_at(status), agent=run_watch.agent_of(self.engine, status),
                    auto=self.auto_round(status)))
        return found

    @staticmethod
    def started_at(status):
        try:
            return datetime.datetime.fromisoformat(status['started_at']).timestamp()
        except (KeyError, TypeError, ValueError):
            return 0.0

    @staticmethod
    def auto_round(status):
        try:
            import investigation_states
            return bool(investigation_states.auto_round(status))
        except Exception:
            return False

    def investigations(self):
        now = self.monotonic()
        if self.listed_at is None or now - self.listed_at >= LIST_SECONDS:
            self.listed_at = now
            self.listed = self.read_investigations()
        return self.listed

    def open_session(self, key):
        session = self.sessions().get(key)
        return bool(session and session.get('liveness') != 'closed')

    def recipient(self, investigation):
        starter = investigation.get('starter')
        if starter and self.open_session(starter):
            return starter
        latest = [each for each in self.investigations()
                  if each.get('starter') and self.open_session(each['starter'])]
        latest.sort(key=lambda each: each['started_at'])
        return latest[-1]['starter'] if latest else None

    def investigation_of(self, key):
        return next((each for each in self.investigations() if each['agent'] == key), None)

    def watched_agent(self, key):
        found = self.investigation_of(key)
        return bool(found and not found['auto'] and self.watched(key))

    def watched(self, key):
        session = self.sessions().get(key)
        return bool(session and session.get('runtime') in ('claude', 'codex') and session.get('identity') == 'confirmed'
                    and session.get('liveness') == 'open' and self.lane_of(key) is None
                    and not claude_sessions.moved_away(session))

    def recipient_of_agent(self, key):
        found = self.investigation_of(key)
        return self.recipient(found) if found else None

    def fresh(self, session):
        return bool(session.get('hosted')) or self.now() - session.get('observed_at', 0) <= GAP_SECONDS

    def delivered_since(self, key, session, wall):
        if session.get('sent_at', 0) > wall:
            return True
        return any(a['session'] == key and (a.get('dispatched_at') or 0) > wall
                   for a in self.engine.s['attempts'].values())

    def step(self):
        now, wall = self.monotonic(), self.now()
        self.log_turns(wall)
        found = {each['agent']: each for each in self.investigations() if each['agent'] and not each['auto']}
        seen = set()
        for key, investigation in found.items():
            session = self.sessions().get(key)
            if not session:
                continue
            session.setdefault('key', key)
            if not (session.get('response') == 'waiting' and self.watched(key) and self.fresh(session)):
                continue
            seen.add(key)
            self.watch(key, session, investigation, now, wall)
        for key in [k for k in self.windows if k not in seen]:
            del self.windows[key]
        self.end_stops()
        self.tell_due()

    def watch(self, key, session, investigation, now, wall):
        epoch = session.get('response_epoch', 0)
        window = self.windows.get(key)
        if (window is None or now - window['last'] > GAP_SECONDS or window['epoch'] != epoch
                or self.delivered_since(key, session, window['wall'])):
            ended = session.get('waiting_at') if session.get('epoch_at') == epoch else None
            found = next((s['id'] for s in self.stops.values() if s['agent'] == key and s['epoch'] == epoch
                          and s['state'] in ('open', 'recorded')), None)
            window = self.windows[key] = dict(since=now, last=now, epoch=epoch, wall=wall,
                                              ended=ended if ended is not None else wall,
                                              ending=None, hold=None, state='counting', stop=found)
        window['last'] = now
        if window['stop'] is not None or window['state'] == 'interrupted':
            return
        age = now - window['since']
        if window['ending'] is None and age >= min(READ_AFTER_SECONDS, self.span / 2):
            self.settle(key, session, investigation, window, wall)
        if window['ending'] is None or window['state'] == 'interrupted':
            return
        hold = window['hold']
        if hold is not None and not hold.get('over'):
            released = self.released(key, window, hold, wall)
            if released is None:
                window['state'] = 'held'
                return
            hold['over'] = True
            window['state'] = 'counting'
            window['since'] = now - max(0.0, wall - released)
            age = now - window['since']
        if age < self.span:
            return
        reading = self.reading(key, session, window)
        if reading:
            window['state'] = 'busy'
            return
        window['state'] = 'counting'
        self.make_stop(key, session, investigation, window, reading, wall)

    def settle(self, key, session, investigation, window, wall):
        ending = self.read_ending(key, session, window)
        window['ending'] = ending
        if ending['outcome'] == 'interrupted' and not self.sent_interrupt(key, session):
            window['state'] = 'interrupted'
            return
        hold = self.hold_of(key, ending, window, investigation)
        if hold is not None:
            window['hold'] = hold
            window['state'] = 'held'

    def read_ending(self, key, session, window):
        runtime = self.runtime_of(session)
        if runtime is not None:
            outcome = 'usage_limit' if runtime.state.get('limit') else runtime.last_outcome
            outcome = None if outcome == 'completed' else outcome
            limit = runtime.state.get('limit') or {}
            reset = limit.get('reset_at')
            return dict(outcome=outcome, error='rate_limit' if outcome == 'usage_limit' else None, text=None,
                        model=(runtime.state.get('info') or {}).get('model'),
                        resets_at=reset if isinstance(reset, (int, float)) and reset > window['ended'] else None)
        found = self.facts_of_session(session) or dict(outcome=None, error=None, text=None, model=None)
        found['resets_at'] = reset_time(found.get('text'), window['ended']) if found['outcome'] == 'usage_limit' else None
        return found

    def sent_interrupt(self, key, session):
        began = session.get('working_at', 0)
        return any(each['session'] == key and each['at'] >= began for each in self.state['interrupts'])

    def hold_of(self, key, ending, window, investigation):
        error = ending.get('error')
        if ending['outcome'] == 'usage_limit':
            kind = limit_kind(ending.get('text')) if ending.get('text') else 'session'
        elif error in ACCOUNT_ERRORS:
            kind = 'account'
        else:
            return None
        family = kind if kind in FAMILIES else None
        if family:
            agent_family = family_of(ending.get('model'))
            told = self.recipient(investigation)
            told_family = self.family_of_session(told) if told else None
            if (agent_family and agent_family != family) or (told_family and told_family != family):
                return None
        return dict(kind=kind, family=family, error=error or 'rate_limit', resets_at=ending.get('resets_at'),
                    ended=window['ended'], over=False)

    def family_of_session(self, key):
        session = self.sessions().get(key)
        if not session:
            return None
        runtime = self.runtime_of(session)
        if runtime is not None:
            return family_of((runtime.state.get('info') or {}).get('model'))
        facts = self.facts_of_session(session)
        return family_of(facts.get('model'))

    @staticmethod
    def facts_of_session(session):
        if session.get('runtime') != 'claude':
            return {}
        import _turn
        path = _turn.transcript_file(session.get('native'), session.get('config_dir'))
        return _turn.transcript_end(path) if path else {}

    def log_turns(self, wall):
        for key, session in self.sessions().items():
            if session.get('runtime') != 'claude':
                continue
            epoch = session.get('response_epoch', 0)
            earlier = self.epochs.get(key)
            self.epochs[key] = epoch
            if earlier is not None and epoch != earlier:
                self.log.append(dict(key=key, epoch=epoch, started=session.get('working_at'), ended=wall,
                                     read=False, normal=None, family=None))
        horizon = wall - LOG_SECONDS
        self.log = [each for each in self.log if each['ended'] >= horizon][-LOG_LIMIT:]

    def turn_facts(self, entry):
        if entry['read']:
            return entry
        entry['read'] = True
        session = self.sessions().get(entry['key'])
        if not session or session.get('response_epoch', 0) != entry['epoch']:
            return entry
        runtime = self.runtime_of(session)
        if runtime is not None:
            entry.update(normal=runtime.last_outcome == 'completed' and not runtime.state.get('limit'),
                         family=family_of((runtime.state.get('info') or {}).get('model')))
            return entry
        facts = self.facts_of_session(session)
        entry.update(normal=facts.get('outcome') is None, family=family_of(facts.get('model')))
        return entry

    def released(self, key, window, hold, wall):
        times = []
        if hold.get('resets_at') is not None and wall >= hold['resets_at']:
            times.append(hold['resets_at'])
        for entry in self.log:
            if entry['key'] == key or entry['started'] is None or entry['started'] <= hold['ended']:
                continue
            facts = self.turn_facts(entry)
            if facts['normal'] and (hold['family'] is None or facts['family'] == hold['family']):
                times.append(entry['ended'])
                break
        return min(times) if times else None

    def reading(self, key, session, window):
        runtime = self.runtime_of(session)
        if runtime is not None:
            return list(runtime.state.get('background') or [])
        stop = self.engine.s.get('stops', {}).get(key) or {}
        if stop.get('at', 0) > session.get('working_at', 0) and isinstance(stop.get('background'), list):
            return stop['background']
        return None

    def make_stop(self, key, session, investigation, window, reading, wall):
        identifier = 'stop-' + uuid.uuid4().hex[:8]
        ending = window['ending'] or {}
        error = ending.get('error') or ending.get('outcome')
        window['stop'] = identifier
        self.stops[identifier] = dict(
            id=identifier, agent=key, investigation=investigation['name'], repository=investigation['repository'],
            epoch=window['epoch'], turn_ended_at=window['ended'], found_at=wall,
            background='missing' if reading is None else reading, error=error,
            pane=self.pane_of(session, investigation), state='open', told_to=None, told_at=None,
            ground=None, recorded_at=None, woken_at=None, woken_text=None, ended_at=None)
        self.engine.registry.save()

    @staticmethod
    def pane_of(session, investigation):
        return session.get('pane') or ((investigation['status'].get('herdr') or {}).get('pane_id'))

    def end_stops(self):
        wall = self.now()
        changed = False
        for stop in self.stops.values():
            if stop['state'] == 'ended':
                continue
            session = self.sessions().get(stop['agent']) or {}
            if (session.get('response_epoch', 0) != stop['epoch'] or session.get('response') == 'working'
                    or session.get('liveness') == 'closed'):
                stop.update(state='ended', ended_at=wall)
                changed = True
        horizon = wall - 7 * 86400
        for identifier in [i for i, s in self.stops.items() if s['state'] == 'ended' and (s['ended_at'] or 0) < horizon]:
            del self.stops[identifier]
            changed = True
        self.state['interrupts'] = [each for each in self.state['interrupts'] if each['at'] >= horizon][-INTERRUPT_LIMIT:]
        if changed:
            self.engine.registry.save()

    def due(self):
        return [stop for stop in self.stops.values() if stop['state'] == 'open' and stop['told_at'] is None]

    def tell_due(self):
        by = {}
        for stop in self.due():
            investigation = self.investigation_of(stop['agent'])
            target = self.recipient(investigation) if investigation else None
            if target and target != stop['agent']:
                by.setdefault(target, []).append(stop)
        for target, stops in by.items():
            session = self.sessions().get(target) or {}
            if (target in self.sending or session.get('response') != 'waiting' or session.get('liveness') != 'open'
                    or session.get('identity') != 'confirmed' or not self.fresh(session)
                    or claude_sessions.moved_away(session) or self.monotonic() < self.retry_at.get(target, 0)):
                continue
            if self.route(session) == 'waiter' and not self.waiter_ready(target):
                continue
            if self.route(session) == 'unsupported':
                continue
            self.sending.add(target)
            self.resident.spawn('patrol_tell', self.tell(target, [s['id'] for s in stops]))

    async def tell(self, target, identifiers):
        try:
            session = self.sessions().get(target)
            stops = [self.stops[i] for i in identifiers if i in self.stops and self.stops[i]['state'] == 'open'
                     and self.stops[i]['told_at'] is None]
            if not session or not stops:
                return
            work = self.engine.s['work'].get(session.get('worker'), {})
            if not await self.resident.send_one(dict(session, key=target), dict(work), self.text(stops),
                                                kind='stop notice'):
                self.retry_at[target] = self.monotonic() + RETRY_SECONDS
                return
            for stop in stops:
                if stop['id'] in self.stops:
                    stop.update(told_to=target, told_at=self.now())
            self.engine.registry.save()
        finally:
            self.sending.discard(target)

    def last_delivery(self, key):
        session = self.sessions().get(key) or {}
        found = [session.get('last_delivery') or ({} if not session.get('sent_at') else dict(at=session['sent_at'], kind='text'))]
        found += [dict(at=a['dispatched_at'], kind='notice') for a in self.engine.s['attempts'].values()
                  if a['session'] == key and a.get('dispatched_at')]
        investigation = self.investigation_of(key)
        status = investigation['status'] if investigation else {}
        found += [dict(at=m['delivered_at'], kind=m['kind']) for m in status.get('messages', [])
                  if isinstance(m, dict) and isinstance(m.get('delivered_at'), (int, float))]
        if investigation and status.get('lane'):
            try:
                import kept
                items = (kept.load(Path(investigation['repository']), status['lane']) or {}).get('items', {})
            except (OSError, ValueError, ImportError):
                items = {}
            found += [dict(at=item['since'], kind='lane') for item in items.values()
                      if isinstance(item, dict) and isinstance(item.get('since'), (int, float))]
        last = max((each for each in found if each), key=lambda each: each['at'], default=None)
        return f'{last["kind"]} at {clock_time(last["at"])}' if last else 'none'

    def block(self, stop):
        record, wake = stop_commands(stop['id'])
        if stop['background'] == 'missing':
            reading = 'none running listed; the reading is missing (no Stop report or host reading after the turn ended)'
        else:
            reading = 'none running'
        lines = [f'Stop: {stop["id"]}',
                 f'Investigation: {stop["investigation"]} (repository {stop["repository"]})',
                 f'Agent session: {stop["agent"]}' + (f' (herdr pane {stop["pane"]})' if stop.get('pane') else ''),
                 f'Turn ended: {clock_time(stop["turn_ended_at"])} ({how_long(self.now() - stop["turn_ended_at"])} ago)',
                 f'Background work: {reading}']
        if stop.get('error'):
            lines.append(f'The turn ended on an API error: {stop["error"]}')
        lines.append(f'Last delivery by the Supervisor to it: {self.last_delivery(stop["agent"])}')
        lines.append(f'To record why it stops: `{record}`')
        lines.append(f'To wake it to do its work: `{wake}`')
        return '\n'.join(lines)

    def text(self, stops):
        sentence = ('[agent-harness] An investigation agent you started has stopped with nothing of it running, so read '
                    'its last message and either record why it stops or wake it to do its work.')
        return '\n\n'.join([sentence, *(self.block(stop) for stop in stops)])

    def stop_named(self, identifier, caller):
        stop = self.stops.get(identifier)
        if stop is None:
            raise ValueError(f'no stop has the id {identifier}')
        if caller == stop['agent']:
            raise ValueError('an agent does not record or wake its own stop')
        if stop['state'] == 'ended':
            raise ValueError(f'the agent of {identifier} has started a turn since, so there is nothing to answer')
        if stop['ground'] is not None or stop['woken_at'] is not None:
            raise ValueError(f'{identifier} was answered already')
        return stop

    def record(self, identifier, ground, caller):
        stop = self.stop_named(identifier, caller)
        ground = ' '.join(str(ground or '').split())
        if not ground:
            raise ValueError('a ground is a few words')
        stop.update(state='recorded', ground=ground, recorded_at=self.now(), recorded_by=caller)
        self.engine.registry.save()
        return dict(recorded=identifier)

    async def wake(self, identifier, text, caller):
        stop = self.stop_named(identifier, caller)
        text = str(text or '').strip()
        if not text:
            raise ValueError('a wake carries the work to start')
        key = stop['agent']
        session = self.sessions().get(key)
        if not session or session.get('liveness') == 'closed':
            raise ValueError('the agent is gone, so nothing is sent')
        if self.route(session) == 'waiter' and not self.waiter_ready(key):
            raise ValueError('the agent cannot take a text this moment, so try again shortly')
        work = self.engine.s['work'].get(session.get('worker'), {})
        sent = await self.resident.send_one(dict(session, key=key), dict(work), '[agent-harness] ' + text, kind='wake')
        if not sent:
            raise ValueError('the text did not reach the agent')
        stop.update(state='woken', woken_at=self.now(), woken_text=text, woken_by=caller)
        self.engine.registry.save()
        return dict(woken=identifier)

    def interrupted(self, key, by):
        self.state['interrupts'].append(dict(session=key, at=self.now(), by=by))
        self.engine.registry.save()

    def row_of(self, key):
        stops = [s for s in self.stops.values() if s['agent'] == key]
        stop = max(stops, key=lambda s: s['found_at']) if stops else None
        window = self.windows.get(key) or {}
        held = window.get('hold') if window.get('state') == 'held' else None
        waiting_on = dict(kind=held['kind'], error=held['error'], resets_at=held.get('resets_at')) if held else None
        if stop is None or stop['state'] == 'ended':
            return dict(held=waiting_on) if waiting_on else None
        return dict(id=stop['id'], state=stop['state'], turn_ended_at=stop['turn_ended_at'], told_to=stop['told_to'],
                    told_at=stop['told_at'], ground=stop['ground'], woken_at=stop['woken_at'], held=waiting_on)
