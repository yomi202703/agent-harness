"""The agents the host runs, as the Supervisor holds them (docs/specs/leave-herdr.md items 8 and 9).

A hosted agent's session is registered here, by the Supervisor itself, when the
vendor reports its session or thread id, bound to the vendor's process, so that
`show`, `whoami`, `admit` and `/inv` find its commands as its own. What herdr
tells of a session in a pane the agent's own record tells here: working while a
turn is open, blocked while a request of the vendor's waits for the owner,
waiting once its `result` or `turn/completed` has been read, closed when its
record ends with its exit.

A text for such a session goes to it as a user message through the host: a
notice at once to a vendor that holds it until the running turn ends, and to
another once the turn has ended; the hand-off is when the record shows the
message taken. A `tell` goes at once into the running turn, a kept message when
the agent is free, and a main session gets what `human_input_stale.py` gives
one in herdr at its start, without a turn, and ahead of each message of the
owner's.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import uuid

from harness.agent_host import agentdir
from harness.agent_host.adapter import NeedsOwner, Refused

from . import roles

ROOT = Path(__file__).resolve().parents[2]
START_NOTE = '[agent-harness] The owner started this main session from the chat page.'
MARKER = '.agent-harness.json'
# How long a message just written to a free agent has to show as taken.
TAKEN_SECONDS = 60
REGISTER_SECONDS = 30
GONE_STATUSES = ('closed', 'ended')


class Hosted:
    def __init__(self, resident, service):
        self.resident = resident
        self.engine = resident.engine
        self.service = service
        self.taking = {}          # input uuid -> future, done when the record shows the input taken
        self.recovered = False
        self.starting = asyncio.Lock()
        service.on_event = self.event

    async def recover(self):
        await self.service.recover()
        self.recovered = True

    # --- what the record says -------------------------------------------------------------------

    def sessions_of(self, agent_id):
        return [s for s in self.engine.s['sessions'].values() if s.get('hosted') == agent_id]

    def session_of(self, runtime):
        """The registered session the agent's vendor process now holds."""
        identity = runtime.state.get('session')
        if not identity:
            return None
        from .supervisor import session_key
        session = self.engine.s['sessions'].get(session_key(runtime.agent.start.get('vendor'), identity))
        return session if session and session.get('hosted') == runtime.agent.id else None

    def register(self, runtime):
        from .supervisor import precise_start, session_key
        identity, pid = runtime.state.get('session'), runtime.state.get('pid')
        if not identity or not pid or runtime.state.get('ended'):
            return
        started = precise_start(pid)
        if started is None:
            return
        start = runtime.agent.start
        vendor = start.get('vendor')
        if vendor not in ('claude', 'codex'):
            return
        key = session_key(vendor, identity)
        current = self.engine.s['sessions'].get(key)
        if (current and current.get('hosted') == runtime.agent.id and current.get('pid') == pid
                and current.get('start') == started and not current.get('ended_instance')):
            return
        harness = start.get('harness') or {}
        self.engine.register_hosted(
            key, vendor, identity, dict(pid=pid, start=started), agent_id=runtime.agent.id,
            repository=harness.get('repository') or start.get('cwd'), name=harness.get('name'),
            queues_input=runtime.adapter.queues_input)

    def refresh(self, runtime):
        if runtime.status == 'attached':
            self.register(runtime)
            session = self.session_of(runtime)
            if session:
                response = ('blocked' if runtime.state['requests'] else
                            'working' if runtime.state['turn_open'] else 'waiting')
                self.engine.observe_hosted(session['key'], response)
            return
        for session in self.sessions_of(runtime.agent.id):
            if session.get('ended_instance'):
                continue
            if runtime.status in GONE_STATUSES:
                self.engine.close_hosted(session['key'])
            else:
                session.update(liveness='unknown', response='unknown')

    def sync(self):
        """Every hosted session as its agent now is; one whose agent this Supervisor no longer holds after it has
        taken its agents back has ended."""
        for runtime in list(self.service.runtimes.values()):
            self.refresh(runtime)
        if not self.recovered:
            return
        for session in list(self.engine.s['sessions'].values()):
            if (session.get('hosted') and session.get('liveness') != 'closed' and not session.get('ended_instance')
                    and session['hosted'] not in self.service.runtimes):
                self.engine.close_hosted(session['key'])

    def event(self, runtime, event):
        kind = event['kind']
        news = event['at'] >= runtime.handled
        if kind == 'session':
            self.register(runtime)
        elif kind == 'input_taken' and news:
            self.taken(runtime, str(event.get('uuid')))
        elif kind == 'turn_ended' and news:
            for session in self.sessions_of(runtime.agent.id):
                self.engine.hosted_turn_ended(session['key'])
        if kind in ('session', 'turn_started', 'turn_ended', 'approval_asked', 'question_asked', 'request_closed'):
            self.refresh(runtime)
            self.resident.mark('agent')

    def taken(self, runtime, identity):
        for wanted, future in list(self.taking.items()):
            if identity.endswith(wanted) and not future.done():
                future.set_result(True)
        for session in self.sessions_of(runtime.agent.id):
            self.engine.hosted_taken(session['key'], identity)

    # --- the notices ----------------------------------------------------------------------------

    def attached(self, agent_id):
        runtime = self.service.runtimes.get(agent_id)
        return runtime if runtime is not None and runtime.status == 'attached' else None

    async def wake(self, attempt):
        """The route `host`: the notice's text as a message the Supervisor composes."""
        session = self.engine.s['sessions'][attempt['session']]
        runtime = self.attached(session.get('hosted'))
        if runtime is None or runtime.state.get('session') != session.get('native'):
            return dict(result='nothing_sent', reason='the hosted agent is not attached to this session')
        identity = str(uuid.uuid4())
        stored = self.engine.s['attempts'].get(attempt['id'])
        if stored is None:
            return dict(result='nothing_sent', reason='the notice was resolved meanwhile')
        stored['input_uuid'] = identity
        arguments = dict(text=attempt['text'], composed=True, uuid=identity)
        if runtime.adapter.queues_input:
            arguments['priority'] = 'later'
        try:
            await self.service.operate(runtime.agent.id, 'send_input', **arguments)
        except Refused as error:
            return dict(result='nothing_sent', reason=str(error))
        return dict(result='submitted', accepted=True)

    async def send_once(self, agent_id, text):
        """One text sent once and not kept."""
        arguments = dict(text=text, composed=True)
        runtime = self.service.get(agent_id)
        if runtime.adapter.queues_input:
            arguments['priority'] = 'later'
        return await self.service.operate(agent_id, 'send_input', **arguments)

    # --- the owner's messages -------------------------------------------------------------------

    async def backup(self, runtime):
        """What `human_input_stale.py` gives a main session in herdr, added to the session's context without
        starting a turn."""
        from .supervisor import queue_home
        session = self.session_of(runtime)
        if session is None:
            return None
        repository = queue_home(runtime.agent.start.get('cwd')) or queue_home(ROOT)
        if not repository:
            return None
        found = self.engine.backup_for(session, repository, uuid.uuid4().hex)
        if not found.get('text'):
            return None
        try:
            await self.service.operate(runtime.agent.id, 'note', text=found['text'])
        except (Refused, NeedsOwner, OSError) as error:
            self.engine.result(found['attempt'], dict(result='nothing_sent', reason=str(error)))
        else:
            self.engine.result(found['attempt'], dict(result='submitted'))
        self.engine.registry.save()
        return found['text']

    async def deliver(self, runtime, text, composed, images=None, now=False):
        """One message into the agent, into the running turn when there is one."""
        agent_id = runtime.agent.id
        arguments = dict(text=text, composed=composed)
        if images:
            arguments['images'] = images
        if runtime.adapter.queues_input:
            if now:
                arguments['priority'] = 'now'
            return await self.service.operate(agent_id, 'send_input', **arguments)
        if runtime.state['turn_open']:
            try:
                return await self.service.operate(agent_id, 'steer', **arguments)
            except Refused:
                pass    # the turn ended meanwhile: the message starts one
        return await self.service.operate(agent_id, 'send_input', **arguments)

    async def message(self, agent_id, text, images=None, now=False):
        """A message of the owner's. A main session is first given what waits for it."""
        runtime = self.service.get(agent_id)
        if runtime.status != 'attached':
            raise Refused(f'{agent_id} is {runtime.status}, not attached')
        if (runtime.agent.start.get('harness') or {}).get('role') == 'main':
            await self.backup(runtime)
        return await self.deliver(runtime, text, False, images, now)

    async def tell(self, agent_id, text):
        """The main session's `tell`: sent at once, refused at once when the agent is gone."""
        runtime = self.attached(agent_id)
        if runtime is None:
            raise Refused('the agent is gone, so nothing is sent')
        return await self.deliver(runtime, text, True)

    async def hand(self, agent_id, text):
        """One kept message, when the agent is free: `started`, `held` (it is not free, nothing was sent),
        `unsent`, or `unstarted` (sent, and not seen taken)."""
        runtime = self.service.runtimes.get(agent_id)
        if runtime is None or runtime.status in GONE_STATUSES:
            return dict(outcome='unsent', reason='the agent is gone')
        if runtime.status != 'attached' or runtime.state['turn_open'] or runtime.state['requests']:
            return dict(outcome='held')
        identity = str(uuid.uuid4())
        future = asyncio.get_running_loop().create_future()
        self.taking[identity] = future
        try:
            try:
                await self.service.operate(agent_id, 'send_input', text=text, composed=True, uuid=identity)
            except (Refused, NeedsOwner, OSError) as error:
                return dict(outcome='unsent', reason=str(error))
            try:
                await asyncio.wait_for(future, TAKEN_SECONDS)
            except asyncio.TimeoutError:
                return dict(outcome='unstarted')
            return dict(outcome='started')
        finally:
            self.taking.pop(identity, None)

    # --- starting a role ------------------------------------------------------------------------

    def choice(self, role):
        """The provider, model and effort of a workflow role: models.toml on main, and nothing the asker names.
        An isolated Supervisor's config may name its own."""
        config = self.resident.config
        named = ((config.get('agents') or {}).get('choices') or {}).get(role)
        if named:
            return named
        providers = roles.workers()
        try:
            found = providers.committed_choice(role)
            if self.resident.lists:
                providers.check_offered(role, found, self.resident.lists)
        except providers.ChoiceRefused as error:
            raise roles.Refused(str(error)) from error
        return found

    async def start_role(self, message):
        async with self.starting:
            return await self._start_role(message)

    async def _start_role(self, message):
        role = message.get('harness_role')
        if role not in roles.ROLES:
            raise Refused(f'role is one of {", ".join(roles.ROLES)}')
        if not message.get('repository'):
            raise Refused('a role is started in a repository')
        repository = main_checkout(message['repository'])
        if not (repository / MARKER).is_file():
            raise Refused(f'{repository} holds no {MARKER}')
        harness = dict(role=role, repository=str(repository))
        cwd = repository
        if role == 'main':
            vendor = message.get('vendor') or 'claude'
            model, effort = message.get('model'), message.get('effort')
            harness['name'] = f'main {repository.name}'
        else:
            chosen = self.choice(role)
            vendor, model, effort = chosen['provider'], chosen['model'], chosen['effort']
            if message.get('vendor') and message['vendor'] != vendor:
                raise Refused(f'role {role} runs on {vendor}, as harness/config/models.toml names it')
        investigation = None
        if role == 'investigate':
            investigation = component(message.get('investigation'))
            self.check_investigation_free(repository, investigation)
            harness.update(investigation=investigation, name=investigation)
        elif role in ('writer', 'reviewer'):
            lane = component(message.get('lane'))
            number = int(message.get('round') or 1)
            harness.update(lane=lane, round=number, name=f'{lane} r{number} {role}')
            cwd = Path(message.get('cwd') or repository).resolve()
        params = await asyncio.to_thread(roles.start_of, role, vendor, model, effort,
                                         investigation=investigation, checkout=str(repository))
        agent_id = await self.service.start_agent(vendor=vendor, cwd=str(cwd), harness=harness, **params)
        runtime = self.service.get(agent_id)
        if investigation:
            record_investigator(repository, investigation, runtime)
        if role == 'main':
            # Claude Code names its session only once it is sent something: a note that starts no turn.
            if not runtime.state.get('session'):
                await self.service.operate(agent_id, 'note', text=START_NOTE)
            if await self.service.wait(lambda: self.session_of(runtime), REGISTER_SECONDS):
                await self.backup(runtime)
        if message.get('prompt'):
            await self.deliver(runtime, message['prompt'], bool(message.get('composed')))
        return agent_id

    def check_investigation_free(self, repository, name):
        status = agentdir.read_json(repository / '_dev/explore' / name / 'status.json', {})
        herdr = status.get('herdr') or {}
        if herdr.get('ledger'):
            raise Refused(f'investigation {name} has its agent in herdr')
        runtime = self.service.runtimes.get(herdr.get('host_agent'))
        if runtime is not None and runtime.status not in GONE_STATUSES:
            raise Refused(f'investigation {name} has an agent already: {runtime.agent.id}')

    async def continue_as(self, agent_id, session, fork=False, replace=False, prompt=None):
        """A new agent started as `agent_id` was, that takes up the conversation `session`: the owner's
        `/resume`, `/branch`, `/fork` and `/restart`. With `replace` the old one is closed first, and the new one
        is the investigation's agent where the old one was."""
        async with self.starting:
            runtime = self.service.get(agent_id)
            if not session:
                raise Refused('there is no conversation to take up')
            start = runtime.agent.start
            harness = dict(start.get('harness') or {})
            if not replace:
                # A second agent of a role is not the role's agent: the record of the work still names the first.
                if harness.get('name'):
                    harness['name'] = f'{harness["name"]} ({"branch" if fork else "resumed"})'
                for key in ('investigation', 'lane', 'round'):
                    harness.pop(key, None)
                if harness.get('role') in roles.WORKFLOW_ROLES:
                    harness['role'] = 'main'
            fields = {key: start[key] for key in ('role', 'model', 'effort', 'permission_mode', 'env', 'settings',
                                                  'codex_config', 'disallowed_tools', 'sandbox', 'approval_policy',
                                                  'herdr_argv') if start.get(key) is not None}
            if replace:
                await self.service.close_agent(agent_id)
            new = await self.service.start_agent(vendor=start['vendor'], cwd=start['cwd'], harness=harness or None,
                                                 resume_from=session, fork=bool(fork), **fields)
            started = self.service.get(new)
            if replace and harness.get('investigation'):
                record_investigator(Path(harness['repository']), harness['investigation'], started)
        if prompt:
            await self.deliver(started, prompt, False)
        return new

    # --- the requests of control.sock -----------------------------------------------------------

    async def handle(self, message):
        op = message['op']
        if op == 'agent_start' and message.get('harness_role'):
            return dict(id=await self.start_role(message))
        if op == 'agent_message':
            return dict(result=await self.message(message['id'], message.get('text', ''), message.get('images'),
                                                  bool(message.get('now'))) or {})
        if op == 'agent_tell':
            return dict(result=await self.tell(message['id'], message['text']) or {})
        if op == 'agent_hand':
            return await self.hand(message['id'], message['text'])
        if op == 'agent_continue':
            return dict(id=await self.continue_as(message['id'], message.get('session'), bool(message.get('fork')),
                                                  bool(message.get('replace')), message.get('prompt')))
        return await self.service.handle(message)


