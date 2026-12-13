#!/usr/bin/env python3
"""Stop the Supervisor that started this and start one on the code its checkout holds now, from a process the stop
does not end. When the new one does not serve, the failure and the end of serve.err are written where the Stop
waiter of each session named reads.

Standard library only and nothing of the harness is imported: what landed may not import."""
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

STOP_SECONDS = 120
# `start` bounds its own wait for the serving line; this only ends a `start` that hangs before it.
START_SECONDS = 600
TAIL_LINES = 20


def held(lock):
    try:
        with open(lock, 'a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    return False


def report(notices, text):
    for path in map(Path, notices):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            unread = path.read_text() + '\n'
        except FileNotFoundError:
            unread = ''
        temporary = path.with_suffix('.restart.tmp')
        temporary.write_text(unread + text)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)


def restart(directory, pid):
    """None when a Supervisor serves again, or why none does."""
    # A parent that is no longer this one has ended, and its number may be another process's by now.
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
        said = '\n'.join((done.stdout + done.stderr).strip().splitlines()[-TAIL_LINES:])
        return f'`start` exited {done.returncode}:\n{said}'
    return None


def main(argv=None):
    """Arguments: the state directory, the Supervisor's process number, then each notice file to write a failure
    to. The Supervisor also hands down the lock of one restart at a time, which this holds until it ends."""
    directory, pid, *notices = sys.argv[1:] if argv is None else argv
    directory = Path(directory)
    try:
        failure = restart(directory, int(pid))
    except Exception as error:
        failure = f'The restart failed: {type(error).__name__}: {error}'
    if failure is None:
        return 0
    try:
        tail = ''.join((directory / 'serve.err').read_text(errors='replace')
                       .splitlines(keepends=True)[-TAIL_LINES:])
    except OSError as error:
        tail = f'(it could not be read: {error})'
    root = Path(__file__).resolve().parents[2]
    text = ('The agent-harness Supervisor was being started again on code that landed in '
            f'{root}, and no new one serves. {failure}\nThe last {TAIL_LINES} lines of serve.err are:\n{tail}\n'
            f'Once the code is mended, `{root}/scripts/main restart` starts one.')
    print(text, file=sys.stderr, flush=True)
    report(notices, text)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
