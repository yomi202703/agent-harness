#!/usr/bin/env python3
"""A vendor with no protocol, for the agent-host tests: it answers each line it reads with one JSON line
holding the line's length and digest, so a test can tell that a line reached it whole and in order.

    quit           ends it with status 3
    err:TEXT       writes TEXT to its standard error

STAND_IN_STALL=1 reads nothing at all. STAND_IN_TICK=SECONDS makes it write a `tick` line at that
interval whether or not anyone reads what it writes.
"""
import hashlib
import json
import os
import sys
import threading
import time


def tick(interval):
    count = 0
    while True:
        print(json.dumps(dict(tick=count)), flush=True)
        count += 1
        time.sleep(interval)


def main():
    if os.environ.get('STAND_IN_TICK'):
        threading.Thread(target=tick, args=(float(os.environ['STAND_IN_TICK']),), daemon=True).start()
    if os.environ.get('STAND_IN_STALL'):
        time.sleep(3600)
        return 0
    for raw in sys.stdin.buffer:
        line = raw.rstrip(b'\n')
        if line == b'quit':
            return 3
        if line.startswith(b'err:'):
            sys.stderr.write(line[4:].decode() + '\n')
            sys.stderr.flush()
        print(json.dumps(dict(n=len(line), sha=hashlib.sha256(line).hexdigest(), head=line[:16].decode('utf-8', 'replace'))),
              flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
