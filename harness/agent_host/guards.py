from __future__ import annotations

from dataclasses import dataclass
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
CLAUDE_TEMPLATE = 'claude-settings.json'
CODEX_TEMPLATE = 'codex-hooks.json'
HERDR_TEMPLATE = 'herdr-hooks.json'
MARK = 'AGENT_HARNESS_HOOK='
HERDR_SCRIPTS = ('harness/hooks/human_input_stale.py', 'harness/hooks/supervisor_signal.py',
                 'harness/hooks/supervisor_waiter.py')
INVESTIGATE_GUARD_TIMEOUT = 30
PLACEHOLDER = re.compile(r'\{python\}|\{root\}([^\s"\']*)')


class GuardError(ValueError):
    pass


def template(name, repo=ROOT):
    path = Path(repo) / 'harness/config' / name
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise GuardError(f'the guard template {path} cannot be read: {error}') from error
    if not isinstance(value, dict):
        raise GuardError(f'the guard template {path} is not a JSON object')
    return value


def fill(value, python, root):
    if isinstance(value, str):
        return PLACEHOLDER.sub(
            lambda m: shlex.quote(str(python)) if m.group(1) is None else shlex.quote(str(root) + m.group(1)), value)
    if isinstance(value, dict):
        return {key: fill(item, python, root) for key, item in value.items()}
    if isinstance(value, list):
        return [fill(item, python, root) for item in value]
    return value


def machine_python(repo=ROOT, machine=None):
    path = Path(repo) / 'scripts/render_harness.py'
    module = sys.modules.get('render_harness')
    if module is None:
        spec = importlib.util.spec_from_file_location('render_harness', path)
        module = importlib.util.module_from_spec(spec)
        sys.modules['render_harness'] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop('render_harness', None)
            raise
    return module.machine_context(machine, repo=Path(repo)).values['python']


@dataclass
class Host:
    checkout: Path = ROOT
    state: Path | None = None

    def interpreter(self):
        return machine_python(ROOT)


def merged(base, more):
    result = dict(base)
    for key, value in more.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merged(result[key], value)
        else:
            result[key] = value
    return result


def write_guards(hooks):
    return [hook for groups in hooks.values() for group in groups for hook in group['hooks']
            if hook['command'].startswith(MARK + 'spec-guard ')]


def investigation_words(investigation, checkout):
    return ' ' + shlex.join(['--investigation', investigation, '--main', str(checkout)])



def claude_template(python, root, repo=ROOT):
    return fill(template(CLAUDE_TEMPLATE, repo), python, root)


def codex_template(python, root, repo=ROOT):
    return fill(template(CODEX_TEMPLATE, repo), python, root)


