#!/usr/bin/env python3
"""Assert absent paths, independently scoped forbidden literals and valid JSON.

    python3 verify_migration.py --root REPO [--absent PATH...]
        [--no-literal TEXT [--scope PATHSPEC...]]... [--json-valid PATH...] [--tracked-only]

--absent fails on a path that exists, a dangling symlink included. Each
--no-literal opens a group; the --scope pathspecs that follow belong to it alone,
and a group with no scope searches the whole repository (a --scope with no
preceding literal is an argument error). Tracked and untracked files are both
searched, because a migration's own output is not staged yet; gitignored paths
never are, which keeps the secret environment file uninspected. --tracked-only
is the commit-boundary reading. --json-valid parses each file.

Exit 0 when every assertion holds, 1 with one line per violation and a closing
`<root>: NEXT:` line, 2 when git itself failed (an unreadable inventory is never
a clean migration). Nothing here moves or edits anything.
"""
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
    next_line = (f'{root}: NEXT: finish the migration for the paths above and rerun; history that '
                 f'must keep the literal goes behind a --scope exclusion such as \':!docs/decisions\'')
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
            print(f'ERROR: {root}: git grep failed: {result.stderr.decode(errors="replace").strip()}',
                  file=sys.stderr)
            print(f'{root}: NEXT: --root must be a git work tree; the search inventory is git\'s',
                  file=sys.stderr)
            return 2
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
    if failures:
        print(next_line)
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
