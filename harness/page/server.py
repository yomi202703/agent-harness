#!/usr/bin/env python3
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

from harness.agent_host import agentdir
from harness.page import functions
from harness.page.conversations import Conversations, window
from harness.page.transcripts import Transcripts
from harness.supervisor.page_view import checkout_of
from harness.supervisor.supervisor import Refused, rpc
from one_line_parser import OneLineParser

STATIC = Path(__file__).resolve().with_name('static')
CONTENT_TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
                 '.css': 'text/css; charset=utf-8', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8'}
FILES = {'/' + path.relative_to(STATIC).as_posix(): path for path in sorted(STATIC.rglob('*'))
         if path.suffix in CONTENT_TYPES}
FILES['/'] = FILES.pop('/index.html')
HERDR = 'herdr:'
HERDR_ONLY = 'herdr で動いているエージェントには、ここからはメッセージを送ることだけができます'
KEY_HEADER = 'X-Agent-Harness-Key'
TOKEN_HEADER = 'X-Page-Token'
CODE_SECONDS = 600
CODES_KEPT = 100
BODY_LIMIT = 40 * 1024 * 1024
HEADERS = {
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'; "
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
        return self.ask('agent_continue', session=session, fork=fork, replace=replace, prompt=prompt)['id']

    def earlier_sessions(self):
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
        self.transcripts = Transcripts()
        self.last_providers = {}
        self.key = secrets.token_urlsafe(32)
        self.codes = {}
        self.sessions = {}
        self.lock = threading.Lock()
        self.last_view = None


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
        with self.lock:
            until = self.codes.pop(digest(code), None)
            if until is None or until < time.monotonic():
                return None
            cookie, token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            self.sessions[digest(cookie)] = token
        return cookie, token

    def admitted(self, cookie, token):
        with self.lock:
            held = self.sessions.get(digest(cookie)) if cookie else None
        return bool(held and token and hmac.compare_digest(held, token))


    def ask(self, message, timeout=200):
        return rpc(message, self.state_dir, timeout=timeout)

    def view(self):
        try:
            found = self.ask(dict(op='page_view'), timeout=5)
        except (OSError, ValueError):
            return False, self.last_view or self.view_of_records()
        found.pop('ok', None)
        self.last_view = found
        return True, found

    def view_of_records(self):
        agents = self.conversations.known()
        for agent in agents:
            agent['repository'] = checkout_of(agent['repository'])[1] if agent['repository'] else None
        home = checkout_of(str(ROOT))[1]
        repositories = []
        for path in sorted({a['repository'] for a in agents if a['repository']}):
            mine = [a for a in agents if a['repository'] == path]
            mains = [a for a in mine if a['role'] == 'main' and path == home]
            repositories.append(dict(path=path, name=Path(path).name, home=path == home, startable=False,
                                     mains=mains, investigations=[], lanes=[],
                                     others=[a for a in mine if a not in mains]))
        return dict(repositories=repositories, notices=[], agents=agents)


    def providers(self):
        try:
            lists = self.ask(dict(op='model_lists'), timeout=5)['lists']
        except (OSError, ValueError, KeyError):
            return self.last_providers
        self.last_providers = {
            name: [dict(model=each['model'], efforts=each.get('efforts') or []) for each in held.get('models') or []]
            for name, held in lists.items() if held.get('ok')}
        return self.last_providers


    def herdr_session(self, identity):
        return self.ask(dict(op='page_session', slot=identity[len(HERDR):]), timeout=5)['session']

    def herdr_transcript(self, identity):
        session = self.herdr_session(identity)
        held = self.transcripts.get(session.get('runtime'), session.get('native'), session.get('config_dir'))
        return session, held

    def herdr_events(self, identity, after=-1, before=None):
        session, held = self.herdr_transcript(identity)
        events = held.events if held else []
        title = held.title if held else None
        return dict(
            **window(events, after, before), started={},
            agent=dict(id=identity, vendor=session.get('runtime'), role=None,
                       name=title or session.get('name') or identity, cwd=session.get('repository'),
                       repository=session.get('repository')),
            turn_open=False, requests=[], session=session.get('native'), info={}, background=[], ended=None,
            limit=None, title=title)

    def say(self, identity, body):
        text = str(body.get('text') or '')
        if body.get('images') or body.get('page') or not text.strip() or text.lstrip().startswith(('/', '!')):
            raise Refused(HERDR_ONLY)
        self.ask(dict(op='page_prompt', slot=identity[len(HERDR):], text=text), timeout=60)
        return functions.sent()


    def read_marks(self):
        return agentdir.read_json(self.directory / 'read.json', [])

    def mark_read(self, ids):
        with self.lock:
            marks = [m for m in self.read_marks() if m not in ids] + [i for i in ids if isinstance(i, str)]
            agentdir.write_json(self.directory / 'read.json', marks[-1000:])


    def native(self):
        _, view = self.view()
        code = self.new_code()
        return dict(code=code, url=f'{self.origin}/#code={code}',
                    agents=[dict(id=a.get('id'), name=a.get('name'), role=a.get('role'),
                                 repository=a.get('repository'), state=a.get('state'))
                            for a in listed_agents(view)])

    def session(self, agent_id):
        if str(agent_id).startswith(HERDR):
            raise Refused(HERDR_ONLY)
        conversation = self.conversations.get(agent_id)
        if conversation is None:
            raise LookupError('そのエージェントはありません')
        return Session(self, conversation)

    def get(self, path, query):
        if path == '/api/state':
            up, view = self.view()
            return dict(supervisor=up, view=view, read=self.read_marks(), providers=self.providers())
        if path == '/api/events':
            identity, after = query.get('id', ''), int(query.get('after', -1))
            before = int(query['before']) if 'before' in query else None
            if identity.startswith(HERDR):
                return self.herdr_events(identity, after, before)
            found = self.conversations.page(identity, after, before)
            if found is None:
                raise LookupError('そのエージェントはありません')
            return found
        if path == '/api/history':
            identity = query.get('id', '')
            if identity.startswith(HERDR):
                held = self.herdr_transcript(identity)[1]
                return dict(prompts=[e['text'] for e in held.events if e['kind'] == 'message' and e.get('human')]
                            if held else [])
            found = self.conversations.earlier_prompts(identity)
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
            if str(body.get('id')).startswith(HERDR):
                return self.say(str(body['id']), body)
            session = self.session(body.get('id'))
            text, images = str(body.get('text') or ''), body.get('images') or None
            if not images and text.startswith(('/', '!')) and len(text) > 1:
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
            return self.start(body)
        if path == '/api/restart':
            session = self.session(body.get('id'))
            return dict(id=session.continue_as(session.identity(), fork=False, replace=True))
        if path == '/api/complete':
            return dict(paths=self.complete(self.session(body.get('id')), str(body.get('query') or '')))
        if path == '/api/read':
            self.mark_read(list(body.get('ids') or []))
            return {}
        raise LookupError('no such path')

    def start(self, body):
        fields = {k: body[k] for k in ('repository', 'vendor', 'model', 'effort') if body.get(k)}
        made = self.ask(dict(fields, op='agent_start', harness_role='main'))['id']
        answer = dict(id=made)
        text, images = str(body.get('text') or ''), body.get('images') or None
        try:
            if body.get('permission'):
                line = '/permissions ' if fields.get('vendor') == 'codex' else '/mode '
                functions.operate(self.session(made), line + str(body['permission']))
        except (OSError, ValueError, LookupError) as error:
            answer['refused'] = str(error)
        if text or images:
            try:
                self.post('/api/send', dict(id=made, text=text, images=images))
            except (OSError, ValueError, LookupError) as error:
                answer.update(refused=str(error), unsent=True)
        return answer

    def complete(self, session, query):
        if session.vendor == 'claude':
            return [s.get('path') for s in session.control('file_suggestions', query=query).get('suggestions') or []]
        found = session.call('fuzzyFileSearch', query=query, roots=[session.cwd()])
        return [f.get('path') for f in found.get('files') or []]


def listed_agents(view):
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
        except Exception as error:
            print(f'page: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
            self.reply(500, dict(error=f'{type(error).__name__}: {error}'))

    def do_GET(self):
        if not self.own_host():
            return self.refuse(403, 'this page answers only at its own address')
        parts = urlsplit(self.path)
        if parts.path in FILES:
            file = FILES[parts.path]
            return self.reply(200, file.read_bytes(), CONTENT_TYPES[file.suffix])
        if parts.path == '/api/native':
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
    parser = OneLineParser()
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--key-file', required=True)
    parser.add_argument('--agents', required=True)
    parser.add_argument('--state-dir', required=True)
    options = parser.parse_args()
    page = Page(options.port, options.key_file, options.agents, options.state_dir)
    page.directory.mkdir(parents=True, exist_ok=True)
    os.chmod(page.directory, 0o700)
    lock = os.open(page.directory / 'page.lock', os.O_RDWR | os.O_CREAT, 0o600)
    for attempt in range(20):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if attempt == 19:
                print('page: another page process runs here', file=sys.stderr)
                return 1
            time.sleep(0.05)
    handler = type('PageHandler', (Handler,), dict(page=page))
    server = ThreadingHTTPServer(('127.0.0.1', options.port), handler)
    server.daemon_threads = True
    write_private(page.key_file, page.key + '\n')
    write_private(page.directory / 'page.json',
                  json.dumps(dict(pid=os.getpid(), port=options.port, started_at=time.time())))
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    print(f'page: serving {page.origin}', flush=True)
    server.serve_forever()
    return 0


if __name__ == '__main__':
    sys.exit(main())
