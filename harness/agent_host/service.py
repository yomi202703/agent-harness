"""What the Supervisor's `serve` does with its agents (docs/specs/agent-host.md items 2 to 8).

`AgentService` starts an agent through a host, reads the record on from the
offset it has handled, folds it into events through the agent's adapter,
turns operations into lines for the host's FIFO, takes its agents back after
its own restart, resumes an agent whose process ended with its host, and
closes an agent by the word to close. It names no vendor: it reads what the
adapter declares.

An agent comes back in one of two ways. A host that is alive is taken up
again: the record is folded from its start into the adapter's state, the FIFO
is opened under `writer.lock` after the host's answer to SIGUSR1, and the
adapter attaches to a vendor that may be mid-turn, taking up the vendor's open
requests once each by id. A host that is gone, with a record that has no exit
line or whose vendor exited without the word to close, is started again with
the vendor's resume form and `start.json`.
"""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import time
import tomllib

from . import agentdir, fifo
from .adapter import GO_ON, Link, NeedsOwner, Refused

ROLES = ('owner', 'worker')
# Go-on messages sent to a worker in a row, with no turn completed between, before it is raised with the owner.
GO_ON_LIMIT = 3
POLL = 0.03


class Runtime:
    """One agent, as this Supervisor holds it."""

    def __init__(self, service, agent, adapter):
        self.service = service
        self.agent = agent
        self.adapter = adapter
        self.state = adapter.new_state()
        self.events = []
        self.offset = 0
        self.writer = fifo.Writer(agent, service.loop)
        self.link = Link(agent=agent, start=agent.start, write=self.write_line)
        self.status = 'new'          # new, attached, resuming, ended, unattached, closed
        self.live = False            # the record up to now has been read; what comes is news
        self.pump_task = None
        self.timer = None
        self.closing = False
        self.raised = list(agent.cursor.get('raised', []))
        # What an earlier Supervisor had handled of the record: folding it again rebuilds the state, but what was
        # done about it then is not done again.
        self.handled = agent.cursor.get('offset', 0)
        self.operations = asyncio.Lock()
        self.turns = 0               # turns the record shows ended, and how the last one did
        self.last_outcome = None

    # --- lines to the host ----------------------------------------------------------------------

    def write_line(self, line):
        if '\n' in line:
            raise ValueError('a line has no newline inside it')
        self.writer.send(line.encode('utf-8') + b'\n')

    # --- the cursor -----------------------------------------------------------------------------

    def save(self, **changes):
        cursor = self.agent.cursor
        cursor.update(offset=self.offset, raised=self.raised)
        cursor.update(changes)
        self.agent.save_cursor(cursor)

    @property
    def role(self):
        return self.agent.start.get('role', 'worker')

    def summary(self):
        start = self.agent.start
        return dict(id=self.agent.id, vendor=start.get('vendor'), role=self.role, status=self.status,
                    turn_open=self.state['turn_open'], session=self.state.get('session'),
                    open_requests=sorted(map(str, self.state['requests'])), raised=self.raised,
                    limit=self.state.get('limit'), host_alive=self.agent.host_alive(), cwd=start.get('cwd'),
                    harness=start.get('harness') or {}, created=start.get('created'),
                    title=self.state.get('title'), turns=self.turns, last_outcome=self.last_outcome)


