#!/usr/bin/env python3
"""Report SessionStart facts, silently and fail open. Never inspect conversation text."""
import json
import os
from pathlib import Path
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main():
    if os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        return 0  # Inside the Supervisor's own /usage read, which is no session.
    try:
        # Imported inside the guard: a broken Supervisor never breaks the session.
        from harness.supervisor.supervisor import submit
        payload = json.load(sys.stdin)
        if payload.get('hook_event_name', 'SessionStart') != 'SessionStart':
            return 0
        runtime = sys.argv[1] if len(sys.argv) > 1 else None
        message = dict(op='register', runtime=runtime, session_id=payload.get('session_id'),
                       source=payload.get('source'), agent_id=payload.get('agent_id'),
                       observed_at=time.time(), event_id=uuid.uuid4().hex,
                       # The launch token is the open_session.py join key; pane and
                       # repository come from herdr's own facts, never this hook (item 3).
                       token=os.environ.get('AGENT_SUPERVISOR_LAUNCH_TOKEN'))
        if runtime == 'claude':
            # The process Claude Code names as its own and the directory it keeps
            # its files in (docs/specs/session-carry.md item 3). A Codex run
            # inside Claude Code inherits both, which say nothing of it.
            message.update(claude_pid=os.environ.get('CLAUDE_PID'), config_dir=os.environ.get('CLAUDE_CONFIG_DIR'))
        submit(message)
    except Exception:
        pass  # Registration failure never prevents the runtime starting.
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
