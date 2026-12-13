"""docs/specs/stuck-cmd.md item 4 with real Claude Code agents, a test Supervisor
and a stand-in herdr: one lane worker and one investigate agent, with the two
spans set to 60 s and 30 s, about 4 minutes. A failed run prints what it saw, and keeps it in
AGENT_HARNESS_LIVE_REPORT when that names a file."""
import fcntl
import glob
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import traceback
import uuid

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ROOT, S, Serve, eventually
from harness.supervisor import command_watch as W

sys.path.append(str(ROOT / 'harness/workers/scripts'))
import flags

pytestmark = pytest.mark.skipif(
    os.environ.get('AGENT_HARNESS_LIVE') != '1' or sys.platform != 'darwin' or not shutil.which('tmux'),
    reason='live: AGENT_HARNESS_LIVE=1 makes real model calls (macOS and tmux)')

FAKE_HERDR = '''#!/usr/bin/env python3
import json, sys
STATE, PROMPTS = {state!r}, {prompts!r}
panes = json.load(open(STATE))
args = sys.argv[1:]
result = {{}}
if args[:2] == ['agent', 'list']:
    result = dict(agents=[dict(name=p['name'], pane_id=pane, tab_id=pane, agent='claude', agent_status='working',
                               agent_session=dict(kind='id', agent='claude', source='herdr:claude',
                                                  value=p['native'])) for pane, p in panes.items()])
elif args[:2] == ['pane', 'process-info']:
    found = panes[args[3]]
    result = dict(process_info=dict(foreground_processes=[dict(pid=found['pid'], cwd=found['cwd'])]))
elif args[:2] == ['agent', 'prompt']:
    with open(PROMPTS, 'a') as stream:
        stream.write(json.dumps(dict(name=args[2], text=args[3], at=__import__('time').time())) + '\\n')
print(json.dumps(dict(result=result)))
'''

IGNORING_TERM = '''import signal, subprocess, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
subprocess.Popen(['sleep', '3600'])
time.sleep(3600)
'''
BUSY = '''import time
while True:
    began = time.process_time()
    while time.process_time() - began < .2:
        pass
    time.sleep(5)
'''
IDLE_SECONDS, STOP_SECONDS = 60, 30


