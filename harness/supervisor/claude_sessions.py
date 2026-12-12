from __future__ import annotations

import calendar
import json
from pathlib import Path
import time

FIELDS = ('pid', 'procStart', 'sessionId', 'kind', 'jobId', 'parkedJobId')
DEFAULT_DIRECTORY = '~/.claude'


def directory(value=None) -> Path:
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
    if not pid or found.get('pid') != pid:
        return False
    try:
        written = calendar.timegm(time.strptime(found['procStart'], '%a %b %d %H:%M:%S %Y'))
        return written == int(float(start))
    except (KeyError, TypeError, ValueError):
        return False


def of_process(pid, start, config_dir=None) -> dict | None:
    if not pid:
        return None
    found = read(directory(config_dir) / 'sessions' / f'{pid}.json')
    return found if found and same_process(found, pid, start) else None


def of_session(session: dict) -> dict | None:
    if session.get('runtime') != 'claude':
        return None
    return of_process(session.get('pid'), session.get('start'), session.get('config_dir'))


def config_of(sessions, pid, start):
    for each in sessions:
        if each.get('config_dir') and pid and (each.get('pid'), each.get('start')) == (pid, start):
            return each['config_dir']
    return None


def counted(pid, start, sessions) -> dict | None:
    found = of_process(pid, start, config_of(sessions, pid, start))
    session = (found or {}).get('sessionId')
    return found if isinstance(session, str) and session else None


def background(session: dict) -> dict | None:
    found = of_session(session)
    if found and found.get('kind') == 'bg' and found.get('sessionId') == session.get('native'):
        return found
    return None


def moved_away(session: dict) -> bool:
    return bool((of_session(session) or {}).get('parkedJobId'))


def parked(config_dir, job) -> list[dict]:
    found = (read(path) for path in sorted((directory(config_dir) / 'sessions').glob('*.json')))
    return [each for each in found if each and each.get('parkedJobId') == job]