class AgentService:
    def __init__(self, root, adapters, *, settings_path=None, clock=time.time, grace=None, poll=POLL, loop=None):
        self.root = Path(root)
        self.factories = adapters
        self.adapters = {}
        self.settings_path = Path(settings_path) if settings_path else None
        self.clock = clock
        self.grace = grace
        self.poll = poll
        self.loop = loop or asyncio.get_event_loop()
        self.runtimes = {}
        self.tasks = set()
        self.watcher = None
        self.notices = []
        # Called with (runtime, event) for each event as it is read, so the Supervisor can register a session when
        # the vendor names it (docs/specs/leave-herdr.md item 8).
        self.on_event = None

    # --- adapters -------------------------------------------------------------------------------

    def raise_with_owner(self, reason, runtime=None):
        """Something only the owner can settle. It is kept in the agent's cursor, and in `owner-notices.jsonl` of the
        agents root, and shown by `agent list` and `agent events`; the owner's channel for it is leave-herdr's."""
        notice = dict(at=self.clock(), agent=runtime.agent.id if runtime else None, reason=str(reason))
        self.notices.append(notice)
        if runtime is not None:
            runtime.raised.append(dict(at=notice['at'], reason=notice['reason']))
            runtime.save()
        try:
            agentdir.private_directory(self.root)
            with open(self.root / 'owner-notices.jsonl', 'a') as stream:
                stream.write(json.dumps(notice) + '\n')
            os.chmod(self.root / 'owner-notices.jsonl', 0o600)
        except OSError:
            pass
        return notice

    def adapter(self, vendor):
        if vendor not in self.adapters:
            if vendor not in self.factories:
                raise Refused(f'no adapter for {vendor}')
            self.adapters[vendor] = self.factories[vendor]()
        return self.adapters[vendor]

    def spawn(self, coroutine):
        task = asyncio.ensure_future(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def env_table(self):
        if not self.settings_path:
            return {}
        try:
            table = tomllib.loads(self.settings_path.read_text()).get('env', {})
        except (OSError, ValueError):
            return {}
        return {str(k): str(v) for k, v in table.items()}

    # --- starting an agent ----------------------------------------------------------------------

    async def start_agent(self, vendor, cwd, role='worker', model=None, effort=None, permission_mode='default',
                          prompt=None, env=None, settings=None, codex_config=None, composed=False,
                          disallowed_tools=None, sandbox=None, approval_policy=None, herdr_argv=None, harness=None,
                          resume_from=None, fork=False):
        if role not in ROLES:
            raise Refused(f'role is one of {", ".join(ROLES)}')
        if self.watcher is None:
            self.watcher = self.spawn(self.watch_hosts())
        adapter = self.adapter(vendor)
        start = dict(vendor=vendor, role=role, model=model, effort=effort, permission_mode=permission_mode,
                     cwd=str(Path(cwd).resolve()), env=dict(env or {}), settings=settings or {},
                     env_table=self.env_table(), codex_config=codex_config or {}, session_id=None,
                     created=self.clock())
        # What a role of the harness's is started with and which one it is (docs/specs/leave-herdr.md items 8, 9).
        start.update({key: value for key, value in dict(
            disallowed_tools=disallowed_tools, sandbox=sandbox, approval_policy=approval_policy,
            herdr_argv=herdr_argv, harness=harness, resume_from=resume_from, fork=fork or None).items() if value})
        # Judged before anything is made: an argv that cannot be built, or a mode that is refused, leaves no directory.
        try:
            launch = adapter.launch(start)
        except NeedsOwner as error:
            self.raise_with_owner(error)
            raise
        agent = agentdir.AgentDir(self.root / agentdir.new_agent_id())
        agent.create(start)
        runtime = Runtime(self, agent, adapter)
        self.runtimes[agent.id] = runtime
        try:
            await self.run_host(runtime, launch)
            await self.attach(runtime)
        except (NeedsOwner, Refused, fifo.HostGone, OSError, asyncio.TimeoutError) as error:
            await self.fail(runtime, error)
            raise
        if prompt:
            await self.operate(agent.id, 'send_input', text=prompt, composed=composed)
        return agent.id

    async def run_host(self, runtime, launch):
        # The host notes the start of its vendor after it has opened its FIFO, so its note, not its lock or a record
        # an earlier host wrote, tells that the FIFO can be opened.
        before = runtime.agent.record_size()
        runtime.agent.spawn_host(launch.argv, launch.env, launch.cwd, grace=self.grace)
        alive = await self.wait(lambda: runtime.agent.host_alive() and any(
            entry.get('s') == 'start' for entry in runtime.agent.read(before)[0]), 15)
        if not alive:
            raise fifo.HostGone(f'{runtime.agent.id}: the host did not start')

    async def wait(self, function, timeout, interval=0.02):
        until = time.monotonic() + timeout
        while True:
            value = function()
            if value:
                return value
            if time.monotonic() >= until:
                return value
            await asyncio.sleep(interval)

    async def attach(self, runtime, before=0):
        """Open the FIFO under the lock, wait for the host's answer, then attach the adapter to the vendor the
        record shows started after `before` starts."""
        runtime.writer.take_lock()
        runtime.writer.reopen()
        await runtime.writer.handshake()
        runtime.link.start = runtime.agent.start
        if runtime.pump_task is None:
            runtime.pump_task = self.spawn(self.pump(runtime))
        # The adapter attaches to the process the record shows, so the pump has read its start first.
        if not await self.wait(lambda: runtime.state['started'] > before, 15):
            raise fifo.HostGone(f'{runtime.agent.id}: the record shows no start of the vendor')
        runtime.writer.on_gone = lambda: self.gone(runtime)
        await runtime.adapter.attach(runtime.link, runtime.state)
        runtime.status = 'attached'
        runtime.live = True

    async def fail(self, runtime, error):
        self.raise_with_owner(error, runtime)
        if isinstance(error, NeedsOwner) or isinstance(error, Refused):
            await self.close_agent(runtime.agent.id, quiet=True)
        else:
            runtime.status = 'unattached'

    # --- the record -----------------------------------------------------------------------------

    def ingest(self, runtime, entry):
        for event in runtime.adapter.fold(entry, runtime.state):
            event.setdefault('at', entry['at'])
            event.setdefault('t', entry.get('t'))
            runtime.events.append(event)
            self.react(runtime, event)

    def react(self, runtime, event):
        kind = event['kind']
        if kind in ('session', 'session_reset'):
            # After a `/clear` the old id leaves `start.json` at once, and the new one is written when it comes.
            identity = event.get('id') if kind == 'session' else None
            start = runtime.agent.start
            if start.get('session_id') != identity and (kind == 'session' or event['at'] >= runtime.handled):
                start['session_id'] = identity
                runtime.agent.save_start(start)
                runtime.link.start = start
        elif kind == 'turn_started':
            self.cancel_timer(runtime)
        elif kind == 'turn_ended':
            runtime.turns += 1
            runtime.last_outcome = event['outcome']
            if event['outcome'] == 'completed' and event['at'] >= runtime.handled:
                runtime.save(goon_streak=0)
            if event['outcome'] == 'usage_limit' and event.get('reset_at') is not None:
                self.schedule_reset(runtime, event['reset_at'])
        elif kind == 'process_ended':
            if runtime.live and not event['closing'] and not runtime.closing and runtime.status == 'attached':
                runtime.status = 'ended'
                self.spawn(self.process_ended(runtime))
        if self.on_event is not None:
            try:
                self.on_event(runtime, event)
            except Exception as error:  # the record goes on being read whatever the listener does
                self.raise_with_owner(f'handling {kind} failed: {error}', runtime)

    async def watch_hosts(self):
        """A host killed with its vendor leaves no exit line in the record, so a lock that nobody holds any more
        is how an agent whose process ended with its host is found while this Supervisor runs."""
        while True:
            await asyncio.sleep(max(self.poll * 10, 0.2))
            for runtime in list(self.runtimes.values()):
                if runtime.status == 'attached' and runtime.live and not runtime.closing \
                        and not runtime.agent.host_alive():
                    # The host's last lines are read first: an exit line with the word to close is no death.
                    entries, end = runtime.agent.read(runtime.offset)
                    for entry in entries:
                        self.ingest(runtime, entry)
                    if entries:
                        runtime.offset = end
                    if runtime.status == 'attached':
                        runtime.status = 'ended'
                        self.spawn(self.process_ended(runtime))

    async def pump(self, runtime):
        while True:
            entries, end = runtime.agent.read(runtime.offset)
            for entry in entries:
                self.ingest(runtime, entry)
            if entries:
                runtime.offset = end
                runtime.save()
            await asyncio.sleep(self.poll)

    def catch_up(self, runtime):
        entries, end = runtime.agent.read(0)
        for entry in entries:
            self.ingest(runtime, entry)
        runtime.offset = end
        return entries

    # --- taking agents back, resuming -----------------------------------------------------------

    async def recover(self):
        if self.watcher is None:
            self.watcher = self.spawn(self.watch_hosts())
        for agent in agentdir.list_agents(self.root):
            try:
                await self.adopt(agent)
            except Exception as error:  # one agent that cannot be taken back does not stop the others
                runtime = self.runtimes.get(agent.id)
                if runtime is not None:
                    self.raise_with_owner(f'taking it back failed: {error}', runtime)
                    runtime.status = 'unattached'

    async def adopt(self, agent):
        if not agent.file(agentdir.RECORD).exists():
            return    # closed: its record is gzipped
        start = agent.start
        adapter = self.adapter(start.get('vendor'))
        runtime = Runtime(self, agent, adapter)
        self.runtimes[agent.id] = runtime
        entries = self.catch_up(runtime)
        control = agentdir.last_control(entries)
        if control and control['s'] == 'exit' and control.get('closing'):
            runtime.status = 'closed'
            agent.gzip_record()
            return
        try:
            runtime.writer.take_lock()
        except fifo.WriterHeld as error:
            runtime.status = 'unattached'
            self.raise_with_owner(error, runtime)
            return
        if agent.host_alive():
            try:
                await self.attach(runtime, before=runtime.state['started'] - 1)
            except fifo.HostGone:
                await self.dead(runtime, control)
            return
        await self.dead(runtime, control)

    async def dead(self, runtime, control):
        """The host is gone, and the record shows no exit with the word to close."""
        if control is None:
            await self.resume(runtime, fresh=True)
        elif not runtime.adapter.can_resume:
            runtime.status = 'ended'
            self.raise_with_owner('the process ended and the adapter declares no resume', runtime)
        else:
            await self.resume(runtime)

    async def process_ended(self, runtime):
        """The vendor exited with no word to close: the host exited with it."""
        if not runtime.adapter.can_resume:
            self.raise_with_owner('the process ended and the adapter declares no resume', runtime)
            return
        await self.resume(runtime)

    async def resume(self, runtime, fresh=False):
        """A new host with the vendor's resume form and `start.json` (item 8)."""
        runtime.status = 'resuming'
        runtime.live = False
        cut_off = bool(runtime.state['turn_open'])
        before = runtime.state['started']
        await runtime.adapter.detach(runtime.link)
        try:
            launch = runtime.adapter.launch(runtime.agent.start, resume=not fresh and bool(runtime.agent.start.get('session_id')))
            await self.run_host(runtime, launch)
            await self.attach(runtime, before=before)
        except (NeedsOwner, Refused, fifo.HostGone, OSError, asyncio.TimeoutError) as error:
            runtime.status = 'ended'
            self.raise_with_owner(f'resume failed: {error}', runtime)
            return
        if fresh or not cut_off:
            return
        await self.go_on(runtime)

    async def go_on(self, runtime):
        """An owner's session waits for the owner's next input, and the turn without an end was marked as cut off
        by the fold. A worker is sent one message to go on, without the last message again."""
        if runtime.role == 'owner':
            return
        cursor = runtime.agent.cursor
        streak = cursor.get('goon_streak', 0)
        if streak >= GO_ON_LIMIT:
            self.raise_with_owner(f'{streak} go-on messages in a row did not end a turn', runtime)
            return
        runtime.save(goon_streak=streak + 1)
        await self.send_composed(runtime, GO_ON)

    async def send_composed(self, runtime, text):
        """A message the Supervisor composes. What only the owner can settle was raised with them by `run`, and no
        caller waits for this one."""
        try:
            await self.run(runtime, 'send_input', text=text, composed=True)
        except NeedsOwner:
            pass

    async def run(self, runtime, op, **arguments):
        """One operation through the agent's adapter, one at a time; an error answer is not retried but raised with
        the owner. A `control` request waits for no other operation and holds none back."""
        async with (contextlib.nullcontext() if op == 'control' else runtime.operations):
            try:
                return await runtime.adapter.operate(runtime.link, runtime.state, op, **arguments)
            except NeedsOwner as error:
                self.raise_with_owner(error, runtime)
                raise

    def gone(self, runtime):
        """The host's FIFO has no reader any more."""
        if runtime.live and not runtime.closing and runtime.status == 'attached':
            if not runtime.agent.host_alive():
                runtime.status = 'ended'
                if runtime.adapter.can_resume:
                    self.spawn(self.process_ended(runtime))

    # --- usage limits ---------------------------------------------------------------------------

    def cancel_timer(self, runtime):
        if runtime.timer is not None:
            runtime.timer.cancel()
            runtime.timer = None

    def schedule_reset(self, runtime, reset_at):
        self.cancel_timer(runtime)
        handled = runtime.agent.cursor.get('limit_handled', [])
        if reset_at in handled:
            return
        delay = max(0.0, float(reset_at) - self.clock())
        runtime.timer = self.loop.call_later(delay, lambda: self.spawn(self.at_reset(runtime, reset_at)))

    async def at_reset(self, runtime, reset_at):
        """At a usage limit's reset the same is done for every agent stopped at it: one go-on message; the owner
        can cancel it for an owner's session."""
        cursor = runtime.agent.cursor
        if reset_at in cursor.get('limit_handled', []) or reset_at in cursor.get('limit_cancelled', []):
            return
        if runtime.status != 'attached' or not runtime.state.get('limit'):
            return
        runtime.save(limit_handled=cursor.get('limit_handled', []) + [reset_at])
        await self.send_composed(runtime, GO_ON)

    def cancel_reset(self, agent_id):
        runtime = self.get(agent_id)
        if runtime.role != 'owner':
            raise Refused('only the reset of an owner\'s session is cancelled')
        limit = runtime.state.get('limit')
        if not limit or limit.get('reset_at') is None:
            raise Refused('the agent is stopped at no usage limit')
        cursor = runtime.agent.cursor
        runtime.save(limit_cancelled=cursor.get('limit_cancelled', []) + [limit['reset_at']])
        self.cancel_timer(runtime)

    # --- operations -----------------------------------------------------------------------------

    def get(self, agent_id):
        runtime = self.runtimes.get(agent_id)
        if runtime is None:
            raise Refused(f'no agent {agent_id}')
        return runtime

    async def operate(self, agent_id, op, **arguments):
        runtime = self.get(agent_id)
        runtime.adapter.check(op)
        if runtime.status != 'attached':
            raise Refused(f'{agent_id} is {runtime.status}, not attached')
        if op in ('send_input', 'steer'):
            arguments.setdefault('composed', False)
        return await self.run(runtime, op, **arguments)

    def info(self, agent_id):
        runtime = self.get(agent_id)
        return dict(runtime.summary(), start={k: v for k, v in runtime.agent.start.items() if k != 'env'},
                    vendor_info=runtime.adapter.server_info(runtime.link, runtime.state),
                    operations=sorted(runtime.adapter.operations))

    def events(self, agent_id, after=-1):
        runtime = self.get(agent_id)
        found = [e for e in runtime.events if e['at'] > after]
        return dict(events=found, offset=runtime.offset, raised=runtime.raised)

    def listing(self):
        return [r.summary() for r in self.runtimes.values()]

    # --- closing --------------------------------------------------------------------------------

    async def close_agent(self, agent_id, quiet=False):
        """The word to close is SIGTERM to the host, which closes the vendor's input, waits a bounded time and
        ends it. The record is gzipped; nothing is removed."""
        runtime = self.get(agent_id)
        runtime.closing = True
        self.cancel_timer(runtime)
        agent = runtime.agent
        pid = agent.host_pid()
        if pid and agent.host_alive():
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            await self.wait(lambda: not agent.host_alive(), (self.grace or 30) + 15)
        # What the host wrote last is read before the pump ends.
        entries, end = agent.read(runtime.offset)
        for entry in entries:
            self.ingest(runtime, entry)
        runtime.offset = end
        try:
            await runtime.adapter.detach(runtime.link)
        except Exception:
            pass
        if runtime.pump_task is not None:
            runtime.pump_task.cancel()
            runtime.pump_task = None
        runtime.writer.close()
        runtime.status = 'closed'
        runtime.save()
        agent.gzip_record()
        return dict(closed=agent.id)

    async def stop(self):
        """This Supervisor ends: every adapter detaches and every lock is released, and no host or vendor is
        touched."""
        for runtime in self.runtimes.values():
            self.cancel_timer(runtime)
            if runtime.pump_task is not None:
                runtime.pump_task.cancel()
            try:
                await runtime.adapter.detach(runtime.link)
            except Exception:
                pass
            runtime.writer.close()
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    # --- the requests of control.sock -----------------------------------------------------------

    async def handle(self, message):
        op = message['op']
        if op == 'agent_start':
            fields = {k: message[k] for k in ('vendor', 'cwd') if k in message}
            for key in ('role', 'model', 'effort', 'permission_mode', 'prompt', 'env', 'settings', 'codex_config'):
                if message.get(key) is not None:
                    fields[key] = message[key]
            return dict(id=await self.start_agent(**fields))
        if op == 'agent_list':
            return dict(agents=self.listing(), notices=self.notices)
        if op == 'agent_events':
            return self.events(message['id'], message.get('after', -1))
        if op == 'agent_info':
            return self.info(message['id'])
        if op == 'agent_close':
            return await self.close_agent(message['id'])
        if op == 'agent_cancel_reset':
            self.cancel_reset(message['id'])
            return {}
        if op == 'agent_op':
            arguments = dict(message.get('arguments') or {})
            return dict(result=await self.operate(message['id'], message['name'], **arguments) or {})
        raise ValueError('unsupported operation')


def load_adapter(spec):
    """An adapter named by a config entry: a Python file and the class in it (isolated tests' stand-ins)."""
    module_spec = importlib.util.spec_from_file_location('agent_host_adapter_' + Path(spec['python']).stem, spec['python'])
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return getattr(module, spec['class'])(**spec.get('arguments', {}))


def default_factories(config=None):
    """The adapters of this work, built when first wanted, and any the config names."""
    config = config or {}

    def claude():
        from .claude import ClaudeAdapter
        return ClaudeAdapter(cli_path=config.get('claude_cli'))

    def codex():
        from .codex import CodexAdapter
        return CodexAdapter(codex=config.get('codex', 'codex'), kept=config.get('codex_schema'))

    factories = dict(claude=claude, codex=codex)
    for name, spec in (config.get('adapters') or {}).items():
        factories[name] = (lambda spec=spec: load_adapter(spec))
    return factories
