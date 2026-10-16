#!/usr/bin/env python3
"""Check the explicit shared-identity and client-adapter source boundaries.

This checks declaration completeness and known bypasses, not arbitrary semantic
clones. tests/test_skill_policy_adapters.py supplies lifecycle behavior evidence.
"""
from __future__ import annotations
import argparse
import ast
from pathlib import Path
import tomllib


POLICY_SOURCES = frozenset(f'scripts/{name}.py' for name in (
    'harnessctl', 'skillctl', 'skill_identity', 'skill_policy',
    'check_skill_policy', 'check_skill_lifecycle', 'claude_skill_guard',
))


def boundary_findings(repo: Path) -> list[str]:
    """Bounded route contracts, with a negative fixture for every source file."""
    trees = {path: ast.parse((repo / path).read_text()) for path in POLICY_SOURCES}
    errors = []
    def calls(node, attr):
        return [n for n in ast.walk(node) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == attr]
    def method(path, owner, name):
        tree = trees['scripts/' + path + '.py']
        cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner), None)
        return next((n for n in (cls.body if cls else tree.body) if isinstance(n, ast.FunctionDef) and n.name == name), None)
    def require(node, attr, label):
        if node is None or not calls(node, attr):
            errors.append(label)
    install = method('harnessctl', 'HarnessManager', 'install')
    require(install, 'identity_context', 'harnessctl install must obtain shared identity_context')
    for path, owner, name, attr in (
        ('harnessctl', 'HarnessManager', 'set_skill_enabled', '_validate_proposed_registry'),
        ('harnessctl', 'HarnessManager', 'register_skill', '_validate_proposed_registry'),
        ('harnessctl', 'HarnessManager', 'install_surfaces', 'native_plans'),
        ('harnessctl', 'HarnessManager', 'audit', 'audit_native'),
        ('harnessctl', 'HarnessManager', 'reconcile_claude_project', 'prepare'),
        ('skillctl', 'Manager', 'identity_context', 'build'),
        ('skillctl', 'Manager', 'install', 'discovery_dir'),
        ('skill_identity', 'SkillContext', 'build', 'get'),
    ):
        require(method(path, owner, name), attr, f'{path}.{name} must use {attr}')
    # The physical route is internal to the facade operation, never its CLI.
    harness = trees['scripts/harnessctl.py']
    for node in ast.walk(harness):
        if isinstance(node, ast.FunctionDef) and node.name != 'install':
            for call in calls(node, 'install'):
                if isinstance(call.func.value, ast.Attribute) and call.func.value.attr == 'skills':
                    errors.append('harnessctl physical install belongs only in HarnessManager.install')
    physical = method('skillctl', 'Manager', 'install')
    for node in ast.walk(physical):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'dest' for t in node.targets):
            if not calls(node.value, 'discovery_dir'):
                errors.append('skillctl install destinations must come from SkillContext.discovery_dir')
    identity = trees['scripts/skill_identity.py']
    for node in ast.walk(identity):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and (
            node.value.startswith(('.agents/', '~/.agents/', '.claude/', '~/.claude/', '.codex/', '.gemini/', '.grok/', '.pi/'))
            or node.value in {'skillOverrides', 'skills.config', 'disabledSkills'}):
            errors.append(f'skill_identity.py:{node.lineno}: client paths and native policy belong to registry/CLIENTS')
    lifecycle = trees['scripts/check_skill_lifecycle.py']
    for name in ('check', 'main'):
        node = method('check_skill_lifecycle', None, name)
        if node is None or not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'policy_findings' for n in ast.walk(node)):
            errors.append(f'check_skill_lifecycle.{name} must invoke policy_findings')
    imported = any(isinstance(n, ast.ImportFrom) and n.module == 'check_skill_policy'
                   and any(a.name == 'POLICY_SOURCES' for a in n.names) for n in lifecycle.body)
    if not imported:
        errors.append('check_skill_lifecycle must import the complete POLICY_SOURCES catalog')
    checker = trees['scripts/check_skill_policy.py']
    find = method('check_skill_policy', None, 'findings')
    if find is None or not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'boundary_findings' for n in ast.walk(find)):
        errors.append('check_skill_policy.findings must run every boundary contract')
    guard = method('claude_skill_guard', None, 'main')
    require(guard, 'reconcile_claude_project', 'claude_skill_guard must enroll and reconcile first-use projects')
    require(guard, 'claude_project_drift', 'claude_skill_guard must check subsequent prompts/config changes')
    return errors


