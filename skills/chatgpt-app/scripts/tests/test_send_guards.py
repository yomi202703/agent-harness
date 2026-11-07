"""Guards of the send against a stand-in app (d-ah-20261014-133351).

The real ask.main() runs -- claim, run_prompt, the check, the issued record
-- against a small model of the app: chat windows that answer the JavaScript
ask.py sends over CDP by what each evaluation asks for, and a server that
answers the conversation reads of the app's request service. No app, no
process, no network. What the guards hold is in _dev/plan/test-reset-design.md
section 4: isolation (4.1) and an unknown outcome never reported as a stored
mismatch (4.3); and section 5: argv and file input load the same prompt. Two
more hold d-ah-20261016-114849 (_dev/plan/chatgpt-app-wait-design.md): an id
issued at registration, before its reply settles, and a fetch that polls and
reports an unsettled reply as its own outcome.
The last guards (t-ah-20261013-181921) reach the windows through the real
cdp.WS on a Socket: a 1.2 MB prompt is pasted within --timeout, and a page
that stops answering ends the send by it.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

REAL_CONNECT = ask.connect

OWNER = cdp.PORT
WORKER = ask.MANAGED_PORTS[0]
PROMPT = "Name one prime number.\n\nAnswer in one word."
MODULE_URL = "app://-/assets/chatgpt-request-current.js"


class Account:
    """Conversations by id, as the app's request service reads them."""

    def __init__(self):
        self.conversations = {}      # id -> the one user prompt it holds
        self.made = 0
        self.read_failure = None     # an envelope every read answers instead
        self.stream = ask.STREAM_COMPLETE
        self.writing = 0             # graph reads the reply is still written for
        self.reads = 0               # graph reads answered
        self.pending_user_timestamp = False

    def create(self, prompt):
        self.made += 1
        conv = f"c-{self.made:04d}"
        # The app stores prompt.trim() (reference/ui-contract.md).
        self.conversations[conv] = prompt.strip(ask.JS_TRIM)
        return conv

    def request(self, route, conv):
        if self.read_failure:
            return self.read_failure
        if route == ask.STREAM_ROUTE:
            return {"body": {"status": "IS_STREAMING" if self.writing
                             else self.stream}}
        self.reads += 1
        writing = bool(self.writing)
        if self.writing:
            self.writing -= 1

        def message(mid, role, text, **more):
            return {"id": mid, "author": {"role": role}, "status": ask.FINISHED,
                    "content": {"content_type": "text", "parts": [text]},
                    "create_time": 1000.0, "update_time": 1000.0,
                    "recipient": "all", "weight": 1.0,
                    "metadata": {"turn_exchange_id": "k1"},
                    "end_turn": None, "channel": None, **more}

        prompts = self.conversations[conv]
        if isinstance(prompts, str):
            prompts = [prompts]
        mapping = {
            "root": {"id": "root", "message": None, "parent": None,
                     "children": ["u"]},
            "u": {"id": "u", "parent": "root", "children": ["a"],
                  "message": message("u", "user", prompts[0])},
            "a": {"id": "a", "parent": "u", "children": [],
                  "message": message("a", "assistant", "2", end_turn=True,
                                     channel="final", status="in_progress"
                                     if writing and len(prompts) == 1
                                     else ask.FINISHED)},
        }
        previous = "a"
        for n, prompt in enumerate(prompts[1:], 2):
            uid, aid = f"u{n}", f"a{n}"
            mapping[previous]["children"] = [uid]
            for mid, parent, children, role, text, more in (
                (uid, previous, [aid], "user", prompt, {}),
                (aid, uid, [], "assistant", "2", {"end_turn": True,
                    "channel": "final", "status": "in_progress"
                    if writing and n == len(prompts) else ask.FINISHED}),
            ):
                mapping[mid] = {"id": mid, "parent": parent,
                                "children": children,
                                "message": message(mid, role, text,
                                    metadata={"turn_exchange_id": f"k{n}"},
                                    **more)}
            previous = aid
        if self.pending_user_timestamp and len(prompts) > 1:
            mapping[f"u{len(prompts)}"]["message"]["update_time"] = None
            self.pending_user_timestamp = False
        return {"body": {"conversation_id": conv, "title": "t",
                         "create_time": 999.0, "update_time": 1000.0,
                         "current_node": previous, "mapping": mapping}}


