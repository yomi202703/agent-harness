"""The Claude Code adapter (docs/specs/agent-host.md item 5).

Claude Code runs through `claude-agent-sdk`, pinned in requirements.txt, with a
`Transport` of this adapter's own that writes through the host's FIFO and reads
the record, so the SDK neither starts nor ends the process: its `close()` and
`end_input()` only detach it from the host. Only this module imports
`claude_agent_sdk`, and only inside functions, so `show`, `audit`, `whoami` and
the item 10 command run without it.

The argv is what the pinned SDK's own transport builds for the same options,
with the CLI the SDK bundles (not the installed `claude`), the stream-json
input and output, `--permission-prompt-tool stdio`, `--permission-mode` with
the mode `start.json` names (never `dontAsk`), `--setting-sources project` and
an inline `--settings` that holds the template of `start.json`,
`crossSessionInbound` `refuse` and the `[env]` entries read when the agent was
started. No hook is registered here.
"""
from __future__ import annotations

import asyncio
import json
import os

from .adapter import Adapter, Launch, NeedsOwner, Refused

PERMISSION_MODES = ('default', 'acceptEdits', 'plan', 'bypassPermissions', 'auto')
# What the SDK's own transport adds to the environment of the CLI beyond the options' `env`,
# and what this adapter adds so the process reports its state.
EMIT_STATE = 'CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS'
APPROVAL_SUBTYPES = ('can_use_tool',)
QUESTION_SUBTYPES = ('elicitation', 'user_dialog', 'ask_user_question')


def sdk():
    import claude_agent_sdk
    return claude_agent_sdk


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict):
            if block.get('type') == 'text':
                parts.append(block.get('text', ''))
            elif block.get('type') == 'tool_result':
                inner = block.get('content')
                parts.append(inner if isinstance(inner, str) else text_of(inner))
    return '\n'.join(p for p in parts if p)


def settings_of(start):
    """The `--settings` value: the settings of the role as tool-approval gives them, which `start.json` holds,
    and the two entries this work owns."""
    settings = json.loads(json.dumps(start.get('settings') or {}))
    settings['crossSessionInbound'] = 'refuse'
    environment = dict(settings.get('env') or {})
    environment.update(start.get('env_table') or {})
    if environment:
        settings['env'] = environment
    return settings