class Machine:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.work = tmp_path / 'work'
        self.work.mkdir()
        self.socket = 'stuck-cmd-' + uuid.uuid4().hex[:8]
        self.panes, self.started = {}, []
        self.state = tmp_path / 'panes.json'
        self.prompts = tmp_path / 'prompts.jsonl'
        self.state.write_text('{}')
        herdr = tmp_path / 'herdr-stand-in'
        herdr.write_text(FAKE_HERDR.format(state=str(self.state), prompts=str(self.prompts)))
        herdr.chmod(0o755)
        self.serve = Serve(tmp_path, env={'HERDR_BIN_PATH': str(herdr), W.IDLE_VARIABLE: str(IDLE_SECONDS),
                                          W.STOP_VARIABLE: str(STOP_SECONDS)})
        config = json.loads(self.serve.config.read_text())
        del config['herdr_argv']
        config['command_watch'] = {}
        self.serve.config.write_text(json.dumps(config))

    def show(self, pane, name, native, pid):
        self.panes[pane] = dict(name=name, native=native, pid=pid, cwd=str(self.work))
        partial = self.state.with_suffix('.tmp')
        partial.write_text(json.dumps(self.panes))
        os.replace(partial, self.state)

    def registry(self):
        held = S.Registry(self.serve.directory, readonly=True)
        try:
            return json.loads(held.store.read_state())
        finally:
            held.store.close()

    def tmux(self, *args):
        return subprocess.run(['tmux', '-f', '/dev/null', '-L', self.socket, *args], capture_output=True,
                              text=True, check=False).stdout

    def claude(self, name, prompt, env):
        """A real interactive `claude` with the harness's session and waiter hooks
        of this tree, and no settings of the owner's."""
        session = str(uuid.uuid4())

        def hook(script, **fields):
            return dict(type='command', command=f'python3 {ROOT}/harness/hooks/{script}', **fields)

        waiter = hook('supervisor_waiter.py', timeout=3600, asyncRewake=True)
        settings = dict(hooks=dict(
            SessionStart=[dict(hooks=[hook('supervisor_signal.py claude', timeout=10), waiter])],
            Stop=[dict(hooks=[waiter])]))
        kept = {key: os.environ[key] for key in ('HOME', 'PATH', 'USER', 'LANG') if key in os.environ}
        kept.update(TERM='xterm-256color', AGENT_SUPERVISOR_STATE_DIR=str(self.serve.directory), **env)
        argv = ['env', '-i', *(f'{key}={value}' for key, value in kept.items()), shutil.which('claude'), prompt,
                '--model', 'claude-haiku-5-5', '--setting-sources', '', '--strict-mcp-config',
                '--settings', json.dumps(settings), '--session-id', session, '--allowedTools', 'Bash']
        self.tmux('new-session', '-d', '-s', name, '-x', '200', '-y', '60', '-c', str(self.work), shlex.join(argv))
        key = S.session_key('claude', session)

        def registered():
            if 'trust' in self.tmux('capture-pane', '-p', '-t', name).lower():
                self.tmux('send-keys', '-t', name, 'Enter')
            found = self.registry()['sessions'].get(key)
            return found and found.get('identity') == 'confirmed' and found

        found = eventually(registered, 60, 1)
        self.started.append(found['pid'])
        return key, session, found

    def agent(self, name, role, prompt, env):
        key, session, found = self.claude(name, prompt, env)
        pane = 'p-' + name
        self.show(pane, name, session, found['pid'])
        self.serve.call('work', record=dict(
            id=name, kind='worker', runtime='claude', name=name, pane_id=pane, runtime_pid=found['pid'],
            runtime_start=found['start'], origin='claude:main-1', repository=str(self.work),
            **(dict(role=role, lane='live-1') if role else {})))
        eventually(lambda: self.registry()['sessions'][key].get('worker') == name, 30, 1)
        return key, session, found

    def commands(self, key, found):
        return W.read(W.System(), {key: (found['pid'], found['start'])})

    def seen(self):
        """What a failed run is read by."""
        found = [traceback.format_exc()]
        for name in ('w-live', 'inv-live'):
            found.append(f'--- {name}\n' + self.tmux('capture-pane', '-p', '-S', '-200', '-t', name))
        try:
            state = self.registry()
            found.append(json.dumps(dict(idle=state.get('idle_commands'), faults=state.get('faults'),
                                         sessions=state.get('sessions')), indent=1, default=str))
        except (OSError, ValueError, TypeError) as error:
            found.append(f'registry unread: {error}')
        for path in (self.prompts, self.serve.directory / 'serve.err'):
            found.append(f'--- {path.name}\n' + (path.read_text()[-4000:] if path.exists() else 'none'))
        return '\n'.join(found)

    def close(self):
        everything = W.children_of(W.System().table())
        left = W.below(everything, self.started)
        self.tmux('kill-server')
        for pid in left:
            try:
                os.kill(pid, 9)
            except (ProcessLookupError, PermissionError):
                pass
        self.serve.stop()


def alive(processes):
    system = W.System()
    table = system.table()
    return [[pid, name] for pid, start, name in processes
            if pid in table and not table[pid][2] and system.start(pid) == start]


