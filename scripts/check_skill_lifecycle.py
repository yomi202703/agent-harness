#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from skillctl import Manager, SkillError
from skill_policy import audit_native
from check_skill_policy import findings as policy_findings
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser



def source_findings(manager: Manager) -> list[str]:
    findings = [f"source/registration: {name}: {error}"
                for name, errors in manager.validate(include_unregistered=True).items()
                for error in errors]
    result = subprocess.run(
        ["git", "-C", str(manager.repo), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        capture_output=True, text=True, check=True,
    )
    registered = {s.source for s in manager.skills.values()}
    for directory in sorted({p.split('/')[1] for p in result.stdout.split('\0')
                             if p.startswith('skills/') and len(p.split('/')) > 2}):
        source = manager.repo / 'skills' / directory
        existing = [p for p in source.rglob('*') if p.is_file() and
                    (p.name == 'SKILL.md' or 'scripts' in p.relative_to(source).parts) and
                    not any(part in p.relative_to(source).parts for part in ('_dev', '__pycache__', '.pytest_cache'))]
        if existing and source.resolve() not in registered:
            findings.append(f"source/registration: skills/{directory}: unregistered skill source")
    return sorted(set(findings))


def check(manager: Manager, *, live: bool = False) -> list[str]:
    findings = [*source_findings(manager), *policy_findings(manager.repo)]
    if live:
        context = manager.identity_context()
        for name in sorted(context.pending_retired_names):
            findings.append(f'retirement: {name}: run harnessctl install to remove the previous native policy')
        for row in [*manager.audit(context=context), *audit_native(context)]:
            if row['status'] not in {'ok-link', 'ok-copy', 'ok-disabled', 'ok-policy'}:
                findings.append(f"install/switches: {row['target']}/{row['name']}: {row['status']}")
    return findings


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args(argv)
    try:
        manager = Manager(args.repo, home=args.home)
        findings = check(manager, live=args.live)
        if findings:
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
