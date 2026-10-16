#!/usr/bin/env python3
"""Enforce shared skills on first Claude project use and before later actions."""
import argparse
import json
from pathlib import Path
import sys
from harnessctl import HarnessManager
from mutation_guard import atomic_write_json, mutation_lock


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path)
    parser.add_argument('--state-root', type=Path)
    args = parser.parse_args(argv)
    event = 'UserPromptSubmit'
    try:
        payload = json.load(sys.stdin)
        event = payload['hook_event_name']
        directory = Path(payload['cwd']).resolve(strict=True)
        manager = HarnessManager(args.repo, args.home, args.state_root, render_runtime=False)
        session = payload['session_id']
        if not isinstance(session, str) or not session or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in session):
            raise ValueError('invalid session_id')
        barrier = manager.state_root / 'claude-session-policy' / (session + '.json')
        with mutation_lock(manager.state_root, timeout=2.0):
            if event == 'SessionStart':
                manager.recover_incomplete_groups()
                stale = bool(manager.claude_project_drift(directory))
                if payload.get('source') in {'compact', 'clear', 'fork'} and barrier.is_file():
                    stale |= bool(json.loads(barrier.read_text()).get('restart_required'))
                # Settings are cached before SessionStart. Repair on disk, but
                # never let that session proceed with the old catalog.
                atomic_write_json(barrier, {'restart_required': stale})
                manager.reconcile_claude_project(directory)
                output = {'hookSpecificOutput': {'hookEventName': event, 'reloadSkills': True}}
                if stale:
                    output['continue'] = False
                    output['stopReason'] = 'Shared skill settings repaired. Restart Claude to load the common state.'
                print(json.dumps(output))
                return 0
            if event != 'ConfigChange' and barrier.is_file() and json.loads(barrier.read_text()).get('restart_required'):
                raise ValueError('settings were repaired at startup; restart Claude before continuing')
            drift = manager.claude_project_drift(directory)
        if drift:
            raise ValueError('shared skill policy drift: ' + ', '.join(drift) + '; run harnessctl install, then restart Claude')
        return 0
    except Exception as error:
        reason = 'Claude shared skill policy: ' + str(error)
        if event == 'PreToolUse':
            output = {'hookSpecificOutput': {'hookEventName': event, 'permissionDecision': 'deny', 'permissionDecisionReason': reason}}
        elif event == 'SessionStart':
            output = {'continue': False, 'stopReason': reason}
        else:
            output = {'decision': 'block', 'reason': reason}
        print(json.dumps(output))
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
