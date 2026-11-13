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
try:
    # A broken Supervisor import leaves the hook silent and fail-open.
    from harness.supervisor.supervisor import queue_home, rpc, submit
except Exception:
    queue_home = rpc = submit = None


def queue_root(directory):
    # As before: the session's own queue only when it is a v3 queue, else
    # agent-harness's; from a worktree, the main checkout's queue it copies.
    for candidate in (directory, ROOT):
        root = queue_home(candidate)
        if root:
            return Path(root)
    return None


def main():
    if rpc is None or os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        # Also silent inside the Supervisor's own /usage read, which is no session.
        return 0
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
        # The runtime discards a hook past its 5 s limit and says so to the
        # owner, so the reply wait and the fallback record fit under it.
        result = rpc(dict(op='backup', repository=str(root), event_id=identity), timeout=3)
        if result.get('text'):
            # The hand-off text goes unchanged, as on every route; the attempt
            # goes in systemMessage, a field both runtimes' hook output names.
            print(json.dumps({'systemMessage': 'Supervisor attempt ' + str(result['attempt']),
                'hookSpecificOutput': {'hookEventName': event,
                'additionalContext': result['text']}}), flush=True)
            submit(dict(op='printed', attempt=result['attempt']))
    except Exception as error:
        # An unidentified caller is answered without a refusal; a refusal or
        # no answer means the backup cannot be used and is recorded so.
        # No output is claimed as delivered, and no session is blocked.
        try:
            submit(dict(op='backup_unavailable', reason=str(error)), timeout=1)
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
