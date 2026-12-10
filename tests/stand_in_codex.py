#!/usr/bin/env python3
"""A stand-in for `codex app-server`, for the agent-host tests. It makes no model call.

    stand_in_codex.py app-server                          JSON-RPC over standard input and output
    stand_in_codex.py app-server generate-json-schema --out DIRECTORY
    stand_in_codex.py --version

What a turn does is told by the text of its input, as stand_in_claude.py's:
`echo:TEXT`, `sleep:SECONDS`, `ask:COMMAND` (a server request for approval) and `limit:SECONDS`.
STAND_IN_DIR holds `log.jsonl`, every line in, and `hashes.jsonl`, those of an app-server the adapter
starts only to ask the hashes of hooks. `hooks/list` by a thread's id lists the hooks of that thread's
config, with a hash made from each declaration, trusted and enabled as the config's `state` says; a file
`herdr-hooks` there makes it, by id or by directory, also name the user's hooks of the herdr integration
and one other. A file `untrusted` holds a part of a command whose hook is listed untrusted by id whatever
the `state` says, a file `herdr-on` lists the herdr hooks enabled whatever it says, and a file `version`
holds what `--version` prints.
STAND_IN_SCHEMA_DIFFERENCE names a file whose schema
`generate-json-schema` gives differently. A file `resolve` in STAND_IN_DIR makes it resolve every
open server request with `serverRequest/resolved`.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
DIRECTORY = Path(os.environ.get('STAND_IN_DIR', '.'))
lock = threading.Lock()
state = dict(initialized=False, thread=None, turn=None, next_request=1000)
threads = {}    # thread id -> the `hooks` of its config
pending = {}
interrupt = threading.Event()


def emit(message):
    with lock:
        sys.stdout.write(json.dumps(message) + '\n')
        sys.stdout.flush()


def notify(method, params):
    emit(dict(method=method, params=params))


def run_turn(turn_id, thread, text):
    if text.startswith('Go on') and os.environ.get('STAND_IN_GOON') == 'sleep':
        text = 'sleep:30'
    interrupt.clear()
    turn = dict(id=turn_id, status='inProgress', items=[], error=None)
    notify('thread/status/changed', dict(threadId=thread, status=dict(type='active', activeFlags=[])))
    notify('turn/started', dict(threadId=thread, turn=turn))
    command, _, rest = text.partition(':')
    if command == 'limit':
        notify('account/rateLimits/updated', dict(rateLimits=dict(primary=dict(
            usedPercent=100, windowDurationMins=300, resetsAt=int(time.time() + float(rest or 1) + 1)))))
        notify('error', dict(threadId=thread, turnId=turn_id, willRetry=False, error=dict(
            message='usage limit', codexErrorInfo='usageLimitExceeded')))
        done(thread, turn, 'failed')
        return
    if command == 'ask':
        identity = state['next_request']
        state['next_request'] += 1
        held = dict(event=threading.Event(), answer=None)
        pending[identity] = held
        emit(dict(id=identity, method='item/commandExecution/requestApproval', params=dict(
            threadId=thread, turnId=turn_id, itemId=str(uuid.uuid4()), command=rest)))
        while not held['event'].wait(0.1):
            if identity not in pending:
                done(thread, turn, 'interrupted')
                return
            if interrupt.is_set():
                pending.pop(identity, None)
                done(thread, turn, 'interrupted')
                return
        pending.pop(identity, None)
        if (held['answer'] or {}).get('decision') != 'accept':
            done(thread, turn, 'completed')
            return
    if command in ('sleep', 'ask'):
        item = str(uuid.uuid4())
        notify('item/started', dict(threadId=thread, turnId=turn_id, item=dict(
            type='commandExecution', id=item, command=rest, status='inProgress')))
        until = time.time() + (float(rest or 1) if command == 'sleep' else 0)
        while time.time() < until:
            if interrupt.is_set():
                done(thread, turn, 'interrupted')
                return
            time.sleep(0.05)
        notify('item/completed', dict(threadId=thread, turnId=turn_id, item=dict(
            type='commandExecution', id=item, command=rest, aggregatedOutput='done', exitCode=0)))
    notify('item/completed', dict(threadId=thread, turnId=turn_id, item=dict(
        type='agentMessage', id=str(uuid.uuid4()), text=f'ok: {text}')))
    done(thread, turn, 'completed')


def done(thread, turn, status):
    turn = dict(turn, status=status)
    notify('thread/status/changed', dict(threadId=thread, status=dict(type='idle')))
    notify('turn/completed', dict(threadId=thread, turn=turn))


def watch_resolve():
    flag = DIRECTORY / 'resolve'
    while True:
        if flag.exists():
            flag.unlink()
            for identity in list(pending):
                pending.pop(identity, None)
                notify('serverRequest/resolved', dict(requestId=identity, threadId=state['thread']))
        time.sleep(0.05)


def flag(name):
    try:
        return (DIRECTORY / name).read_text().strip()
    except OSError:
        return None


def user_hooks():
    if flag('herdr-hooks') is None:
        return []
    return [dict(key=f'/user/hooks.json:{key}', source='user', eventName=event, matcher=None, command=command,
                 enabled=True, trustStatus='trusted', currentHash='sha256:user')
            for key, event, command in (
                ('session_start:0:0', 'sessionStart', 'python3 /x/harness/hooks/human_input_stale.py'),
                ('session_start:1:0', 'sessionStart', 'python3 /x/harness/hooks/supervisor_signal.py codex'),
                ('pre_tool_use:0:0', 'preToolUse', 'python3 /x/other_hook.py'))]


def thread_hooks(thread):
    """What `hooks/list` gives for a thread: the user's hooks and those of its config, under its `state`."""
    declared = threads.get(thread) or {}
    trust = declared.get('state') or {}
    found = user_hooks()
    for event, groups in declared.items():
        if event == 'state':
            continue
        snake = ''.join('_' + c.lower() if c.isupper() else c for c in event).lstrip('_')
        for group_at, group in enumerate(groups):
            for hook_at, hook in enumerate(group['hooks']):
                digest = hashlib.sha256(json.dumps([event, group.get('matcher'), hook], sort_keys=True).encode())
                found.append(dict(key=f'/<session-flags>/config.toml:{snake}:{group_at}:{hook_at}',
                                  source='sessionFlags', eventName=event[0].lower() + event[1:],
                                  matcher=group.get('matcher'), command=hook['command'], enabled=True,
                                  currentHash='sha256:' + digest.hexdigest(), trustStatus='untrusted'))
    for hook in found:
        said = trust.get(hook['key']) or {}
        if said.get('trusted_hash') == hook['currentHash']:
            hook['trustStatus'] = 'trusted'
        if said.get('enabled') is False and not (flag('herdr-on') is not None and hook['source'] == 'user'):
            hook['enabled'] = False
        if flag('untrusted') and flag('untrusted') in hook['command']:
            hook['trustStatus'] = 'untrusted'
    return found


