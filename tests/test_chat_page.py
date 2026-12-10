"""Guards of the chat page and of the sessions it starts (docs/specs/leave-herdr.md), on an isolated `serve`
with the stand-in for Claude Code, which makes no model call."""
import json
import os
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_host_fixtures as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Chat:
    """An isolated Supervisor whose config names a page of its own, and a repository to start sessions in."""

    def __init__(self, tmp_path):
        self.serve = F.Serve(tmp_path)
        self.project = tmp_path / 'project'
        (self.project / 'docs/human-input/items').mkdir(parents=True)
        (self.project / 'docs/rows').mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True)
        (self.project / '.agent-harness.json').write_text('{}')
        self.port = free_port()
        self.directory = tmp_path / 'page'
        config = json.loads(self.serve.config.read_text())
        config['page'] = dict(port=self.port, key_file=str(self.directory / 'key'), agents=str(self.serve.agents_root))
        config['queues'].append(str(self.project))
        config['settings']['wake_seconds'] = 1
        self.serve.config.write_text(json.dumps(config))
        self.origin = f'http://127.0.0.1:{self.port}'
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.session = {}

    def request(self, path, body=None, headers=None):
        """(status, answer, response headers)."""
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.origin + path, data=data, headers=headers or {})
        try:
            with self.opener.open(request, timeout=60) as response:
                raw, status, sent = response.read(), response.status, response.headers
        except urllib.error.HTTPError as error:
            raw, status, sent = error.read(), error.code, error.headers
        try:
            return status, json.loads(raw), sent
        except ValueError:
            return status, raw, sent

    def code(self):
        return F.eventually(lambda: self.serve.call('page_url')['url'], 20).split('#code=')[1]

    def post_headers(self, origin=None):
        return {'Content-Type': 'application/json', 'Origin': origin or self.origin, **self.session}

    def open(self):
        status, answer, sent = self.request('/api/open', {'code': self.code()}, self.post_headers())
        assert status == 200, answer
        self.session = {'Cookie': sent['Set-Cookie'].split(';')[0], 'X-Page-Token': answer['token']}
        return self

    def post(self, path, body):
        return self.request(path, body, self.post_headers())

    def pid(self):
        return json.loads((self.directory / 'page.json').read_text())['pid']

    def stop(self):
        self.serve.stop()
        F.kill_hosts(self.serve.tmp)
        if (self.directory / 'page.json').exists():
            try:
                os.kill(self.pid(), signal.SIGTERM)
            except ProcessLookupError:
                pass


@pytest.fixture
def chat(tmp_path):
    made = Chat(tmp_path)
    try:
        made.serve.start()
        made.code()
        yield made
    finally:
        made.stop()


def test_the_page_answers_only_the_browser_that_opened_it_with_a_code(chat):
    key = (chat.directory / 'key').read_text().strip()
    assert stat.S_IMODE((chat.directory / 'key').stat().st_mode) == 0o600
    json_post = {'Content-Type': 'application/json', 'Origin': chat.origin}

    assert chat.request('/api/state')[0] == 401
    assert chat.request('/api/send', {'id': 'a', 'text': 'x'}, json_post)[0] == 401
    assert chat.request('/', headers={'Host': f'localhost:{chat.port}'})[0] == 403
    code = chat.code()
    assert chat.request('/api/open', {'code': code}, json_post)[0] == 200
    assert chat.request('/api/open', {'code': code}, json_post)[0] == 401

    chat.open()
    status, _, sent = chat.request('/api/state', headers=chat.session)
    assert status == 200
    assert "frame-ancestors 'none'" in sent['Content-Security-Policy'] and sent['X-Frame-Options'] == 'DENY'
    assert 'Access-Control-Allow-Origin' not in sent
    # A page of another port of this address gets the cookie sent along, and neither the token nor its own origin.
    assert chat.request('/api/state', headers={'Cookie': chat.session['Cookie']})[0] == 401
    other = 'http://127.0.0.1:1'
    assert chat.request('/api/start', {'repository': str(chat.project)}, chat.post_headers(other))[0] == 403
    assert chat.request('/api/start', {'repository': str(chat.project)},
                        {**chat.post_headers(), 'Content-Type': 'text/plain'})[0] == 415

    # The key opens one route, to no browser, and it gives a code and the agents.
    with_key = {'X-Agent-Harness-Key': key}
    assert chat.request('/api/native', headers={**with_key, 'Origin': chat.origin})[0] == 401
    assert chat.request('/api/native', headers={**with_key, 'Sec-Fetch-Site': 'same-origin'})[0] == 401
    assert chat.request('/api/state', headers=with_key)[0] == 401
    status, answer, _ = chat.request('/api/native', headers=with_key)
    assert status == 200 and set(answer) == {'code', 'url', 'agents'} and key not in json.dumps(answer)