def findings(repo: Path) -> list[str]:
    policy = ast.parse((repo / 'scripts/skill_policy.py').read_text())
    functions = {n.name: n for n in policy.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    declarations = [n.value for n in policy.body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == 'CLIENTS' for t in n.targets)]
    errors = boundary_findings(repo)
    physical = ast.parse((repo / 'scripts/skillctl.py').read_text())
    cli = {node.name: node for node in physical.body if isinstance(node, ast.FunctionDef)}
    parser = cli.get('parser')
    entries = [node for node in ast.walk(parser) if isinstance(node, ast.Call)
               and isinstance(node.func, ast.Attribute) and node.func.attr == 'add_parser'] if parser else []
    commands = [node.args[0].value for node in entries
                if node.args and isinstance(node.args[0], ast.Constant)]
    if set(commands) != {'inventory', 'validate'} or len(commands) != 2 or len(entries) != 2:
        errors.append('skillctl public commands must be inventory/validate only; use harnessctl for lifecycle operations')
    main = cli.get('main')
    if main is None or any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                           and node.func.attr in {'install', 'audit', 'rollback', 'adopt', 'adopt_state'}
                           for node in ast.walk(main)):
        errors.append('skillctl main must not expose physical lifecycle primitives')
    if len(declarations) != 1 or not isinstance(declarations[0], (ast.Tuple, ast.List)):
        return ['declare exactly one literal CLIENTS catalog']
    targets = tomllib.loads((repo / 'registry.toml').read_text())['targets']
    names, paths, catalog_nodes = set(), set(), set()
    for entry in declarations[0].elts:
        catalog_nodes.update(id(n) for n in ast.walk(entry))
        if not isinstance(entry, ast.Call) or not isinstance(entry.func, ast.Name) or entry.func.id != 'NativeClient' or len(entry.args) not in (6, 7):
            errors.append('CLIENTS entries must declare NativeClient(name, target, path, codec, merge, owned[, local_merge])')
            continue
        try:
            name, target, path, codec = [ast.literal_eval(a) for a in entry.args[:4]]
        except (ValueError, TypeError):
            errors.append('client name, target, path and codec must be literal declarations')
            continue
        if name in names:
            errors.append(f'duplicate client: {name}')
        names.add(name)
        if target not in targets:
            errors.append(f'{name}: unknown discovery target {target}')
        callbacks = entry.args[4:]
        if path is None:
            if codec is not None or any(not isinstance(a, ast.Constant) or a.value is not None for a in callbacks):
                errors.append(f'{name}: discovery-only client must have no native callbacks/codec')
        else:
            if not isinstance(path, str) or Path(path).is_absolute() or '..' in Path(path).parts or path in paths:
                errors.append(f'{name}: native path must be unique and relative to home')
            paths.add(path)
            if codec not in ('json', 'toml'):
                errors.append(f'{name}: unsupported codec {codec}')
            if any(not isinstance(a, ast.Name) or a.id not in functions for a in callbacks):
                errors.append(f'{name}: every native lifecycle callback must exist')
    for node in ast.walk(policy):
        if isinstance(node, ast.Attribute) and node.attr in ('source', 'previous_sources', 'previous_discovery'):
            errors.append(f'skill_policy.py:{node.lineno}: adapters must use SkillContext ownership, not reconstruct source/history')
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('path_owner', 'name_owner'):
            if not isinstance(node.func.value, ast.Name) or node.func.value.id != 'context':
                errors.append(f'skill_policy.py:{node.lineno}: ownership must use the supplied context')
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith(('.agents/', '~/.agents/', '.claude/', '.codex/', '.gemini/', '.grok/', '.pi/')) and id(node) not in catalog_nodes:
            errors.append(f'skill_policy.py:{node.lineno}: native/discovery paths belong in CLIENTS or registry targets')
    for name, function in functions.items():
        if name == 'local_override_paths':
            continue  # Invocation-directory traversal is unrelated to skill identity.
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('resolve', 'expanduser'):
                errors.append(f'skill_policy.py:{node.lineno}: path normalization belongs to SkillContext')
    audit = functions.get('audit_native')
    if audit is None or any(isinstance(n, ast.Attribute) and n.attr in ('enabled', 'source', 'path_owner', 'name_owner') for n in ast.walk(audit)):
        errors.append('audit_native must observe adapter.prepare, not independently match enabled state or ownership')
    elif not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'prepare' for n in ast.walk(audit)):
        errors.append('audit_native must use adapter.prepare')
    return sorted(set(errors))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    try:
        errors = findings(args.repo)
    except (OSError, ValueError, KeyError, SyntaxError) as error:
        errors = [str(error)]
    if errors:
        print('\n'.join(errors))
        print('NEXT use SkillContext for ownership and enroll native behavior in CLIENTS.')
    else:
        print('SKILL-POLICY-OK')
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
