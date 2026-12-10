#!/usr/bin/env python3
"""The chat page's process (docs/specs/leave-herdr.md items 2 and 6).

    server.py --port N --key-file PATH --agents DIR --state-dir DIR

The Supervisor starts it (harness/supervisor/page_process.py). It listens on
127.0.0.1 alone, reads conversations from the agents' records and sends what the
owner does through the Supervisor's socket. harness/page/README.md says who may
ask it what.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import signal
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from harness.agent_host import agentdir                      # noqa: E402
from harness.page import functions                           # noqa: E402
from harness.page.conversations import Conversations         # noqa: E402
from harness.supervisor.supervisor import Refused, rpc       # noqa: E402
from one_line_parser import OneLineParser                    # noqa: E402

STATIC = Path(__file__).resolve().with_name('static')
FILES = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
         '/keys.js': ('keys.js', 'text/javascript; charset=utf-8'),
         '/style.css': ('style.css', 'text/css; charset=utf-8')}
KEY_HEADER = 'X-Agent-Harness-Key'
TOKEN_HEADER = 'X-Page-Token'
CODE_SECONDS = 600
CODES_KEPT = 100
BODY_LIMIT = 40 * 1024 * 1024
HEADERS = {
    # Nothing but the page's own files runs or loads, no other page may frame it, and no string becomes markup.
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
                               "require-trusted-types-for 'script'",
    'X-Frame-Options': 'DENY',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Cross-Origin-Resource-Policy': 'same-origin',
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cache-Control': 'no-store',
}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Session:
    """The agent a function of functions.py acts on."""

    def __init__(self, page, conversation):
        self.page = page
        self.conversation = conversation
        self.id = conversation.agent.id
        self.vendor = conversation.agent.start.get('vendor')

    def ask(self, op, **fields):
        return self.page.ask(dict(fields, op=op, id=self.id))

    def info(self):
        return self.ask('agent_info')

    def operate(self, name, **arguments):
        return self.ask('agent_op', name=name, arguments=arguments).get('result') or {}

    def control(self, subtype, **fields):
        return self.operate('control', request=dict(fields, subtype=subtype))

    def call(self, method, **params):
        return self.operate('control', method=method, params=params)

    def message(self, text, images=None, now=False):
        return self.ask('agent_message', text=text, images=images, now=now)

    def close(self):
        return self.ask('agent_close')

    def cancel_reset(self):
        return self.ask('agent_cancel_reset')

    def cwd(self):
        return self.conversation.agent.start.get('cwd')

    def identity(self):
        found = self.conversation.state.get('session')
        if not found:
            raise functions.Unusable('この会話にはまだ ID がありません')
        return found

    def events(self):
        return self.conversation.events

    def warnings(self):
        return list(self.conversation.warnings)

    def last_denial(self):
        return self.conversation.denial

    def last_turn(self):
        return next((e['turn_id'] for e in reversed(self.conversation.events)
                     if e['kind'] == 'turn_ended' and e.get('turn_id')), None)

    def continue_as(self, session, fork, replace, prompt=None):
        """A new agent like this one that takes up the conversation `session`."""
        return self.ask('agent_continue', session=session, fork=fork, replace=replace, prompt=prompt)['id']

    def earlier_sessions(self):
        """Claude Code's saved conversations of this directory, listed as the SDK lists them."""
        try:
            from claude_agent_sdk import list_sessions
        except ImportError:
            return []
        found = list_sessions(directory=self.cwd(), limit=30)
        return [(s.session_id, (s.custom_title or s.summary or s.session_id)[:80]) for s in found
                if s.session_id != self.conversation.state.get('session')]


