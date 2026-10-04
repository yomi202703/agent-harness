#!/usr/bin/env python3
"""Observe repository completeness separately from the four-role commit gate."""
import argparse
import json
from pathlib import Path
import re
import sys

from check_repo import INSTALL_ROOT, repo_root

GLOBAL_DOC = INSTALL_ROOT / 'harness/global/CLAUDE.md'


def shape():
    text = GLOBAL_DOC.read_text(encoding='utf-8')
    block = re.search(r'## Repository shape\s+```text\n(.*?)```', text, re.S)
    if block is None:
        raise ValueError('global document has no Repository shape tree')
    stack, entries = [], []
    for line in block[1].splitlines():
        match = re.match(r'([│ ├└─]+)(\S+)(?:\s+(.*))?$', line)
        if match is None:
            continue
        prefix, name, comment = match.groups()
        depth = (len(prefix) - 4) // 4
        stack = stack[:depth]
        relative = '/'.join([*stack, name.rstrip('/')])
        entries.append((relative + ('/' if name.endswith('/') else ''), comment or ''))
        if name.endswith('/'):
            stack.append(name.rstrip('/'))
    return entries


def inspect(root):
    items = []
    for name, note in shape():
        if name in ('.env', 'docs/decisions/'):
            continue
        path = root / name
        present = path.is_dir() if name.endswith('/') else path.is_file()
        required, condition = True, 'unconditional'
        if name == 'source/':
            # Existing packages are permitted module-directory names.
            modules = [p for p in root.iterdir() if p.is_dir() and
                       (p / '__init__.py').is_file()]
            present = any((root / n).is_dir() for n in ('src', 'scripts', 'source')) or bool(modules)
            condition = 'src/, scripts/, source/ or a Python module directory exists'
        elif name == 'docs/decisions/README.md':
            required = (root / 'docs/decisions/units').is_dir()
            condition = f'unit-form directory exists: {required}'
        elif name in ('_dev/plan/', '_dev/archive/'):
            required = (root / '_dev').is_dir()
            condition = f'_dev/ exists: {required}'
        elif name == 'docs/sources.md':
            required = (root / 'data/raw').is_dir()
            condition = f'data/raw/ exists: {required}'
        elif name in ('data/raw/', 'data/received/', '_dev/'):
            # External inputs and drafts have no mandatory presence. Their
            # on-tree evidence is the corresponding directory, not guessed work.
            required = present
            condition = f'{note}; on-tree evidence exists: {required}'
        elif name == 'docs/failures/':
            # Created by the first filing, never ahead of it: a repository with
            # no broken premise on record has nothing to hold there.
            required = present
            condition = f'a failure has been filed: {required}'
        items.append(dict(name=name, state=('present' if present else 'absent')
                          if required else 'not-required', condition=condition))
    return items


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        root = repo_root(args.root)
        items = inspect(root)
    except (OSError, ValueError) as error:
        root = Path(args.root or Path.cwd()).resolve()
        payload = dict(root=str(root), items=[], error=str(error))
        print(json.dumps(payload) if args.json else f'{root}\n{root}: {error}')
        return 2
    if args.json:
        print(json.dumps(dict(root=str(root), items=items), ensure_ascii=False))
    else:
        print(root)
        for item in items:
            print(f"{root / item['name']}: {item['state']} ({item['condition']})")
    return int(any(item['state'] == 'absent' for item in items))


if __name__ == '__main__':
    sys.exit(main())
