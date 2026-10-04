#!/usr/bin/env python3
"""Run the documentation-role checks (four since 2026-10-05) against one repository."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

INSTALL_ROOT = Path(__file__).resolve().parents[3]
LEDGER_DIRS = ('docs/decisions', 'report/decisions', 'decisions')
FAILURE_DIRS = ('docs/failures', 'report/failures', 'failures')


def repo_root(value=None):
    candidate = Path(value or Path.cwd()).resolve()
    result = subprocess.run(['git', '-C', str(candidate), 'rev-parse', '--show-toplevel'],
                            capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f'{candidate}: not a git work tree')
    return candidate if value is not None else Path(result.stdout.strip()).resolve()


def run_checks(root, no_staged_only=False):
    # Never walk out of this repository looking for a parent's ledger.
    decisions = next((root / name for name in LEDGER_DIRS if (root / name).exists()), None)
    failures = next((root / name for name in FAILURE_DIRS if (root / name).exists()), None)
    agents, todo = root / 'AGENTS.md', root / 'docs/TODO.jsonl'
    specs = [
        ('always-loaded', agents, [str(agents), '--decisions-root',
                                   str(decisions or root / 'docs/decisions')]),
        ('todo', todo, [str(todo)]),
        ('decision-records', decisions, ['--root', str(decisions or root / 'docs/decisions')] +
         (['--no-staged-only'] if no_staged_only else [])),
        ('failure-records', failures, ['--dir', str(failures or root / 'docs/failures')] +
         (['--no-staged-only'] if no_staged_only else [])),
    ]
    scripts = ('check_always_loaded.py', 'check_todo.py', 'check_decision_records.py',
               'check_failure_records.py')
    checks = []
    for (name, target, arguments), script in zip(specs, scripts):
        argv = [sys.executable, str(INSTALL_ROOT / 'scripts' / script), *arguments]
        if target is None or not target.exists():
            checks.append(dict(name=name, argv=argv, exit=0, lines=[], state='skipped'))
            continue
        try:
            result = subprocess.run(argv, cwd=root, capture_output=True, text=True)
            code = result.returncode if result.returncode in (0, 1, 2) else 2
            lines = []
            for line in (result.stdout + result.stderr).splitlines():
                if not line.strip() or (code == 0 and line.startswith(('TODO-OK ', 'FAILURES-OK '))):
                    continue
                # Keep a delegated diagnostic intact when already rooted here.
                if not (line.startswith(str(root) + '/') or line.startswith(str(root) + ':')):
                    line = f'{target}: {line}'
                lines.append(line)
        except (OSError, UnicodeError) as error:
            code, lines = 2, [f'{target}: could not evaluate: {error}']
        checks.append(dict(name=name, argv=argv, exit=code, lines=lines,
                           state={0: 'passed', 1: 'failed', 2: 'error'}[code]))
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--no-staged-only', action='store_true')
    args = parser.parse_args(argv)
    try:
        root = repo_root(args.root)
    except (ValueError, OSError) as error:
        root = Path(args.root or Path.cwd()).resolve()
        line = f'{root}: {error}'
        payload = dict(root=str(root), checks=[dict(name='root', argv=[], exit=2, lines=[line])])
        print(json.dumps(payload) if args.json else f'{root}\n{line}')
        return 2
    checks = run_checks(root, args.no_staged_only)
    if args.json:
        print(json.dumps(dict(root=str(root), checks=checks), ensure_ascii=False))
    else:
        print(root)
        if all(check['state'] == 'skipped' for check in checks):
            print(f'{root}: all checks skipped; nothing to judge')
        for check in checks:
            for line in check['lines']:
                print(line)
    codes = [check['exit'] for check in checks]
    return 1 if 1 in codes else 2 if 2 in codes else 0


if __name__ == '__main__':
    sys.exit(main())