class ClaudeAdapter(Adapter):
    vendor = 'claude'
    operations = frozenset({'send_input', 'steer', 'interrupt', 'answer', 'set_model', 'set_permission_mode'})
    can_resume = True

    def __init__(self, cli_path=None):
        # A path to another CLI is for the tests' stand-in only; the agent's own is the one the SDK bundles.
        self.cli_path = cli_path

    # --- argv and environment -------------------------------------------------------------------

    def bundled_cli(self):
        from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
        found = SubprocessCLITransport(prompt='', options=sdk().ClaudeAgentOptions())._find_bundled_cli()
        if not found:
            raise NeedsOwner('claude-agent-sdk bundles no Claude Code for this machine')
        return found

    def options(self, start, resume=False, client=False):
        mode = start.get('permission_mode') or 'default'
        if mode not in PERMISSION_MODES:
            raise Refused(f'permission mode {mode} is not one an agent is started with')
        keyword = dict(
            model=start.get('model') or None, effort=start.get('effort') or None, permission_mode=mode,
            cwd=start['cwd'], setting_sources=['project'], settings=json.dumps(settings_of(start)),
            env=dict(start.get('env') or {}),
            system_prompt={'type': 'preset', 'preset': 'claude_code'},
            resume=(start.get('session_id') or None) if resume else None)
        if not client:
            keyword['permission_prompt_tool_name'] = 'stdio'
            keyword['cli_path'] = self.cli_path or self.bundled_cli()
        return sdk().ClaudeAgentOptions(**keyword)

    def launch(self, start, resume=False):
        from claude_agent_sdk._internal.transport import subprocess_cli as module
        options = self.options(start, resume=resume)
        transport = module.SubprocessCLITransport(prompt='', options=options)
        argv = transport._build_command()
        inherited = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        env = {**inherited, 'CLAUDE_CODE_ENTRYPOINT': 'sdk-py', **options.env,
               'CLAUDE_AGENT_SDK_VERSION': sdk().__version__}
        env.pop(module.DERIVED_CLIENT_APP_ENV, None)
        if options.client_app is not None:
            env[module.EXPLICIT_CLIENT_APP_ENV] = options.client_app
        if not any(key.upper() == module._SDK_READS_SESSION_STATE_ENV for key in env):
            env[module._SDK_READS_SESSION_STATE_ENV] = '1'
        env['PWD'] = str(options.cwd)
        env[EMIT_STATE] = '1'
        return Launch(argv=argv, env=env, cwd=str(options.cwd))

    # --- the record to events -------------------------------------------------------------------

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
        kind = message.get('type')
        if stream == 'in':
            if kind == 'user':
                events.append(dict(kind='message', role='user', text=text_of(message.get('message', {}).get('content')),
                                   composed=bool(message.get('client_composed'))))
            elif kind == 'control_response':
                request_id = (message.get('response') or {}).get('request_id')
                if request_id in state['requests']:
                    state['requests'].pop(request_id)
                    events.append(dict(kind='request_closed', request_id=request_id, how='answered'))
            return events
        session = message.get('session_id')
        if session and session != 'default' and session != state.get('session'):
            state['session'] = session
            events.append(dict(kind='session', id=session))
        if kind == 'control_request':
            request = message.get('request') or {}
            subtype = request.get('subtype')
            identity = message.get('request_id')
            if subtype in APPROVAL_SUBTYPES and request.get('tool_name') != 'AskUserQuestion':
                state['requests'][identity] = dict(message=message)
                events.append(dict(kind='approval_asked', request_id=identity, tool=request.get('tool_name'),
                                   input=request.get('input'), tool_use_id=request.get('tool_use_id')))
            elif subtype in APPROVAL_SUBTYPES or subtype in QUESTION_SUBTYPES:
                state['requests'][identity] = dict(message=message)
                events.append(dict(kind='question_asked', request_id=identity, input=request.get('input'),
                                   tool_use_id=request.get('tool_use_id')))
        elif kind == 'control_cancel_request':
            identity = message.get('request_id')
            if identity in state['requests']:
                state['requests'].pop(identity)
                events.append(dict(kind='request_closed', request_id=identity, how='withdrawn'))
        elif kind == 'system':
            subtype = message.get('subtype')
            if subtype == 'session_state_changed':
                value = message.get('state')
                events.append(dict(kind='state', state=value))
                if value == 'running' and not state['turn_open']:
                    state['turn_open'] = True
                    state['limit'] = None
                    events.append(dict(kind='turn_started'))
        elif kind == 'assistant':
            if not state['turn_open']:
                state['turn_open'] = True
                state['limit'] = None
                events.append(dict(kind='turn_started'))
            for block in (message.get('message') or {}).get('content') or []:
                if block.get('type') == 'text':
                    events.append(dict(kind='message', role='assistant', text=block.get('text', '')))
                elif block.get('type') == 'tool_use':
                    events.append(dict(kind='tool_use', id=block.get('id'), name=block.get('name'),
                                       input=block.get('input')))
        elif kind == 'user':
            for block in (message.get('message') or {}).get('content') or []:
                if isinstance(block, dict) and block.get('type') == 'tool_result':
                    events.append(dict(kind='tool_result', id=block.get('tool_use_id'), is_error=bool(block.get('is_error')),
                                       text=text_of(block.get('content'))))
        elif kind == 'rate_limit_event':
            info = message.get('rate_limit_info') or {}
            if info.get('status') == 'rejected':
                state['limit'] = dict(reset_at=info.get('resetsAt'))
        elif kind == 'result':
            outcome = 'completed'
            reset = None
            reason = str(message.get('terminal_reason') or message.get('subtype') or '')
            if message.get('is_error'):
                outcome = 'usage_limit' if state.get('limit') else 'failed'
                reset = (state.get('limit') or {}).get('reset_at')
            elif 'interrupt' in reason or 'abort' in reason:
                outcome = 'interrupted'
            state['turn_open'] = False
            ended = dict(kind='turn_ended', outcome=outcome, text=message.get('result'))
            if reset is not None:
                ended['reset_at'] = reset
            if outcome == 'usage_limit':
                state['limit'] = dict(reset_at=reset)
            else:
                state['limit'] = None
            events.append(ended)
        return events

    # --- the SDK on the host --------------------------------------------------------------------

    async def attach(self, link, state):
        client_module = sdk()
        data = link.data
        data['approvals'] = {}
        data['answered'] = set()
        transport = HostTransport(link, state)
        data['transport'] = transport

        async def can_use_tool(tool_name, tool_input, context):
            key = context.tool_use_id or json.dumps([tool_name, tool_input], sort_keys=True)
            future = asyncio.get_running_loop().create_future()
            data['approvals'][key] = future
            try:
                return await future
            finally:
                data['approvals'].pop(key, None)

        options = self.options(link.start, client=True)
        options.can_use_tool = can_use_tool
        client = client_module.ClaudeSDKClient(options, transport=transport)
        data['client'] = client
        await client.connect()
        data['drain'] = asyncio.ensure_future(self.drain(client))
        info = await client.get_server_info() or {}
        data['info'] = info
        self.check_choice(link.start, info)
        for request in info.get('pending_permission_requests') or []:
            transport.replay(request)
        for request in info.get('pending_user_dialog_requests') or []:
            transport.replay(request)
        for held in list(state['requests'].values()):
            transport.replay(held['message'])

    async def drain(self, client):
        # The SDK's stream of messages is read so that its control requests are served.
        try:
            async for _ in client.receive_messages():
                pass
        except Exception:
            pass

    def check_choice(self, start, info):
        models = info.get('models')
        if not isinstance(models, list):
            return
        model, effort = start.get('model'), start.get('effort')
        entry = None
        if model:
            entry = next((m for m in models if model in (m.get('value'), m.get('resolvedModel'))), None)
            if entry is None:
                raise NeedsOwner(f'the model {model} is not one Claude Code lists')
        if effort:
            levels = (entry or {}).get('supportedEffortLevels')
            if levels is None and entry is None:
                levels = sorted({x for m in models for x in m.get('supportedEffortLevels') or []})
            if effort not in (levels or []):
                raise NeedsOwner(f'the effort {effort} is not one Claude Code lists for {model or "its default model"}')

    async def detach(self, link):
        client = link.data.pop('client', None)
        drain = link.data.pop('drain', None)
        if client is not None:
            try:
                await asyncio.wait_for(client.disconnect(), 10)
            except Exception:
                pass
        if drain is not None:
            drain.cancel()

    def user_line(self, text, composed):
        message = {'type': 'user', 'message': {'role': 'user', 'content': text}, 'parent_tool_use_id': None,
                   'session_id': 'default'}
        if composed:
            message['client_composed'] = True
        return json.dumps(message)

    async def operate(self, link, state, op, **arguments):
        self.check(op)
        client = link.data.get('client')
        if op in ('send_input', 'steer'):
            link.write(self.user_line(arguments['text'], arguments.get('composed', False)))
            return {}
        if client is None:
            raise Refused('the agent is not attached')
        if op == 'interrupt':
            await client.interrupt()
        elif op == 'set_model':
            await client.set_model(arguments['model'])
        elif op == 'set_permission_mode':
            if arguments['mode'] not in PERMISSION_MODES:
                raise Refused(f'permission mode {arguments["mode"]} is not one an agent is given')
            await client.set_permission_mode(arguments['mode'])
        elif op == 'answer':
            await self.answer(link, state, arguments)
        return {}

    async def answer(self, link, state, arguments):
        identity = arguments['request_id']
        held = state['requests'].get(identity)
        if held is None or identity in link.data['answered']:
            raise Refused(f'{identity} is not an open request')
        link.data['answered'].add(identity)
        request = held['message']['request']
        key = request.get('tool_use_id') or json.dumps([request.get('tool_name'), request.get('input')], sort_keys=True)
        future = link.data['approvals'].get(key)
        allow = arguments.get('allow', False)
        if future is not None and not future.done():
            if allow:
                future.set_result(sdk().PermissionResultAllow(updated_input=arguments.get('updated_input')))
            else:
                future.set_result(sdk().PermissionResultDeny(message=arguments.get('message') or 'The owner declined this.'))
            return
        response = ({'behavior': 'allow', 'updatedInput': arguments.get('updated_input') or request.get('input')}
                    if allow else {'behavior': 'deny', 'message': arguments.get('message') or 'The owner declined this.'})
        link.write(json.dumps({'type': 'control_response', 'response': {
            'subtype': 'success', 'request_id': identity, 'response': response}}))


