#!/usr/bin/env python3
"""Refuse incomplete skill publication: source, registration, sharing, install, switches.

    python3 scripts/check_skill_lifecycle.py [--repo ROOT] [--live] [--staged]

The default is portable source validation, including untracked SKILL.md files.
--live additionally checks discovery links on every declared target and native
Claude/Codex/Gemini/Grok/Pi switches against the common registry state. --staged is a commit
gate: do nothing unless the index changes registry.toml or skills/, then require
all stages; in a linked worktree it skips the live install and switch audit. A deliberately disabled skill is complete when hidden everywhere.
No model calls, installation, or configuration writes occur. Exit 0 passes,
1 names unfinished stages, 2 means the check could not run. NEXT names the repair.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from skillctl import Manager, SkillError
from skill_policy import audit_native
from check_skill_policy import POLICY_SOURCES, findings as policy_findings



def source_findings(manager: Manager, *, source_paths: set[str] | None = None) -> list[str]:
    findings = [f"source/registration: {name}: {error}"
                for name, errors in manager.validate(include_unregistered=source_paths is None).items()
                for error in errors]
    result = subprocess.run(
        ["git", "-C", str(manager.repo), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        capture_output=True, text=True, check=True,
    )
    registered = {s.source for s in manager.skills.values()}
    changed_sources = ({p.split('/')[1] for p in source_paths
                        if p.startswith('skills/') and len(p.split('/')) > 2}
                       if source_paths is not None else None)
    if changed_sources is not None and 'registry.toml' in source_paths:
        previous = subprocess.run(['git', '-C', str(manager.repo), 'show', 'HEAD:registry.toml'],
                                  capture_output=True, text=True)
        if previous.returncode == 0:
            old_skills = tomllib.loads(previous.stdout).get('skills', {})
            for name, spec in old_skills.items():
                old_source = Path(spec['source'])
                current = manager.skills.get(name)
                if current is None or (manager.repo / old_source).resolve() != current.source:
                    if len(old_source.parts) >= 2 and old_source.parts[0] == 'skills':
                        changed_sources.add(old_source.parts[1])
    for directory in sorted({p.split('/')[1] for p in result.stdout.split('\0')
                             if p.startswith('skills/') and len(p.split('/')) > 2}):
        if changed_sources is not None and directory not in changed_sources:
            continue
        source = manager.repo / 'skills' / directory
        existing = [p for p in source.rglob('*') if p.is_file() and
                    (p.name == 'SKILL.md' or 'scripts' in p.relative_to(source).parts) and
                    not any(part in p.relative_to(source).parts for part in ('_dev', '__pycache__', '.pytest_cache'))]
        if existing and source.resolve() not in registered:
            findings.append(f"source/registration: skills/{directory}: unregistered skill source")
    return sorted(set(findings))


def check(manager: Manager, *, live: bool = False, source_paths: set[str] | None = None) -> list[str]:
    findings = [*source_findings(manager, source_paths=source_paths), *policy_findings(manager.repo)]
    if live:
        context = manager.identity_context()
        for name in sorted(context.pending_retired_names):
            findings.append(f'retirement: {name}: run harnessctl install to remove the previous native policy')
        for row in [*manager.audit(context=context), *audit_native(context)]:
            if row['status'] not in {'ok-link', 'ok-copy', 'ok-disabled', 'ok-policy'}:
                findings.append(f"install/switches: {row['target']}/{row['name']}: {row['status']}")
    return findings


def staged_findings(manager: Manager) -> list[str]:
    findings = []
    paths = [manager.repo / 'registry.toml', *(s.source / 'SKILL.md' for s in manager.skills.values())]
    for path in paths:
        relative = path.relative_to(manager.repo).as_posix()
        result = subprocess.run(['git', '-C', str(manager.repo), 'show', f':{relative}'],
                                capture_output=True, text=True)
        if result.returncode or result.stdout != path.read_text():
            findings.append(f'index: {relative}: stage the current registry and skill manifests before committing')
    return findings


def linked_worktree(repo: Path) -> bool:
    paths = subprocess.check_output(
        ['git', '-C', str(repo), 'rev-parse', '--path-format=absolute', '--git-dir', '--git-common-dir'],
        text=True).split()
    return Path(paths[0]).resolve() != Path(paths[1]).resolve()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--staged', action='store_true')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        publication = True
        boundary = set()
        if args.staged:
            changed = set(subprocess.check_output(
                ['git', '-C', str(args.repo), 'diff', '--cached', '--no-renames', '--name-only', '-z'], text=True
            ).split('\0'))
            publication = any(p == 'registry.toml' or p.startswith('skills/') for p in changed)
            boundary = changed & POLICY_SOURCES
            if not publication and not boundary:
                return 0
        manager = Manager(args.repo, home=args.home)
        # Installed links point at the main checkout, so a linked worktree's
        # commit cannot match them; the main checkout's commit still audits.
        live = args.live or (args.staged and not linked_worktree(args.repo))
        findings = (check(manager, live=live,
                          source_paths=changed if args.staged else None) if publication or args.live
                    else policy_findings(manager.repo))
        if args.staged:
            if publication:
                findings.extend(staged_findings(manager))
            for relative in sorted(boundary):
                staged = subprocess.run(['git', '-C', str(args.repo), 'show', f':{relative}'],
                                        capture_output=True, text=True)
                if staged.returncode or staged.stdout != (manager.repo / relative).read_text():
                    findings.append(f'index: {relative}: stage the checked policy source before committing')
        if args.json:
            print(json.dumps({'findings': findings, 'complete': not findings}))
        elif findings:
            print('\n'.join(findings), file=sys.stderr)
            print('NEXT register every source, remove per-skill target restrictions, then run '
                  'python3 scripts/harnessctl.py install --replace --retire-legacy and repeat this check.', file=sys.stderr)
        else:
            print(f'SKILL-LIFECYCLE-OK {len(manager.skills)} skills')
        return int(bool(findings))
    except (OSError, ValueError, KeyError, SkillError, subprocess.SubprocessError) as error:
        print(f'ERROR skill lifecycle could not be evaluated: {error}', file=sys.stderr)
        print('NEXT repair the registry or native settings file named above and repeat the check.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
