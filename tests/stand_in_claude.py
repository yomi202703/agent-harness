#!/usr/bin/env python3
"""A stand-in for Claude Code's stream-json protocol, for the agent-host tests. It makes no model call.

What it does is told by the text of a user message:

    echo:TEXT           one assistant message and the end of the turn
    sleep:SECONDS       a tool call that takes that long, interruptible, then the end of the turn
    ask:TOOL:ARGUMENT   a call put to the owner (`can_use_tool`); the turn goes on when it is answered
    limit:SECONDS       a rate limit that rejects, resetting in that many seconds, and an error result
    /clear              `conversation_reset`, then a new session id

As the real CLI does: a message with a `uuid` is reported `started` by `command_lifecycle`, one with
`priority` `later` waits for the running turn to end, and one with `shouldQuery` false makes no model turn.

STAND_IN_DIR holds what it records: `argv.json`, `env.json`, `log.jsonl` (every line in) and, when its
standard input ends, `stdin-eof`. A file `withdraw` in STAND_IN_DIR makes it withdraw every call put to
the owner with `control_cancel_request`. While a file `unseen` is there, a message with `priority` `later`
is read and never reported taken.
"""
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid

DIRECTORY = Path(os.environ.get('STAND_IN_DIR', '.'))
SESSION = None
for index, argument in enumerate(sys.argv):
    if argument.startswith('--resume='):
        SESSION = argument.split('=', 1)[1]
SESSION = SESSION or str(uuid.uuid4())
lock = threading.Lock()
pending = {}          # request_id -> dict(event, request, answer)
interrupt = threading.Event()
turns = threading.Lock()     # held while a turn runs
MODELS = [dict(value=name, resolvedModel=name, supportedEffortLevels=['low', 'medium', 'high'])
          for name in ('sonnet', 'haiku', 'opus')]


def emit(message):
    with lock:
        sys.stdout.write(json.dumps(message) + '\n')
        sys.stdout.flush()


def state(value):
    emit(dict(type='system', subtype='session_state_changed', state=value, session_id=SESSION))


def reply(request_id, response=None, error=None):
    body = dict(subtype='success' if error is None else 'error', request_id=request_id)
    if error is None:
        body['response'] = response or {}
    else:
        body['error'] = error
    emit(dict(type='control_response', response=body))


def result(text, is_error=False, reason='completed'):
    emit(dict(type='result', subtype='success' if not is_error else 'error_during_execution', is_error=is_error,
              result=text, session_id=SESSION, terminal_reason=reason))
    state('idle')


def taken(identity, value):
    if identity:
        emit(dict(type='command_lifecycle', command_uuid=identity, state=value, session_id=SESSION))


def serve_message(message):
    content = message['message']['content']
    text = content if isinstance(content, str) else ''.join(b.get('text', '') for b in content)
    identity = message.get('uuid')
    if message.get('priority') == 'later' and (DIRECTORY / 'unseen').exists():
        return
    taken(identity, 'queued')
    if message.get('priority') == 'later':
        with turns:
            run_message(message, text, identity)
    elif turns.acquire(blocking=False):
        try:
            run_message(message, text, identity)
        finally:
            turns.release()
    else:
        run_message(message, text, identity)


def run_message(message, text, identity):
    global SESSION
    taken(identity, 'started')
    if message.get('shouldQuery') is False:
        state('running')
        emit(dict(type='system', subtype='init', session_id=SESSION, model='stand-in'))
        result('')
    elif text == '/clear':
        state('running')
        old, SESSION = SESSION, str(uuid.uuid4())
        emit(dict(type='conversation_reset', session_id=old, new_conversation_id=str(uuid.uuid4())))
        emit(dict(type='system', subtype='init', session_id=SESSION, model='stand-in'))
        result('')
    else:
        turn(text)
    taken(identity, 'completed')


