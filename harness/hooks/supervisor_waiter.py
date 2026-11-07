#!/usr/bin/env python3
"""One addressed-file wait. A held per-session lock excludes duplicate waiters."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.supervisor.supervisor import (addressed_path, private_directory, session_key, state_directory,
                                           take_waiter_lock)


def wait(directory, key):
    path = addressed_path(directory, key, '.notice')
    private_directory(path.parent)
    with addressed_path(directory, key, '.lock').open('a') as lock:
        try:
            take_waiter_lock(lock)
        except (BlockingIOError, PermissionError):
            return 0
        while True:
            try:
                text = path.read_text()
                path.unlink()
                print(text, file=sys.stderr, flush=True)
                return 2
            except FileNotFoundError:
                time.sleep(.1)


def main():
    try:
        payload = json.load(sys.stdin)
        if payload.get('agent_id'):
            return 0
        return wait(state_directory(), session_key('claude', payload['session_id']))
    except (OSError, ValueError, KeyError):
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