def test_a_lane_workers_idle_command_is_told_and_stopped_and_an_investigate_agents_only_told(tmp_path):
    machine = Machine(tmp_path)
    work = machine.work
    for pipe in ('pipe', 'own-pipe'):
        os.mkfifo(work / pipe)
    (work / 'ignoring_term.py').write_text(IGNORING_TERM)
    (work / 'busy.py').write_text(BUSY)
    (work / 'changing.sh').write_text('while true; do sleep 5; done\n')
    main = lock = None
    try:
        machine.serve.start()
        # The main session: a process named claude, whose waiter the test stands in for.
        main = subprocess.Popen(['claude', '7200'], executable='/bin/sleep')
        machine.show('p-main', 'main', 'main-1', main.pid)
        eventually(lambda: machine.registry()['sessions'].get('claude:main-1', {}).get('pane'), 30, 1)
        path = S.addressed_path(machine.serve.directory, 'claude:main-1', '.lock')
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = path.open('a')
        fcntl.lockf(lock, fcntl.LOCK_EX)
        notice = S.addressed_path(machine.serve.directory, 'claude:main-1', '.notice')

        worker, worker_session, worker_found = machine.agent(
            'w-live', 'writer',
            'This is a test of a command that never ends. Run exactly this command with your Bash tool, in the '
            'foreground: python3 ignoring_term.py & read -r line < pipe\nWhen it returns, quote its whole output '
            'and end your turn. Do not run it again.', flags.CLAUDE_WORKER_ENV)
        wanted = ['python3 ignoring_term.py & read -r line < own-pipe', 'python3 busy.py', 'bash changing.sh']
        investigator, _, investigator_found = machine.agent(
            'inv-live', None,
            'This is a test. Run each of these three commands with your Bash tool, one tool call each, exactly as '
            'written, each with run_in_background set to true: ' + ' ; then '.join(f'`{w}`' for w in wanted)
            + ' . Then end your turn without checking on them. If a message arrives about one of them, reply that '
            'you will let it wait, and run nothing.', {})

        def all_running():
            mine = machine.commands(worker, worker_found)
            theirs = machine.commands(investigator, investigator_found)
            return len(mine) == 1 and len(theirs) == 3 and len(mine[0]['processes']) >= 3 and (mine, theirs)

        (first,), theirs = eventually(all_running, 120, 2)
        began = time.time()
        read = {w: next(each for each in theirs if w in each['line']) for w in wanted}
        assert all(each['output'] and each['readable'] for each in [first, *theirs])

        told = []

        def lane_told():
            if notice.exists():
                told.append(notice.read_text())
                notice.unlink()
            return next((text for text in told if 'lane worker' in text), None)

        text = eventually(lane_told, 2 * 60, 2)
        print(f'main told after {time.time() - began:.0f} s: {text}')
        assert 'w-live' in text and 'read -r line' in text

        eventually(lambda: not alive(first['processes']), began + 3 * 60 - time.time(), 2)
        print(f'every process of the lane command gone after {time.time() - began:.0f} s')
        system = W.System()
        table = system.table()
        assert worker_found['pid'] in table and investigator_found['pid'] in table
        hooks = [pid for pid in W.below(W.children_of(table), [worker_found['pid']])
                 if 'supervisor_waiter' in ' '.join(system.arguments(pid) or [])]
        print(f'waiter hooks of the worker still running: {hooks}')
        assert hooks

        [transcript] = glob.glob(str(Path.home() / f'.claude/projects/*/{worker_session}.jsonl'))
        line = eventually(lambda: next((each for each in Path(transcript).read_text().splitlines()
                                        if 'tool_result' in each and 'The harness stopped this command' in each),
                                       None), 60, 2)
        print('the agent got:', line[line.index('The harness stopped') - 40:][:200])

        def own_told():
            if not machine.prompts.exists():
                return None
            return [json.loads(each) for each in machine.prompts.read_text().splitlines()]

        prompts = eventually(own_told, 60, 2)
        print('herdr was asked to prompt:', prompts)
        assert [each['name'] for each in prompts] == ['inv-live']
        assert 'own-pipe' in prompts[0]['text']
        time.sleep(max(0, began + 3 * 60 - time.time()))
        entries = list(machine.registry()['idle_commands'].values())
        assert [(e['session'], e['deadline'], 'own-pipe' in e['command']) for e in entries] == [
            (investigator, None, True)]
        assert alive(read[wanted[0]]['processes']) and alive(entries[0]['processes'])
        assert not any('lane worker' in each and 'own-pipe' in each for each in told)
    except BaseException:
        report = machine.seen()
        print(report)
        if os.environ.get('AGENT_HARNESS_LIVE_REPORT'):
            Path(os.environ['AGENT_HARNESS_LIVE_REPORT']).write_text(report)
        raise
    finally:
        machine.close()
        if lock:
            lock.close()
        if main:
            main.kill()
            main.wait()
