#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tomllib

DIRECTORY = Path(os.environ.get('STAND_IN_DIR', '.'))


def configured(argv):
    hooks, state = {}, {}
    for flag, value in zip(argv, argv[1:]):
        key, _, text = value.partition('=')
        if flag != '-c' or not key.startswith('hooks.'):
            continue
        parsed = tomllib.loads(f'{key}={text}')['hooks']
        if key == 'hooks.state':
            state = parsed['state']
        else:
            hooks.update(parsed)
    return hooks, state


def content(command):
    found = []
    for word in shlex.split(command):
        if word.endswith('.py') and Path(word).is_file():
            found.append(Path(word).read_text())
    return found


def listing(argv):
    hooks, state = configured(argv)
    found = []
    for event, groups in hooks.items():
        snake = re.sub(r'(?<!^)([A-Z])', r'_\1', event).lower()
        for group_at, group in enumerate(groups):
            for hook_at, hook in enumerate(group['hooks']):
                digest = hashlib.sha256(json.dumps(
                    [event, group.get('matcher'), hook, content(hook['command'])], sort_keys=True).encode())
                found.append(dict(key=f'/<session-flags>/config.toml:{snake}:{group_at}:{hook_at}',
                                  source='sessionFlags', eventName=event[0].lower() + event[1:],
                                  matcher=group.get('matcher'), command=hook['command'], enabled=True,
                                  currentHash='sha256:' + digest.hexdigest(), trustStatus='untrusted'))
    try:
        found += json.loads((DIRECTORY / 'user-hooks.json').read_text())
    except OSError:
        pass
    for hook in found:
        said = state.get(hook['key']) or {}
        if said.get('trusted_hash') == hook['currentHash']:
            hook['trustStatus'] = 'trusted'
        if said.get('enabled') is False:
            hook['enabled'] = False
    return found


def serve(argv):
    for raw in sys.stdin:
        message = json.loads(raw)
        method, identity = message.get('method'), message.get('id')
        if method == 'initialize':
            print(json.dumps(dict(id=identity, result={})), flush=True)
        elif method == 'hooks/list':
            cwd = (message['params'].get('cwds') or [''])[0]
            print(json.dumps(dict(id=identity, result=dict(data=[dict(
                cwd=cwd, errors=[], warnings=[], hooks=listing(argv))]))), flush=True)


def main(argv):
    if argv[:1] == ['--version']:
        print('codex-cli 0.0.0-stand-in')
    elif argv[-1:] == ['app-server']:
        serve(argv[:-1])
    elif argv[:1] == ['queue']:
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        with (DIRECTORY / 'queued.jsonl').open('a') as stream:
            stream.write(json.dumps(argv) + '\n')
    elif argv[:1] == ['resume']:
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        (DIRECTORY / 'resumed.json').write_text(json.dumps(dict(argv=argv, cwd=os.getcwd(), hooks=listing(argv))))
    else:
        print('unsupported', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
