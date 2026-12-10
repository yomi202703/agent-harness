from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / 'harness/page/server.py'
DEFAULT_PORT = 8737
KEY_HEADER = 'X-Agent-Harness-Key'
CHECK_SECONDS = 1.0
RETRY_SECONDS = 10.0


class PageProcess:
    def __init__(self, port, key_file, agents, state_dir):
        self.port = int(port)
        self.key_file = Path(key_file)
        self.agents = Path(agents)
        self.state_dir = Path(state_dir)
        self.directory = self.key_file.parent
        self.checked = 0.0
        self.started = 0.0
        self.child = None

    @classmethod
    def of(cls, config, state_dir, main):
        if config:
            named = config.get('page')
            if named is None:
                return None
            missing = [key for key in ('port', 'key_file', 'agents') if not named.get(key)]
            if missing:
                raise ValueError(f'a config that names a page names its own {", ".join(missing)}')
            return cls(named['port'], named['key_file'], named['agents'], state_dir)
        return cls(DEFAULT_PORT, main / 'outputs/page/key', main / 'outputs/agents', state_dir)

    def alive(self):
        try:
            with open(self.directory / 'page.lock', 'r+') as stream:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return True
        except OSError:
            return False
        return False

    def keep(self, now):
        if self.child is not None and self.child.poll() is not None:
            self.child = None
        if now - self.checked < CHECK_SECONDS:
            return
        self.checked = now
        if self.alive():
            return
        if self.child is not None or now - self.started < RETRY_SECONDS and not self.ran():
            return
        self.started = now
        self.spawn()

    def ran(self):
        try:
            return json.loads((self.directory / 'page.json').read_text()).get('started_at', 0) >= self.started - 1
        except (OSError, ValueError):
            return False

    def spawn(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)
        log = os.open(self.directory / 'page.log', os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            self.child = subprocess.Popen(
                [sys.executable, str(SERVER), '--port', str(self.port), '--key-file', str(self.key_file),
                 '--agents', str(self.agents), '--state-dir', str(self.state_dir)],
                cwd='/', stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, start_new_session=True)
        finally:
            os.close(log)

    def url(self):
        if not self.alive():
            raise ValueError(f'the page is not running (log: {self.directory / "page.log"})')
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/api/native',
                                         headers={KEY_HEADER: self.key_file.read_text().strip()})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=10) as response:
            return json.loads(response.read())['url']