def owner_permissions(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise GuardError(f'the permission settings in {path} cannot be read: {error}') from error
    permissions = value.get('permissions', {}) if isinstance(value, dict) else None
    if not isinstance(permissions, dict):
        raise GuardError(f'the permission settings in {path} cannot be read: they are not a JSON object')
    found = {}
    if permissions.get('ask'):
        found['permissions'] = dict(ask=permissions['ask'])
    if value.get('autoMode') is not None:
        found['autoMode'] = value['autoMode']
    return found


def claude_settings(role_settings, filled, owner):
    result = merged(role_settings or {}, filled)
    result.pop('permissions', None)
    result.pop('autoMode', None)
    result.update(owner)
    return result


def claude_write_guard(python, root, *, investigation, checkout):
    hooks = claude_template(python, root)['hooks']
    found = {}
    for event, groups in hooks.items():
        for group in groups:
            own = write_guards({event: [group]})
            for hook in own:
                hook['command'] += investigation_words(investigation, checkout)
            if own:
                found.setdefault(event, []).append(dict(group, hooks=own))
    if not found:
        raise GuardError(f'the guard template {CLAUDE_TEMPLATE} holds no spec-guard')
    return found



def codex_hooks(python, root, *, investigation=None, checkout=None):
    hooks = fill(template(CODEX_TEMPLATE), python, root)['hooks']
    if investigation:
        for hook in write_guards(hooks):
            hook['command'] += investigation_words(investigation, checkout)
            hook['onFailure'] = 'block'
            hook['timeout'] = INVESTIGATE_GUARD_TIMEOUT
    return hooks


def herdr_hooks(surface, python, root, repo=ROOT):
    return fill(template(HERDR_TEMPLATE, repo)[surface]['hooks'], python, root)


def declared(hooks):
    found = []
    for event, groups in hooks.items():
        if event == 'state':
            continue
        for group in groups:
            for hook in group['hooks']:
                found.append((event[:1].lower() + event[1:], group.get('matcher') or None, hook['command']))
    return found


def is_herdr(hook):
    return any(name in (hook.get('command') or '') for name in HERDR_SCRIPTS)


def listed_hooks(result):
    return [hook for entry in (result or {}).get('data') or [] for hook in entry.get('hooks') or []]


def matching(listed, event, matcher, command):
    return [hook for hook in listed if hook.get('source') == 'sessionFlags' and hook.get('eventName') == event
            and (hook.get('matcher') or None) == matcher and hook.get('command') == command]


def hashes_of(hooks, listed):
    found = {}
    for event, matcher, command in declared(hooks):
        same = matching(listed, event, matcher, command)
        if len(same) != 1 or not same[0].get('key') or not same[0].get('currentHash'):
            raise GuardError(f'Codex lists the {event} hook `{command}` {len(same)} times, not once with its key and hash')
        found[same[0]['key']] = same[0]['currentHash']
    return found


def is_guard(hook):
    return (hook.get('source') != 'sessionFlags' and (hook.get('command') or '').startswith(MARK)
            and not is_herdr(hook))


def guards_off(listed):
    return {hook['key']: dict(enabled=False) for hook in listed if hook.get('key') and is_guard(hook)}


def registered_hooks(args):
    hooks = {}
    for flag, value in zip(args, args[1:]):
        key, _, text = value.partition('=')
        if flag != '-c' or not key.startswith('hooks.') or key == 'hooks.state':
            continue
        try:
            parsed = tomllib.loads(f'{key}={text}')['hooks']
        except tomllib.TOMLDecodeError as error:
            raise GuardError(f'the launch argument {key} is not TOML: {error}') from error
        hooks.update(parsed)
    return hooks


def problems(hooks, listed, *, herdr_off=True):
    found = []
    for event, matcher, command in declared(hooks):
        same = matching(listed, event, matcher, command)
        name = command.split()[0].removeprefix(MARK)
        if len(same) != 1:
            found.append(f'{name} is listed {len(same)} times')
        elif same[0].get('enabled') is not True or same[0].get('trustStatus') != 'trusted':
            found.append(f'{name} is listed as enabled={same[0].get("enabled")} and {same[0].get("trustStatus")}')
    if herdr_off:
        found += [f'the herdr hook {hook.get("key")} is enabled' for hook in listed
                  if is_herdr(hook) and hook.get('enabled') is not False]
    found += [f'the guard {hook.get("key")} of the owner\'s hooks is enabled, so it would run twice'
              for hook in listed if is_guard(hook) and hook.get('enabled') is not False]
    return found


def toml_inline(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return '[' + ','.join(toml_inline(item) for item in value) + ']'
    if isinstance(value, dict):
        return '{' + ','.join(f'{key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else toml_inline(key)}={toml_inline(item)}'
                              for key, item in value.items()) + '}'
    raise GuardError(f'a hook declaration holds a value TOML has no form for: {value!r}')


def hook_args(hooks):
    return [word for event, groups in hooks.items() for word in ('-c', f'hooks.{event}={toml_inline(groups)}')]


def trust_state(hashes):
    return {key: dict(trusted_hash=value) for key, value in hashes.items()}
