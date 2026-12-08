#!/usr/bin/env python3
"""The launch of one farm step (docs/specs/farm-rebuild.md item 5).

The Supervisor starts this as the leader of a session and process group of its
own, with the step's output file and error file as its standard output and
standard error. It starts the step's command as its child, waits for it, writes
the command's exit status and its time into the step's entry of the registry as one
transaction, and exits. It writes no file of its own. A launch that finds its
entry gone, which a drop removed, writes nothing. A write that fails is not tried
again: SQLite's error (or the error of opening the registry) and then `step-launch: exit N` go to the error file and the
launch exits 1, so the entry is left without an exit status.

Usage: step_launch.py --state-dir DIR --key KEY -- COMMAND [ARG ...]
"""
import argparse
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import store  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402


def main(argv=None):
    parser = OneLineParser(description=__doc__)
    parser.add_argument('--state-dir', required=True, type=Path)
    parser.add_argument('--key', required=True, type=int)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL)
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