# The insertion's cost, in work units a page does per second: the shape of
# the 2026-10-13 measurements outside the app (reference/ui-contract.md, the
# prompt's insertion), not their size. A paste is parsed once, one unit a
# UTF-16 unit (1.2 MB in about a second, as measured); execCommand('insertText')
# runs Chromium's TypingCommand, one text insertion and one paragraph
# separator per line, each walking the paragraphs already in the document.
UNITS_PER_S = 1_000_000
# A text/plain paste of this many units or more becomes a "Pasted text"
# attachment, not composer text (26.1007.30912 bundle, ui-contract.md).
BIG_PASTE = 5000


def insertion(prompt, js):
    """(the composer's text, seconds) after the insert step `js` puts
    `prompt` into an empty composer in plain-text mode."""
    if "execCommand('insertText'" in js:
        lines = prompt.split("\n")
        return prompt, sum(i + len(line) for i, line in
                           enumerate(lines)) / UNITS_PER_S
    piece = re.search(r"Math\.min\(at \+ (\d+), PROMPT\.length\)", js)
    assert "new ClipboardEvent('paste'" in js and piece, \
        "the stand-in does not know this insertion route"
    if "setData('text/plain'" not in js:
        return "", 0.0      # plain-text mode reads only text/plain
    if int(piece.group(1)) >= BIG_PASTE and len(prompt) >= BIG_PASTE:
        return "", 0.0      # an attachment
    # The app's handler: one literal paragraph per line, every space, tab,
    # empty line and U+00A0 kept; CR and CRLF become newlines.
    return (prompt.replace("\r\n", "\n").replace("\r", "\n"),
            len(prompt) / UNITS_PER_S)