def turn(text):
    if text.startswith('Go on') and os.environ.get('STAND_IN_GOON') == 'sleep':
        text = 'sleep:30'
    interrupt.clear()
    state('running')
    emit(dict(type='system', subtype='init', session_id=SESSION, model='stand-in'))
    command, _, rest = text.partition(':')
    if command == 'limit':
        emit(dict(type='rate_limit_event', session_id=SESSION, rate_limit_info=dict(
            status='rejected', resetsAt=time.time() + float(rest or 1), rateLimitType='five_hour')))
        result('usage limit reached', is_error=True, reason='error')
        return
    tool_use = str(uuid.uuid4())
    if command in ('sleep', 'ask'):
        name, _, argument = (rest.partition(':') if command == 'ask' else ('Bash', '', rest))
        emit(dict(type='assistant', session_id=SESSION, parent_tool_use_id=None, message=dict(
            role='assistant', content=[dict(type='tool_use', id=tool_use, name=name, input=dict(command=argument))])))
        if command == 'ask':
            identity = str(uuid.uuid4())
            held = dict(event=threading.Event(), answer=None,
                        request=dict(subtype='can_use_tool', tool_name=name, input=dict(command=argument),
                                     tool_use_id=tool_use))
            pending[identity] = held
            state('requires_action')
            emit(dict(type='control_request', request_id=identity, request=held['request']))
            while not held['event'].wait(0.1):
                if identity not in pending:
                    result('the call was withdrawn', reason='aborted')
                    return
                if interrupt.is_set():
                    pending.pop(identity, None)
                    result('interrupted', reason='interrupted')
                    return
            pending.pop(identity, None)
            if (held['answer'] or {}).get('behavior') != 'allow':
                result('declined')
                return
            state('running')
        else:
            until = time.time() + float(argument or 1)
            while time.time() < until:
                if interrupt.is_set():
                    result('interrupted', reason='interrupted')
                    return
                time.sleep(0.05)
        emit(dict(type='user', session_id=SESSION, parent_tool_use_id=None, message=dict(
            role='user', content=[dict(type='tool_result', tool_use_id=tool_use, content='done', is_error=False)])))
    emit(dict(type='assistant', session_id=SESSION, parent_tool_use_id=None, message=dict(
        role='assistant', content=[dict(type='text', text=f'ok: {text}')])))
    result(f'ok: {text}')


def watch_withdraw():
    flag = DIRECTORY / 'withdraw'
    while True:
        if flag.exists():
            flag.unlink()
            for identity in list(pending):
                pending.pop(identity, None)
                emit(dict(type='control_cancel_request', request_id=identity))
        time.sleep(0.05)


def main():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    (DIRECTORY / 'argv.json').write_text(json.dumps(sys.argv))
    (DIRECTORY / 'env.json').write_text(json.dumps(dict(os.environ)))
    threading.Thread(target=watch_withdraw, daemon=True).start()
    log = (DIRECTORY / 'log.jsonl').open('a')
    for raw in sys.stdin:
        log.write(raw)
        log.flush()
        try:
            message = json.loads(raw)
        except ValueError:
            continue
        kind = message.get('type')
        if kind == 'control_request':
            request = message['request']
            subtype = request.get('subtype')
            if subtype == 'initialize':
                held = [dict(request_id=i, request=h['request']) for i, h in pending.items()]
                reply(message['request_id'], dict(commands=[], models=MODELS, pending_permission_requests=held,
                                                  session_state='idle', pid=os.getpid()))
            elif subtype == 'interrupt':
                interrupt.set()
                reply(message['request_id'])
            elif subtype in ('set_model', 'set_permission_mode'):
                reply(message['request_id'])
            else:
                reply(message['request_id'], error=f'unsupported: {subtype}')
        elif kind == 'control_response':
            body = message.get('response') or {}
            held = pending.get(body.get('request_id'))
            if held is not None:
                held['answer'] = body.get('response')
                held['event'].set()
        elif kind == 'user':
            threading.Thread(target=serve_message, args=(message,), daemon=True).start()
    (DIRECTORY / 'stdin-eof').write_text('1')


if __name__ == '__main__':
    main()
