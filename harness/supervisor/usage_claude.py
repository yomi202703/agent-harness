"""Read /usage only. Unrecognized output is explicitly unreadable."""
import datetime as dt
import json
import re
import subprocess


def reset_time(value):
    if isinstance(value, (int, float)):
        return value
    try:
        return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


def parse(output):
    data = json.loads(output) if output.lstrip().startswith('{') else {'result': output}
    windows = data.get('windows', [])
    if not windows and isinstance(data.get('result'), str):
        # Only usage output, never conversation material.
        for line in data['result'].splitlines():
            rate = re.search(r'(\d+(?:\.\d+)?)\s*%\s*(used|remaining)', line)
            reset = re.search(r'(\d{4}-\d\d-\d\dT[^\s,;)]+)', line)
            if rate:
                number = float(rate[1])
                windows.append(dict(used_percent=100-number if rate[2] == 'remaining' else number,
                                    reset_at=reset_time(reset[1]) if reset else None))
    return dict(runtime='claude', windows=[dict(w, reset_at=reset_time(w.get('reset_at'))) for w in windows],
                how='claude -p /usage', num_turns=data.get('num_turns', 0),
                cost=data.get('total_cost_usd', data.get('cost', 0)),
                reason=None if windows else 'unrecognized /usage output')


def read():
    try:
        result = subprocess.run(['claude', '-p', '/usage'], capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise ValueError(f'/usage exit {result.returncode}')
        return parse(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return dict(runtime='claude', windows=[], how='claude -p /usage', reason=str(error))