class Window:
    """One chat window: an empty new chat until a send opens a conversation.

    `lose` lists how the next send steps lose their answer, one entry per
    click: "clicked" (the click sent), "not clicked", "late" (the click sent,
    but the page shows it only after the registration reads) or "unreadable"
    (the click sent, and the page answers nothing from then on).
    """

    def __init__(self, account):
        self.account = account
        self.conv = None
        self.composer = ""
        self.typed = []              # what the send button sent
        self.evaluations = 0
        self.clicks = 0              # send steps evaluated
        self.lose = []
        self.hidden = False          # a "late" click not shown yet
        self.unreadable = False
        self.cost = 0.0              # seconds the last evaluation took
        self.hang = None             # what the page stops answering at (Socket)
        self.asked = []              # each CDP message's step or method (Socket)
        self.module_resource = MODULE_URL
        self.loaded_scripts = ["app://-/assets/other.js", MODULE_URL, MODULE_URL]
        self.module_reads = []
        self.script_listings = 0
        self.debugger_calls = []
        self.debugger_failures = {}
        self.script_error = None
        self.skip_pauses = False
        self.timed_out = False

    def shown(self):
        return None if self.hidden else self.conv

    def snapshot(self):
        return {"href": (cdp.CONVERSATION_URL + self.shown()) if self.shown()
                else cdp.MAIN_URL, "row": self.row(),
                "state": {k: self.state()[k] for k in ask.NEW_CHAT_STATE}}

    def row(self):
        return ask.CONVERSATION_PREFIX + self.shown() if self.shown() else None

    def state(self):
        prompts = self.account.conversations.get(self.shown())
        turns = len(prompts) if isinstance(prompts, list) else int(bool(prompts))
        return {"app_mode": "chatgpt", "last_turn": f"k{turns}" if turns else None,
                "last_answered": bool(turns), "composer": True, "login": False,
                "temporary": False, "picker": "極高", "effort": "max",
                "user_turns": turns, "assistant_turns": turns,
                "generating": bool(turns and self.account.writing),
                "streaming": 0, "policy": False}

    def cmd(self, method, params=None, *, on_event=None):
        if method.startswith("Debugger."):
            self.debugger_calls.append(method)
            failure = self.debugger_failures.get(method)
            if isinstance(failure, BaseException):
                self.timed_out = isinstance(failure, TimeoutError)
                raise failure
            if failure:
                return {"error": {"message": "stand-in protocol failure"}}
            if method == "Debugger.setSkipAllPauses":
                self.skip_pauses = params["skip"]
            elif method == "Debugger.enable":
                assert self.skip_pauses, "script discovery must not pause the page"
                for url in self.loaded_scripts:
                    on_event({"method": "Debugger.scriptParsed",
                              "params": {"url": url}})
            else:
                assert method == "Debugger.disable"
            return {}
        # Page.navigate to MAIN_URL: the claim's reset of a used window.
        assert method == "Page.navigate"
        url = params["url"]
        assert url == cdp.MAIN_URL or url.startswith(cdp.CONVERSATION_URL)
        self.conv = None if url == cdp.MAIN_URL else url[len(cdp.CONVERSATION_URL):]
        self.previous_document = False
        return {}

    def script_urls(self):
        self.script_listings += 1
        try:
            return cdp.WS.script_urls(self)
        except BaseException as exc:
            self.script_error = exc
            raise

    def evaluate(self, js):
        self.evaluations += 1
        self.cost = 0.0
        if self.unreadable:
            raise cdp.CDPError("the page did not answer")
        if js == "location.href":
            return self.snapshot()["href"]
        if "const issue_module_urls = " in js:
            return [self.module_resource] if self.module_resource else []
        if "const ARGS = " in js and "tap.wrapper" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            self.issue_token = args["token"]
            self.issue_conversation_id = None
            return True
        if "const state = globalThis.__chatgptIssueObserver?.active" in js:
            conv = getattr(self, "issue_conversation_id", None)
            return {"conversation_id": conv, "message_id": "u"} if conv else None
        if "tap?.active?.token" in js:
            return None
        if "send_registered: true" in js:
            return json.dumps(dict(self.snapshot(), send_registered=True))
        self.hidden = False
        if "Request.safeGet" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            self.module_reads.append(args["script_urls"])
            seen = set(args["script_urls"])
            if self.module_resource:
                seen.add(self.module_resource)
            found = sorted(url for url in seen if re.search(args["module"], url))
            if len(found) != 1:
                return json.dumps({"error": "the app request module was found "
                                   f"{len(found)} times, not once",
                                   "request_module_missing": not found})
            return json.dumps(dict(self.account.request(args["route"],
                                                        args["conversation_id"]),
                                   request_module_url=found[0]))
        if js == "globalThis.__chatgptAppPreviousDocument = true":
            self.previous_document = True
            return True
        if js == "globalThis.__chatgptAppPreviousDocument === true":
            return getattr(self, "previous_document", False)
        if "reply_guard: true" in js:
            token = re.search(r'const TOKEN = "(\w+)"', js).group(1)
            conv = re.search(r'CONV = "([^"]+)"', js).group(1)
            key = json.loads(re.search(r'KEY = ("(?:[^"\\]|\\.)*")',
                                       js).group(1))
            anywhere = "ANYWHERE = true" in js
            # Each rendered user turn's data-turn-key is its graph user
            # message id (Account.request: u, u2, u3, ...).
            prompts = self.account.conversations.get(self.shown())
            prompts = prompts if isinstance(prompts, list) else [prompts]
            keys = ["u" if n == 1 else f"u{n}"
                    for n, p in enumerate(prompts, 1) if isinstance(p, str)]
            same = (key in keys if anywhere
                    else bool(keys) and keys[-1] == key)
            self.reply_armed = self.conv == conv and same
            return json.dumps(dict(self.snapshot(), reply_guard=True,
                                   token=token, armed=self.reply_armed,
                                   same=same))
        if "send_guard: true" in js:
            token = re.search(r'const TOKEN = "(\w+)"', js).group(1)
            return json.dumps(dict(self.snapshot(), send_guard=True,
                                   token=token, armed=not self.conv))
        step = re.search(r"\{send_guard_(read|insert|send|abandon): true\}", js)
        if step:
            got = self.step(step.group(1), js)
            return None if got is None else json.dumps(got)
        if "clearTimeout(g.timer)" in js:     # disarm_guard
            return None
        if "last_turn:" in js:
            return json.dumps(self.state())
        if 'aria-current="page"' in js:
            return self.row()
        if "const turns = [...document.querySelectorAll" in js:
            return "2" if self.conv else ""
        raise AssertionError(f"the stand-in window does not know {js[:90]!r}")

    def kind(self, js):
        """Which of the send's evaluations `js` is, as `hang` names them."""
        if "{send_guard_insert: true}" in js:
            return "insert"
        if "{send_guard_send: true}" in js:
            return "click"
        if "send_registered: true" in js:
            return "register"
        if "Request.safeGet" in js:
            return "check"
        if "last_turn:" in js and self.clicks:
            return "reply"
        return None

    def answer(self, msg):
        """The page's answer to one CDP message over a Socket, or None if it
        never comes."""
        self.asked.append(msg["method"])
        if self.hang == "hung":
            return None
        method, params = msg["method"], msg.get("params") or {}
        self.cost = 0.0
        if method == "Runtime.enable":
            return {"id": msg["id"], "result": {}}
        if method == "Page.navigate":
            return {"id": msg["id"], "result": self.cmd(method, params)}
        assert method == "Runtime.evaluate", method
        step = self.kind(params["expression"])
        self.asked[-1] = step or method
        if self.hang and step == self.hang:
            self.hang = "hung"
            return None
        try:
            value = self.evaluate(params["expression"])
        except cdp.CDPError:
            return None
        return {"id": msg["id"], "result": {"result": {"type": "string",
                                                       "value": value}}}

    def step(self, name, js):
        """The insertion takes the step's prompt; the send sends it."""
        marker = f"send_guard_{name}"
        if name == "read":
            return {marker: True, "ok": True, "text": self.composer}
        if name == "insert":
            earlier = json.loads(re.search(r"const EARLIER = (.*);\n", js).group(1))
            if self.composer != earlier:
                return {marker: True, "ok": False, "why": "not empty"}
            # JSON on one line: the prompt's own newlines are escaped.
            prompt = json.loads(re.search(r"const PROMPT = (.*);\n", js).group(1))
            self.composer, self.cost = insertion(prompt, js)
            if self.composer != prompt:
                return {marker: True, "ok": False, "why": "not taken"}
            return {marker: True, "ok": True}
        if name == "abandon":
            # As _js_abandon: only exactly the step's prompt is emptied.
            prompt = json.loads(re.search(r"const PROMPT = (.*);\n", js).group(1))
            if self.composer and self.composer != prompt:
                return {marker: True, "ok": True, "cleared": False,
                        "why": "not the prompt"}
            kept = "" if self.composer else "empty"
            self.composer = ""
            return {marker: True, "ok": True, "cleared": not kept,
                    **({"why": kept} if kept else {})}
        self.clicks += 1
        lost = self.lose.pop(0) if self.lose else None
        if lost != "not clicked":
            self.typed.append(self.composer)
            if self.conv and getattr(self, "reply_armed", False):
                prompts = self.account.conversations[self.conv]
                if isinstance(prompts, str):
                    prompts = [prompts]
                self.account.conversations[self.conv] = prompts + [self.composer]
                self.account.pending_user_timestamp = True
            else:
                self.conv = self.account.create(self.composer)
                self.issue_conversation_id = self.conv
            self.composer = ""
        self.hidden = lost == "late"
        self.unreadable = lost == "unreadable"
        return None if lost else {marker: True, "ok": True, "sent": True}


