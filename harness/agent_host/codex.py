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

The adapter follows the Codex the hourly update installs: before it starts a
Codex agent it compares the schema `codex app-server generate-json-schema`
gives for what it uses with a kept copy, and on a difference it starts none and
raises it with the owner, leaving running agents.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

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
    'CommandExecutionRequestApprovalParams.json', 'CommandExecutionRequestApprovalResponse.json',
    'FileChangeRequestApprovalParams.json', 'FileChangeRequestApprovalResponse.json',
    'ToolRequestUserInputParams.json', 'ToolRequestUserInputResponse.json',
)
APPROVALS = ('item/commandExecution/requestApproval', 'item/fileChange/requestApproval',
             'item/permissions/requestApproval', 'applyPatchApproval', 'execCommandApproval')
QUESTIONS = ('item/tool/requestUserInput', 'mcpServer/elicitation/request')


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
        done = subprocess.run([codex, 'app-server', 'generate-json-schema', '--out', directory],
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
    operations = frozenset({'send_input', 'steer', 'interrupt', 'answer', 'set_model'})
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

    def launch(self, start, resume=False):
        self.check_schema()
        env = dict(os.environ)
        env.update(start.get('env') or {})
        return Launch(argv=[self.codex, 'app-server'], env=env, cwd=start['cwd'])

    # --- the record to events -------------------------------------------------------------------

    def new_state(self):
        state = super().new_state()
        state.update(next_id=1, init_id=None, initialized=False, thread_id_sent=None, thread_loaded=False,
                     turn_id=None, waiters={}, rate=None, model=None)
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
            if method and isinstance(identity, int):
                state['next_id'] = max(state['next_id'], identity + 1)
                if method == 'initialize':
                    state['init_id'] = identity
                elif method in ('thread/start', 'thread/resume'):
                    state['thread_id_sent'] = identity
            elif identity is not None and not method:
                # An answer to a request of the server's.
                if identity in state['requests']:
                    state['requests'].pop(identity)
                    events.append(dict(kind='request_closed', request_id=identity, how='answered'))
            if method == 'turn/start':
                # The model a turn was last started on, so one the owner set outlives this Supervisor.
                if (message.get('params') or {}).get('model'):
                    state['model'] = message['params']['model']
                text = ''.join(i.get('text', '') for i in (message.get('params') or {}).get('input') or [])
                events.append(dict(kind='message', role='user', text=text))
            return events
        if identity is not None and not method:
            waiter = state['waiters'].pop(identity, None)
            if identity == state['init_id'] and 'result' in message:
                state['initialized'] = True
            if identity == state['thread_id_sent'] and 'result' in message:
                state['thread_loaded'] = True
                thread = (message['result'] or {}).get('thread') or {}
                if thread.get('id'):
                    state['session'] = thread['id']
                    events.append(dict(kind='session', id=thread['id']))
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
            if thread.get('id') and thread['id'] != state.get('session'):
                state['session'] = thread['id']
                events.append(dict(kind='session', id=thread['id']))
        elif method == 'thread/status/changed':
            kind = (params.get('status') or {}).get('type')
            events.append(dict(kind='state', state={'active': 'running', 'idle': 'idle'}.get(kind, kind)))
        elif method == 'turn/started':
            state['turn_open'] = True
            state['limit'] = None
            state['turn_id'] = (params.get('turn') or {}).get('id')
            events.append(dict(kind='turn_started', turn_id=state['turn_id']))
        elif method == 'item/started':
            # A command is a tool use from when it starts, so a turn is followed while it runs.
            item = params.get('item') or {}
            if item.get('type') == 'commandExecution':
                events.append(dict(kind='tool_use', id=item.get('id'), name='commandExecution',
                                   input=item.get('command')))
        elif method == 'item/completed':
            item = params.get('item') or {}
            kind = item.get('type')
            if kind == 'agentMessage':
                events.append(dict(kind='message', role='assistant', text=item.get('text', '')))
            elif kind == 'commandExecution':
                events.append(dict(kind='tool_result', id=item.get('id'), is_error=bool(item.get('exitCode')),
                                   text=item.get('aggregatedOutput') or ''))
            elif kind not in ('userMessage', 'reasoning', None):
                events.append(dict(kind='tool_use', id=item.get('id'), name=kind, input=None))
        elif method == 'serverRequest/resolved':
            request = params.get('requestId')
            if request in state['requests']:
                state['requests'].pop(request)
                events.append(dict(kind='request_closed', request_id=request, how='withdrawn'))
        elif method == 'account/rateLimits/updated':
            state['rate'] = params.get('rateLimits') or {}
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
            ended = dict(kind='turn_ended', outcome=outcome)
            if outcome == 'failed' and (state.get('limit') or
                                        ((turn.get('error') or {}).get('codexErrorInfo') == 'usageLimitExceeded')):
                ended['outcome'] = 'usage_limit'
                ended['reset_at'] = (state.get('limit') or {}).get('reset_at') or self.reset_of(state.get('rate'))
            state['limit'] = dict(reset_at=ended.get('reset_at')) if ended['outcome'] == 'usage_limit' else None
            events.append(ended)
        return events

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

    async def request(self, link, state, method, params, timeout=60):
        identity, line, waiter = self.line(state, method, params)
        link.write(line)
        try:
            answer = await asyncio.wait_for(waiter, timeout)
        except asyncio.TimeoutError:
            state['waiters'].pop(identity, None)
            raise NeedsOwner(f'codex gave no answer to {method} in {timeout} seconds') from None
        if 'error' in answer:
            # An error answer is not retried.
            raise NeedsOwner(f'codex answered {method} with an error: {json.dumps(answer["error"])[:300]}')
        return answer.get('result')

    def thread_params(self, start):
        params = dict(cwd=start['cwd'], approvalPolicy='never', config=json.loads(json.dumps(start.get('codex_config') or {})))
        if start.get('model'):
            params['model'] = start['model']
        return params

    async def attach(self, link, state):
        link.data.setdefault('model', state.get('model') or link.start.get('model'))
        if state['init_id'] is None:
            await self.request(link, state, 'initialize', dict(
                clientInfo=dict(name='agent-harness', version='1'), capabilities={}))
            link.write(json.dumps({'method': 'initialized'}))
        elif not state['initialized']:
            # The Supervisor ended between its initialize and the answer: the answer is in the record
            # or comes; `initialize` is not sent again.
            await asyncio.wait_for(self.until(lambda: state['initialized']), 60)
        if state['thread_id_sent'] is None:
            session = link.start.get('session_id')
            if session:
                params = dict(self.thread_params(link.start), threadId=session)
                await self.request(link, state, 'thread/resume', params)
            else:
                await self.request(link, state, 'thread/start', self.thread_params(link.start))
        elif not state['thread_loaded']:
            await asyncio.wait_for(self.until(lambda: state['thread_loaded']), 60)

    async def until(self, function):
        while not function():
            await asyncio.sleep(0.02)

    async def operate(self, link, state, op, **arguments):
        self.check(op)
        thread = state.get('session')
        if op == 'send_input':
            params = dict(threadId=thread, input=[dict(type='text', text=arguments['text'])])
            if link.data.get('model'):
                params['model'] = link.data['model']
            if link.start.get('effort'):
                params['effort'] = link.start['effort']
            await self.request(link, state, 'turn/start', params)
        elif op == 'steer':
            if not state.get('turn_id'):
                raise Refused('no turn runs to steer')
            await self.request(link, state, 'turn/steer', dict(
                threadId=thread, expectedTurnId=state['turn_id'], input=[dict(type='text', text=arguments['text'])]))
        elif op == 'interrupt':
            if not state.get('turn_id'):
                raise Refused('no turn runs to interrupt')
            await self.request(link, state, 'turn/interrupt', dict(threadId=thread, turnId=state['turn_id']))
        elif op == 'set_model':
            link.data['model'] = arguments['model']
        elif op == 'answer':
            identity = arguments['request_id']
            held = state['requests'].get(identity)
            if held is None:
                raise Refused(f'{identity} is not an open request')
            method = held['message']['method']
            if method in QUESTIONS:
                result = {'answers': arguments.get('answers') or {}} if method == 'item/tool/requestUserInput' else \
                    {'action': 'accept' if arguments.get('allow') else 'decline', 'content': arguments.get('content')}
            elif method == 'item/permissions/requestApproval':
                result = {'permissions': {}, 'scope': 'turn'}
            else:
                result = {'decision': 'accept' if arguments.get('allow') else 'decline'}
            link.write(json.dumps({'id': identity, 'result': result}))
        return {}
