"""The one interface every provider is spoken to through
(docs/specs/agent-host.md item 4), on t3code's pattern: the Supervisor reads
what an adapter declares it can do and never a provider's name.

An adapter

- puts the guards its vendor's agent runs with into what the agent is
  started with (`declare`, docs/specs/tool-approval.md);
- gives the argv and environment for a new agent and for a resume (`launch`);
- turns the record into one set of events (`fold`, one entry at a time, which
  keeps what it must remember in a state dict the caller holds);
- turns the Supervisor's operations into lines (`operate`);
- declares which operations it gives (`operations`) and whether it can resume
  (`can_resume`).

Events are dicts with `kind` and `at`, the offset of the record line they come
from:

    session         the vendor's session or thread id               id
    turn_started
    message         role (user or assistant), text
    tool_use        id, name, input
    tool_result     id, is_error, text
    approval_asked  request_id, tool, input
    question_asked  request_id, text
    request_closed  request_id, how (answered or withdrawn)
    state           state (running, idle or requires_action)
    turn_ended      outcome: completed, interrupted, failed, usage_limit
                    (reset_at) or cut_off; input_uuid or turn_id when
                    the vendor names the input that started the turn
    process_ended   status, closing
    session_reset   the conversation was replaced; a `session` follows  old
    input_taken     the vendor started on an input sent with a uuid     uuid
    thinking        text
    checklist       items (text, status)
    background      tasks the vendor runs beside the turn              tasks
    info            what the session now runs with
    title           title
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .guards import Host

# The operations the Supervisor asks for, and the words the CLI uses for them.
# `note` adds a text to the session's context without starting a turn; `control` is one request of the vendor's own
# protocol, for what the vendor's terminal screen does and no other operation covers (docs/specs/leave-herdr.md
# item 3).
OPERATIONS = ('send_input', 'steer', 'interrupt', 'answer', 'set_model', 'set_permission_mode', 'note', 'control')

# A worker that was cut off is told this, once, and the last message is not sent again.
GO_ON = 'Go on from where you were.'


class Refused(ValueError):
    """An operation the adapter does not declare, or one it cannot give now."""


class NeedsOwner(RuntimeError):
    """Something only the owner can settle: raised with the owner, not retried."""


@dataclass
class Launch:
    argv: list
    env: dict
    cwd: str


@dataclass
class Link:
    """What the service gives an adapter for one agent."""
    agent: object                  # agentdir.AgentDir
    start: dict
    write: object                  # write(line: str): one line to the host, through the FIFO
    data: dict = field(default_factory=dict)   # the adapter's own memory for this agent while attached


class Adapter:
    vendor = ''
    operations = frozenset()
    can_resume = False
    # Whether an input sent while a turn runs can be held by the vendor until the turn ends.
    queues_input = False
    # What the templates of the guards are filled with; the service gives its own.
    guards = Host()

    def declare(self, start):
        """Put into `start`, which is saved, the guards the agent runs with."""
        start['guards'] = True

    def server_info(self, link, state):
        """What the vendor offers this session, for the owner's choices."""
        return {}

    def launch(self, start, resume=False) -> Launch:
        raise NotImplementedError

    def new_state(self):
        return dict(turn_open=False, requests={}, session=None, limit=None, ended=None, started=0, pid=None)

    def fold(self, entry, state):
        """The events one record entry makes, and the change to `state`."""
        raise NotImplementedError

    def fold_host_note(self, entry, state):
        """The notes the host itself writes mean the same for every vendor."""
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
        """What a new vendor process has not yet had done to it."""

    async def attach(self, link, state):
        """Begin speaking to the vendor on `link`; it may already run, and be mid-turn."""

    async def detach(self, link):
        """Leave the vendor as it is; no process is started or ended here."""

    async def operate(self, link, state, op, **arguments):
        raise Refused(f'{self.vendor} does not give {op}')

    def check(self, op):
        if op not in self.operations:
            raise Refused(f'{self.vendor} does not declare {op}')