@pytest.fixture
def world(monkeypatch, tmp_path):
    """The owner's app on OWNER and a managed worker on WORKER, each with one
    window, under a clock that moves only when the send pauses."""
    def unmocked(*args, **kwargs):
        pytest.fail("unmocked network or subprocess call")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", unmocked)
    monkeypatch.setattr(cdp, "_http_open", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    for name, path in (("LOCK_DIR", "locks"), ("CACHE_DIR", "cache"),
                       ("ISSUED_PATH", "state/issued.jsonl"),
                       ("HOMES_DIR", "state/homes")):
        monkeypatch.setattr(ask, name, str(tmp_path / path))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    now = [1000.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ask.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))

    account = Account()
    windows = {OWNER: Window(account), WORKER: Window(account)}
    up = {OWNER, WORKER}
    connected = []
    # The worker is the instance start_managed recorded on its own home: its
    # pid and start time, read by on_home itself.
    pids = {WORKER: 4242}
    monkeypatch.setattr(ask, "instance_pid", lambda port: pids.get(port))
    monkeypatch.setattr(ask, "_start_time", lambda pid: (7, 7) if pid else None)
    os.makedirs(ask.LOCK_DIR)
    with open(ask._home_record(WORKER), "w") as handle:
        json.dump({"pid": 4242, "start": [7, 7],
                   "settings": dict(ask.DESKTOP_SETTINGS)}, handle)

    monkeypatch.setattr(ask, "port_alive", lambda port: port in up)
    monkeypatch.setattr(ask, "chat_targets", lambda port: (
        [{"id": f"W{port}", "url": cdp.MAIN_URL}] if port in up else []))

    def connect(target):
        port = int(target["id"][1:])
        connected.append(port)
        return windows[port]

    monkeypatch.setattr(ask, "connect", connect)

    def issued():
        try:
            with open(ask.ISSUED_PATH, encoding="utf-8") as handle:
                return [json.loads(line)["conversation_id"] for line in handle]
        except FileNotFoundError:
            return []

    return SimpleNamespace(account=account, windows=windows, up=up, pids=pids,
                           connected=connected, issued=issued, now=now)


