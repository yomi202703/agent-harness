from __future__ import annotations

from dataclasses import dataclass, field

from .guards import Host

OPERATIONS = ('send_input', 'steer', 'interrupt', 'answer', 'set_model', 'set_permission_mode', 'note', 'control')

GO_ON = 'Go on from where you were.'


class Refused(ValueError):
    pass


class NeedsOwner(RuntimeError):
    pass


@dataclass
class Launch:
    argv: list
    env: dict
    cwd: str


@dataclass
class Link:
    agent: object
    start: dict
    write: object
    data: dict = field(default_factory=dict)


class Adapter:
    vendor = ''
    operations = frozenset()
    can_resume = False
    queues_input = False
    guards = Host()

    def declare(self, start):
        start['guards'] = True

    def server_info(self, link, state):
        return {}

    def launch(self, start, resume=False) -> Launch:
        raise NotImplementedError

    def new_state(self):
        return dict(turn_open=False, requests={}, session=None, limit=None, ended=None, started=0, pid=None)

    def fold(self, entry, state):
        raise NotImplementedError

    def fold_host_note(self, entry, state):
        events = []
        kind = entry.get('s')
        if kind == 'start':
            if state['turn_open']:
                events.append(dict(kind='turn_ended', outcome='cut_off'))
                state['turn_open'] = False
            state['requests'] = {}
            state['started'] += 1
            state['pid'] = entry.get('pid')
            state['ended'] = None
            self.new_process(state)
        elif kind == 'exit':
            state['ended'] = dict(status=entry.get('status'), closing=bool(entry.get('closing')))
            events.append(dict(kind='process_ended', status=entry.get('status'), closing=bool(entry.get('closing'))))
        return events

    def new_process(self, state):
        pass

    async def attach(self, link, state):
        pass

    async def detach(self, link):
        pass

    async def operate(self, link, state, op, **arguments):
        raise Refused(f'{self.vendor} does not give {op}')

    def check(self, op):
        if op not in self.operations:
            raise Refused(f'{self.vendor} does not declare {op}')
