#!/usr/bin/env python3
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
