#!/usr/bin/env python3
# What reads a notice file and hands it on imports nothing of the harness: the process that reports a failed restart
# writes to that file, and the code that failed to start must not silence it.
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def report(directory, payload, observed_at):
    try:
        from harness.supervisor.supervisor import submit
        tasks = payload.get('background_tasks')
        if not isinstance(tasks, list):
            return
        running = [dict(id=t.get('id'), type=t.get('type')) for t in tasks if t.get('status') == 'running']
        submit(dict(op='background', session_id=payload['session_id'], background=running,
                    observed_at=observed_at), directory)
    except Exception:
        pass


def state_directory():
    return Path(os.environ.get('AGENT_SUPERVISOR_STATE_DIR',
                               '~/.local/state/agent-harness/supervisor')).expanduser().resolve()


def wait(directory, key, parent):
    waiters = Path(directory) / 'waiters'
    stem = hashlib.sha256(key.encode()).hexdigest()
    path = waiters / (stem + '.notice')
    waiters.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(waiters, 0o700)
    with (waiters / (stem + '.lock')).open('a') as lock:
        try:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
    started = time.time()
    parent = os.getppid()
    try:
        payload = json.load(sys.stdin)
        if payload.get('agent_id'):
            return 0
        directory = state_directory()
        report(directory, payload, started)
        native = payload['session_id']
        if not isinstance(native, str) or not native.strip():
            return 0
        return wait(directory, f'claude:{native}', parent)
    except Exception:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
