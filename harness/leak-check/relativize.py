#!/usr/bin/env python3
"""Rewrite absolute paths under this machine's own home into relative paths.

`relativize_text` is imported by `scripts/todo_v3.py` (`relativize_own_home`)
and `scripts/investigate.py`; the scanner itself stays write-free, and nothing
rewrites paths at commit time.

The own home is os.path.expanduser('~') at the time of the call, the value
.leak-allowhome compares against; no home or user name is written here.
A path below the checkout root (`top`) becomes the path from that root, the
root itself becomes ~/<root from home>, the home itself becomes ~, and any
other path under the home becomes ~/<rest>.
"""
from __future__ import annotations

import os
import re

# The characters at which leak_scan.py stops capturing a home's user name; a
# path component continues through every other character.
STOP = ' \t\n\r"\'`=;|&<>,([{:/)]}\\'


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
