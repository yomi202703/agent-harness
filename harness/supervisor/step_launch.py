#!/usr/bin/env python3
import argparse
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import store
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument('--state-dir', required=True, type=Path)
    parser.add_argument('--key', required=True, type=int)
    parser.add_argument('--finish-on-term', action='store_true')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    child, asked = None, []
    if args.finish_on_term:
        # A SIGTERM of this group only asks the command to end: it has a group of its own, so what it is running
        # is not signalled with it, and its exit is still written here.
        signal.signal(signal.SIGTERM, lambda *_: (asked.append(True), child and child.terminate()))
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                             process_group=0 if args.finish_on_term else None)
    if asked:
        child.terminate()
    code = child.wait()
    ended = time.time()
    try:
        connection = store.Store(args.state_dir)
        try:
            connection.update('steps', args.key, lambda entry: entry.update(exit=code, exit_at=ended))
        finally:
            connection.close()
    except (OSError, sqlite3.Error) as error:
        print(f'step-launch: could not write the exit status: {error}', file=sys.stderr, flush=True)
        print(f'step-launch: exit {code}', file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