# --- 4.1 isolation -----------------------------------------------------------


# --- 4.3 unknown is never a mismatch ----------------------------------------


# --- d-ah-20261016-114849: issued at registration; a fetch polls -----------


# --- argv and file input load the same prompt --------------------------------

# Every content shape the real-app e2e sends, and around it whitespace that
# JavaScript's trim removes (BOM, U+3000) and one it keeps (U+0085).
RAW = (" \n\ufeff\u3000## Context\n\nSee [the docs](https://example.com/a) and "
       "`ask.py`.\n\n```\ncode\n```\n- item\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
       "日本語の文。\u0085\u3000\n")


@pytest.fixture(scope="module")
def js_trimmed():
    """RAW as String.prototype.trim leaves it, from node: an oracle
    independent of ask.JS_TRIM. Module scope, so it runs before the world
    fixture forbids subprocesses."""
    node = shutil.which("node")
    assert node, "node is the independent oracle for String.prototype.trim"
    return json.loads(subprocess.run(
        [node, "-e", "process.stdout.write(JSON.stringify("
         "JSON.parse(require('fs').readFileSync(0, 'utf8')).trim()))"],
        input=json.dumps(RAW), capture_output=True, text=True,
        check=True).stdout)


# --- the send over the real CDP client ---------------------------------------

