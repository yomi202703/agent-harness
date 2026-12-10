#!/usr/bin/env python3
from __future__ import annotations
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    from harness.supervisor.supervisor import queue_home, rpc, submit
except Exception:
    queue_home = rpc = submit = None


def queue_root(directory):
    for candidate in (directory, ROOT):
        root = queue_home(candidate)
        if root:
            return Path(root)
    return None


def main():
    if rpc is None or os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        return 0
    try:
        payload = json.load(sys.stdin)
        event = payload.get('hook_event_name', 'UserPromptSubmit')
        if event not in {'SessionStart', 'UserPromptSubmit'} or payload.get('agent_id'):
            return 0
        root = queue_root(Path(payload.get('cwd') or Path.cwd()))
        if root is None:
            return 0
        identity = ':'.join(str(x) for x in (event, payload.get('session_id'),
                          payload.get('prompt_id') or payload.get('turn_id') or uuid.uuid4().hex))
        result = rpc(dict(op='backup', repository=str(root), event_id=identity), timeout=3)
        if result.get('text'):
            print(json.dumps({'systemMessage': 'Supervisor attempt ' + str(result['attempt']),
                'hookSpecificOutput': {'hookEventName': event,
                'additionalContext': result['text']}}), flush=True)
            submit(dict(op='printed', attempt=result['attempt']))
    except Exception as error:
        try:
            submit(dict(op='backup_unavailable', reason=str(error)), timeout=1)
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