class Page:
    def __init__(self, port, key_file, agents, state_dir):
        self.port = port
        self.host = f'127.0.0.1:{port}'
        self.origin = f'http://{self.host}'
        self.cookie = f'ah_page_{port}'
        self.key_file = Path(key_file)
        self.directory = self.key_file.parent
        self.state_dir = Path(state_dir)
        self.conversations = Conversations(Path(agents))
        self.key = secrets.token_urlsafe(32)
        self.codes = {}       # digest of a one-use code -> when it stops being good
        self.sessions = {}    # digest of a browser's cookie -> the token its script holds
        self.lock = threading.Lock()
        self.last_view = None

    # --- who may ask ------------------------------------------------------------------------

    def new_code(self):
        code = secrets.token_urlsafe(24)
        with self.lock:
            now = time.monotonic()
            self.codes = {k: v for k, v in self.codes.items() if v > now}
            while len(self.codes) >= CODES_KEPT:
                self.codes.pop(next(iter(self.codes)))
            self.codes[digest(code)] = now + CODE_SECONDS
        return code

    def redeem(self, code):
        """A browser's cookie and token for a code, once."""
        with self.lock:
            until = self.codes.pop(digest(code), None)
            if until is None or until < time.monotonic():
                return None
            cookie, token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            self.sessions[digest(cookie)] = token
        return cookie, token

    def admitted(self, cookie, token):
        """Both: a cookie goes to every port of the address, and the token is one origin's alone."""
        with self.lock:
            held = self.sessions.get(digest(cookie)) if cookie else None
        return bool(held and token and hmac.compare_digest(held, token))

    # --- the Supervisor ---------------------------------------------------------------------

    def ask(self, message, timeout=200):
        return rpc(message, self.state_dir, timeout=timeout)

    def view(self):
        """(whether the Supervisor answered, what it lists). While it does not, what it last listed, or the
        agents the records name."""
        try:
            found = self.ask(dict(op='page_view'), timeout=5)
        except (OSError, ValueError):
            return False, self.last_view or self.view_of_records()
        found.pop('ok', None)
        self.last_view = found
        return True, found

    def view_of_records(self):
        agents = self.conversations.known()
        repositories = []
        for path in sorted({a['repository'] for a in agents}):
            mine = [a for a in agents if a['repository'] == path]
            repositories.append(dict(path=path, name=Path(path).name, startable=False,
                                     mains=[a for a in mine if a['role'] == 'main'], investigations=[], lanes=[],
                                     others=[a for a in mine if a['role'] != 'main']))
        return dict(repositories=repositories, notices=[], agents=agents)

    # --- the notices' read marks ------------------------------------------------------------

    def read_marks(self):
        return agentdir.read_json(self.directory / 'read.json', [])

    def mark_read(self, ids):
        with self.lock:
            marks = [m for m in self.read_marks() if m not in ids] + [i for i in ids if isinstance(i, str)]
            agentdir.write_json(self.directory / 'read.json', marks[-1000:])

    # --- what is asked ----------------------------------------------------------------------

    def native(self):
        """For a program of the owner's holding the key: a code that opens the page, and the agents."""
        _, view = self.view()
        code = self.new_code()
        return dict(code=code, url=f'{self.origin}/#code={code}',
                    agents=[dict(id=a.get('id'), name=a.get('name'), role=a.get('role'),
                                 repository=a.get('repository'), state=a.get('state'))
                            for a in listed_agents(view)])

    def session(self, agent_id):
        conversation = self.conversations.get(agent_id)
        if conversation is None:
            raise LookupError('そのエージェントはありません')
        return Session(self, conversation)

    def get(self, path, query):
        if path == '/api/state':
            up, view = self.view()
            return dict(supervisor=up, view=view, read=self.read_marks())
        if path == '/api/events':
            found = self.conversations.page(query.get('id', ''), int(query.get('after', -1)))
            if found is None:
                raise LookupError('そのエージェントはありません')
            return found
        if path == '/api/history':
            found = self.conversations.earlier_prompts(query.get('id', ''))
            if found is None:
                raise LookupError('そのエージェントはありません')
            return dict(prompts=found)
        if path == '/api/info':
            session = self.session(query.get('id', ''))
            info = session.info()
            return dict(info, commands=functions.vendor_commands(session.vendor, info))
        raise LookupError('no such path')

    def post(self, path, body):
        if path == '/api/send':
            session = self.session(body.get('id'))
            text, images = str(body.get('text') or ''), body.get('images') or None
            if not images and text.startswith(('/', '!')) and len(text) > 1:
                # `page` marks a function a button or a choice asked for; a typed line is held back from nothing.
                done = (functions.operate if body.get('page') else functions.typed)(session, text)
                if done is not None:
                    return done
            session.message(text, images, bool(body.get('now')))
            return functions.sent()
        if path == '/api/answer':
            arguments = {k: body[k] for k in ('request_id', 'allow', 'always', 'message', 'updated_input', 'answers',
                                              'content') if k in body}
            session = self.session(body.get('id'))
            session.operate('answer', **arguments)
            # The vendor's "allow" carries no words, so a comment beside it follows as the owner's own message.
            if body.get('allow') and body.get('message'):
                session.message(str(body['message']))
            return {}
        if path == '/api/take_back':
            session = self.session(body.get('id'))
            if session.vendor != 'claude':
                return dict(taken=[])
            return dict(taken=[uuid for uuid in list(body.get('uuids') or [])[:20] if session.control(
                'cancel_async_message', message_uuid=str(uuid)).get('cancelled')])
        if path == '/api/interrupt':
            self.session(body.get('id')).operate('interrupt')
            return {}
        if path == '/api/close':
            self.session(body.get('id')).close()
            return {}
        if path == '/api/start':
            fields = {k: body[k] for k in ('repository', 'vendor', 'model', 'effort') if body.get(k)}
            return dict(id=self.ask(dict(fields, op='agent_start', harness_role='main'))['id'])
        if path == '/api/complete':
            return dict(paths=self.complete(self.session(body.get('id')), str(body.get('query') or '')))
        if path == '/api/read':
            self.mark_read(list(body.get('ids') or []))
            return {}
        raise LookupError('no such path')

    def complete(self, session, query):
        """The files an `@` mention can name, as the vendor completes them."""
        if session.vendor == 'claude':
            return [s.get('path') for s in session.control('file_suggestions', query=query).get('suggestions') or []]
        found = session.call('fuzzyFileSearch', query=query, roots=[session.cwd()])
        return [f.get('path') for f in found.get('files') or []]


