#!/usr/bin/env python3
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

VALUE_FLAGS = frozenset('dnrw')


def print_arguments(argv):
    for word in argv[1:]:
        if word == '--':
            break
        if word == '--print' or word.startswith('--print='):
            return True
        if word.startswith('-') and not word.startswith('--'):
            for letter in word[1:]:
                if letter == 'p':
                    return True
                if letter in VALUE_FLAGS or not (letter.isascii() and letter.isalpha()):
                    break
    return False


def print_session(claude):
    if sys.platform != 'darwin':
        return False
    from harness.supervisor import darwin_process
    info = darwin_process.bsd_info(claude)
    if info is None:
        return False
    if info['terminal'] is None:
        return True
    return print_arguments(darwin_process.arguments(claude) or [])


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
    from harness.supervisor import notice_files
    waiters = Path(directory) / 'waiters'
    stem = hashlib.sha256(key.encode()).hexdigest()
    notices = notice_files.directory_of(directory, key)
    waiters.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(waiters, 0o700)
    with (waiters / (stem + '.lock')).open('a') as lock:
        try:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            return 0
        while True:
            text = notice_files.take(notices)
            if text is not None:
                print(text, file=sys.stderr, flush=True)
                return 2
            if os.getppid() != parent:
                return 0
            time.sleep(.1)


def main():
    if os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        return 0
    started = time.time()
    parent = os.getppid()
    try:
        print_mode = print_session(parent)
    except Exception:
        print_mode = False
    if print_mode:
        return 0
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
