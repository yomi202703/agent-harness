"""What each role the host starts is started with (docs/specs/leave-herdr.md items 4 and 9).

A workflow role (investigate agent, lane writer, lane reviewer) is started with
what its start in herdr gives it: the arguments `providers.py` builds for the
same choice, translated into what the host passes the vendor. The arguments are
kept beside the translation in `start.json` (`herdr_argv`), and an argument this
module does not know how to carry refuses the start, so none is dropped in
silence.

A main session runs in the permission mode `auto`, as it does in herdr.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
WORKERS = ROOT / 'harness/workers/scripts'

ROLES = ('main', 'investigate', 'writer', 'reviewer')
WORKFLOW_ROLES = ('investigate', 'writer', 'reviewer')
# agent-host's own two: an `owner` session waits for the owner after a restart, a `worker` is told to go on.
HOST_ROLE = dict(main='owner', investigate='owner', writer='worker', reviewer='worker')


class Refused(ValueError):
    pass


def workers():
    if str(WORKERS) not in sys.path:
        sys.path.append(str(WORKERS))
    import providers
    return providers


def toml_value(text):
    """A `-c` value as codex reads it: TOML, or else the text itself."""
    try:
        return tomllib.loads('value = ' + text)['value']
    except tomllib.TOMLDecodeError:
        return text


def put(table, path, value):
    for key in path[:-1]:
        table = table.setdefault(key, {})
    table[path[-1]] = value


def from_claude_argv(argv):
    """What the host passes Claude Code for the arguments a herdr start gives it."""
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
    """What the host passes Codex's app-server for the arguments a herdr start gives its terminal screen: the
    `-c` and `--disable` entries as the thread's config, the bypass flag as the thread's approval policy and
    sandbox."""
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


def start_of(role, vendor, model=None, effort=None, *, investigation=None, checkout=None):
    """The fields of `AgentService.start_agent` for one role. May start a `codex app-server` to read the hashes
    of a Codex agent's guards, so it is not called on the Supervisor's own loop. The guards the host gives are
    declared by the agent's adapter, in place of any these arguments translate to (docs/specs/tool-approval.md)."""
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
    else:
        found = from_codex_argv(argv, providers.cx.BYPASS_FLAG)
    return dict(found, role=HOST_ROLE[role], herdr_argv=list(argv))