def test_a_session_started_from_the_page_is_registered_and_given_what_its_notice_route_missed(chat):
    chat.open()
    status, answer, _ = chat.post('/api/start', {'repository': str(chat.project), 'vendor': 'claude', 'model': 'sonnet'})
    assert status == 200, answer
    agent = answer['id']
    directory = chat.serve.directory_of(agent)

    def sessions():
        return [s for s in chat.serve.call('page_view')['repositories'] if s['name'] == 'project'][0]['mains']

    def lines():
        return [m for m in chat.serve.log_lines() if m.get('type') == 'user']

    def text(message):
        content = message['message']['content']
        return content if isinstance(content, str) else ''.join(b.get('text', '') for b in content)

    session = F.eventually(lambda: directory.start.get('session_id'), 20)
    assert [m['id'] for m in sessions()] == [agent]
    # Starting it starts no turn of the model's.
    assert all(m.get('shouldQuery') is False for m in lines())

    # A notice whose wake the session never takes goes with the owner's next message, ahead of it.
    (Path(chat.serve.environment['STAND_IN_DIR']) / 'unseen').write_text('')
    (chat.project / 'docs/human-input/items/20261210-000000-00001.json').write_text(json.dumps(dict(
        id='guard-item-1', type='ESCALATION', recipient='session', rows=[], decision='guard', origin_writer=True,
        created_at='2026-12-10T00:00:00+09:00', session=session, runtime='claude')))
    wake = F.eventually(lambda: [m for m in lines() if 'guard-item-1' in text(m)], 30)[0]
    assert wake.get('priority') == 'later' and wake.get('client_composed') is True and 'origin' not in wake

    def with_message():
        before = len(lines())
        assert chat.post('/api/send', {'id': agent, 'text': 'echo:hello'})[0] == 200
        F.eventually(lambda: any(text(m) == 'echo:hello' for m in lines()[before:]), 20)
        return lines()[before:]

    def handed_with_next_message():
        sent = with_message()
        return sent if any('guard-item-1' in text(m) for m in sent) else None

    sent = F.eventually(handed_with_next_message, 30, interval=1.5)
    backup, owner = [m for m in sent if 'guard-item-1' in text(m)][0], sent[-1]
    assert backup.get('shouldQuery') is False and 'origin' not in backup
    assert owner['origin'] == {'kind': 'human'} and not owner.get('client_composed')

    # After /clear the record names the new session at once.
    F.eventually(lambda: sessions()[0]['state'] == 'waiting', 20)
    assert chat.post('/api/send', {'id': agent, 'text': '/clear'})[0] == 200
    F.eventually(lambda: directory.start.get('session_id') not in (None, session), 20)


def test_a_line_the_owner_types_reaches_claude_code_as_typed(chat):
    chat.open()
    status, answer, _ = chat.post('/api/start', {'repository': str(chat.project), 'vendor': 'claude', 'model': 'sonnet'})
    assert status == 200, answer
    agent = answer['id']
    F.eventually(lambda: chat.serve.directory_of(agent).start.get('session_id'), 20)

    def received():
        contents = [m['message']['content'] for m in chat.serve.log_lines() if m.get('type') == 'user']
        return [c if isinstance(c, str) else ''.join(b.get('text', '') for b in c) for c in contents]

    # Commands the page has a function of its own for, ones the vendor offers no operation for, and `!`.
    for line in ('/permissions', '/logout', '/theme', '/rewind', '!ls'):
        status, answer, _ = chat.post('/api/send', {'id': agent, 'text': line})
        assert (status, answer) == (200, {'kind': 'sent'}), line
        F.eventually(lambda: line in received(), 20)


def test_the_supervisor_keeps_one_page_running_across_its_own_restarts(chat):
    first = chat.pid()
    chat.serve.stop()
    assert chat.request('/')[0] == 200
    chat.serve.start()
    chat.open()
    assert chat.pid() == first
    os.kill(first, signal.SIGTERM)
    F.eventually(lambda: chat.pid() != first, 30)
    # The new process has a new key: the browser opened before is refused, and a new code opens it.
    F.eventually(lambda: chat.request('/api/state', headers=chat.session)[0] == 401, 20)
    chat.open()
    assert chat.request('/api/state', headers=chat.session)[0] == 200


def test_a_config_that_names_no_page_starts_none(tmp_path):
    serve = F.Serve(tmp_path)
    try:
        serve.start()
        with pytest.raises(Exception, match='serves no page'):
            serve.call('page_url')
    finally:
        serve.stop()


def test_the_write_guard_knows_an_investigate_agent_the_host_runs(tmp_path):
    harness = tmp_path / 'harness-checkout'
    (harness / 'harness/hooks').mkdir(parents=True)
    (harness / '.git').mkdir()
    guard = harness / 'harness/hooks/spec_guard.py'
    guard.write_text((ROOT / 'harness/hooks/spec_guard.py').read_text())
    project = tmp_path / 'project'
    (project / '_dev/explore/topic').mkdir(parents=True)
    agent = harness / 'outputs/agents/a-000000000001'
    agent.mkdir(parents=True)
    (agent / 'start.json').write_text(json.dumps(dict(
        session_id='hosted-session', harness=dict(role='investigate', investigation='topic', repository=str(project)))))

    def write(session, path):
        payload = dict(session_id=session, tool_name='Write', cwd=str(project),
                       tool_input=dict(file_path=str(path), content='x'))
        return subprocess.run([sys.executable, str(guard)], input=json.dumps(payload), text=True,
                              capture_output=True, env={**os.environ, 'CLAUDE_PROJECT_DIR': str(project)}).returncode

    assert write('hosted-session', project / 'outside.txt') == 2
    assert write('hosted-session', project / '_dev/explore/topic/topic.md') == 0
    assert write('another-session', project / 'outside.txt') == 0
