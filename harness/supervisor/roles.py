from __future__ import annotations

import json
from pathlib import Path
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
WORKERS = ROOT / 'harness/workers/scripts'

ROLES = ('main', 'investigate', 'writer', 'reviewer')
WORKFLOW_ROLES = ('investigate', 'writer', 'reviewer')
HOST_ROLE = dict(main='owner', investigate='owner', writer='worker', reviewer='worker')


class Refused(ValueError):
    pass


def workers():
    if str(WORKERS) not in sys.path:
        sys.path.append(str(WORKERS))
    import providers
    return providers


def reports():
    if str(WORKERS) not in sys.path:
        sys.path.append(str(WORKERS))
    import _reports
    return _reports


def work_marks():
    scripts = str(ROOT / 'scripts')
    if scripts not in sys.path:
        sys.path.append(scripts)
    import work_marks as module
    return module


def toml_value(text):
    try:
        return tomllib.loads('value = ' + text)['value']
    except tomllib.TOMLDecodeError:
        return text


def put(table, path, value):
    for key in path[:-1]:
        table = table.setdefault(key, {})
    table[path[-1]] = value


def from_claude_argv(argv):
    found = dict(permission_mode='auto', settings={}, disallowed_tools=[])
    index = 0
    while index < len(argv):
        word = argv[index]
        if word in ('--settings', '--model', '--effort', '--permission-mode'):
            value = argv[index + 1]
            if word == '--settings':
                found['settings'] = json.loads(value)
            else:
                found[word[2:].replace('-', '_')] = value
            index += 2
        elif word.startswith('--disallowedTools='):
            found['disallowed_tools'] = word.split('=', 1)[1].split(',')
            index += 1
        else:
            raise Refused(f'the host cannot carry the argument {word} of a Claude Code start in herdr')
    return found


def from_codex_argv(argv, bypass):
    found = dict(codex_config={})
    config = found['codex_config']
    index = 0
    while index < len(argv):
        word = argv[index]
        if word == '-m':
            found['model'] = argv[index + 1]
            index += 2
        elif word == '-c':
            key, _, value = argv[index + 1].partition('=')
            if key == 'model_reasoning_effort':
                found['effort'] = value
            put(config, key.split('.'), toml_value(value))
            index += 2
        elif word == '--disable':
            put(config, ['features', argv[index + 1]], False)
            index += 2
        elif word == bypass:
            found['sandbox'] = 'danger-full-access'
            found['approval_policy'] = 'never'
            index += 1
        else:
            raise Refused(f'the host cannot carry the argument {word} of a Codex start in herdr')
    return found


def start_of(role, vendor, model=None, effort=None, *, investigation=None, checkout=None, work_value=None):
    if role not in ROLES:
        raise Refused(f'role is one of {", ".join(ROLES)}')
    if vendor not in ('claude', 'codex'):
        raise Refused(f'no role runs on {vendor}')
    if role == 'main':
        found = dict(model=model, effort=effort)
        if vendor == 'claude':
            found['permission_mode'] = 'auto'
        return dict(found, role=HOST_ROLE[role])
    if not model or not effort:
        raise Refused(f'role {role} takes the model and effort of its choice')
    providers = workers()
    profile = 'investigate' if role == 'investigate' else 'lane'
    own = dict(investigation=investigation, checkout=checkout) if role == 'investigate' else {}
    if role == 'investigate' and (not investigation or not checkout):
        raise Refused('an investigate agent is started for an investigation, in its main checkout')
    try:
        argv = providers.PROVIDERS[vendor].worker_args(model, effort, profile=profile, **own)
    except providers.ChoiceRefused as error:
        raise Refused(str(error)) from error
    except providers.flags.CodexOpsError as error:
        raise Refused(str(error)) from error
    if vendor == 'claude':
        found = from_claude_argv(argv)
        if work_value:
            found['env'] = {work_marks().VARIABLE: work_value}
    else:
        if work_value:
            argv = [*argv, *work_marks().codex_arguments(work_value)]
        found = from_codex_argv(argv, providers.cx.BYPASS_FLAG)
    return dict(found, role=HOST_ROLE[role], herdr_argv=list(argv))
