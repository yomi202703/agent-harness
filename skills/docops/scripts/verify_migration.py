#!/usr/bin/env python3
"""Assert absent paths, independently scoped forbidden literals and valid JSON."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


class Literal(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        namespace.groups = [*getattr(namespace, 'groups', []), (value, [])]


class Scope(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if not getattr(namespace, 'groups', []):
            parser.error('--scope requires a preceding --no-literal')
        namespace.groups[-1][1].extend(values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--absent', nargs='+', action='extend', default=[])
    parser.add_argument('--json-valid', nargs='+', action='extend', default=[])
    parser.add_argument('--no-literal', action=Literal)
    parser.add_argument('--scope', nargs='+', action=Scope)
    parser.add_argument('--tracked-only', action='store_true',
                        help='search only tracked files, the commit-boundary '
                             'reading; the default also reads untracked ones')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    failures = []
    for name in args.absent:
        path = root / name
        if path.exists() or path.is_symlink():
            failures.append(f'{path}: must be absent')
    # --untracked by default: a migration's own output is not staged yet, so a
    # tracked-only search certifies the one tree state the tool is pointed at
    # and cannot see the files the migration just wrote. Measured 2026-10-03 on
    # a fixture repository: a forbidden literal in an untracked file returns
    # exit 0 and no output, and the same literal returns exit 1 naming the file
    # the moment it is `git add`ed (d-ah-20261003-090010). Gitignored paths
    # stay out -- git grep
    # excludes them unless --no-exclude-standard is passed, which is what keeps
    # the promise that the secret environment file is never inspected.
    untracked = () if args.tracked_only else ('--untracked',)
    for literal, scopes in getattr(args, 'groups', []):
        result = subprocess.run(['git', '-C', str(root), 'grep', *untracked,
                                 '-l', '-z', '-F',
                                 '-e', literal, '--', *scopes], capture_output=True)
        if result.returncode not in (0, 1):
            # Do not turn an unreadable git inventory into a clean migration.
            raise RuntimeError(f'{root}: git grep failed: {result.stderr.decode(errors="replace")}')
        for name in result.stdout.decode().split('\0'):
            if name:
                failures.append(f'{root / name}: contains forbidden literal {literal!r}')
    for name in args.json_valid:
        path = root / name
        try:
            json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError) as error:
            failures.append(f'{path}: invalid JSON: {error}')
    for failure in failures:
        print(failure)
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
