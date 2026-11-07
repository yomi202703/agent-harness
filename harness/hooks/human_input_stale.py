#!/usr/bin/env python3
"""Backup presentation only; the resident Supervisor selects and reserves it."""
from __future__ import annotations
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.supervisor.supervisor import rpc, submit


def queue_root(directory, v3):
    for candidate in (directory, ROOT):
        result = v3.git(candidate, 'rev-parse', '--show-toplevel', check=False)
        if result.returncode:
            continue
        root = Path(result.stdout.decode().strip())
        # As before: the session's own queue only when it is a v3 queue, else agent-harness's.
        if (root / v3.QUEUE).is_file() and v3.v3_queue(root / v3.QUEUE) and (root / v3.INPUTS).is_file():
            return root
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        event = payload.get('hook_event_name', 'UserPromptSubmit')
        if event not in {'SessionStart', 'UserPromptSubmit'} or payload.get('agent_id'):
            return 0
        sys.path.insert(0, str(ROOT / 'scripts'))
        import todo_v3 as V
        root = queue_root(Path(payload.get('cwd') or Path.cwd()), V)
        if root is None:
            return 0
        # prompt_id is only an event id. The prompt and reply are never inspected.
        identity = ':'.join(str(x) for x in (event, payload.get('session_id'),
                          payload.get('prompt_id') or payload.get('turn_id') or uuid.uuid4().hex))
        result = rpc(dict(op='backup', repository=str(root), event_id=identity))
        if result.get('text'):
            print(json.dumps({'hookSpecificOutput': {'hookEventName': event,
                'additionalContext': result['text']}, 'supervisor_attempt': result['attempt']}), flush=True)
            submit(dict(op='printed', attempt=result['attempt']))
    except Exception as error:
        # No output is claimed as delivered, and no session is blocked.
        try:
            submit(dict(op='backup_unavailable', reason=str(error)))
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
