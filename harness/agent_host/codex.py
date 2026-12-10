"""The Codex adapter (docs/specs/agent-host.md item 6).

Codex runs as one `codex app-server` per agent holding one thread, spoken to
over standard input and output as JSON-RPC: `initialize` (not again after a
Supervisor restart), `thread/start`, `thread/resume`, `turn/start`,
`turn/steer`, `turn/interrupt` and the answers to the server's requests. A
usage limit is the turn error `usageLimitExceeded`, its reset from
`account/rateLimits/updated`. Request ids go on past the highest in the
record, and an error answer is not retried but raised with the owner.

The approval policy is `never`. What Codex reads is left to it: the `config` of
`thread/start` and `thread/resume` holds what `start.json` holds for it, and
no `-c` is passed, which 0.175.0 deprecates and limits to legacy keys.
`initialize` asks for `capabilities.experimentalApi`, without which the
app-server refuses its background terminals and a question put to the owner.

The guards (docs/specs/tool-approval.md item 2) are the `hooks` of that
config, which `start.json` holds, with a `state` made for each call: it trusts
each of them by the hash Codex computes and turns off the user's hooks of the
herdr integration, which `hooks/list` names. The hashes are asked of a separate
app-server, from an ephemeral thread started with the hooks and no turn, and
cached in the Supervisor's state directory under the Codex version and the
declaration. After the call, `hooks/list` of the thread must show them as they
were declared, enabled and trusted, and the herdr hooks disabled; until it has,
the thread is given no prompt, and when it does not the owner is told why.

The adapter follows the Codex the hourly update installs: before it starts a
Codex agent it compares the schema `codex app-server generate-json-schema`
gives for what it uses with a kept copy, and on a difference it starts none and
raises it with the owner, leaving running agents.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

from . import agentdir, guards
from .adapter import Adapter, Launch, NeedsOwner, Refused

KEPT_SCHEMA = Path(__file__).resolve().with_name('codex_schema.json')
# The schema files of what the adapter sends, reads and answers.
USED_SCHEMA = (
    'v1/InitializeParams.json', 'v1/InitializeResponse.json',
    'v2/ThreadStartParams.json', 'v2/ThreadStartResponse.json',
    'v2/ThreadResumeParams.json', 'v2/ThreadResumeResponse.json',
    'v2/TurnStartParams.json', 'v2/TurnStartResponse.json',
    'v2/TurnSteerParams.json', 'v2/TurnInterruptParams.json',
    'v2/HooksListParams.json', 'v2/HooksListResponse.json',
    'v2/ThreadStartedNotification.json', 'v2/ThreadStatusChangedNotification.json',
    'v2/TurnStartedNotification.json', 'v2/TurnCompletedNotification.json',
    'v2/ErrorNotification.json', 'v2/ItemStartedNotification.json', 'v2/ItemCompletedNotification.json',
    'v2/AccountRateLimitsUpdatedNotification.json', 'v2/ServerRequestResolvedNotification.json',
    'v2/ThreadInjectItemsParams.json', 'v2/ThreadSettingsUpdateParams.json',
    'v2/ThreadSettingsUpdatedNotification.json', 'v2/ThreadNameUpdatedNotification.json',
    'v2/ThreadTokenUsageUpdatedNotification.json', 'v2/TurnPlanUpdatedNotification.json',
    'v2/ThreadCompactStartParams.json', 'v2/ThreadShellCommandParams.json', 'v2/ReviewStartParams.json',
    'v2/ThreadBackgroundTerminalsListParams.json', 'v2/ThreadBackgroundTerminalsCleanParams.json',
    'v2/ThreadBackgroundTerminalsTerminateParams.json',
    'PermissionsRequestApprovalParams.json', 'PermissionsRequestApprovalResponse.json',
    'McpServerElicitationRequestParams.json', 'McpServerElicitationRequestResponse.json',
    'CommandExecutionRequestApprovalParams.json', 'CommandExecutionRequestApprovalResponse.json',
    'FileChangeRequestApprovalParams.json', 'FileChangeRequestApprovalResponse.json',
    'ToolRequestUserInputParams.json', 'ToolRequestUserInputResponse.json',
)
APPROVALS = ('item/commandExecution/requestApproval', 'item/fileChange/requestApproval',
             'item/permissions/requestApproval', 'applyPatchApproval', 'execCommandApproval')
QUESTIONS = ('item/tool/requestUserInput', 'mcpServer/elicitation/request')
# The methods that give a thread something to act on: none is sent to a thread whose guards have not been seen.
PROMPTING = frozenset({'turn/start', 'turn/steer', 'review/start', 'thread/compact/start', 'thread/shellCommand',
                       'thread/sample', 'thread/goal/set', 'thread/inject_items',
                       'thread/approveGuardianDeniedAction'})
# The name this adapter gives itself to the app-server it asks hashes of.
HASH_CLIENT = 'agent-harness-hooks'
HASH_TIMEOUT = 60
# The ids this adapter gives its inputs, which tell the owner's apart from the harness's in the record.
OWNER_INPUT = 'ah-owner-'
COMPOSED_INPUT = 'ah-composed-'
CONTROL_TIMEOUT = 180


def input_items(text, images):
    items = [dict(type='image', url=f'data:{i["media_type"]};base64,{i["data"]}') for i in images or []]
    if text or not items:
        items.append(dict(type='text', text=text))
    return items


def text_of_items(items):
    return ''.join(i.get('text', '') for i in items or [] if isinstance(i, dict))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def schema_summary(directory):
    """What the schema the installed Codex gives holds for what the adapter uses: a digest of each file and
    the names of its properties."""
    found = {}
    for name in USED_SCHEMA:
        path = Path(directory) / name
        if not path.exists():
            found[name] = None
            continue
        value = json.loads(path.read_text())
        found[name] = dict(sha256=hashlib.sha256(canonical(value).encode()).hexdigest(),
                           properties=sorted((value.get('properties') or {}).keys()))
    return found


def generate_schema(codex):
    with tempfile.TemporaryDirectory() as directory:
        done = subprocess.run([codex, 'app-server', 'generate-json-schema', '--experimental', '--out', directory],
                              capture_output=True, text=True, timeout=120)
        if done.returncode:
            raise NeedsOwner(f'{codex} app-server generate-json-schema ended {done.returncode}: {done.stderr.strip()[-200:]}')
        return schema_summary(directory)


def schema_difference(current, kept):
    differences = []
    for name in sorted(set(current) | set(kept)):
        if current.get(name) != kept.get(name):
            differences.append(name)
    return differences


class CodexAdapter(Adapter):
    vendor = 'codex'
    operations = frozenset({'send_input', 'steer', 'interrupt', 'answer', 'set_model', 'note', 'control'})
    can_resume = True

    def __init__(self, codex='codex', kept=None):
        self.codex = codex
        self.kept = Path(kept) if kept else KEPT_SCHEMA

    # --- the schema -----------------------------------------------------------------------------

    def check_schema(self):
        """Raise NeedsOwner when the schema the installed Codex gives differs from the kept copy. It is
        generated afresh before each Codex agent is started: the hourly update may have changed the binary."""
        if not self.kept.exists():
            raise NeedsOwner(f'no kept copy of the Codex schema at {self.kept}')
        kept = json.loads(self.kept.read_text()).get('files', {})
        different = schema_difference(generate_schema(self.codex), kept)
        if different:
            raise NeedsOwner(f'the schema of {self.codex} differs from the kept copy in {", ".join(different)}')

    def update_kept(self):
        files = generate_schema(self.codex)
        version = subprocess.run([self.codex, '--version'], capture_output=True, text=True).stdout.strip()
        self.kept.write_text(json.dumps(dict(codex=version, files=files), indent=1, sort_keys=True) + '\n')
        return version

    # --- argv and environment -------------------------------------------------------------------

    def declare(self, start):
        """Put the template's hooks into `start`, in place of any hooks its config held."""
        harness = start.get('harness') or {}
        investigation = harness.get('investigation') if harness.get('role') == 'investigate' else None
        try:
            hooks = guards.codex_hooks(self.guards.interpreter(), self.guards.checkout, investigation=investigation,
                                       checkout=harness.get('repository'))
        except guards.GuardError as error:
            raise NeedsOwner(str(error)) from error
        start['codex_config'] = dict(start.get('codex_config') or {}, hooks=hooks)
        start.pop('env_table', None)
        start['guards'] = True

    def environment(self, start):
        env = dict(os.environ)
        env.update(start.get('env') or {})
        return env

    def launch(self, start, resume=False):
        self.check_schema()
        return Launch(argv=[self.codex, 'app-server'], env=self.environment(start), cwd=start['cwd'])

    # --- the record to events -------------------------------------------------------------------

    def new_state(self):
        state = super().new_state()
        state.update(next_id=1, init_id=None, initialized=False, thread_id_sent=None, thread_loaded=False,
                     turn_id=None, waiters={}, rate=None, model=None, effort=None, collaboration=None, info={},
                     background=[], title=None, usage=None, sent_inputs={}, turn_inputs={})
        return state

    def new_process(self, state):
        state.update(init_id=None, initialized=False, thread_id_sent=None, thread_loaded=False, turn_id=None)

    def fold(self, entry, state):
        stream = entry.get('s')
        if stream not in ('in', 'out'):
            return self.fold_host_note(entry, state)
        try:
            message = json.loads(entry.get('line', ''))
        except ValueError:
            return []
        if not isinstance(message, dict):
            return []
        events = []
        method = message.get('method')
        identity = message.get('id')
        if stream == 'in':
            params = message.get('params') or {}
            if method and isinstance(identity, int):
                state['next_id'] = max(state['next_id'], identity + 1)
                if method == 'initialize':
                    state['init_id'] = identity
                elif method in ('thread/start', 'thread/resume'):
                    state['thread_id_sent'] = identity
                    # The owner replaced the conversation (`/clear`, `/new`, `/resume`): the old id is let go of at once.
                    if state.get('session') and params.get('threadId') != state['session']:
                        events.append(dict(kind='session_reset', old=state['session']))
                        state['session'] = None
                        state['title'] = None
                        state['thread_loaded'] = False
            elif identity is not None and not method:
                # An answer to a request of the server's.
                if identity in state['requests']:
                    state['requests'].pop(identity)
                    events.append(dict(kind='request_closed', request_id=identity, how='answered'))
            if method in ('turn/start', 'turn/steer'):
                # What a turn was last started on, so what the owner set outlives this Supervisor.
                for key, name in (('model', 'model'), ('effort', 'effort'), ('collaborationMode', 'collaboration')):
                    if params.get(key):
                        state[name] = params[key]
                client = str(params.get('clientUserMessageId') or '')
                event = dict(kind='message', role='user', text=text_of_items(params.get('input')),
                             composed=client.startswith(COMPOSED_INPUT), human=client.startswith(OWNER_INPUT))
                if client:
                    event['uuid'] = client
                    state['sent_inputs'][identity] = (method, client)
                images = sum(1 for i in params.get('input') or [] if i.get('type') in ('image', 'localImage'))
                if images:
                    event['images'] = images
                events.append(event)
            elif method == 'thread/inject_items':
                for item in params.get('items') or []:
                    events.append(dict(kind='message', role='user', composed=True, note=True,
                                       text=text_of_items(item.get('content'))))
            elif method == 'thread/settings/update':
                for key, name in (('model', 'model'), ('effort', 'effort'), ('collaborationMode', 'collaboration')):
                    if params.get(key):
                        state[name] = params[key]
            return events
        if identity is not None and not method:
            waiter = state['waiters'].pop(identity, None)
            if identity == state['init_id'] and 'result' in message:
                state['initialized'] = True
            if identity == state['thread_id_sent'] and 'result' in message:
                state['thread_loaded'] = True
                result = message['result'] or {}
                thread = result.get('thread') or {}
                if thread.get('id') and thread['id'] != state.get('session'):
                    state['session'] = thread['id']
                    events.append(dict(kind='session', id=thread['id']))
                if result.get('model'):
                    events.extend(self.learned(state, dict(model=result['model'])))
            sent = state['sent_inputs'].pop(identity, None)
            if sent and 'result' in message:
                method_sent, client = sent
                turn = ((message['result'] or {}).get('turn') or {}).get('id')
                if method_sent == 'turn/steer':
                    events.append(dict(kind='input_taken', uuid=client))
                elif turn:
                    state['turn_inputs'][turn] = client
                    if state.get('turn_id') == turn:
                        events.append(dict(kind='input_taken', uuid=client))
            if waiter is not None and not waiter.done():
                waiter.set_result(message)
            return events
        if identity is not None and method:
            if method in APPROVALS:
                state['requests'][identity] = dict(message=message)
                params = message.get('params') or {}
                events.append(dict(kind='approval_asked', request_id=identity, tool=method,
                                   input=params.get('command') or params, tool_use_id=params.get('itemId')))
            elif method in QUESTIONS:
                state['requests'][identity] = dict(message=message)
                events.append(dict(kind='question_asked', request_id=identity, input=message.get('params'),
                                   tool_use_id=(message.get('params') or {}).get('itemId')))
            return events
        params = message.get('params') or {}
        if method == 'thread/started':
            thread = params.get('thread') or {}
            # A subagent's thread is not this agent's conversation.
            if thread.get('id') and thread['id'] != state.get('session') and not thread.get('parentThreadId') \
                    and state.get('session') is None:
                state['session'] = thread['id']
                events.append(dict(kind='session', id=thread['id']))
        elif method and params.get('threadId') and state.get('session') and params['threadId'] != state['session']:
            return events    # another thread of this server's: a subagent's, whose turns are not the agent's
        elif method == 'thread/status/changed':
            kind = (params.get('status') or {}).get('type')
            events.append(dict(kind='state', state={'active': 'running', 'idle': 'idle'}.get(kind, kind)))
        elif method == 'turn/started':
            state['turn_open'] = True
            state['limit'] = None
            state['turn_id'] = (params.get('turn') or {}).get('id')
            events.append(dict(kind='turn_started', turn_id=state['turn_id']))
            if state['turn_id'] in state['turn_inputs']:
                events.append(dict(kind='input_taken', uuid=state['turn_inputs'][state['turn_id']]))
        elif method == 'item/started':
            # A command is a tool use from when it starts, so a turn is followed while it runs.
            item = params.get('item') or {}
            if item.get('type') == 'commandExecution':
                events.append(dict(kind='tool_use', id=item.get('id'), name='commandExecution',
                                   input=item.get('command')))
                state['background'] = [t for t in state['background'] if t['id'] != item.get('processId')]
        elif method == 'item/completed':
            item = params.get('item') or {}
            kind = item.get('type')
            if kind == 'agentMessage':
                events.append(dict(kind='message', role='assistant', text=item.get('text', '')))
            elif kind == 'commandExecution':
                events.append(dict(kind='tool_result', id=item.get('id'), is_error=bool(item.get('exitCode')),
                                   text=item.get('aggregatedOutput') or ''))
            elif kind == 'reasoning':
                text = '\n'.join(str(x) for x in item.get('summary') or [] if x)
                if text:
                    events.append(dict(kind='thinking', text=text))
            elif kind == 'plan':
                events.append(dict(kind='message', role='assistant', text=item.get('text', '')))
            elif kind == 'contextCompaction':
                events.append(dict(kind='message', role='assistant', text='The conversation was compacted.'))
            elif kind not in ('userMessage', None):
                detail = {k: v for k, v in item.items() if k not in ('id', 'type', 'result') and v is not None}
                events.append(dict(kind='tool_use', id=item.get('id'), name=kind, input=detail or None))
                if item.get('result') is not None:
                    events.append(dict(kind='tool_result', id=item.get('id'), is_error=bool(item.get('error')),
                                       text=json.dumps(item['result'], ensure_ascii=False)[:20000]))
        elif method == 'serverRequest/resolved':
            request = params.get('requestId')
            if request in state['requests']:
                state['requests'].pop(request)
                events.append(dict(kind='request_closed', request_id=request, how='withdrawn'))
        elif method == 'account/rateLimits/updated':
            state['rate'] = params.get('rateLimits') or {}
        elif method == 'turn/plan/updated':
            events.append(dict(kind='checklist', items=[
                dict(text=step.get('step'), status=step.get('status')) for step in params.get('plan') or []]))
        elif method == 'thread/name/updated':
            state['title'] = params.get('threadName') or params.get('name')
            events.append(dict(kind='title', title=state['title']))
        elif method == 'thread/tokenUsage/updated':
            state['usage'] = params.get('tokenUsage')
        elif method == 'thread/settings/updated':
            settings = params.get('threadSettings') or {}
            sandbox = settings.get('sandboxPolicy') or {}
            events.extend(self.learned(state, dict(
                model=settings.get('model'), effort=settings.get('effort'),
                approval_policy=settings.get('approvalPolicy'), sandbox=sandbox.get('type'),
                collaboration=(settings.get('collaborationMode') or {}).get('mode'))))
        elif method == 'error':
            info = (params.get('error') or {}).get('codexErrorInfo')
            if info == 'usageLimitExceeded' and not params.get('willRetry'):
                state['limit'] = dict(reset_at=self.reset_of(state.get('rate')))
        elif method == 'turn/completed':
            turn = params.get('turn') or {}
            status = turn.get('status')
            state['turn_open'] = False
            state['turn_id'] = None
            outcome = {'completed': 'completed', 'interrupted': 'interrupted'}.get(status, 'failed')
            ended = dict(kind='turn_ended', outcome=outcome, turn_id=turn.get('id'))
            if turn.get('id') in state['turn_inputs']:
                ended['input_uuid'] = state['turn_inputs'].pop(turn['id'])
            if outcome == 'failed' and (turn.get('error') or {}).get('message'):
                ended['text'] = turn['error']['message']
            if outcome == 'failed' and (state.get('limit') or
                                        ((turn.get('error') or {}).get('codexErrorInfo') == 'usageLimitExceeded')):
                ended['outcome'] = 'usage_limit'
                ended['reset_at'] = (state.get('limit') or {}).get('reset_at') or self.reset_of(state.get('rate'))
            state['limit'] = dict(reset_at=ended.get('reset_at')) if ended['outcome'] == 'usage_limit' else None
            events.append(ended)
        return events

    def learned(self, state, changed):
        changed = {k: v for k, v in changed.items() if v is not None and state['info'].get(k) != v}
        if not changed:
            return []
        state['info'].update(changed)
        return [dict(kind='info', **changed)]

    def server_info(self, link, state):
        return dict(now=dict(state['info']), title=state['title'], usage=state['usage'],
                    rate_limits=state['rate'], thread=state.get('session'), turn=state.get('turn_id'))

    @staticmethod
    def reset_of(rate):
        windows = [w for w in ((rate or {}).get('primary'), (rate or {}).get('secondary')) if w]
        full = [w for w in windows if (w.get('usedPercent') or 0) >= 100]
        chosen = full or windows
        return max((w.get('resetsAt') for w in chosen if w.get('resetsAt')), default=None)

    # --- speaking ---------------------------------------------------------------------------------

    def line(self, state, method, params, expect=True):
        identity = state['next_id']
        state['next_id'] += 1
        message = {'id': identity, 'method': method, 'params': params}
        waiter = None
        if expect:
            waiter = asyncio.get_running_loop().create_future()
            state['waiters'][identity] = waiter
        return identity, json.dumps(message), waiter

    async def answer_to(self, link, state, method, params, timeout):
        identity, line, waiter = self.line(state, method, params)
        link.write(line)
        try:
            return await asyncio.wait_for(waiter, timeout)
        except asyncio.TimeoutError:
            state['waiters'].pop(identity, None)
            return None

    async def request(self, link, state, method, params, timeout=60):
        answer = await self.answer_to(link, state, method, params, timeout)
        if answer is None:
            raise NeedsOwner(f'codex gave no answer to {method} in {timeout} seconds')
        if 'error' in answer:
            # An error answer is not retried.
            raise NeedsOwner(f'codex answered {method} with an error: {json.dumps(answer["error"])[:300]}')
        return answer.get('result')

    async def ask(self, link, state, method, params, timeout=CONTROL_TIMEOUT):
        """A request of the owner's, whose refusal is told to whoever asked and to nobody else."""
        answer = await self.answer_to(link, state, method, params, timeout)
        if answer is None:
            raise Refused(f'codex gave no answer to {method} in {timeout} seconds')
        if 'error' in answer:
            raise Refused(f'codex refused {method}: {(answer["error"] or {}).get("message")}')
        return answer.get('result')

    def thread_params(self, start):
        params = dict(cwd=start['cwd'], approvalPolicy='never', config=json.loads(json.dumps(start.get('codex_config') or {})))
        if start.get('model'):
            params['model'] = start['model']
        if start.get('sandbox'):
            params['sandbox'] = start['sandbox']
        return params

    # --- the guards -------------------------------------------------------------------------------

    async def guarded_thread(self, link, state, method, params, refused=NeedsOwner):
        """`thread/start` or `thread/resume` with the guards in its config, and the thread's hooks seen to be
        them before anything is given to it. An error answer is raised as `refused`."""
        if not link.start.get('guards'):
            # An agent made before the guards were declared gets them, saved, here.
            start = link.agent.start
            self.declare(start)
            link.agent.save_start(start)
            link.start = start
        link.data['unchecked'] = True
        hooks = link.start['codex_config']['hooks']
        cwd = params.get('cwd') or link.start['cwd']
        hashes, cache = await self.hook_hashes(link.start, hooks, cwd)
        listed = await self.request(link, state, 'hooks/list', dict(cwds=[cwd]))
        herdr_off = {hook['key']: dict(enabled=False) for hook in guards.listed_hooks(listed)
                     if hook.get('key') and guards.is_herdr(hook)}
        config = dict(params.get('config') or {})
        config['hooks'] = dict(hooks, state={**guards.trust_state(hashes), **herdr_off})
        answer = await self.answer_to(link, state, method, dict(params, config=config), CONTROL_TIMEOUT)
        if answer is None:
            raise refused(f'codex gave no answer to {method} in {CONTROL_TIMEOUT} seconds')
        if 'error' in answer:
            raise refused(f'codex refused {method}: {json.dumps(answer["error"])[:300]}')
        result = answer.get('result')
        await self.check_thread(link, state, ((result or {}).get('thread') or {}).get('id'), cache)
        return result

    async def check_thread(self, link, state, thread, cache=None):
        """Raise NeedsOwner unless the thread's own hook list shows the guards as declared."""
        hooks = link.start['codex_config']['hooks']
        try:
            if not thread:
                raise NeedsOwner('codex named no thread')
            listed = await self.request(link, state, 'hooks/list', dict(threadId=thread))
        except NeedsOwner as error:
            raise NeedsOwner(f'the thread gets no prompt, since its hooks cannot be listed: {error}') from error
        wrong = guards.problems(hooks, guards.listed_hooks(listed))
        if wrong:
            if cache is not None and any('untrusted' in line or 'modified' in line for line in wrong):
                cache.unlink(missing_ok=True)
            raise NeedsOwner(f'the thread gets no prompt, since its hooks are not the guards: {", and ".join(wrong)}')
        cursor = link.agent.cursor
        cursor['hooks_checked'] = state['thread_id_sent']
        link.agent.save_cursor(cursor)
        link.data.pop('unchecked', None)

    def require_checked(self, link, state):
        if not link.start.get('guards'):
            return
        if link.data.get('unchecked') or link.agent.cursor.get('hooks_checked') != state['thread_id_sent']:
            raise Refused('the thread gets no prompt: its guards have not been seen to run')

    async def codex_version(self, env):
        process = await asyncio.create_subprocess_exec(self.codex, '--version', env=env, stdin=subprocess.DEVNULL,
                                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            out, _ = await asyncio.wait_for(process.communicate(), HASH_TIMEOUT)
        except asyncio.TimeoutError:
            process.kill()
            raise NeedsOwner(f'{self.codex} --version did not answer in {HASH_TIMEOUT} seconds')
        if process.returncode:
            raise NeedsOwner(f'{self.codex} --version ended {process.returncode}')
        return out.decode('utf-8', 'replace').strip()

    async def hook_hashes(self, start, hooks, cwd):
        """({key: hash}, the file they are cached in or None). A cache entry that cannot be read is a miss."""
        env = self.environment(start)
        cache = None
        if self.guards.state is not None:
            key = hashlib.sha256(canonical([await self.codex_version(env), hooks]).encode()).hexdigest()
            cache = Path(self.guards.state) / 'codex-hooks' / f'{key}.json'
            found = agentdir.read_json(cache)
            if isinstance(found, dict) and len(found) == len(guards.declared(hooks)) \
                    and all(isinstance(value, str) for value in found.values()):
                return found, cache
        found = await self.ask_hashes(env, hooks, cwd)
        if cache is not None:
            try:
                cache.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                agentdir.write_json(cache, found)
            except OSError:
                cache = None    # asked again next time
        return found, cache

    async def ask_hashes(self, env, hooks, cwd):
        """The hash Codex computes for each of `hooks`: what `hooks/list` gives, by the id of an ephemeral thread
        started with them, with no `state` and no turn, in an app-server of its own."""
        try:
            process = await asyncio.create_subprocess_exec(
                self.codex, 'app-server', env=env, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, limit=16 * 1024 * 1024)
        except OSError as error:
            raise NeedsOwner(f'{self.codex} app-server could not start to compute the hashes of the guards: '
                             f'{error}') from error

        def send(message):
            process.stdin.write((json.dumps(message) + '\n').encode())

        async def call(identity, method, params):
            send(dict(id=identity, method=method, params=params))
            await process.stdin.drain()
            while True:
                line = await process.stdout.readline()
                if not line:
                    raise NeedsOwner(f'codex app-server ended before it answered {method}')
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if message.get('id') == identity and 'method' not in message:
                    if 'error' in message:
                        raise NeedsOwner(f'codex answered {method} with an error: {json.dumps(message["error"])[:300]}')
                    return message.get('result') or {}

        async def exchange():
            await call(1, 'initialize', dict(clientInfo=dict(name=HASH_CLIENT, version='1'),
                                             capabilities=dict(experimentalApi=True)))
            send(dict(method='initialized'))
            started = await call(2, 'thread/start', dict(cwd=cwd, ephemeral=True, config=dict(hooks=hooks)))
            return await call(3, 'hooks/list', dict(threadId=(started.get('thread') or {}).get('id')))

        try:
            listed = await asyncio.wait_for(exchange(), HASH_TIMEOUT)
            return guards.hashes_of(hooks, guards.listed_hooks(listed))
        except asyncio.TimeoutError as error:
            raise NeedsOwner(f'codex did not give the hashes of the guards in {HASH_TIMEOUT} seconds') from error
        except (OSError, guards.GuardError) as error:
            raise NeedsOwner(f'the hashes of the guards cannot be had from codex: {error}') from error
        finally:
            with contextlib.suppress(OSError):
                process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), 5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()

    # --- attaching and operating ----------------------------------------------------------------------

    async def attach(self, link, state):
        link.data.setdefault('model', state.get('model') or link.start.get('model'))
        link.data.setdefault('effort', state.get('effort') or link.start.get('effort'))
        link.data.setdefault('collaboration', state.get('collaboration'))
        if state['init_id'] is None:
            await self.request(link, state, 'initialize', dict(
                clientInfo=dict(name='agent-harness', version='1'), capabilities=dict(experimentalApi=True)))
            link.write(json.dumps({'method': 'initialized'}))
        elif not state['initialized']:
            # The Supervisor ended between its initialize and the answer: the answer is in the record
            # or comes; `initialize` is not sent again.
            await asyncio.wait_for(self.until(lambda: state['initialized']), 60)
        if state['thread_id_sent'] is None:
            session = link.start.get('session_id') or link.start.get('resume_from')
            params = self.thread_params(link.start)
            if session:
                await self.guarded_thread(link, state, 'thread/resume', dict(params, threadId=session))
            else:
                await self.guarded_thread(link, state, 'thread/start', params)
            return
        if not state['thread_loaded']:
            await asyncio.wait_for(self.until(lambda: state['thread_loaded']), 60)
        # The Supervisor ended before it had seen the thread's hooks.
        if link.start.get('guards') and link.agent.cursor.get('hooks_checked') != state['thread_id_sent']:
            await self.check_thread(link, state, state.get('session'))

    async def until(self, function):
        while not function():
            await asyncio.sleep(0.02)

    def turn_params(self, link, state, arguments):
        client = (COMPOSED_INPUT if arguments.get('composed') else OWNER_INPUT) + \
            (arguments.get('uuid') or uuid.uuid4().hex)
        return client, dict(threadId=state.get('session'), clientUserMessageId=client,
                            input=input_items(arguments.get('text', ''), arguments.get('images')))

    async def operate(self, link, state, op, **arguments):
        self.check(op)
        thread = state.get('session')
        if op in ('send_input', 'steer', 'note') or (op == 'control' and arguments.get('method') in PROMPTING):
            self.require_checked(link, state)
        if op == 'send_input':
            client, params = self.turn_params(link, state, arguments)
            for key in ('model', 'effort'):
                if link.data.get(key):
                    params[key] = link.data[key]
            if link.data.get('collaboration'):
                params['collaborationMode'] = link.data['collaboration']
            result = await self.request(link, state, 'turn/start', params)
            return dict(uuid=client, turn_id=((result or {}).get('turn') or {}).get('id'))
        if op == 'steer':
            if not state.get('turn_id'):
                raise Refused('no turn runs to steer')
            client, params = self.turn_params(link, state, arguments)
            # A turn that ended meanwhile makes this fail, and the caller then starts one.
            await self.ask(link, state, 'turn/steer', dict(params, expectedTurnId=state['turn_id']), 60)
            return dict(uuid=client)
        if op == 'note':
            await self.ask(link, state, 'thread/inject_items', dict(threadId=thread, items=[dict(
                type='message', role='user', content=[dict(type='input_text', text=arguments['text'])])]), 60)
            return {}
        if op == 'interrupt':
            if not state.get('turn_id'):
                raise Refused('no turn runs to interrupt')
            await self.request(link, state, 'turn/interrupt', dict(threadId=thread, turnId=state['turn_id']))
        elif op == 'set_model':
            link.data['model'] = arguments['model']
        elif op == 'control':
            return await self.control(link, state, arguments.get('method'), arguments.get('params'))
        elif op == 'answer':
            link.write(json.dumps({'id': arguments['request_id'], 'result': self.answer_of(state, arguments)}))
        return {}

    async def control(self, link, state, method, params):
        """One method of the app-server's for the owner. `$thread` and `$turn` stand for this agent's thread and
        running turn. A thread started or resumed here gets what the agent's first one got."""
        if not isinstance(method, str) or not method:
            raise Refused('a control request names a method')
        if params is not None:
            params = dict(params)
            for key, value in list(params.items()):
                if value == '$thread':
                    params[key] = state.get('session')
                elif value == '$turn':
                    if not state.get('turn_id'):
                        raise Refused('no turn runs')
                    params[key] = state['turn_id']
        if method in ('thread/start', 'thread/resume'):
            base = self.thread_params(link.start)
            base.pop('model', None)
            if link.data.get('model'):
                base['model'] = link.data['model']
            params = guards.merged(base, params or {})
            result = await self.guarded_thread(link, state, method, params, refused=Refused)
        else:
            result = await self.ask(link, state, method, params)
        if method in ('thread/settings/update', 'turn/settings/update'):
            for key, name in (('model', 'model'), ('effort', 'effort'), ('collaborationMode', 'collaboration')):
                if (params or {}).get(key):
                    link.data[name] = params[key]
        return result if isinstance(result, dict) else dict(result=result)

    def answer_of(self, state, arguments):
        identity = arguments['request_id']
        held = state['requests'].get(identity)
        if held is None:
            raise Refused(f'{identity} is not an open request')
        method = held['message']['method']
        allow = arguments.get('allow', False)
        if method == 'item/tool/requestUserInput':
            return {'answers': arguments.get('answers') or {}}
        if method == 'mcpServer/elicitation/request':
            return {'action': 'accept' if allow else 'decline', 'content': arguments.get('content')}
        if method == 'item/permissions/requestApproval':
            wanted = (held['message'].get('params') or {}).get('permissions') or {}
            return {'permissions': wanted if allow else {}, 'scope': 'session' if arguments.get('always') else 'turn'}
        if method in ('applyPatchApproval', 'execCommandApproval'):
            return {'decision': ('approved_for_session' if arguments.get('always') else 'approved') if allow else 'denied'}
        return {'decision': ('acceptForSession' if arguments.get('always') else 'accept') if allow else 'decline'}