_TRANSPORT = []


def HostTransport(link, state):
    """The adapter's own `Transport`, built when first wanted so that importing this module needs no SDK.

    It writes through the host's FIFO and reads the record, from where the Supervisor's attach found its end:
    what the CLI sent before then is not fed to the SDK, except the requests still open, which are fed once
    each by their id. `close()` and `end_input()` only detach: the process is the host's."""
    if not _TRANSPORT:
        from claude_agent_sdk._internal.transport import Transport

        class Host(Transport):
            def __init__(self, link, state):
                self.link, self.state = link, state
                self.offset = link.agent.record_size()
                self.replayed = []
                self.seen = set()
                self.detached = False
                self.ready = False

            def replay(self, request):
                """A request the CLI holds open, fed to the SDK once by its id."""
                identity = request.get('request_id')
                if identity in self.seen:
                    return
                self.seen.add(identity)
                if 'type' not in request:
                    request = dict(request, type='control_request')
                self.replayed.append(request)

            async def connect(self):
                self.ready = True

            async def write(self, data):
                if self.detached:
                    raise ConnectionError('the agent is detached from this Supervisor')
                for line in data.splitlines():
                    if line.strip():
                        self.link.write(line)

            async def read_messages(self):
                while not self.detached:
                    while self.replayed:
                        yield self.replayed.pop(0)
                    entries, end = self.link.agent.read(self.offset)
                    self.offset = end
                    for entry in entries:
                        if entry.get('s') != 'out':
                            continue
                        try:
                            message = json.loads(entry.get('line', ''))
                        except ValueError:
                            continue
                        if not isinstance(message, dict):
                            continue
                        if message.get('type') == 'control_request':
                            identity = message.get('request_id')
                            if identity in self.seen:
                                continue
                            self.seen.add(identity)
                        yield message
                    if not entries:
                        await asyncio.sleep(0.03)

            async def close(self):
                self.detached = True
                self.ready = False

            def is_ready(self):
                return self.ready and not self.detached

            async def end_input(self):
                # The host's input stays open: the SDK ending its prompt stream does not close the vendor's.
                return None

        _TRANSPORT.append(Host)
    return _TRANSPORT[0](link, state)
