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
the mode `start.json` names (never `dontAsk`), `--setting-sources project`,
`--prompt-suggestions`, `--plugin-dir` naming the main checkout, whose skills
the agent so gets, and an inline `--settings` that holds the settings of
`start.json` and `crossSessionInbound` `refuse`.

The settings are the filled `harness/config/claude-settings.json` over the
settings of the role, with the `permissions.ask` and `autoMode` of the owner's
`~/.claude/settings.json` as it stands at the agent's start
(docs/specs/tool-approval.md item 2): the guards are Claude Code's own hooks,
and the Supervisor relays and judges no tool call.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import uuid

from . import guards
from .adapter import Adapter, Launch, NeedsOwner, Refused

PERMISSION_MODES = ('default', 'acceptEdits', 'plan', 'bypassPermissions', 'auto')
# What the SDK's own transport adds to the environment of the CLI beyond the options' `env`,
# and what this adapter adds so the process reports its state.
EMIT_STATE = 'CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS'
APPROVAL_SUBTYPES = ('can_use_tool',)
QUESTION_SUBTYPES = ('elicitation', 'user_dialog', 'ask_user_question')
CONTROL_TIMEOUT = 120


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
    """The `--settings` value: the settings `start.json` holds and the entry this work owns."""
    settings = json.loads(json.dumps(start.get('settings') or {}))
    settings['crossSessionInbound'] = 'refuse'
    return settings


