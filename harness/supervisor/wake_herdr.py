"""Send to a checked worker instance. Owner-operated sessions never use this part."""
import importlib.util
from pathlib import Path
import subprocess

from harness.supervisor import claude_sessions


def wake(target):
    spec = importlib.util.spec_from_file_location('supervisor_wake_facts', Path(__file__).with_name('supervisor.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        facts = module.herdr_snapshot()
        match = [f for f in facts if f.get('agent') == target.get('agent') and
                 f.get('pane') == target.get('pane') and f.get('pid') == target.get('pid') and
                 f.get('start') == target.get('start') and f.get('ready')]
        if len(match) != 1:
            return dict(result='nothing_sent', accepted=False, reason='worker target replaced or unobservable')
        if claude_sessions.moved_away(target):
            # Nothing is typed into a pane whose conversation was moved to a background session
            # (docs/specs/session-carry.md item 5).
            return dict(result='nothing_sent', accepted=False, reason='conversation moved to a background session')
        if match[0]['status'] == 'blocked':
            return dict(result='nothing_sent', accepted=False, reason='agent_blocked', observation=match[0])
        if match[0]['status'] not in {'idle', 'done'}:
            return dict(result='nothing_sent', accepted=False, reason='worker not ready', observation=match[0])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return dict(result='nothing_sent', accepted=False, reason=str(error))
    try:
        answer = module.herdr_call('agent', 'prompt', target['agent'], target['text'])
        return dict(result='submitted', accepted=True, observation=answer)
    except FileNotFoundError:
        return dict(result='nothing_sent', accepted=False, reason='herdr executable unavailable')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        reason = str(error)
        return dict(result='nothing_sent' if 'agent_blocked' in reason else 'outcome_unknown',
                    accepted=False, reason='agent_blocked' if 'agent_blocked' in reason else reason)
