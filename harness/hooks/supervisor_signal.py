#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main():
    if os.environ.get('AGENT_SUPERVISOR_USAGE_READ'):
        return 0
    try:
        from harness.supervisor.supervisor import submit
        payload = json.load(sys.stdin)
        if payload.get('hook_event_name', 'SessionStart') != 'SessionStart':
            return 0
        runtime = sys.argv[1] if len(sys.argv) > 1 else None
        message = dict(op='register', runtime=runtime, session_id=payload.get('session_id'),
                       source=payload.get('source'), agent_id=payload.get('agent_id'),
                       observed_at=time.time(), event_id=uuid.uuid4().hex,
                       token=os.environ.get('AGENT_SUPERVISOR_LAUNCH_TOKEN'))
        if runtime == 'claude':
            message.update(claude_pid=os.environ.get('CLAUDE_PID'), config_dir=os.environ.get('CLAUDE_CONFIG_DIR'))
        submit(message)
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