def listed_agents(view):
    """Every agent the view lists, one in herdr among them, with its repository."""
    for repository in view.get('repositories', []):
        rows = list(repository.get('mains', []))
        rows += [i['agent'] for i in repository.get('investigations', [])]
        for lane in repository.get('lanes', []):
            rows += lane.get('agents', [])
        rows += repository.get('others', [])
        for row in rows:
            yield dict(row, repository=repository.get('path'))


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'agent-harness-page'
    sys_version = ''
    timeout = 60
    page: Page

    def log_message(self, format, *args):
        pass

    def reply(self, status, body, content_type='application/json', headers=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        for name, value in {**HEADERS, 'Content-Type': content_type, 'Content-Length': str(len(body)),
                            **(headers or {})}.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def refuse(self, status, reason):
        self.close_connection = True
        self.reply(status, dict(error=reason))

    def own_host(self):
        """A request for another name or address, as a page of a name made to point here sends, is refused."""
        return self.client_address[0] == '127.0.0.1' and self.headers.get_all('Host') == [self.page.host]

    def cookie_value(self):
        for part in (self.headers.get('Cookie') or '').split(';'):
            name, _, value = part.strip().partition('=')
            if name == self.page.cookie:
                return value
        return None

    def from_own_page(self, post):
        site = self.headers.get('Sec-Fetch-Site')
        origin = self.headers.get('Origin')
        if post:
            return origin == self.page.origin and site in (None, 'same-origin')
        return origin in (None, self.page.origin) and site in (None, 'same-origin', 'none')

    def answer(self, function):
        try:
            self.reply(200, function())
        except LookupError as error:
            self.reply(404, dict(error=str(error)))
        except (Refused, ValueError, TypeError, KeyError) as error:
            self.reply(409, dict(error=str(error)))
        except OSError as error:
            self.reply(503, dict(error=f'Supervisor に届きません。送信は戻るまで待ちます（{error}）', waiting=True))
        except Exception as error:  # told to the owner rather than a dropped connection
            print(f'page: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
            self.reply(500, dict(error=f'{type(error).__name__}: {error}'))

    def do_GET(self):
        if not self.own_host():
            return self.refuse(403, 'this page answers only at its own address')
        parts = urlsplit(self.path)
        if parts.path in FILES:
            name, content_type = FILES[parts.path]
            return self.reply(200, (STATIC / name).read_bytes(), content_type)
        if parts.path == '/api/native':
            # No browser's request: one carries Origin or Sec-Fetch-Site, and a program of the owner's neither.
            given = self.headers.get(KEY_HEADER) or ''
            if (self.headers.get('Origin') is not None or self.headers.get('Sec-Fetch-Site') is not None
                    or not hmac.compare_digest(given.encode(), self.page.key.encode())):
                return self.refuse(401, 'the key is not this page\'s')
            return self.answer(self.page.native)
        if not parts.path.startswith('/api/'):
            return self.refuse(404, 'no such path')
        if not self.from_own_page(post=False):
            return self.refuse(403, 'asked by another page')
        if not self.page.admitted(self.cookie_value(), self.headers.get(TOKEN_HEADER)):
            return self.refuse(401, 'not opened with a code of this page process')
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.answer(lambda: self.page.get(parts.path, query))

    def do_POST(self):
        if not self.own_host():
            return self.refuse(403, 'this page answers only at its own address')
        if not self.from_own_page(post=True):
            return self.refuse(403, 'asked by another page')
        if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            return self.refuse(415, 'JSON only')
        path = urlsplit(self.path).path
        opening = path == '/api/open'
        if not opening and not self.page.admitted(self.cookie_value(), self.headers.get(TOKEN_HEADER)):
            return self.refuse(401, 'not opened with a code of this page process')
        try:
            length = int(self.headers.get('Content-Length', ''))
            if not 0 <= length <= (1000 if opening else BODY_LIMIT):
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.refuse(400, 'not a request this page reads')
        if opening:
            made = self.page.redeem(str(body.get('code') or ''))
            if made is None:
                return self.refuse(401, 'the code was used or is no longer good')
            cookie, token = made
            return self.reply(200, dict(token=token), headers={
                'Set-Cookie': f'{self.page.cookie}={cookie}; HttpOnly; SameSite=Strict; Path=/'})
        self.answer(lambda: self.page.post(path, body))


def write_private(path, text):
    temporary = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    with contextlib.suppress(FileNotFoundError):
        temporary.unlink()
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(text)
    os.replace(temporary, path)


def main():
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--key-file', required=True)
    parser.add_argument('--agents', required=True)
    parser.add_argument('--state-dir', required=True)
    options = parser.parse_args()
    page = Page(options.port, options.key_file, options.agents, options.state_dir)
    page.directory.mkdir(parents=True, exist_ok=True)
    os.chmod(page.directory, 0o700)
    # Held while this process runs, which is how the Supervisor tells that a page runs.
    lock = os.open(page.directory / 'page.lock', os.O_RDWR | os.O_CREAT, 0o600)
    for attempt in range(20):    # the Supervisor's own look at the lock holds it for a moment
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if attempt == 19:
                print('page: another page process runs here', file=sys.stderr)
                return 1
            time.sleep(0.05)
    handler = type('PageHandler', (Handler,), dict(page=page))
    # The loopback address alone.
    server = ThreadingHTTPServer(('127.0.0.1', options.port), handler)
    server.daemon_threads = True
    # Written once the port is this process's, so a start that fails leaves the key another page serves with.
    write_private(page.key_file, page.key + '\n')
    write_private(page.directory / 'page.json',
                  json.dumps(dict(pid=os.getpid(), port=options.port, started_at=time.time())))
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    print(f'page: serving {page.origin}', flush=True)
    server.serve_forever()
    return 0


if __name__ == '__main__':
    sys.exit(main())
