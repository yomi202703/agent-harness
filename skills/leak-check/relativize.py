#!/usr/bin/env python3
"""Rewrite absolute paths under this machine's own home into relative paths.

The leak-check commit gate calls this; the scanner itself stays write-free.

    python3 relativize.py stage     # pre-commit: rewrite the staged files (index and working tree)
    python3 relativize.py restage   # post-commit: stage the rewritten working-tree files again

The own home is os.path.expanduser('~') at the time of the call, the value
.leak-allowhome compares against; no home or user name is written here.
A path below the checkout root (git rev-parse --show-toplevel) becomes the path
from that root, the root itself becomes ~/<root from home>, the home itself
becomes ~, and any other path under the home becomes ~/<rest>.

`stage` prints each rewritten file:line with the user name masked as the
HOMEPATH fingerprint masks it, and records the rewritten paths in the
per-worktree git dir so that `restage` can bring the index kept for the next
commit in line after a pathspec commit (git commit --only -- PATHS), whose
pre-commit hook sees only git's temporary index.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

# The characters at which leak_scan.py stops capturing a home's user name; a
# path component continues through every other character.
STOP = ' \t\n\r"\'`=;|&<>,([{:/)]}\\'
RECORD = 'leak-check-relativized'


def own_home() -> str:
    return os.path.expanduser('~').rstrip('/')


def pattern(home: bytes, top: bytes) -> re.Pattern:
    comp = b'[^' + re.escape(STOP.encode()) + b']'
    root = b''
    if top.startswith(home + b'/'):
        root = (b'(?:(?P<root>' + re.escape(top[len(home):]) + b')(?!' + comp + b')'
                b'(?P<below>/(?=' + comp + b'))?)?')
    return re.compile(b'(?<![\\w.])' + re.escape(home) + b'(?!' + comp + b')' + root)


def relativize(data: bytes, home: str | None = None, top: str | None = None) -> bytes:
    home_b = os.fsencode(home if home is not None else own_home())
    top_b = os.fsencode((top or '').rstrip('/'))
    rx = pattern(home_b, top_b)

    def sub(m: re.Match) -> bytes:
        groups = m.groupdict()
        if groups.get('root') and groups.get('below'):
            return b''
        if groups.get('root'):
            return b'~' + groups['root']
        return b'~'
    return rx.sub(sub, data)


def relativize_text(text: str, home: str | None = None, top: str | None = None) -> str:
    return relativize(text.encode(), home, top).decode()


def masked(home: str) -> str:
    head, _, name = home.rpartition('/')
    return f'{head}/{name[:1]}***'


def git(*args: str, data: bytes | None = None) -> bytes:
    r = subprocess.run(['git', *args], input=data, capture_output=True)
    if r.returncode:
        raise SystemExit(f'relativize: git {args[0]} failed: '
                         f'{r.stderr.decode(errors="replace").strip()}')
    return r.stdout


def changed_lines(old: bytes, new: bytes) -> list[int]:
    a, b = old.split(b'\n'), new.split(b'\n')
    return [i for i, (x, y) in enumerate(zip(a, b), 1) if x != y]


def stage() -> int:
    home = own_home()
    top = git('rev-parse', '--show-toplevel').decode().strip()
    names = set(git('diff', '--cached', '--name-only', '-z', '--diff-filter=ACMRT').split(b'\0')) - {b''}
    entries = []
    for rec in git('ls-files', '-s', '-z').split(b'\0'):
        if not rec:
            continue
        meta, _, path = rec.partition(b'\t')
        mode, oid, _ = meta.split()
        if path in names and mode in (b'100644', b'100755'):
            entries.append((mode, oid, path))
    rewritten = []
    for mode, oid, path in entries:
        old = git('cat-file', 'blob', oid.decode())
        if b'\0' in old:
            continue
        new = relativize(old, home, top)
        if new == old:
            continue
        name = os.fsdecode(path)
        new_oid = git('hash-object', '-w', '--no-filters', '--stdin', data=new).decode().strip()
        git('update-index', '--cacheinfo', f'{mode.decode()},{new_oid},{name}')
        wt = os.path.join(top, name)
        if os.path.isfile(wt) and not os.path.islink(wt):
            with open(wt, 'rb') as fh:
                cur = fh.read()
            fixed = relativize(cur, home, top)
            if fixed != cur:
                with open(wt, 'wb') as fh:
                    fh.write(fixed)
        for line in changed_lines(old, new):
            print(f'  {name}:{line}  {masked(home)}')
        rewritten.append(path)
    if rewritten:
        record = git('rev-parse', '--git-path', RECORD).decode().strip()
        with open(os.path.join(top, record) if not os.path.isabs(record) else record, 'ab') as fh:
            fh.write(b''.join(p + b'\0' for p in rewritten))
    return 0


def restage() -> int:
    top = git('rev-parse', '--show-toplevel').decode().strip()
    record = git('rev-parse', '--git-path', RECORD).decode().strip()
    record = record if os.path.isabs(record) else os.path.join(top, record)
    if not os.path.exists(record):
        return 0
    with open(record, 'rb') as fh:
        paths = [p for p in fh.read().split(b'\0') if p]
    os.unlink(record)
    os.chdir(top)
    for path in dict.fromkeys(paths):
        name = os.fsdecode(path)
        if not os.path.isfile(name):
            continue
        committed = subprocess.run(['git', 'rev-parse', '-q', '--verify', f'HEAD:{name}'],
                                   capture_output=True).stdout.strip()
        staged = subprocess.run(['git', 'rev-parse', '-q', '--verify', f':{name}'],
                                capture_output=True).stdout.strip()
        worktree = git('hash-object', '--', name).strip()
        # Stage only a working-tree file that holds exactly what was committed,
        # so no unstaged edit of the writer's is swept into the index.
        if committed and worktree == committed and staged != committed:
            git('add', '--', f':(literal){name}')
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ['stage']:
        return stage()
    if argv[:1] == ['restage']:
        return restage()
    print((__doc__ or '').split('\n\n')[1], file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
