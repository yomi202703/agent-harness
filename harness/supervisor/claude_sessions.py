"""Claude Code's `sessions/PID.json` under its config directory, one per running
Claude process, which tells of a conversation moved to a background session
(docs/specs/session-carry.md items 2, 3 and 5). Claude Code's docs describe no
such file. Only the fields of `FIELDS` are read from it. Standard library only.
"""
from __future__ import annotations

import calendar
import json
from pathlib import Path
import time

FIELDS = ('pid', 'procStart', 'sessionId', 'kind', 'jobId', 'parkedJobId')
DEFAULT_DIRECTORY = '~/.claude'


def directory(value=None) -> Path:
    """Claude Code's config directory: the `CLAUDE_CONFIG_DIR` a session runs
    under, else `~/.claude`."""
    return Path(value or DEFAULT_DIRECTORY).expanduser()


def read(path) -> dict | None:
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(value, dict):
        return None
    return {field: value[field] for field in FIELDS if field in value}


def same_process(found: dict, pid, start) -> bool:
    """Whether the file was written by the process `pid` that started at `start`,
    the kernel's start time in seconds. `procStart` is `ps`'s `lstart` in UTC."""
    if not pid or found.get('pid') != pid:
        return False
    try:
        written = calendar.timegm(time.strptime(found['procStart'], '%a %b %d %H:%M:%S %Y'))
        return written == int(float(start))
    except (KeyError, TypeError, ValueError):
        return False


def of_session(session: dict) -> dict | None:
    """The file of the process a registered Claude session is bound to, or None
    when it is bound to none or that process has written none."""
    pid, start = session.get('pid'), session.get('start')
    if session.get('runtime') != 'claude' or not pid:
        return None
    found = read(directory(session.get('config_dir')) / 'sessions' / f'{pid}.json')
    return found if found and same_process(found, pid, start) else None


def background(session: dict) -> dict | None:
    """The file of the session's process, when it names the session as a
    background one."""
    found = of_session(session)
    if found and found.get('kind') == 'bg' and found.get('sessionId') == session.get('native'):
        return found
    return None


def moved_away(session: dict) -> bool:
    """Whether the conversation of the session's process was moved to a
    background session. The file keeps `parkedJobId` after the terminal returns
    to a conversation."""
    return bool((of_session(session) or {}).get('parkedJobId'))


def parked(config_dir, job) -> list[dict]:
    """The files of the directory whose terminal's conversation went on as the
    background job `job`."""
    found = (read(path) for path in sorted((directory(config_dir) / 'sessions').glob('*.json')))
    return [each for each in found if each and each.get('parkedJobId') == job]
