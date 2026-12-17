from __future__ import annotations

import os

SPAN_VARIABLE = 'AGENT_HARNESS_NUDGE_SECONDS'
SPAN_SECONDS = 1800.0


def span():
    value = os.environ.get(SPAN_VARIABLE)
    if value is None:
        return SPAN_SECONDS
    seconds = float(value)
    if not seconds > 0:
        raise ValueError(f'{SPAN_VARIABLE} must be a positive number of seconds, not {value!r}')
    return seconds


def how_long(seconds):
    seconds = int(seconds)
    return f'{seconds // 60} min' if seconds >= 60 else f'{seconds} s'
