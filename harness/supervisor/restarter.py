#!/usr/bin/env python3
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

STOP_SECONDS = 120
START_SECONDS = 600
QUEUE_SECONDS = 20


def held(lock):
    try:
        with open(lock, 'a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    return False


def queue(thread, text):
    try:
        done = subprocess.run(['codex', 'queue', '--thread', thread, '--message', text], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors='replace', timeout=QUEUE_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'The failure could not be queued to codex thread {thread}: {error}', file=sys.stderr, flush=True)
        return
    if done.returncode:
        print(f'`codex queue` for thread {thread} exited {done.returncode}: {done.stderr.strip()[-200:]}',
              file=sys.stderr, flush=True)


def notice(directory, text):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    stage = directory / f'.{os.getpid()}.{os.urandom(6).hex()}.stage'
    descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(text)
        numbers = []
        for name in os.listdir(directory):
            head = name.split('.')[0]
            if name.endswith('.notice') and head.isdigit():
                numbers.append(int(head))
        number = max(numbers, default=0) + 1
        while True:
            try:
                os.link(stage, directory / f'{number:012d}.notice')
                return
            except FileExistsError:
                number += 1
    finally:
        os.unlink(stage)


def report(notices, text):
    for each in notices:
        if each.startswith('codex:'):
            queue(each.removeprefix('codex:'), text)
        else:
            notice(each, text)


def restart(directory, pid):
    if os.getppid() == pid:
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + STOP_SECONDS
    while held(directory / 'supervisor.lock'):
        if time.monotonic() > deadline:
            return f'The Supervisor still held its lock {STOP_SECONDS} seconds after its stop, so none was started.'
        time.sleep(.1)
    supervisor = Path(__file__).resolve().parent / 'supervisor.py'
    try:
        done = subprocess.run([sys.executable, str(supervisor), '--state-dir', str(directory), 'start'], cwd='/',
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace',
                              timeout=START_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f'`start` did not end: {error}'
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    sys.stderr.flush()
    if done.returncode:
        return f'`start` exited {done.returncode}'
    return None


def main(argv=None):
    directory, pid, *notices = sys.argv[1:] if argv is None else argv
    directory = Path(directory)
    try:
        failure = restart(directory, int(pid))
    except Exception as error:
        failure = f'The restart failed: {type(error).__name__}: {error}'
    if failure is None:
        return 0
    root = Path(__file__).resolve().parents[2]
    print(failure, file=sys.stderr, flush=True)
    text = f'The agent-harness Supervisor failed to restart on the code that landed in {root}, so read the end of {directory / "serve.err"}'
    print(text, file=sys.stderr, flush=True)
    report(notices, text)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