def serve():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=watch_resolve, daemon=True).start()
    log = None
    for raw in sys.stdin:
        try:
            message = json.loads(raw)
        except ValueError:
            message = None
        if log is None:
            client = ((message or {}).get('params') or {}).get('clientInfo') or {}
            asks_hashes = client.get('name') == 'agent-harness-hooks'
            if not asks_hashes:
                (DIRECTORY / 'argv.json').write_text(json.dumps(sys.argv))
            log = (DIRECTORY / ('hashes.jsonl' if asks_hashes else 'log.jsonl')).open('a')
        log.write(raw)
        log.flush()
        if message is None:
            continue
        method, identity, params = message.get('method'), message.get('id'), message.get('params') or {}
        if method is None and identity in pending:
            pending[identity]['answer'] = message.get('result')
            pending[identity]['event'].set()
        elif method == 'initialize':
            if state['initialized']:
                emit(dict(id=identity, error=dict(code=-32600, message='Already initialized')))
            else:
                state['initialized'] = True
                emit(dict(id=identity, result=dict(userAgent='stand-in', codexHome='/', platformFamily='unix',
                                                   platformOs='macos')))
        elif method in ('thread/start', 'thread/resume'):
            if not state['initialized']:
                emit(dict(id=identity, error=dict(code=-32002, message='Not initialized')))
                continue
            state['thread'] = params.get('threadId') or str(uuid.uuid4())
            threads[state['thread']] = (params.get('config') or {}).get('hooks')
            emit(dict(id=identity, result=dict(thread=dict(id=state['thread'], status=dict(type='idle')),
                                               model=params.get('model'), cwd=params.get('cwd'))))
            notify('thread/started', dict(thread=dict(id=state['thread'])))
        elif method == 'turn/start':
            turn_id = str(uuid.uuid4())
            state['turn'] = turn_id
            emit(dict(id=identity, result=dict(turn=dict(id=turn_id, status='inProgress', items=[]))))
            text = ''.join(i.get('text', '') for i in params.get('input', []))
            threading.Thread(target=run_turn, args=(turn_id, state['thread'], text), daemon=True).start()
        elif method == 'turn/steer':
            emit(dict(id=identity, result=dict(turnId=params.get('expectedTurnId'))))
        elif method == 'hooks/list':
            hooks = thread_hooks(params['threadId']) if params.get('threadId') else user_hooks()
            emit(dict(id=identity, result=dict(data=[dict(cwd=(params.get('cwds') or [''])[0], errors=[],
                                                          warnings=[], hooks=hooks)])))
        elif method == 'thread/inject_items':
            emit(dict(id=identity, result={}))
        elif method == 'turn/interrupt':
            interrupt.set()
            emit(dict(id=identity, result={}))
        elif identity is not None:
            emit(dict(id=identity, error=dict(code=-32601, message=f'no method {method}')))
    (DIRECTORY / 'stdin-eof').write_text('1')


def _difference():
    try:
        return (DIRECTORY / 'schema-difference').read_text().strip()
    except OSError:
        return None


def schema(out):
    from harness.agent_host import codex
    out = Path(out)
    for name in codex.USED_SCHEMA:
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        properties = {'threadId': {'type': 'string'}}
        if name == os.environ.get('STAND_IN_SCHEMA_DIFFERENCE') or name == _difference():
            properties['added'] = {'type': 'string'}
        path.write_text(json.dumps(dict(title=name, type='object', properties=properties)))


def main(argv):
    if argv[:1] == ['--version']:
        print(flag('version') or 'codex-cli 0.0.0-stand-in')
    elif argv[:2] == ['app-server', 'generate-json-schema']:
        schema(argv[argv.index('--out') + 1])
    elif argv[:1] == ['app-server']:
        serve()
    else:
        print('unsupported', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
