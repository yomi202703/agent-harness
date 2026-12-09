"""Live, with the owner's login on this machine (docs/specs/agent-host.md Verification, last item): Claude Code and Codex each,
started by the item 10 command's own path, run a shell command of over 60 seconds while the Supervisor is killed and started after
60 seconds; a call put to the owner survives the same kill; a killed host comes back on the same session or thread with the model,
effort and permission mode the vendor itself reports. It makes real model calls, so it runs only when AGENT_HARNESS_LIVE=1;
AGENT_HARNESS_LIVE_REPORT names a file it writes what it saw to."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ROOT, eventually, serving  # noqa: E402

pytestmark = pytest.mark.skipif(os.environ.get('AGENT_HARNESS_LIVE') != '1', reason='live: AGENT_HARNESS_LIVE=1 makes real model calls')
DOWN = 60
COMMAND = 'sleep 65; echo LIVE-DONE-$((6*7)) | tee live-out.txt'
MODE = 'default'


def events_of(serve, agent, kind):
    return [e for e in serve.events(agent)['events'] if e['kind'] == kind]


def ended(serve, agent, count):
    return len([e for e in events_of(serve, agent, 'turn_ended')]) >= count


def down_for_a_minute(serve):
    serve.kill()
    time.sleep(DOWN)
    serve.start()


def report(vendor, **found):
    path = os.environ.get('AGENT_HARNESS_LIVE_REPORT')
    if path:
        kept = json.loads(Path(path).read_text()) if Path(path).exists() else {}
        kept.setdefault(vendor, {}).update(found)
        Path(path).write_text(json.dumps(kept, indent=1, default=str))


def starts(agent_directory):
    return len([e for e in agent_directory.read(0)[0] if e['s'] == 'start'])


def after_last_start(agent_directory):
    entries = agent_directory.read(0)[0]
    last = max(i for i, e in enumerate(entries) if e['s'] == 'start')
    return entries[last:]


def vendor_report(vendor, entries):
    """What the vendor says it runs on, from the lines it wrote after its last start."""
    found = {}
    for entry in entries:
        if entry['s'] != 'out':
            continue
        try:
            message = json.loads(entry['line'])
        except ValueError:
            continue
        if vendor == 'claude' and message.get('type') == 'system' and message.get('subtype') == 'init':
            found = dict(model=message.get('model'), permission_mode=message.get('permissionMode'), session=message.get('session_id'))
        if vendor == 'codex' and isinstance(message.get('result'), dict) and 'thread' in message['result'] and 'model' in message['result']:
            result = message['result']
            found = dict(model=result.get('model'), effort=result.get('reasoningEffort'), thread=result['thread'].get('id'),
                         approval_policy=result.get('approvalPolicy'))
    return found


def test_claude_code_runs_a_long_command_through_the_kills_and_comes_back_on_its_session(tmp_path):
    with serving(tmp_path, agents=dict(claude_cli=None)) as serve:
        owner_line = next(line.strip() for line in (ROOT / 'harness/global/CLAUDE.md').read_text().splitlines()
                          if len(line.strip()) > 40 and not line.startswith(('#', '|', '-', '`')))
        # A directory with no settings of its own: the project allow rules of this tree would let the command run unasked.
        work = tmp_path / 'work'
        work.mkdir()
        prompt = (f'Read the file {ROOT}/harness/global/CLAUDE.md with your Read tool. Then run exactly this command with your Bash tool: '
                  f'{COMMAND} . Then, in your last message, quote one full line of that file verbatim and end with the word FINISHED.')
        agent = serve.start_agent('claude', role='worker', cwd=str(work), model='sonnet', effort='low', permission_mode=MODE, prompt=prompt)
        answered = set()

        def bash_asked():
            for event in events_of(serve, agent, 'approval_asked'):
                if event['tool'] == 'Bash':
                    return event
                if event['request_id'] not in answered:
                    # The read of a file outside the directory is put to the owner too: allowed.
                    answered.add(event['request_id'])
                    serve.agent(agent, 'answer', request_id=event['request_id'], allow=True)
        request = eventually(bash_asked, 180, 1)['request_id']
        # The call put to the owner survives the kill.
        down_for_a_minute(serve)
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 60)
        assert serve.listing(agent)['open_requests'] == [str(request)]
        serve.agent(agent, 'answer', request_id=request, allow=True)
        eventually(lambda: [e for e in events_of(serve, agent, 'tool_use') if e['name'] == 'Bash'], 60, 1)
        # And the Supervisor is down again during the command itself.
        down_for_a_minute(serve)
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 60)
        eventually(lambda: ended(serve, agent, 1), 300, 1)
        events = serve.events(agent)['events']
        results = [e for e in events if e['kind'] == 'tool_result' and 'LIVE-DONE-42' in (e.get('text') or '')]
        assert len(results) == 1 and not results[0]['is_error']
        assert len([e for e in events if e['kind'] == 'approval_asked' and e['tool'] == 'Bash']) == 1
        said = '\n'.join(e['text'] for e in events if e['kind'] == 'message' and e['role'] == 'assistant')
        read = [line.strip() for line in (ROOT / 'harness/global/CLAUDE.md').read_text().splitlines() if len(line.strip()) > 25]
        assert any(line in said for line in read), said
        session = next(e['id'] for e in events if e['kind'] == 'session')
        directory = serve.directory_of(agent)
        before = vendor_report('claude', after_last_start(directory))
        # The host is killed: it comes back on the same session with what start.json holds.
        os.kill(directory.host_pid(), signal.SIGKILL)
        eventually(lambda: starts(directory) == 2 and serve.listing(agent)['status'] == 'attached', 90, 1)
        # Claude Code reports its model and permission mode with the first turn of a process, so one is asked for.
        serve.agent(agent, 'send_input', text='Reply with the single word READY.')
        eventually(lambda: ended(serve, agent, 2), 120, 1)
        after = vendor_report('claude', after_last_start(directory))
        # It reports no effort: the process's own command line, as the system shows it, holds the one it was started with.
        pid = [e for e in after_last_start(directory) if e['s'] == 'start'][0]['pid']
        command = subprocess.run(['ps', '-o', 'command=', '-p', str(pid)], capture_output=True, text=True).stdout
        report('claude', session=session, before=before, after=after, command_line_effort=[w for w in command.split() if w.startswith('--effort')],
               quoted=next(line for line in read if line in said), start=directory.start)
        assert after['session'] == session and after['permission_mode'] == MODE and after['model'] == before['model']
        assert directory.start['model'] == 'sonnet' and 'sonnet' in after['model']
        assert '--effort=low' in command.split() and f'--resume={session}' in command.split()


def test_codex_runs_a_long_command_through_the_kill_and_comes_back_on_its_thread(tmp_path):
    with serving(tmp_path, agents=dict(codex='codex', codex_schema=None)) as serve:
        prompt = f'Run exactly this command in the shell: {COMMAND} . Then say FINISHED.'
        agent = serve.start_agent('codex', role='worker', cwd=str(tmp_path), model=None, effort='low', prompt=prompt)
        eventually(lambda: [e for e in events_of(serve, agent, 'tool_use') if e['name'] == 'commandExecution'], 180, 1)
        # The Supervisor is killed while the command runs, not after it.
        assert not events_of(serve, agent, 'tool_result')
        down_for_a_minute(serve)
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 60)
        eventually(lambda: ended(serve, agent, 1), 300, 1)
        events = serve.events(agent)['events']
        assert any('LIVE-DONE-42' in json.dumps(e) for e in events if e['kind'] == 'tool_result')
        thread = next(e['id'] for e in events if e['kind'] == 'session')
        directory = serve.directory_of(agent)
        before = vendor_report('codex', directory.read(0)[0])
        os.kill(directory.host_pid(), signal.SIGKILL)
        eventually(lambda: starts(directory) == 2 and serve.listing(agent)['status'] == 'attached', 90, 1)
        eventually(lambda: vendor_report('codex', after_last_start(directory)).get('thread'), 60, 1)
        after = vendor_report('codex', after_last_start(directory))
        report('codex', thread=thread, before=before, after=after, start=directory.start)
        assert after['thread'] == thread and after['model'] == before['model']
        # thread/start reports the default effort, which a turn's own `effort` overrides; the resumed thread reports the last turn's.
        assert after['effort'] == directory.start['effort'] == 'low' and after['approval_policy'] == 'never'
