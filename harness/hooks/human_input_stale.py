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
from harness.supervisor.supervisor import queue_home, rpc, submit


def queue_root(directory):
    # As before: the session's own queue only when it is a v3 queue, else
    # agent-harness's; from a worktree, the main checkout's queue it copies.
    for candidate in (directory, ROOT):
        root = queue_home(candidate)
        if root:
            return Path(root)
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        event = payload.get('hook_event_name', 'UserPromptSubmit')
        if event not in {'SessionStart', 'UserPromptSubmit'} or payload.get('agent_id'):
            return 0
        root = queue_root(Path(payload.get('cwd') or Path.cwd()))
        if root is None:
            return 0
        # prompt_id is only an event id. The prompt and reply are never inspected.
        identity = ':'.join(str(x) for x in (event, payload.get('session_id'),
                          payload.get('prompt_id') or payload.get('turn_id') or uuid.uuid4().hex))
        result = rpc(dict(op='backup', repository=str(root), event_id=identity))
        if result.get('text'):
            # Codex refuses any field its hook output schema does not name, so
            # the attempt goes beside the unchanged text, inside the context.
            context = result['text'] + '\n\n(Supervisor attempt ' + str(result['attempt']) + ')'
            print(json.dumps({'hookSpecificOutput': {'hookEventName': event,
                'additionalContext': context}}), flush=True)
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
