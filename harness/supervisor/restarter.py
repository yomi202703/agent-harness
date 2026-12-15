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
TAIL_LINES = 20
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


def report(notices, text):
    for notice in notices:
        if notice.startswith('codex:'):
            queue(notice.removeprefix('codex:'), text)
    for path in (Path(notice) for notice in notices if not notice.startswith('codex:')):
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
