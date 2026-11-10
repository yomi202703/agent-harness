"""Read /usage only. Unrecognized output is explicitly unreadable."""
import datetime as dt
import json
import os
import re
import subprocess
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# JSON output carries num_turns and total_cost_usd, so a read that ran a model
# turn or cost money is seen as a usage-part fault (Spec item 11).
# Only /usage is passed and no hook or trust setting is changed (items 11, 14):
# the user's hooks run as in any session. A usage read is not a session
# (items 11 and 12), so USAGE_READ_ENV keeps only the Supervisor's own
# registration, waiter and backup hooks silent inside it.
ARGV = ['claude', '-p', '/usage', '--output-format', 'json']
USAGE_READ_ENV = 'AGENT_SUPERVISOR_USAGE_READ'
# Measured 27.7 s on 2026-11-07 at load ~50; a timeout reads as unreadable.
TIMEOUT = 90
MONTHS = {m: i for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug',
                                       'Sep', 'Oct', 'Nov', 'Dec'), 1)}
# Claude Code 2.1.x: "Current week (all models): 11% used · resets Nov 14 at 2am (Asia/Tokyo)";
# a window resetting today names only the time: "resets 3:30pm (Asia/Tokyo)".
LOCAL_RESET = re.compile(r'resets\s+(?:(?P<month>[A-Z][a-z]{2})\s+(?P<day>\d{1,2})(?:,\s*(?P<year>\d{4}))?'
                         r',?(?:\s+at)?\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d\d))?\s*(?P<half>am|pm)'
                         r'\s*\((?P<zone>[^)]+)\)', re.IGNORECASE)


def reset_time(value):
    if isinstance(value, (int, float)):
        return value
    try:
        return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


def local_reset(match, now):
    """The next instant the named local time occurs, never one already past by a day."""
    try:
        zone = ZoneInfo(match['zone'].strip())
    except (ZoneInfoNotFoundError, ValueError):
        return None
    hour = int(match['hour']) % 12 + (12 if match['half'].lower() == 'pm' else 0)
    minute = int(match['minute'] or 0)
    today = dt.datetime.fromtimestamp(now, zone)
    try:
        if match['month']:
            month = MONTHS.get(match['month'].title())
            if not month:
                return None
            year = int(match['year'] or today.year)
            moment = dt.datetime(year, month, int(match['day']), hour, minute, tzinfo=zone)
            if not match['year'] and moment.timestamp() < now - 86400:
                moment = moment.replace(year=year + 1)  # "Jan 2" read on Dec 30.
        else:
            moment = today.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if moment.timestamp() < now:
                moment += dt.timedelta(days=1)
    except ValueError:
        return None
    return moment.timestamp()


def parse(output, now=None):
    now = dt.datetime.now().timestamp() if now is None else now
    data = json.loads(output) if output.lstrip().startswith('{') else {'result': output}
    windows = data.get('windows') or [] if isinstance(data, dict) else None
    if not isinstance(windows, list) or not all(isinstance(w, dict) for w in windows):
        raise ValueError('unexpected /usage format')  # read() reports it as unreadable
    windows = list(windows)
    if not windows and isinstance(data.get('result'), str):
        # Only usage output, never conversation material.
        for line in data['result'].splitlines():
            rate = re.search(r'(\d+(?:\.\d+)?)\s*%\s*(used|remaining)', line)
            if rate:
                number = float(rate[1])
                iso = re.search(r'(\d{4}-\d\d-\d\dT[^\s,;)]+)', line)
                local = LOCAL_RESET.search(line)
                windows.append(dict(used_percent=100-number if rate[2] == 'remaining' else number,
                                    reset_at=reset_time(iso[1]) if iso else
                                    local_reset(local, now) if local else None))
    return dict(runtime='claude', windows=[dict(w, reset_at=reset_time(w.get('reset_at'))) for w in windows],
                how=' '.join(ARGV), num_turns=data.get('num_turns', 0),
                cost=data.get('total_cost_usd', data.get('cost', 0)),
                reason=None if windows else 'unrecognized /usage output')


def read():
    try:
        result = subprocess.run(ARGV, capture_output=True, text=True, timeout=TIMEOUT,
                                env=dict(os.environ, **{USAGE_READ_ENV: '1'}))
        if result.returncode:
            raise ValueError(f'/usage exit {result.returncode}')
        return parse(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return dict(runtime='claude', windows=[], how=' '.join(ARGV), reason=str(error))
