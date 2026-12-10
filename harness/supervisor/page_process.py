"""The Supervisor's side of the chat page's process (docs/specs/leave-herdr.md item 2).

The page runs as a process of its own, in a session of its own, so it outlives
the Supervisor's restarts. It holds `page.lock` in its directory while it runs;
a Supervisor that finds the lock free starts one, and again when it has ended.
Each start makes a new key (harness/page/README.md).

`serve` without --config runs the owner's page, in `outputs/page/` of the main
checkout. A `serve` with --config runs none unless its config names one of its
own under `page`: `port`, `key_file` and `agents`.
"""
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
# A page that cannot start, its port taken say, is tried again this far apart.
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
        """The page this Supervisor serves, or None."""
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
        """Start the page when it is not running; called on each pass."""
        if self.child is not None and self.child.poll() is not None:
            self.child = None
        if now - self.checked < CHECK_SECONDS:
            return
        self.checked = now
        if self.alive():
            return
        # One that ran for a while and ended is started again at once; one that ends as it starts is not retried
        # on every pass.
        if self.child is not None or now - self.started < RETRY_SECONDS and not self.ran():
            return
        self.started = now
        self.spawn()

    def ran(self):
        """Whether the page last started got as far as serving."""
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
        """A URL with a one-use code that opens the page, asked of the page with its key."""
        if not self.alive():
            raise ValueError(f'the page is not running (log: {self.directory / "page.log"})')
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/api/native',
                                         headers={KEY_HEADER: self.key_file.read_text().strip()})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=10) as response:
            return json.loads(response.read())['url']