def component(value):
    value = str(value or '')
    if not value or value.startswith('.') or '/' in value or '\0' in value or len(value) > 128:
        raise Refused(f'{value!r} is not a name')
    return value


def main_checkout(path):
    """The main checkout of the repository `path` is in."""
    from .supervisor import main_root
    try:
        return main_root(Path(path).expanduser()).resolve()
    except Exception as error:
        raise Refused(f'{path} is in no git repository') from error


def record_investigator(repository, name, runtime):
    """The investigation's record names the hosted agent as its agent, where one in herdr names its ledger. An
    investigation this start begins gets the draft and the record a start in herdr makes."""
    sys.path.append(str(ROOT / 'scripts'))
    import investigate
    import investigation_tools
    directory = repository / '_dev/explore' / name
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with investigate.investigation_lock.locked(directory):
        path = directory / 'status.json'
        status = agentdir.read_json(path, None)
        if status is None:
            draft = directory / f'{name}.md'
            if not draft.exists():
                template = investigate.SPEC_TEMPLATE.read_text(encoding='utf-8')
                draft.write_text(template.replace('{name}', name), encoding='utf-8')
            status = {'state': 'running', 'spec': f'docs/specs/{name}.md', 'started_at': investigate.now(),
                      'draft': draft.relative_to(repository).as_posix(), 'agent_state': 'discussing',
                      investigation_tools.RECORD: investigation_tools.fresh()}
        status['herdr'] = dict(host_agent=runtime.agent.id, host_directory=str(runtime.agent.path))
        status['provider'] = runtime.agent.start.get('vendor')
        agentdir.write_json(path, status)
