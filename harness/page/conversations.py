"""Each agent's conversation, read from the record `agent-host` writes
(docs/specs/leave-herdr.md item 2).

The page reads the record itself, through the same adapter fold the Supervisor
uses, so a conversation is shown while the Supervisor is down. Nothing here
writes into an agent's directory.
"""
from __future__ import annotations

import gzip
import json
import re
import threading

from harness.agent_host import agentdir

AGENT_ID = re.compile(r'a-[0-9a-f]{12}\Z')
# What of one event is sent to the browser; the record keeps all of it.
TEXT_LIMIT = 20000
# The events of a conversation sent on its first load; what came before stays in the record.
FIRST_LOAD = 1500
# How many earlier agents of one directory, and how many of their messages, history recall reaches.
EARLIER_AGENTS = 20
EARLIER_PROMPTS = 500


def adapter_of(vendor):
    if vendor == 'claude':
        from harness.agent_host.claude import ClaudeAdapter
        return ClaudeAdapter()
    if vendor == 'codex':
        from harness.agent_host.codex import CodexAdapter
        return CodexAdapter()
    return None


def clipped(value):
    if isinstance(value, str):
        return value if len(value) <= TEXT_LIMIT else value[:TEXT_LIMIT] + f'\n… ({len(value) - TEXT_LIMIT} more characters)'
    if isinstance(value, dict):
        return {k: clipped(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clipped(v) for v in value[:200]]
    return value


class Conversation:
    def __init__(self, agent, adapter):
        self.agent = agent
        self.adapter = adapter
        self.state = adapter.new_state()
        self.events = []
        self.offset = 0
        self.warnings = []
        self.denial = None     # the last action Codex's auto review refused, for `/approve`

    def lines(self):
        """The whole lines of the record after `offset`, from the record or, once the agent is closed, its gzip."""
        if self.agent.file(agentdir.RECORD).exists():
            entries, end = self.agent.read(self.offset)
            self.offset = end
            return entries
        entries = []
        try:
            with gzip.open(self.agent.file(agentdir.RECORD_GZ), 'rb') as stream:
                stream.seek(self.offset)
                position = self.offset
                for raw in stream:
                    if not raw.endswith(b'\n'):
                        break
                    try:
                        entry = json.loads(raw)
                    except ValueError:
                        entry = None
                    if isinstance(entry, dict):
                        entry['at'], entry['end'] = position, position + len(raw)
                        entries.append(entry)
                    position += len(raw)
                self.offset = position
        except (OSError, EOFError):
            pass
        return entries

    def read_on(self):
        for entry in self.lines():
            self.note_extra(entry)
            for event in self.adapter.fold(entry, self.state):
                event.setdefault('at', entry['at'])
                event.setdefault('t', entry.get('t'))
                if event['kind'] != 'state':
                    self.events.append(clipped(event))

    def note_extra(self, entry):
        """What a Codex app-server sends that its terminal screen keeps for a command: the warnings (`/warnings`)
        and the last denial of its auto review (`/approve`)."""
        line = entry.get('line', '')
        head = line[:80]
        if entry.get('s') != 'out' or not ('arning' in head or 'autoApprovalReview/completed' in head):
            return
        try:
            message = json.loads(line)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        method = str(message.get('method') or '')
        params = message.get('params') or {}
        if method.endswith(('warning', 'Warning')):
            self.warnings.append(str(params.get('message') or params.get('summary') or params)[:2000])
            del self.warnings[:-100]
        elif method == 'item/autoApprovalReview/completed' and (params.get('review') or {}).get('status') == 'denied':
            review = params['review']
            self.denial = dict(
                id=params.get('reviewId'), target_item_id=params.get('targetItemId'), turn_id=params.get('turnId'),
                started_at_ms=params.get('startedAtMs'), completed_at_ms=params.get('completedAtMs'), status='denied',
                risk_level=review.get('riskLevel'), user_authorization=review.get('userAuthorization'),
                rationale=review.get('rationale'), decision_source=params.get('decisionSource'),
                action=params.get('action'))


class Conversations:
    def __init__(self, root):
        self.root = root
        self.held = {}
        self.lock = threading.Lock()

    def agent(self, agent_id):
        if not isinstance(agent_id, str) or not AGENT_ID.match(agent_id):
            return None
        agent = agentdir.AgentDir(self.root / agent_id)
        return agent if agent.file(agentdir.START).exists() else None

    def get(self, agent_id):
        """The conversation read up to now, or None when there is no such agent."""
        with self.lock:
            held = self.held.get(agent_id)
            if held is None:
                agent = self.agent(agent_id)
                adapter = adapter_of(agent.start.get('vendor')) if agent else None
                if adapter is None:
                    return None
                held = self.held[agent_id] = Conversation(agent, adapter)
            held.read_on()
            return held

    def page(self, agent_id, after=-1):
        """The events from place `after` on, and what the record says the agent now is."""
        held = self.get(agent_id)
        if held is None:
            return None
        total = len(held.events)
        first = max(0, total - FIRST_LOAD) if after < 0 or after > total else after
        start = held.agent.start
        harness = start.get('harness') or {}
        state = held.state
        return dict(
            first=first, total=total, events=held.events[first:], reread=after > total,
            agent=dict(id=agent_id, vendor=start.get('vendor'), role=harness.get('role') or start.get('role'),
                       name=harness.get('name') or state.get('title') or agent_id, cwd=start.get('cwd'),
                       repository=harness.get('repository') or start.get('cwd')),
            turn_open=state['turn_open'], requests=[str(key) for key in state['requests']],
            session=state.get('session'), info=clipped(dict(state.get('info') or {})),
            background=state.get('background') or [], ended=state.get('ended'), limit=state.get('limit'),
            title=state.get('title'))

    def earlier_prompts(self, agent_id):
        """What the owner sent to the other agents that ran in this one's directory, oldest first."""
        held = self.get(agent_id)
        if held is None:
            return None
        cwd = held.agent.start.get('cwd')
        others = [a for a in agentdir.list_agents(self.root)
                  if a.id != agent_id and AGENT_ID.match(a.id) and a.start.get('cwd') == cwd]
        others.sort(key=lambda a: str(a.start.get('created') or ''))
        prompts = []
        for agent in others[-EARLIER_AGENTS:]:
            other = self.get(agent.id)
            if other is not None:
                prompts.extend(e['text'] for e in other.events
                               if e['kind'] == 'message' and e.get('role') == 'user' and not e.get('composed'))
        return prompts[-EARLIER_PROMPTS:]

    def known(self):
        """Every agent of the directory with what its record says, for when the Supervisor does not answer."""
        rows = []
        for agent in agentdir.list_agents(self.root):
            if not agent.file(agentdir.RECORD).exists():
                continue
            start = agent.start
            harness = start.get('harness') or {}
            rows.append(dict(id=agent.id, name=harness.get('name') or agent.id,
                             role=harness.get('role') or start.get('role'), vendor=start.get('vendor'),
                             state='unknown', created=start.get('created'), lane=harness.get('lane'),
                             round=harness.get('round'), investigation=harness.get('investigation'),
                             repository=harness.get('repository') or start.get('cwd')))
        return rows
