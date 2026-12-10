#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def wait(directory, key):
    from harness.supervisor.supervisor import addressed_path, private_directory, take_waiter_lock
    parent = os.getppid()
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
                if os.getppid() != parent:
                    return 0
                time.sleep(.1)


def main():
    if os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        return 0
    try:
        from harness.supervisor.supervisor import session_key, state_directory
        payload = json.load(sys.stdin)
        if payload.get('agent_id'):
            return 0
        return wait(state_directory(), session_key('claude', payload['session_id']))
    except Exception:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
