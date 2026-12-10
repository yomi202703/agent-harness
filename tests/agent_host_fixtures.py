from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S
from harness.agent_host import agentdir

CLAUDE = str(ROOT / 'tests/stand_in_claude.py')
CODEX = str(ROOT / 'tests/stand_in_codex.py')
ECHO = str(ROOT / 'tests/stand_in_echo.py')
THIRD = str(ROOT / 'tests/third_adapter.py')


def eventually(function, timeout=20, interval=0.05):
    until = time.monotonic() + timeout
    last = None
    while time.monotonic() < until:
        try:
            last = function()
            if last:
                return last
        except (OSError, ValueError, KeyError, S.Refused):
            pass
        time.sleep(interval)
    raise AssertionError(f'condition did not become true: {last}')


def kept_schema(tmp_path):
    from harness.agent_host.codex import CodexAdapter
    kept = tmp_path / 'codex_schema.json'
    CodexAdapter(codex=CODEX, kept=kept).update_kept()
    return kept


class Serve:

    def __init__(self, tmp_path, *, agents=None, umask=None, name='state', env=None):
        self.tmp = tmp_path
        self.directory = tmp_path / name
        self.agents_root = tmp_path / 'agents'
        self.umask = umask
        self.process = None
        self.starts = 0
        fake = tmp_path / 'herdr.py'
        fake.write_text('import sys\nsys.stdin.read()\nprint("[]")\n')
        repo = tmp_path / 'repo'
        (repo / 'docs/rows').mkdir(parents=True, exist_ok=True)
        (repo / 'docs/human-input/items').mkdir(parents=True, exist_ok=True)
        settings = dict(directory=str(self.agents_root), claude_cli=CLAUDE, codex=CODEX,
                        codex_schema=str(kept_schema(tmp_path)), grace=3)
        settings.update(agents or {})
        self.config = tmp_path / 'config.json'
        self.config.write_text(json.dumps(dict(
            queues=[str(repo)], settings=dict(reconcile_seconds=.3, herdr_seconds=.2),
            herdr_argv=[sys.executable, str(fake)], agents=settings)))
        self.environment = {k: v for k, v in os.environ.items() if k not in ('HERDR_SOCKET_PATH', 'AGENT_HARNESS_GIT_GUARD')}
        self.environment['AGENT_HARNESS_INFRA_STATE_DIR'] = str(tmp_path / 'infrastructure')
        self.environment['STAND_IN_DIR'] = str(tmp_path / 'stand-in')
        self.environment.update(env or {})

    def start(self):
        self.starts += 1
        log = (self.tmp / f'serve-{self.starts}.log').open('w')
        kwargs = {}
        if self.umask is not None:
            kwargs['preexec_fn'] = lambda: os.umask(self.umask)
        self.process = subprocess.Popen(
            [sys.executable, str(ROOT / 'harness/supervisor/supervisor.py'), '--state-dir', str(self.directory),
             'serve', '--config', str(self.config)], stdout=log, stderr=log, env=self.environment, **kwargs)
        eventually(lambda: S.rpc({'op': 'audit'}, self.directory, timeout=30), 40)
        return self

    def kill(self):
        self.process.kill()
        self.process.wait(timeout=10)

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()

    def call(self, op, timeout=60, **fields):
        return S.rpc(dict(op=op, **fields), self.directory, timeout=timeout)

    def agent(self, agent_id, op, timeout=60, **arguments):
        return self.call('agent_op', timeout, id=agent_id, name=op, arguments=arguments)

    def start_agent(self, vendor='claude', role='worker', **fields):
        fields.setdefault('cwd', str(self.tmp))
        fields.setdefault('model', 'sonnet')
        fields.setdefault('effort', 'high')
        return self.call('agent_start', 90, vendor=vendor, role=role, **fields)['id']

    def events(self, agent_id, after=-1):
        return self.call('agent_events', id=agent_id, after=after)

    def kinds(self, agent_id):
        return [e['kind'] for e in self.events(agent_id)['events']]

    def listing(self, agent_id):
        return next(a for a in self.call('agent_list')['agents'] if a['id'] == agent_id)

    def directory_of(self, agent_id):
        return agentdir.AgentDir(self.agents_root / agent_id)

    def log_lines(self, name='log.jsonl'):
        path = Path(self.environment['STAND_IN_DIR']) / name
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def kill_hosts(under):
    for pid_file in Path(under).rglob('host.pid'):
        try:
            if not agentdir.AgentDir(pid_file.parent).host_alive():
                continue
            pid = int(pid_file.read_text().strip() or 0)
        except (OSError, ValueError):
            continue
        for target in (lambda: os.killpg(pid, signal.SIGKILL), lambda: os.kill(pid, signal.SIGKILL)):
            try:
                target()
            except (ProcessLookupError, PermissionError):
                continue
            break


@contextmanager
def serving(tmp_path, **options):
    serve = Serve(tmp_path, **options).start()
    try:
        yield serve
    finally:
        serve.stop()
        kill_hosts(serve.tmp)
