"""The guards an agent runs with (docs/specs/tool-approval.md).

Two templates the repository holds, each in its vendor's own shape, are the
whole declaration: `harness/config/claude-settings.json` (Claude Code settings)
and `harness/config/codex-hooks.json` (a Codex `hooks.json`). The hooks of the
herdr integration, which only an agent started in herdr runs, are in
`harness/config/herdr-hooks.json`. A command names the interpreter as
`{python}` and the main checkout as `{root}`; `fill` puts them in.

Standard library only: the renderer, the install, the launch of a herdr worker
and the Supervisor's adapters all import this.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys

ROOT = Path(__file__).resolve().parents[2]
CLAUDE_TEMPLATE = 'claude-settings.json'
CODEX_TEMPLATE = 'codex-hooks.json'
HERDR_TEMPLATE = 'herdr-hooks.json'
MARK = 'AGENT_HARNESS_HOOK='
# The scripts of the herdr integration, which no agent the host runs is to run.
HERDR_SCRIPTS = ('harness/hooks/human_input_stale.py', 'harness/hooks/supervisor_signal.py',
                 'harness/hooks/supervisor_waiter.py')
PLACEHOLDER = re.compile(r'\{python\}|\{root\}([^\s"\']*)')


class GuardError(ValueError):
    """A declaration that cannot be read."""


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
    """`value` with `{python}` and `{root}/...` of every string put in, each as one shell word."""
    if isinstance(value, str):
        return PLACEHOLDER.sub(
            lambda m: shlex.quote(str(python)) if m.group(1) is None else shlex.quote(str(root) + m.group(1)), value)
    if isinstance(value, dict):
        return {key: fill(item, python, root) for key, item in value.items()}
    if isinstance(value, list):
        return [fill(item, python, root) for item in value]
    return value


def machine_python(repo=ROOT, machine=None):
    """The interpreter the machine's config names, read as the renderer reads it."""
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
    """What a Supervisor fills the templates with."""
    checkout: Path = ROOT          # the main checkout, whose scripts the guards are
    state: Path | None = None      # the Supervisor's state directory, where the hashes of Codex are cached

    def interpreter(self):
        return machine_python(ROOT)


def merged(base, more):
    """A copy of `base` with `more` over it, a table merged into a table and anything else replaced."""
    result = dict(base)
    for key, value in more.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merged(result[key], value)
        else:
            result[key] = value
    return result


def write_guards(hooks):
    """Each hook of a `hooks` table that is the write guard."""
    return [hook for groups in hooks.values() for group in groups for hook in group['hooks']
            if hook['command'].startswith(MARK + 'spec-guard ')]


def investigation_words(investigation, checkout):
    """What the write guard's command of an investigate agent ends with."""
    return ' ' + shlex.join(['--investigation', investigation, '--main', str(checkout)])


# --- Claude Code ------------------------------------------------------------------------------------------------

def claude_template(python, root, repo=ROOT):
    return fill(template(CLAUDE_TEMPLATE, repo), python, root)


def owner_permissions(path):
    """The two keys of the owner's `~/.claude/settings.json` an agent runs with: `permissions.ask` and
    `autoMode`. A file that is not there holds neither; one that cannot be read is an error, so that no agent
    runs without the questions the owner asks to be put."""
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
    """The settings of a Claude Code agent: the filled template over the settings of its role, with the owner's
    questions. Permission settings come from the owner's file alone."""
    result = merged(role_settings or {}, filled)
    result.pop('permissions', None)
    result.pop('autoMode', None)
    result.update(owner)
    return result


def claude_write_guard(python, root, *, investigation, checkout):
    """The `hooks` a Claude investigate agent in a herdr pane is launched with, beside those of the user
    settings: the template's write guard alone, told its investigation and main checkout, so that every session
    of that launch is held to them (docs/specs/session-carry.md item 4)."""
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


# --- Codex ------------------------------------------------------------------------------------------------------

def codex_hooks(python, root, *, investigation=None, checkout=None):
    """The `hooks` of a Codex agent's config. The write guard of an investigate agent is also told its
    investigation and main checkout (docs/specs/stay-in-main.md item 2)."""
    hooks = fill(template(CODEX_TEMPLATE), python, root)['hooks']
    if investigation:
        for hook in write_guards(hooks):
            hook['command'] += investigation_words(investigation, checkout)
    return hooks


def herdr_hooks(surface, python, root, repo=ROOT):
    """The hooks of the herdr integration for `claude` or `codex`."""
    return fill(template(HERDR_TEMPLATE, repo)[surface]['hooks'], python, root)


def declared(hooks):
    """(event as `hooks/list` names it, matcher, command) of every hook of a `hooks` table."""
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
    """The hooks of a `hooks/list` answer."""
    return [hook for entry in (result or {}).get('data') or [] for hook in entry.get('hooks') or []]


def matching(listed, event, matcher, command):
    return [hook for hook in listed if hook.get('source') == 'sessionFlags' and hook.get('eventName') == event
            and (hook.get('matcher') or None) == matcher and hook.get('command') == command]


def hashes_of(hooks, listed):
    """{key: hash} of the declared hooks, as a `hooks/list` of a session holding them gives it."""
    found = {}
    for event, matcher, command in declared(hooks):
        same = matching(listed, event, matcher, command)
        if len(same) != 1 or not same[0].get('key') or not same[0].get('currentHash'):
            raise GuardError(f'Codex lists the {event} hook `{command}` {len(same)} times, not once with its key and hash')
        found[same[0]['key']] = same[0]['currentHash']
    return found


def problems(hooks, listed, *, herdr_off=True):
    """What in a `hooks/list` answer keeps the declared hooks from being what runs: each is listed once, with
    its event, matcher and command, enabled and trusted, and (for an agent of the host's) each hook of the herdr
    integration is disabled. An empty list is a pass."""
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
    return found


def toml_inline(value):
    """A value as one line of TOML. A TOML basic string is a JSON string without ASCII escaping."""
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
    """`-c hooks.<Event>=...` for a Codex command line."""
    return [word for event, groups in hooks.items() for word in ('-c', f'hooks.{event}={toml_inline(groups)}')]


def trust_state(hashes):
    return {key: dict(trusted_hash=value) for key, value in hashes.items()}