class Socket:
    """A chat window's DevTools socket under the stand-in clock.

    The real cdp.WS talks to it. The window answers each message after the
    seconds its evaluation took (Window.cost), or never once it reaches
    `hang` (a renderer busy for good). A read waits for the answer no longer
    than the timeout cdp.WS set, moving the clock by what it waited, and
    raises TimeoutError as a socket does; a read or write with no timeout
    inside a send fails the test, since nothing would end it.
    """

    def __init__(self, window, now):
        self.window, self.now = window, now
        self.timeout = None
        self.pending = b"HTTP/1.1 101 Switching Protocols\r\n\r\n"
        self.ready = now[0]
        self.upgraded = False
        self.closed = False

    def settimeout(self, timeout):
        self.timeout = timeout

    def _bounded(self):
        assert not self.closed, "a dropped connection is used again"
        if self.timeout is None:
            pytest.fail("a CDP socket call with no deadline inside a send")

    def sendall(self, data):
        self._bounded()
        if not self.upgraded:
            self.upgraded = True
            return
        ln = data[1] & 0x7f
        at = {126: 4, 127: 10}.get(ln, 2)
        mask, body = data[at:at + 4], data[at + 4:]
        key = (mask * (len(body) // 4 + 1))[:len(body)]
        msg = json.loads((int.from_bytes(body, "big") ^ int.from_bytes(
            key, "big")).to_bytes(len(body), "big").decode())
        value = self.window.answer(msg)
        if value is None:                     # never answers
            self.ready = float("inf")
            return
        frame = json.dumps(value).encode()
        n = len(frame)
        head = bytes([0x81, n]) if n < 126 else (
            bytes([0x81, 126]) + n.to_bytes(2, "big") if n < 65536
            else bytes([0x81, 127]) + n.to_bytes(8, "big"))
        self.pending += head + frame
        self.ready = max(self.ready, self.now[0]) + self.window.cost

    def recv(self, n):
        self._bounded()
        wait = self.ready - self.now[0]
        if wait > self.timeout:
            self.now[0] += self.timeout
            raise TimeoutError("timed out")
        self.now[0] += max(wait, 0)
        out, self.pending = self.pending[:n], self.pending[n:]
        return out

    def close(self):
        self.closed = True


@pytest.fixture
def page(world, monkeypatch):
    """`world`, with ask's own connect: every window is reached through a
    real cdp.WS on a Socket."""
    sockets = []
    # This fixture models composer/CDP transport, without the native HTTP RPC service.
    monkeypatch.setattr(ask, "install_http_gate", lambda ws, url: None)

    def create_connection(address, timeout=None):
        assert address[1] in world.up
        sockets.append(Socket(world.windows[address[1]], world.now))
        return sockets[-1]

    monkeypatch.setattr(cdp.socket, "create_connection", create_connection)
    monkeypatch.setattr(ask, "chat_targets", lambda port: [
        {"id": f"W{port}", "url": cdp.MAIN_URL,
         "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/W{port}"}
    ] if port in world.up else [])

    def connect(target):
        world.connected.append(int(target["id"][1:]))
        return REAL_CONNECT(target)

    monkeypatch.setattr(ask, "connect", connect)
    world.sockets = sockets
    return world


def big_prompt():
    """A prompt shaped like the owner's 1,200,129-byte indented file of
    2026-10-13 (about 24,000 two-line blocks, 51,070 lines), with leading
    and doubled spaces, a literal U+00A0 and blank lines in every block."""
    blocks = [f"    item{i:05d}:  value {i}\n        note  {i}  ends\n"
              + ("\n" if i % 8 == 0 else "") for i in range(24000)]
    return "Read this file.\n\n" + "".join(blocks) + "Done."


STAGE = re.compile(r"^chatgpt-app: stage (\w+) (\d+\.\d) s$", re.M)


# --- d-ah-20261013-210432, superseded by d-ah-20261019-215321 / t-ah-20261013-210903: same-conversation reply ---


def start_conversation(world, capsys):
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    return "c-0001"


def expiring_reply_guard(win, monkeypatch, on_expiry=None):
    evaluate, step = win.evaluate, win.step
    seen = {"token": None, "expired": set()}
    def timed(js):
        if "reply_guard: true" in js:
            seen["token"] = re.search(r'const TOKEN = "(\w+)"', js).group(1)
        return evaluate(js)
    def guarded(name, js):
        token = re.search(r'g\.token !== "(\w+)"', js).group(1)
        if token in seen["expired"]:
            return {f"send_guard_{name}": True, "ok": False, "why": "gone"}
        got = step(name, js)
        if name == "insert":
            seen["expired"].add(seen["token"])
            if on_expiry:
                on_expiry()
        return got
    monkeypatch.setattr(win, "evaluate", timed)
    monkeypatch.setattr(win, "step", guarded)


def _reply_mark(conv):
    try:
        with open(ask.replied_file(conv), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def test_a_window_showing_only_chatgpt_work_is_refused_without_waiting(monkeypatch):
    """f-ah-20261023-122153, f-ah-20261023-142406: a managed instance whose
    app finds Chat unavailable shows only ChatGPT Work and never a model
    picker. The claim read it as a closed window's leftover page and waited
    out its whole budget (901.4 s, 902.9 s). It is refused by name instead,
    with nothing sent and no wait."""
    work_only = {"app_mode": "work_only", "composer": True, "picker": None,
                 "login": False, "policy": False, "user_turns": 0,
                 "assistant_turns": 0, "generating": False}

    class Lock:
        def __init__(self, port, name):
            pass

        def acquire(self, block=False):
            return True

        def release(self):
            pass

    def no_wait(seconds):
        raise AssertionError("the claim waited for a window that cannot change")

    monkeypatch.setattr(ask, "WindowLock", Lock)
    monkeypatch.setattr(ask, "worker_ports", lambda inspection=False: [WORKER])
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [WORKER])
    monkeypatch.setattr(ask, "_takeable", lambda port, inspection=False: True)
    monkeypatch.setattr(ask, "chat_targets", lambda port: [{"id": "E5790406" + "0" * 24}])
    monkeypatch.setattr(ask, "_clicked_since", lambda *a, **k: False)
    monkeypatch.setattr(ask, "connect", lambda target: object())
    monkeypatch.setattr(ask, "read_state", lambda ws: dict(work_only))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap of 1"))
    monkeypatch.setattr(ask, "_restart_pending", lambda port: None)
    monkeypatch.setattr(ask, "port_alive", lambda port=None: True)
    monkeypatch.setattr(ask, "late", lambda: False)
    monkeypatch.setattr(ask, "pause", no_wait)
    claimed, reason, _ = ask.claim(wait=900)
    assert claimed is None
    assert "ChatGPT Work" in reason and "nothing was sent" in reason
    assert "leftover page" not in reason
    assert ask.claim.wrong_mode == (WORKER, True)
    assert ask.classify_ui_failure({"wrong_mode": ask.claim.wrong_mode}, "claim") == (1, "mode")


def test_a_hidden_stop_button_and_a_bubble_outside_every_turn_do_not_hold_a_send_open():
    # f-ah-20261026-022907 (app 26.1021): after a one-word answer the page
    # kept a stop button with no layout and a user bubble outside every turn, so
    # the state read two user turns and generating, and the send ended exit 11.
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed; it runs the page-state JavaScript")
    program = r"""
      const sel = %s, none = () => null;
      const el = (attrs, rects, extra) => Object.assign({
        getAttribute: a => attrs[a] === undefined ? null : attrs[a],
        getClientRects: () => ({length: rects}), offsetParent: rects ? {} : null,
        innerText: '', textContent: '', querySelector: none}, extra || {});
      const answer = el({}, 1);
      const turn = el({'data-turn-key': 'turn-1'}, 1,
        {querySelector: s => s === sel.assistant ? answer : null});
      const inside = el({}, 1), outside = el({}, 0);
      const stop = el({'aria-label': '停止'}, 0);
      const table = {'button': [stop], 'a,button': [stop], [sel.turn]: [turn],
        [sel.user]: [inside, outside], [sel.turn + ' ' + sel.user]: [inside]};
      global.document = {querySelectorAll: s => table[s] || [],
        querySelector: s => s === sel.composer ? el({}, 1) : null,
        body: {innerText: ''}};
      console.log(eval(%s));
    """ % (json.dumps({"assistant": ask.ASSISTANT_BLOCK, "turn": ask.TURN,
                       "user": ask.USER_TURN, "composer": ask.COMPOSER}),
           json.dumps(ask._js_state()))
    done = subprocess.run([node, "-e", program], check=True, capture_output=True, text=True)
    state = json.loads(done.stdout)
    assert (state["user_turns"], state["assistant_turns"], state["generating"]) == (1, 1, False)


@pytest.mark.parametrize("command", ["send", "fetch"])
def test_a_tool_call_left_in_progress_before_a_finished_answer_settles(
        world, capsys, monkeypatch, command):
    # Finding f-ah-20261029-191323: a reply that ends in a finished
    # final answer can keep an earlier tool call (content type code, sent to
    # a tool, not to all) in_progress on the selected branch. The answer is
    # finished, so the send settles and a fetch returns it; the tool call is
    # not part of any turn's text.
    request = world.account.request
    def tool_call_left_open(route, conv):
        got = request(route, conv)
        if route == ask.GRAPH_ROUTE:
            mapping = got["body"]["mapping"]
            call = json.loads(json.dumps(mapping["a"]))
            call.update(id="t", parent="u", children=["a"])
            call["message"].update(
                id="t", status="in_progress", end_turn=None, channel=None,
                recipient="q7dr546",
                content={"content_type": "code", "text": "x"})
            mapping["t"] = call
            mapping["u"]["children"] = ["t"]
            mapping["a"]["parent"] = "t"
        return got
    monkeypatch.setattr(world.account, "request", tool_call_left_open)
    monkeypatch.setattr(sys, "argv", ["ask.py", PROMPT])
    assert ask.run() == 0
    assert capsys.readouterr().out == "c-0001\n"
    if command == "fetch":
        monkeypatch.setattr(sys, "argv", ["ask.py", "fetch", "c-0001"])
        assert ask.run() == 0
        got = json.loads(capsys.readouterr().out)
        assert [t["assistant"] for t in got["turns"]] == ["2"]
