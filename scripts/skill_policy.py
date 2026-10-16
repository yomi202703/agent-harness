"""Project one common skill switch into native settings without taking foreign keys.

The registry owns enabled state. Disabled skills have no discovery link on any
target, including clients without native switches. Claude presentation modes
such as name-only are retained while enabled. Native UI changes are drift,
reported by audit and reconciled by the next harness install.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from skill_identity import SkillContext


def merge_claude(settings: dict, context: SkillContext, remembered_modes: dict | None = None) -> dict:
    result = copy.deepcopy(settings)
    overrides = result.setdefault("skillOverrides", {})
    for name in context.retired_names:
        overrides.pop(name, None)
    for skill in context.current:
        if not skill.enabled:
            overrides[skill.name] = "off"
        elif overrides.get(skill.name) == "off":
            mode = (remembered_modes or {}).get(skill.name)
            if mode and mode != 'off':
                overrides[skill.name] = mode
            else:
                overrides.pop(skill.name)
    if not overrides:
        result.pop("skillOverrides", None)
    return result


def codex_owner(row: dict, context: SkillContext) -> str | None:
    return context.path_owner(row['path'])


def merge_codex(text: str, context: SkillContext, modes=None) -> str:
    original = tomllib.loads(text)

    def managed(row):
        return codex_owner(row, context) is not None

    def foreign(config):
        result = copy.deepcopy(config)
        policy = result.get('skills', {})
        if 'config' in policy:
            remaining = [row for row in policy['config'] if not managed(row)]
            if remaining:
                policy['config'] = remaining
            else:
                policy.pop('config')
        if 'skills' in result and not policy:
            result.pop('skills')
        return result

    chunks = re.split(r"(?=^[ \t]*\[)", text, flags=re.M)
    retained = []
    for chunk in chunks:
        if re.match(r"^[ \t]*\[\[\s*skills\.config\s*\]\]", chunk):
            data = tomllib.loads(chunk)["skills"]["config"][0]
            if managed(data):
                continue
        retained.append(chunk)
    result = "".join(retained).rstrip()
    remaining = tomllib.loads(result)
    if any(managed(row) for row in remaining.get('skills', {}).get('config', [])):
        raise ValueError('cannot safely remove every managed Codex skills.config row')
    if foreign(remaining) != foreign(original):
        raise ValueError('refusing to change unrelated Codex TOML settings')
    canonical = []
    for skill in context.current:
        canonical.append({'path': str(skill.current_source / 'SKILL.md'), 'enabled': skill.enabled})
        result += (
            "\n\n[[skills.config]]\n"
            f"path = {json.dumps(str(skill.current_source / 'SKILL.md'))}\n"
            f"enabled = {'true' if skill.enabled else 'false'}"
        )
    result = result.lstrip("\n") + "\n"
    projected = tomllib.loads(result)
    rows = projected.get('skills', {}).get('config', [])
    if [row for row in rows if managed(row)] != canonical or foreign(projected) != foreign(original):
        raise ValueError('refusing noncanonical Codex switches or changes to unrelated TOML settings')
    return result


def merge_gemini(settings: dict, context: SkillContext, modes=None) -> dict:
    result = copy.deepcopy(settings)
    skills = context.current
    policy = result.setdefault('skills', {})
    disabled = [name for name in policy.get('disabled', []) if context.name_owner(name, casefold=True) is None]
    disabled.extend(s.name for s in skills if not s.enabled)
    if disabled or 'disabled' in policy:
        policy['disabled'] = disabled
    if any(s.enabled for s in skills) and policy.get('enabled') is False:
        raise ValueError('Gemini skills.enabled=false blocks managed ON state; '
                         'enable it explicitly before install. The harness will not enable foreign skills.')
    if not policy:
        result.pop('skills', None)
    return result


def merge_grok(text: str, context: SkillContext, modes=None) -> str:
    skills = context.current
    config = tomllib.loads(text)
    disabled = [name for name in config.get('skills', {}).get('disabled', []) if context.name_owner(name) is None]
    disabled.extend(s.name for s in skills if not s.enabled)
    expected = copy.deepcopy(config)
    if disabled or 'disabled' in config.get('skills', {}):
        expected.setdefault('skills', {})['disabled'] = disabled

    def validated(result):
        if tomllib.loads(result) != expected:
            raise ValueError('refusing to change unrelated Grok TOML settings')
        return result

    pattern = r'(^[ \t]*\[skills\][ \t]*(?:#[^\r\n]*)?(?:\r?\n|$))(.*?)(?=^[ \t]*\[|\Z)'
    match = re.search(pattern, text, flags=re.M | re.S)
    if not match:
        if 'skills' in config:
            raise ValueError('cannot safely locate Grok [skills] table; keep an explicit [skills] header')
        result = text if not disabled else text.rstrip() + '\n\n[skills]\ndisabled = ' + json.dumps(disabled) + '\n'
        return validated(result)
    body = match[2]
    line = 'disabled = ' + json.dumps(disabled)
    if 'disabled' in config.get('skills', {}):
        entry = re.search(r'^[ \t]*disabled[ \t]*=[ \t]*', body, flags=re.M)
        if not entry:
            raise ValueError('cannot locate Grok skills.disabled array')
        # The TOML parser decides where the array ends, including literal and
        # multiline strings and comments containing brackets. Never consume a
        # following setting merely because its closing bracket looks usable.
        for closing in re.finditer(r'\]', body[entry.end():]):
            end = entry.end() + closing.end()
            try:
                value = tomllib.loads(body[entry.start():end])
            except tomllib.TOMLDecodeError:
                continue
            if value == {'disabled': config['skills']['disabled']}:
                body = body[:entry.end()] + json.dumps(disabled) + body[end:]
                break
        else:
            raise ValueError('cannot safely locate Grok skills.disabled array end')
    elif disabled:
        body = ('' if match[1].endswith('\n') else '\n') + line + '\n' + body
    result = text[:match.start(2)] + body + text[match.end(2):]
    return validated(result)


def pi_switch(skill, context: SkillContext) -> str:
    return ('+' if skill.enabled else '-') + str(skill.discovery_dir(client('pi').target) / 'SKILL.md')


def pi_owner(entry: str, context: SkillContext) -> str | None:
    return context.path_owner(entry.lstrip('+-!'), directories=True)


def merge_pi(settings: dict, context: SkillContext, modes=None) -> dict:
    result = copy.deepcopy(settings)
    existing = result.get('skills', [])
    result['skills'] = [entry for entry in existing if pi_owner(entry, context) is None]
    result['skills'].extend(pi_switch(s, context) for s in context.current)
    return result


def local_override_paths(spec, home: Path, directory: Path | None = None) -> list[Path]:
    """Read local overrides within HOME or the nearest external Git worktree.

    A supplied HOME can be a sibling of the invocation repository. In that
    case its ancestors are not this operation's global configuration scope.
    Without a Git boundary, inspect only the invocation directory itself.
    """
    home = home.resolve()
    global_path = spec.path(home)
    local_name = global_path.stem + '.local' + global_path.suffix
    paths = {global_path.with_name(local_name)}
    directory = (directory or Path.cwd()).resolve()
    roots = (directory, *directory.parents)
    boundary = home if directory.is_relative_to(home) else next(
        (root for root in roots if (root / '.git').exists()), directory)
    for root in roots:
        if root == home or root == root.parent:
            break
        paths.update(root / global_path.parent.name / name for name in (global_path.name, local_name))
        if root == boundary:
            break
    git_root = next((root for root in roots if (root / '.git').exists()), None)
    if git_root is not None and (git_root / '.git').is_file():
        # Claude reads shared/local settings at the primary checkout root.
        result = subprocess.run(['git', '-C', str(git_root), 'worktree', 'list', '--porcelain'],
                                text=True, capture_output=True, check=True, timeout=3)
        first = result.stdout.splitlines()[0] if result.stdout else ''
        if first.startswith('worktree '):
            primary = Path(first.removeprefix('worktree '))
            paths.update(primary / global_path.parent.name / name for name in (global_path.name, local_name))
    return sorted(path for path in paths if path.is_file() and path != global_path)


def clear_local_switches(settings: dict, context: SkillContext, modes=None) -> dict:
    result = copy.deepcopy(settings)
    overrides = result.get('skillOverrides', {})
    for name, skill in context.identities.items():
        if overrides.get(name) == 'off' or skill.retired or not skill.enabled:
            overrides.pop(name, None)
    if 'skillOverrides' in result and not overrides:
        result.pop('skillOverrides')
    return result


def owned_claude(settings: dict, context: SkillContext) -> dict:
    return {name: [value] for name, value in settings.get('skillOverrides', {}).items()
            if context.name_owner(name) is not None}


def owned_names(values, context: SkillContext, *, casefold=False) -> dict:
    result = {}
    for value in values:
        name = context.name_owner(value, casefold=casefold)
        if name is not None:
            result.setdefault(name, []).append(value)
    return result


def owned_gemini(settings: dict, context: SkillContext) -> dict:
    return owned_names(settings.get('skills', {}).get('disabled', []), context, casefold=True)


def owned_grok(settings: dict, context: SkillContext) -> dict:
    return owned_names(settings.get('skills', {}).get('disabled', []), context)


def owned_codex(settings: dict, context: SkillContext) -> dict:
    result = {}
    for row in settings.get('skills', {}).get('config', []):
        name = codex_owner(row, context)
        if name is not None:
            result.setdefault(name, []).append(row)
    return result


def owned_pi(settings: dict, context: SkillContext) -> dict:
    result = {}
    for index, entry in enumerate(settings.get('skills', [])):
        name = pi_owner(entry, context)
        if name is not None:
            # Pi evaluates ordered patterns. Position relative to foreign
            # globs is part of the owned switch's observable meaning.
            result.setdefault(name, []).append({'entry': entry, 'index': index})
    return result


@dataclass(frozen=True)
class NativeClient:
    name: str
    target: str
    relative: str | None
    codec: str | None
    merge: Callable | None
    owned: Callable | None
    local_merge: Callable | None = None

    def path(self, home: Path) -> Path:
        if self.relative is None:
            raise ValueError(f'{self.name} has no native settings surface')
        return home / self.relative

    def parse(self, document):
        return tomllib.loads(document) if self.codec == 'toml' else document

    def read(self, path: Path):
        if not path.is_file():
            return '' if self.codec == 'toml' else {}
        text = path.read_text()
        return text if self.codec == 'toml' else json.loads(text)

    def serialize(self, document) -> str:
        return document if self.codec == 'toml' else json.dumps(document, ensure_ascii=False, indent=2) + '\n'

    def prepare(self, document, context: SkillContext, modes=None, *, original=None, path=None, local=False):
        merge = self.local_merge if local else self.merge
        projected = merge(document, context, modes)
        before = document if original is None else original
        owned_before = self.owned(self.parse(before), context)
        owned_after = self.owned(self.parse(projected), context)
        changes = frozenset(name for name in context.identities
                            if owned_before.get(name, []) != owned_after.get(name, []))
        return NativePlan(self, path or self.path(context.home), before, projected, changes, local)


@dataclass(frozen=True)
class NativePlan:
    client: NativeClient
    path: Path
    before: object
    after: object
    changes: frozenset[str]
    local: bool = False

    @property
    def changed(self) -> bool:
        return self.before != self.after

    def audit_rows(self, context: SkillContext) -> list[dict[str, str]]:
        target = f'{self.client.name}-local:{self.path}' if self.local else f'{self.client.name}-switch'
        return [{'target': target, 'name': name,
                 'status': 'drift' if name in self.changes else 'ok-policy'}
                for name in context.identities]


# One declaration enrolls a client in projection, observation, retirement and
# audit. Physical roots remain in registry.toml; native differences live here.
CLIENTS = (
    NativeClient('claude', 'claude', '.claude/settings.json', 'json', merge_claude, owned_claude, clear_local_switches),
    NativeClient('codex', 'codex', '.codex/config.toml', 'toml', merge_codex, owned_codex),
    NativeClient('gemini', 'codex', '.gemini/settings.json', 'json', merge_gemini, owned_gemini),
    NativeClient('grok', 'codex', '.grok/config.toml', 'toml', merge_grok, owned_grok),
    NativeClient('pi', 'codex', '.pi/agent/settings.json', 'json', merge_pi, owned_pi),
    NativeClient('opencode', 'codex', None, None, None, None),
)


def client(name: str) -> NativeClient:
    return next(spec for spec in CLIENTS if spec.name == name)


def active_clients(context: SkillContext):
    return tuple(spec for spec in CLIENTS if spec.target in context.roots)


def project_override_paths(spec, context: SkillContext) -> list[Path]:
    """Known projects are checked from any invocation; hooks enroll new ones."""
    # The state path is supplied by SkillContext, including isolated test homes.
    inventory = context.state_root / 'managed/claude-projects.json'
    directories = json.loads(inventory.read_text()) if inventory.is_file() else []
    if not isinstance(directories, list) or any(not isinstance(p, str) or not Path(p).is_absolute() for p in directories):
        raise ValueError('invalid Claude project inventory')
    paths = set(local_override_paths(spec, context.home))
    for directory in directories:
        paths.update(local_override_paths(spec, context.home, Path(directory)))
    return sorted(paths)


def native_plans(context: SkillContext, modes=None, *, documents=None, originals=None):
    documents, originals = documents or {}, originals or {}
    plans = []
    for spec in active_clients(context):
        if spec.merge is None:
            continue
        original = originals[spec.name] if spec.name in originals else spec.read(spec.path(context.home))
        document = documents.get(spec.name, original)
        plans.append(spec.prepare(document, context, modes, original=original))
        if spec.local_merge is not None:
            for path in project_override_paths(spec, context):
                plans.append(spec.prepare(spec.read(path), context, modes, path=path, local=True))
    return plans


def audit_native(context: SkillContext) -> list[dict[str, str]]:
    rows = []
    for spec in active_clients(context):
        if spec.merge is None:
            continue
        paths = [(spec.path(context.home), False)]
        if spec.local_merge is not None:
            paths.extend((path, True) for path in project_override_paths(spec, context))
        for path, local in paths:
            try:
                plan = spec.prepare(spec.read(path), context, path=path, local=local)
                rows.extend(plan.audit_rows(context))
            except (ValueError, KeyError) as error:
                target = f'{spec.name}-local:{path}' if local else f'{spec.name}-switch'
                rows.extend({'target': target, 'name': name, 'status': 'drift', 'detail': str(error)}
                            for name in context.identities or ('configuration',))
    return rows


def set_enabled(text: str, name: str, enabled: bool) -> str:
    tomllib.loads(text)["skills"][name]
    pattern = rf"(^\[skills\.{re.escape(name)}\]\n)(.*?)(?=^\[|\Z)"
    def replace(match):
        body = match[2]
        line = f"enabled = {'true' if enabled else 'false'}"
        if re.search(r"^enabled\s*=", body, re.M):
            body = re.sub(r"^enabled\s*=.*$", line, body, flags=re.M)
        else:
            body = line + "\n" + body
        return match[1] + body
    result, count = re.subn(pattern, replace, text, flags=re.M | re.S)
    if count != 1:
        raise ValueError(f"cannot locate [skills.{name}] uniquely")
    tomllib.loads(result)
    return result
