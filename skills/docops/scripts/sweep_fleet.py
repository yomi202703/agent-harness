#!/usr/bin/env python3
"""Record read-only role checks, or judge a previously recorded fleet sweep."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

CHECKER = Path(__file__).resolve().with_name('check_repo.py')


def under_root(line, root):
    # Diagnostic paths end at the first colon (possibly followed by a line number).
    path = Path(line.split(':', 1)[0])
    return path.is_absolute() and path.is_relative_to(root) and path.resolve().is_relative_to(root)


def judge(payload, expected):
    issues = []
    rows = payload.get('rows') if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return ['invalid rows array']
    if len(rows) != expected:
        issues.append(f'expected {expected} rows; recorded {len(rows)}')
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            issues.append(f'row {index}: not an object')
            continue
        root_text = row.get('root')
        if not isinstance(root_text, str) or str(Path(root_text).resolve()) != root_text:
            issues.append(f'row {index}: root must be an absolute real path')
            continue
        root = Path(root_text)
        if type(row.get('exit')) is not int or row['exit'] not in (0, 1, 2):
            issues.append(f'{root}: invalid exit')
        argv = row.get('argv')
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
            issues.append(f'{root}: invalid argv')
        stdout, stderr = row.get('stdout'), row.get('stderr')
        if not isinstance(stdout, str) or not isinstance(stderr, str):
            issues.append(f'{root}: invalid streams')
            continue
        if 'Traceback' in stdout or 'Traceback' in stderr:
            issues.append(f'{root}: traceback in recorded output')
        lines = stdout.splitlines()
        if not lines or lines[0] != root_text:
            issues.append(f'{root}: first stdout line does not name root')
        for line in [*lines[1:], *stderr.splitlines()]:
            if line.strip() and not under_root(line, root):
                issues.append(f'{root}: foreign diagnostic: {line}')
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--repos')
    mode.add_argument('--check', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--expect-rows', type=int)
    args = parser.parse_args(argv)
    if args.check:
        if args.expect_rows is None or args.expect_rows < 0 or args.out is not None:
            parser.error('--check requires non-negative --expect-rows and no --out')
        try:
            issues = judge(json.loads(args.check.read_text()), args.expect_rows)
        except (OSError, ValueError) as error:
            issues = [f'{args.check}: cannot read recording: {error}']
        for issue in issues:
            print(issue)
        return int(bool(issues))
    if args.out is None or args.expect_rows is not None:
        parser.error('--repos requires --out and no --expect-rows')
    # Every root is checked for containment before the first one is inspected.
    # The guard used to sit inside the sweep loop, so a fleet whose --out lives
    # in its last repository ran a full governance check on every repository
    # before it, then refused. Measured 2026-10-03 on a two-repository fixture:
    # the same refusal cost 0.062s with the offending root first and 0.208s
    # with it second, and a seven-repository fleet would pay for six sweeps to
    # learn its output path was wrong (d-ah-20261003-090923).
    roots = [Path(name).expanduser().resolve() for name in args.repos.split(',')]
    out = args.out.resolve()
    if any(out.is_relative_to(root) for root in roots):
        parser.error('--out must be outside every inspected repository')
    rows = []
    for root in roots:
        command = [sys.executable, str(CHECKER), '--root', str(root), '--no-staged-only']
        result = subprocess.run(command, capture_output=True, text=True)
        rows.append(dict(root=str(root), argv=command, exit=result.returncode,
                         stdout=result.stdout, stderr=result.stderr))
    args.out.write_text(json.dumps(dict(rows=rows), ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