class ClaudeAdapter(Adapter):
    vendor = 'claude'
    operations = frozenset({'send_input', 'steer', 'interrupt', 'answer', 'set_model', 'set_permission_mode',
                            'note', 'control'})
    can_resume = True
    # A message sent with `priority` `later` waits in the CLI's own queue until the running turn ends, so one is
    # handed over at once even while a turn runs (docs/specs/leave-herdr.md item 8).
    queues_input = True

    def __init__(self, cli_path=None):
        # A path to another CLI is for the tests' stand-in only; the agent's own is the one the SDK bundles.
        self.cli_path = cli_path

    # --- argv and environment -------------------------------------------------------------------

    def declare(self, start):
        """Put the template's settings, the owner's questions and the repository's plugin into `start`."""
        settings = dict(start.get('settings') or {})
        # A `start.json` made before the guards holds the `[env]` of settings.toml, which the template now holds.
        start.pop('env_table', None)
        try:
            filled = guards.claude_template(self.guards.interpreter(), self.guards.checkout)
            owner = guards.owner_permissions(Path.home() / '.claude/settings.json')
        except guards.GuardError as error:
            raise NeedsOwner(str(error)) from error
        start['settings'] = guards.claude_settings(settings, filled, owner)
        start['plugin_dir'] = str(self.guards.checkout)
        start['guards'] = True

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
            # The terminal screen suggests the next message; headless, the CLI does so only when asked.
            extra_args={'prompt-suggestions': None},
            resume=(start.get('session_id') or None) if resume else None)
        if start.get('disallowed_tools'):
            keyword['disallowed_tools'] = list(start['disallowed_tools'])
        if start.get('plugin_dir'):
            keyword['plugins'] = [dict(type='local', path=start['plugin_dir'])]
        # An earlier conversation the owner took up in a new agent (`/resume`, `/branch`), for its first start only:
        # a resume of this agent goes by the session id its own record gave.
        if not resume and start.get('resume_from'):
            keyword['resume'] = start['resume_from']
            keyword['fork_session'] = bool(start.get('fork'))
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

    def new_state(self):
        state = super().new_state()
        state.update(waiters={}, reset_from=None, info={}, background=[], title=None, withdrawing={})
        return state

    def new_process(self, state):
        state.update(background=[])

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
                content = message.get('message', {}).get('content')
                event = dict(kind='message', role='user', text=text_of(content),
                             composed=bool(message.get('client_composed')),
                             human=(message.get('origin') or {}).get('kind') == 'human')
                if message.get('uuid'):
                    event['uuid'] = message['uuid']
                if message.get('shouldQuery') is False:
                    event['note'] = True
                images = sum(1 for b in content if isinstance(b, dict) and b.get('type') == 'image') \
                    if isinstance(content, list) else 0
                if images:
                    event['images'] = images
                events.append(event)
            elif kind == 'control_request':
                request = message.get('request') or {}
                changed = {}
                if request.get('subtype') == 'set_model':
                    changed['model'] = request.get('model') or 'default'
                elif request.get('subtype') == 'set_permission_mode':
                    changed['permission_mode'] = request.get('mode')
                elif request.get('subtype') == 'apply_flag_settings' and 'effortLevel' in (request.get('settings') or {}):
                    changed['effort'] = request['settings']['effortLevel']
                events.extend(self.learned(state, changed))
                if request.get('subtype') == 'cancel_async_message':
                    state['withdrawing'][message.get('request_id')] = request.get('message_uuid')
            elif kind == 'control_response':
                request_id = (message.get('response') or {}).get('request_id')
                if request_id in state['requests']:
                    state['requests'].pop(request_id)
                    events.append(dict(kind='request_closed', request_id=request_id, how='answered'))
            return events
        if kind == 'conversation_reset':
            # `session_id` is the session that was reset; the next message carries the new one (the pinned SDK's
            # `ConversationResetMessage`). The old id is let go of at once.
            state['reset_from'] = message.get('session_id') or state.get('session')
            state['session'] = None
            state['title'] = None
            events.append(dict(kind='session_reset', old=state['reset_from']))
            return events
        session = message.get('session_id')
        if session and session != 'default' and session != state.get('session') and session != state.get('reset_from'):
            state['session'] = session
            events.append(dict(kind='session', id=session))
        if kind == 'command_lifecycle':
            if message.get('state') == 'started':
                events.append(dict(kind='input_taken', uuid=message.get('command_uuid')))
        elif kind == 'prompt_suggestion':
            events.append(dict(kind='suggestion', text=str(message.get('suggestion') or '')))
        elif kind == 'control_response':
            response = message.get('response') or {}
            withdrawn = state['withdrawing'].pop(response.get('request_id'), None)
            if withdrawn and (response.get('response') or {}).get('cancelled'):
                events.append(dict(kind='input_withdrawn', uuid=withdrawn))
            waiter = state['waiters'].pop(response.get('request_id'), None)
            if waiter is not None and not waiter.done():
                waiter.set_result(response)
        elif kind == 'control_request':
            request = message.get('request') or {}
            subtype = request.get('subtype')
            identity = message.get('request_id')
            if subtype in APPROVAL_SUBTYPES and request.get('tool_name') != 'AskUserQuestion':
                state['requests'][identity] = dict(message=message)
                events.append(dict(kind='approval_asked', request_id=identity, tool=request.get('tool_name'),
                                   input=request.get('input'), tool_use_id=request.get('tool_use_id')))
            elif subtype in APPROVAL_SUBTYPES or subtype in QUESTION_SUBTYPES:
                state['requests'][identity] = dict(message=message)
                events.append(dict(kind='question_asked', request_id=identity, input=request.get('input') or request,
                                   tool_use_id=request.get('tool_use_id')))
        elif kind == 'control_cancel_request':
            identity = message.get('request_id')
            if identity in state['requests']:
                state['requests'].pop(identity)
                events.append(dict(kind='request_closed', request_id=identity, how='withdrawn'))
        elif kind == 'system':
            subtype = message.get('subtype')
            if subtype == 'init':
                events.extend(self.learned(state, dict(
                    model=message.get('model'), permission_mode=message.get('permissionMode'),
                    slash_commands=message.get('slash_commands'))))
            elif subtype == 'status' and message.get('permissionMode'):
                events.extend(self.learned(state, dict(permission_mode=message['permissionMode'])))
            elif subtype == 'status' and message.get('compact_result'):
                done = message['compact_result'] == 'success'
                events.append(dict(kind='message', role='assistant', text='The conversation was compacted.' if done else
                                   f'The conversation was not compacted: {message.get("compact_error") or message["compact_result"]}'))
            elif subtype == 'session_title_changed':
                state['title'] = message.get('title')
                events.append(dict(kind='title', title=state['title']))
            elif subtype == 'background_tasks_changed':
                state['background'] = [dict(id=t.get('task_id'), type=t.get('task_type'),
                                            description=t.get('description')) for t in message.get('tasks') or []]
                events.append(dict(kind='background', tasks=state['background']))
            elif subtype == 'session_state_changed':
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
                elif block.get('type') == 'thinking' and block.get('thinking'):
                    events.append(dict(kind='thinking', text=block['thinking']))
                elif block.get('type') == 'tool_use':
                    events.append(dict(kind='tool_use', id=block.get('id'), name=block.get('name'),
                                       input=block.get('input')))
                    if block.get('name') == 'TodoWrite':
                        todos = (block.get('input') or {}).get('todos') or []
                        events.append(dict(kind='checklist', items=[
                            dict(text=t.get('content'), status=t.get('status')) for t in todos]))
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
            # Claude Code ends an interrupted turn with is_error and a terminal_reason such as aborted_streaming.
            if 'interrupt' in reason or 'abort' in reason:
                outcome = 'interrupted'
            elif message.get('is_error'):
                outcome = 'usage_limit' if state.get('limit') else 'failed'
                reset = (state.get('limit') or {}).get('reset_at')
            state['turn_open'] = False
            ended = dict(kind='turn_ended', outcome=outcome, text=message.get('result'))
            if message.get('user_message_uuid'):
                ended['input_uuid'] = message['user_message_uuid']
            if reset is not None:
                ended['reset_at'] = reset
            if outcome == 'usage_limit':
                state['limit'] = dict(reset_at=reset)
            else:
                state['limit'] = None
            events.append(ended)
        return events

    def learned(self, state, changed):
        """What the CLI or a request of the owner's says the session now runs with, as an event when it changes."""
        changed = {k: v for k, v in changed.items() if v is not None and state['info'].get(k) != v}
        if not changed:
            return []
        state['info'].update(changed)
        return [dict(kind='info', **changed)]

    # --- the SDK on the host --------------------------------------------------------------------

    async def attach(self, link, state):
        client_module = sdk()
        data = link.data
        data['approvals'] = {}
        data['suggestions'] = {}
        data['answered'] = set()
        transport = HostTransport(link, state)
        data['transport'] = transport

        async def can_use_tool(tool_name, tool_input, context):
            key = context.tool_use_id or json.dumps([tool_name, tool_input], sort_keys=True)
            future = asyncio.get_running_loop().create_future()
            data['approvals'][key] = future
            data['suggestions'][key] = list(context.suggestions or [])
            try:
                return await future
            finally:
                data['approvals'].pop(key, None)
                data['suggestions'].pop(key, None)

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

    def user_line(self, text, composed, identity=None, priority=None, images=None, query=True):
        """One user message. The owner's carries `origin` of kind `human`; a text the harness composes carries
        `client_composed` and no origin."""
        content = text
        if images:
            content = [{'type': 'image', 'source': {'type': 'base64', 'media_type': i['media_type'], 'data': i['data']}}
                       for i in images]
            if text:
                content.append({'type': 'text', 'text': text})
        message = {'type': 'user', 'message': {'role': 'user', 'content': content}, 'parent_tool_use_id': None,
                   'session_id': 'default', 'uuid': identity or str(uuid.uuid4())}
        if composed:
            message['client_composed'] = True
        else:
            message['origin'] = {'kind': 'human'}
        if priority:
            message['priority'] = priority
        if not query:
            message['shouldQuery'] = False
        return json.dumps(message)

    async def control(self, link, state, request, timeout=CONTROL_TIMEOUT):
        """One control request of the owner's, written as the SDK writes its own, answered from the record."""
        if not isinstance(request, dict) or not isinstance(request.get('subtype'), str):
            raise Refused('a control request is an object with a subtype')
        identity = 'ah-' + uuid.uuid4().hex
        waiter = asyncio.get_running_loop().create_future()
        state['waiters'][identity] = waiter
        link.write(json.dumps({'type': 'control_request', 'request_id': identity, 'request': request}))
        try:
            response = await asyncio.wait_for(waiter, timeout)
        except asyncio.TimeoutError:
            state['waiters'].pop(identity, None)
            raise Refused(f'Claude Code gave no answer to {request["subtype"]} in {timeout} seconds') from None
        if response.get('subtype') == 'error':
            raise Refused(f'Claude Code refused {request["subtype"]}: {response.get("error")}')
        return response.get('response') or {}

    async def operate(self, link, state, op, **arguments):
        self.check(op)
        client = link.data.get('client')
        if op in ('send_input', 'steer', 'note'):
            identity = arguments.get('uuid') or str(uuid.uuid4())
            link.write(self.user_line(arguments.get('text', ''), arguments.get('composed', False) or op == 'note',
                                      identity, arguments.get('priority'), arguments.get('images'), query=op != 'note'))
            return {'uuid': identity}
        if op == 'control':
            return await self.control(link, state, arguments.get('request'))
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

    def server_info(self, link, state):
        """What the CLI answered `initialize` with (its commands, models, agents and output styles) and what the
        session now runs with."""
        info = link.data.get('info') or {}
        return dict({k: info.get(k) for k in ('commands', 'models', 'agents', 'output_style',
                                               'available_output_styles', 'account', 'claude_code_version')},
                    now=dict(state['info']), background=list(state['background']), title=state['title'])

    async def answer(self, link, state, arguments):
        identity = arguments['request_id']
        held = state['requests'].get(identity)
        if held is None or identity in link.data['answered']:
            raise Refused(f'{identity} is not an open request')
        link.data['answered'].add(identity)
        request = held['message']['request']
        if request.get('subtype') in QUESTION_SUBTYPES:
            allow = arguments.get('allow', False)
            response = ({'action': 'accept' if allow else 'decline', 'content': arguments.get('content')}
                        if request['subtype'] == 'elicitation'
                        else {'behavior': 'completed' if allow else 'cancelled', 'result': arguments.get('content')})
            link.write(json.dumps({'type': 'control_response', 'response': {
                'subtype': 'success', 'request_id': identity, 'response': response}}))
            return
        key = request.get('tool_use_id') or json.dumps([request.get('tool_name'), request.get('input')], sort_keys=True)
        future = link.data['approvals'].get(key)
        allow = arguments.get('allow', False)
        if future is not None and not future.done():
            if allow:
                # "Always" is the rules the CLI itself suggested for this request, as its terminal screen offers.
                rules = link.data['suggestions'].get(key) if arguments.get('always') else None
                future.set_result(sdk().PermissionResultAllow(updated_input=arguments.get('updated_input'),
                                                              updated_permissions=rules or None))
            else:
                future.set_result(sdk().PermissionResultDeny(message=arguments.get('message') or 'The owner declined this.'))
            return
        response = ({'behavior': 'allow', 'updatedInput': arguments.get('updated_input') or request.get('input')}
                    if allow else {'behavior': 'deny', 'message': arguments.get('message') or 'The owner declined this.'})
        if allow and arguments.get('always') and request.get('permission_suggestions'):
            response['updatedPermissions'] = request['permission_suggestions']
        link.write(json.dumps({'type': 'control_response', 'response': {
            'subtype': 'success', 'request_id': identity, 'response': response}}))


_TRANSPORT = []


def owners_alone(message):
    """A question of the CLI's that the SDK has no callback for, and would answer with an error: it is not fed
    to the SDK, and waits for the owner's answer."""
    return (message.get('request') or {}).get('subtype') in QUESTION_SUBTYPES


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
                if identity in self.seen or owners_alone(request):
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
                            if identity in self.seen or owners_alone(message):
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
