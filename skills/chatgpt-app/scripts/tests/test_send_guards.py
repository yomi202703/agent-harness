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

def test_an_unpinned_send_runs_only_on_the_managed_instance(world, capsys):
    assert ask.main([PROMPT]) == 0
    assert world.connected == [WORKER], "only the managed window is attached"
    assert world.windows[OWNER].evaluations == 0, "the owner's app is not read"
    assert world.windows[WORKER].typed == [PROMPT]
    assert capsys.readouterr().out == "c-0001\n"
    assert world.issued() == ["c-0001"]


@pytest.mark.parametrize("worker", ["off its home", "down"])
def test_a_send_with_no_identified_managed_instance_stops(world, capsys, worker):
    if worker == "down":
        world.up.discard(WORKER)
    else:
        world.pids[WORKER] = 4343      # a process the record does not name
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 1 and captured.out == "", captured.err
    assert world.account.made == 0 and world.issued() == []
    assert world.connected == [], "no window of any instance is attached"
    assert world.windows[OWNER].evaluations == 0, "the owner's app is not read"


# --- 4.3 unknown is never a mismatch ----------------------------------------

@pytest.mark.parametrize("module_resource", [MODULE_URL, None],
                         ids=["resource", "parsed scripts"])
def test_reads_failing_until_the_deadline_are_unknown_not_a_mismatch(
        world, capsys, module_resource):
    # The 2026-10-13 defect: the check's conversation reads answered HTTP 429
    # after the prompt was sent, and the send reported a stored mismatch
    # (exit 9). The outcome is unknown: the deadline's exit 5, saying the
    # prompt was sent, and never sent again.
    world.account.read_failure = {
        "error": "the app request failed: Error (HTTP 429)", "status": 429,
        "retry_after": 0}
    window = world.windows[WORKER]
    window.module_resource = module_resource
    rc = ask.main(["--timeout", "120", PROMPT])
    captured = capsys.readouterr()
    assert rc == 5, f"exit {rc}, not the unknown outcome's 5: {captured.err}"
    assert "the prompt was sent" in captured.err
    assert captured.out == "" and world.issued() == []
    assert world.windows[WORKER].typed == [PROMPT], "sent once, never again"
    assert window.script_listings == int(module_resource is None)
    assert window._request_module_url == MODULE_URL, "cached across read retries"


@pytest.mark.parametrize("lose,rc,typed,clicks", [
    (["clicked"], 0, 1, 1),
    (["unreadable"], 5, 1, 1),
], ids=["turn appears", "page unreadable"])
def test_a_lost_click_answer_is_settled_by_the_page(
        world, capsys, lose, rc, typed, clicks):
    # d-ah-20261015-133924 (a): a lost click answer, or a retry refused after
    # a first click that did not register, returned 9 at once without
    # looking whether the prompt reached the conversation.
    window = world.windows[WORKER]
    window.lose = list(lose)
    got = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert got == rc, f"exit {got}, not {rc}: {captured.err}"
    assert window.typed == [PROMPT] * typed and window.clicks == clicks
    if rc == 0:
        assert captured.out == "c-0001\n" and world.issued() == ["c-0001"]
        return
    assert captured.out == "" and world.issued() == []
    if rc == 5:
        assert "the prompt may have been sent" in captured.err


def test_a_stored_prompt_that_differs_is_a_mismatch(world, capsys, monkeypatch):
    real_create = world.account.create
    monkeypatch.setattr(world.account, "create",
                        lambda prompt: real_create(prompt + " (edited)"))
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 9, captured.err
    assert "its first is not the prompt this send typed" in captured.err
    assert captured.out == "" and world.issued() == []
    assert world.windows[WORKER].typed == [PROMPT]


# --- d-ah-20261016-114849: issued at registration; a fetch polls -----------

def test_a_send_issues_its_id_at_registration_before_the_reply_settles(
        world, capsys, monkeypatch):
    # The 2026-10-16 send: the reply was still being written when the
    # deadline passed, so the conversation was left unissued (exit 5) and no
    # fetch could read it. Now the id is recorded and on stdout once the
    # stored first prompt equals the typed one, before the reply is waited
    # for; a reply still written at the deadline is unsettled (11), never a
    # mismatch, and the prompt is never sent again.
    world.account.writing = 10 ** 9          # the reply never finishes
    at_reply = []
    real_poll = ask.poll_reply

    def poll_reply(*args, **kwargs):
        at_reply.append((world.issued(), capsys.readouterr().out))
        return real_poll(*args, **kwargs)

    monkeypatch.setattr(ask, "poll_reply", poll_reply)
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "120", PROMPT])
    rc = ask.run()
    captured = capsys.readouterr()
    assert at_reply == [(["c-0001"], "c-0001\n")], \
        "issued and printed before the reply was waited for"
    assert rc == 11, f"exit {rc}, not the unsettled outcome's 11: {captured.err}"
    assert captured.out == "", "the id is printed once, the reply never"
    assert world.issued() == ["c-0001"]
    assert world.windows[WORKER].typed == [PROMPT], "sent once, never again"
    next_line = captured.err.splitlines()[-1]
    assert "ask.py fetch c-0001" in next_line and "never resend" in next_line


@pytest.mark.parametrize("writing,rc", [(3, 0), (10 ** 9, 11)],
                         ids=["settles while polled", "still written"])
@pytest.mark.parametrize("lookup", ["resource", "scripts", "missing", "ambiguous",
                                  "enable error", "closed socket", "two failures",
                                  "disable error", "skip error", "timeout"])
def test_a_fetch_polls_and_reports_an_unsettled_reply_never_9_never_a_reply(
        world, capsys, monkeypatch, writing, rc, lookup):
    # An issued conversation whose reply is still being written: the fetch
    # asks again, paced, until two reads agree and the reply is finished
    # (exit 0, the conversation) or its --timeout passes (exit 11, nothing
    # on stdout, a NEXT line to fetch again later).
    monkeypatch.setattr(ask, "quit_if_free", lambda port: None)
    conv = world.account.create(PROMPT)
    os.makedirs(os.path.dirname(ask.ISSUED_PATH), exist_ok=True)
    with open(ask.ISSUED_PATH, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"conversation_id": conv}) + "\n")
    world.account.writing = writing
    window = world.windows[WORKER]
    window.module_resource = MODULE_URL if lookup == "resource" else None
    primary = ConnectionError("original closed socket")
    if lookup == "missing":
        window.loaded_scripts = []
    elif lookup == "ambiguous":
        window.loaded_scripts.append("app://-/assets/chatgpt-request-second.js")
    elif lookup == "enable error":
        window.debugger_failures["Debugger.enable"] = "protocol error"
    elif lookup in ("closed socket", "two failures"):
        window.debugger_failures["Debugger.enable"] = primary
        if lookup == "two failures":
            window.debugger_failures["Debugger.disable"] = OSError("cleanup failure")
    elif lookup == "disable error":
        window.debugger_failures["Debugger.disable"] = "protocol error"
    elif lookup == "skip error":
        window.debugger_failures["Debugger.setSkipAllPauses"] = "protocol error"
    elif lookup == "timeout":
        window.debugger_failures["Debugger.enable"] = TimeoutError("listing timed out")
    start = world.now[0]
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "300", "fetch", conv])
    got = ask.run()
    captured = capsys.readouterr()
    if lookup == "timeout":
        # The fetch's deadline met inside discovery is still unsettled (11).
        assert got == 11 and captured.out == "", captured.err
        assert world.account.reads == 0
        assert "Debugger.disable" not in window.debugger_calls
        assert not hasattr(window, "_request_module_url")
        return
    if lookup not in ("resource", "scripts"):
        assert got == 1 and captured.out == "", captured.err
        assert "the app request module" in captured.err and "NEXT:" in captured.err
        assert world.account.reads == 0
        assert world.now[0] == start, "lookup errors are not retried as HTTP failures"
        assert not hasattr(window, "_request_module_url"), "no ambiguous or failed cache"
        if lookup in ("closed socket", "two failures"):
            assert window.script_error is primary, "cleanup preserves the original error"
            assert "ConnectionError" in captured.err
        elif lookup == "enable error":
            assert isinstance(window.script_error, cdp.CDPError)
            assert "Debugger.enable" in str(window.script_error)
        elif lookup == "skip error":
            assert "Debugger.disable" not in window.debugger_calls
        return
    assert got == rc, f"exit {got}, not {rc}: {captured.err}"
    assert window.script_listings == int(lookup == "scripts")
    assert window._request_module_url == MODULE_URL
    assert window.module_reads[1:] == [[MODULE_URL]] * (len(window.module_reads) - 1)
    assert world.account.reads > 3, "the fetch asked more than once"
    assert world.now[0] - start <= 300 + ask.FETCH_EVERY_S
    if rc == 0:
        out = json.loads(captured.out)
        assert out["settled"] is True and out["turns"][0]["assistant"] == "2"
        return
    assert captured.out == "", "an unsettled reply is never printed"
    # t-ah-20261025-160258: nonzero outcomes include ERROR and actionable NEXT,
    # while an unsettled snapshot still prints nothing and remains exit 11.
    assert "unsettled" in captured.err and "ERROR: issued response not proven settled" in captured.err
    next_line = captured.err.splitlines()[-1]
    assert next_line.startswith("NEXT: ") and f"ask.py fetch {conv}" in next_line
    assert world.now[0] - start >= 300 - ask.FETCH_EVERY_S, "polled to its timeout"


def test_show_failure_after_issue_keeps_the_id_and_exit_zero(
        world, capsys, monkeypatch):
    # The original viewer failure was sys.exit(1) in wait_signed_in
    # (d-ah-20261014-183707). No real viewer is opened here.
    before_show = []

    def failing_show(conv):
        assert world.issued() == [conv], "the send issued its id before show"
        before_show.append(capsys.readouterr().out)
        raise SystemExit(1)

    monkeypatch.setattr(ask, "show", failing_show)
    monkeypatch.setattr(sys, "argv", ["ask.py", "--show", PROMPT])
    rc = ask.run()
    captured = capsys.readouterr()
    assert rc == 0, f"issued send returned {rc}; stdout={before_show + [captured.out]!r}"
    assert before_show == ["c-0001\n"]
    assert captured.out == "", "the issued id is printed exactly once, before show"
    assert "ERROR: could not show:" in captured.err
    assert "NEXT:" in captured.err and "show" in captured.err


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


def test_argv_file_and_stdin_send_the_same_trimmed_prompt(
        js_trimmed, world, capsys, monkeypatch, tmp_path):
    path = tmp_path / "prompt.txt"
    path.write_bytes(RAW.encode("utf-8"))
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(
        buffer=io.BytesIO(RAW.encode("utf-8"))))
    for argv in ([RAW], ["--prompt-file", str(path)], ["--prompt-file", "-"]):
        assert ask.main(argv) == 0, capsys.readouterr().err
    assert world.windows[WORKER].typed == [js_trimmed] * 3
    assert len(world.issued()) == 3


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


def test_a_large_prompt_is_pasted_whole_within_the_timeout(page, capsys, tmp_path):
    # t-ah-20261013-181921: the owner's two sends of a 1,200,129-byte file
    # never returned (2026-10-13); one execCommand('insertText') with the
    # whole prompt runs Chromium's insertion line by line on a growing
    # document. The insertion is a paste the composer parses once.
    prompt = big_prompt()
    assert len(prompt.encode()) > 1_100_000 and prompt.count("\n") > 50_000
    path = tmp_path / "big.txt"
    path.write_text(prompt, encoding="utf-8")
    start = page.now[0]
    rc = ask.main(["--timeout", "600", "--prompt-file", str(path)])
    captured = capsys.readouterr()
    assert rc == 0, f"exit {rc}: {captured.err[-600:]}"
    assert page.windows[WORKER].typed == [prompt], "the composer took it exactly"
    assert page.account.conversations["c-0001"] == prompt
    assert captured.out == "c-0001\n"
    stages = dict(STAGE.findall(captured.err))
    assert {"claim", "insert", "click", "register", "reply"} <= set(stages), \
        captured.err
    assert float(stages["insert"]) < 5, stages
    assert page.now[0] - start < 600
    assert "item00001" not in captured.err and "Read this file" not in captured.err, \
        "stderr carries no prompt text"


@pytest.mark.parametrize("hang,stage,what,clicks", [
    ("insert", "insert", "the composer may hold the prompt", 0),
    ("click", "click", "the click may have sent the prompt", 1),
    ("reply", "reply", "the prompt was sent and its id issued", 1),
])
def test_a_page_that_stops_answering_ends_the_send_at_the_timeout(
        page, capsys, hang, stage, what, clicks):
    # t-ah-20261013-181921: --timeout clocked only the reply's poll and a
    # CDP call had no deadline, so one evaluation could block a send for
    # ever. At --timeout the send exits 5 naming the stage, with a NEXT
    # line; the connection is dropped and nothing more is asked of the
    # page, and a click whose answer was cut off is never repeated. Past
    # the issuance (d-ah-20261016-114849) the id is already printed, and the
    # deadline leaves the reply unsettled (exit 11).
    window = page.windows[WORKER]
    window.hang = hang
    start = page.now[0]
    rc = ask.main(["--timeout", "60", PROMPT])
    captured = capsys.readouterr()
    assert rc == (11 if hang == "reply" else 5), f"exit {rc}: {captured.err}"
    assert f"TIMEOUT after 60s, in the send's {stage} stage" in captured.err, \
        captured.err
    assert what in captured.err, captured.err
    assert window.hang == "hung", "the page stopped answering where asked"
    assert window.asked[-1] == hang, f"nothing asked after the hang: {window.asked}"
    assert page.now[0] - start <= 60, "the send ended by its deadline"
    assert window.asked.count("click") == clicks, "a cut-off click is never repeated"
    assert all(s.closed for s in page.sockets if s.window is window
               and s.ready == float("inf")), "the connection is dropped"
    issued = ["c-0001"] if hang == "reply" else []
    assert captured.out == "".join(c + "\n" for c in issued)
    assert page.issued() == issued


# --- d-ah-20261013-210432, superseded by d-ah-20261019-215321 / t-ah-20261013-210903: same-conversation reply ---


def start_conversation(world, capsys):
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    return "c-0001"


def test_a_reply_while_another_reply_runs_names_that_reply(world, capsys):
    # Finding 19:5: the conversation's reply lock held exited 6 with the
    # generic NEXT for busy windows, which says nothing of the other reply.
    import client
    conv = start_conversation(world, capsys)
    held = ask.WindowLock("reply", ask.prompt_digest(conv))
    assert held.acquire()
    try:
        assert ask.main(["reply", conv, "More context."]) == 6
    finally:
        held.release()
    captured = capsys.readouterr()
    assert captured.out == "" and "nothing sent" in captured.err
    assert world.windows[WORKER].typed == [PROMPT]
    assert "another reply" in client.EXIT_MEANING[6]


def test_a_reply_without_a_saved_snapshot_continues(world, capsys):
    conv = start_conversation(world, capsys)
    os.remove(ask.history_file(conv))
    # Owner turns need no fetch before the next automated reply.
    world.account.conversations[conv] = [PROMPT, "the owner's follow-up"]
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.conversations[conv] == [
        PROMPT, "the owner's follow-up", "More context."]


def test_a_reply_continues_the_issued_conversation_exactly(
        world, capsys, tmp_path, monkeypatch):
    import client
    monkeypatch.setattr(ask, "read_model", lambda ws: "test model")
    conv = start_conversation(world, capsys)
    before = ask.issued_record(conv)["history"]
    prompt = "## More material\n\n  `a_b` and [docs](https://example.com/a_b)\n\n日本語   spaces."
    command = client.reply_command(conv, " \n﻿　" + prompt + "　\n",
                                   tmp_path / "reply-meta.json", 60, effort="keep")
    assert ask.main(command[2:]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.made == 1
    assert world.windows[WORKER].typed == [PROMPT, prompt]
    assert world.windows[OWNER].typed == []
    assert world.issued() == [conv]
    assert ask.issued_record(conv)["history"][:len(before)] == before
    assert json.loads((tmp_path / "reply-meta.json").read_text())["settled"] is True
    # Both fetching routes retain every turn, and a second reply uses the
    # latest saved branch rather than the original first turn.
    for args in (["fetch", conv], ["read", "--all", conv]):
        assert ask.main(args + ["--port", str(WORKER)]) == 0
        output = capsys.readouterr().out
        if args[0] == "fetch":
            got = json.loads(output)
            assert [turn["user"] for turn in got["turns"]] == [PROMPT, prompt]
            assert got["settled"] is True
        else:
            assert prompt in output
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.conversations[conv] == [PROMPT, prompt, "One more definition."]


def test_a_reply_refuses_a_foreign_id_before_touching_the_app(world, capsys):
    assert ask.main(["reply", "foreign", "More context."]) == 10
    assert not world.connected
    assert not world.windows[WORKER].typed
    # The NEXT names the issued-id move first, not only the one for a
    # prompt beginning with the word reply (finding 21:4).
    captured = capsys.readouterr()
    assert captured.out == ""


@pytest.mark.parametrize("change", ["prompt", "answer", "metadata"])
def test_a_reply_accepts_changed_earlier_turns(world, capsys, monkeypatch, change):
    conv = start_conversation(world, capsys)
    request = world.account.request
    def changed(route, requested):
        got = request(route, requested)
        if route == ask.GRAPH_ROUTE:
            mapping = got["body"]["mapping"]
            if change == "prompt":
                mapping["u"]["message"]["content"]["parts"] = ["edited"]
            elif change == "answer":
                # Even an unfinished preceding assistant message is not this reply's check.
                mapping["a"]["message"]["status"] = "in_progress"
            else:
                mapping["a"]["message"]["metadata"]["citations"] = ["added"]
        return got
    monkeypatch.setattr(world.account, "request", changed)
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.windows[WORKER].typed == [PROMPT, "More context."]
    assert world.windows[WORKER].clicks == 2


def test_a_reply_refuses_a_composer_that_does_not_take_the_text(
        world, capsys, monkeypatch):
    conv = start_conversation(world, capsys)
    monkeypatch.setattr(sys.modules[__name__], "insertion", lambda *args: ("", 0))
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "NEXT:" in captured.err
    assert world.windows[WORKER].typed == [PROMPT]
    assert world.windows[WORKER].clicks == 1


@pytest.mark.parametrize("when", ["arm", "click"])
def test_a_reply_refuses_a_conversation_change(world, capsys, monkeypatch, when):
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    if when == "arm":
        evaluate = win.evaluate
        def moved(js):
            if "reply_guard: true" in js:
                win.conv = world.account.create("Unrelated conversation.")
            return evaluate(js)
        monkeypatch.setattr(win, "evaluate", moved)
    else:
        step = win.step
        def moved(name, js):
            got = step(name, js)
            if name == ("insert" if when == "insert" else "send"):
                win.conv = world.account.create("Unrelated conversation.")
            return got
        monkeypatch.setattr(win, "step", moved)
    # Before the click a window on another conversation is not ready (8,
    # nothing sent); after it the graph was not read, so the outcome is
    # unknown (5), never a proven mismatch (9).
    assert ask.main(["reply", conv, "More context."]) == (5 if when == "click" else 8)
    assert capsys.readouterr().out == ""
    assert win.clicks == (2 if when == "click" else 1)
    assert win.typed == ([PROMPT, "More context."] if when == "click" else [PROMPT])


@pytest.mark.parametrize("lost,expected", [("clicked", 0), ("not clicked", 5),
                                           ("unreadable", 5)])
def test_a_reply_never_reclicks_an_unknown_outcome(world, capsys, monkeypatch,
                                                 lost, expected):
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    win.lose = [lost]
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "30", "reply", conv,
                                     "More context."])
    assert ask.run() == expected
    captured = capsys.readouterr()
    assert captured.out == (conv + "\n" if expected == 0 else "")
    assert win.clicks == 2  # the initial send and one possible reply click
    assert len(win.typed) == (1 if lost == "not clicked" else 2)
    if expected:
        assert "NEXT:" in captured.err and "inspect the attempt" in captured.err


def test_a_reply_issues_before_its_answer_settles_and_fetch_finishes_it(
        world, capsys, monkeypatch):
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def writing(name, js):
        got = step(name, js)
        if name == "send":
            world.account.writing = 1000
        return got
    monkeypatch.setattr(win, "step", writing)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    history = ask.issued_record(conv)["history"]
    assert history[-1]["message"]["content_sha256"] == ask.prompt_digest(
        json.dumps({"content_type": "text", "parts": ["More context."]},
                   sort_keys=True, ensure_ascii=False))
    world.account.writing = 0
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    got = json.loads(capsys.readouterr().out)
    assert len(got["turns"]) == 2 and got["settled"] is True
    assert ask.issued_record(conv)["history"][-1]["id"] == "a2"


def test_an_older_issued_conversation_gets_its_history_from_fetch(world, capsys):
    conv = world.account.create(PROMPT)
    os.makedirs(os.path.dirname(ask.ISSUED_PATH), exist_ok=True)
    with open(ask.ISSUED_PATH, "w") as handle:
        handle.write(json.dumps({"conversation_id": conv}) + "\n")
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.conversations[conv] == [PROMPT, "More context."]


@pytest.mark.parametrize("route", ["fetch"])
def test_a_fetch_refuses_changed_earlier_turns_without_a_retry(
        world, capsys, monkeypatch, route):
    conv = start_conversation(world, capsys)
    assert ask.main(["reply", conv, "More context."]) == 0
    capsys.readouterr()
    request = world.account.request

    def changed(route_name, requested):
        got = request(route_name, requested)
        if route_name == ask.GRAPH_ROUTE:
            got["body"]["mapping"]["u"]["message"]["content"]["parts"] = ["edited"]
        return got

    monkeypatch.setattr(world.account, "request", changed)
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    assert ask.main(args + ["--port", str(WORKER)]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "earlier turns changed" in captured.err


@pytest.mark.parametrize("route", ["fetch"])
def test_a_fetch_of_a_conversation_never_replied_to_returns_owner_edits(
        world, capsys, monkeypatch, route):
    # Before any reply, an owner's edit in a shown conversation is returned
    # as before (reference/owner-view.md); its saved proof is kept, so a
    # later reply continues the conversation as it is now.
    conv = start_conversation(world, capsys)
    saved = ask.issued_record(conv)["history"]
    world.account.conversations[conv] = "edited by the owner"
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    assert ask.main(args + ["--port", str(WORKER)]) == 0
    assert "edited by the owner" in capsys.readouterr().out
    assert ask.issued_record(conv)["history"] == saved
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.windows[WORKER].typed == [PROMPT, "More context."]


@pytest.mark.parametrize("route", ["fetch"])
def test_a_fetch_returns_owner_edits_to_their_own_follow_up(
        world, capsys, route):
    # The owner typed a follow-up and a fetch saved it, so two user turns are
    # saved, but no reply continued the conversation: an owner's later edit
    # is returned as before (reference/owner-view.md), never refused.
    conv = start_conversation(world, capsys)
    world.account.conversations[conv] = [PROMPT, "the owner's follow-up"]
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    assert ask.main(args + ["--port", str(WORKER)]) == 0
    capsys.readouterr()
    world.account.conversations[conv] = [PROMPT, "the owner's edited follow-up"]
    assert ask.main(args + ["--port", str(WORKER)]) == 0
    assert "the owner's edited follow-up" in capsys.readouterr().out
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.windows[WORKER].typed == [PROMPT, "More context."]


@pytest.mark.parametrize("change", ["earlier-before-click", "earlier-after-click",
                                    "stored-reply"])
def test_a_reply_checks_only_its_exact_storage_at_the_send(
        world, capsys, monkeypatch, change):
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def changed(name, js):
        got = step(name, js)
        if name == "insert" and change == "earlier-before-click":
            world.account.conversations[conv] = "edited earlier prompt"
        if name == "send" and change != "earlier-before-click":
            prompts = world.account.conversations[conv]
            prompts[0 if change == "earlier-after-click" else 1] = "stored different text"
        return got
    monkeypatch.setattr(win, "step", changed)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == (9 if change == "stored-reply" else 0)
    captured = capsys.readouterr()
    assert captured.out == ("" if change == "stored-reply" else conv + "\n")
    assert win.clicks == 2
    if change == "stored-reply":
        assert "NEXT:" in captured.err
        assert ask.issued_record(conv)["history"][-1]["id"] == "a"


@pytest.mark.parametrize("case,ready", [("selected-row", True), ("no-row", True),
    ("foreign-row", False), ("foreign-route", False),
    ("no-row-foreign-turn", False), ("rendered-text-differs", True),
    ("take-back-gained", True), ("take-back-foreign", False)])
def test_the_reply_document_guard_checks_its_actual_javascript(monkeypatch, case, ready):
    # Evaluate the arming JavaScript itself with a supplied page snapshot.
    # The app may render a conversation without a highlighted sidebar row
    # after Page.navigate (live continuation probe, 2026-10-16), and the
    # route can be stale after in-app navigation, so the last rendered user
    # turn must carry the saved proof's last user message id (finding 24:2).
    # The rendered bubble's text is not compared: live, it drops markdown's
    # backquotes and fences and collapses a long prompt (findings 28:2-28:4).
    # node runs the arming JavaScript; without it the guard cannot run, and
    # the skip names that dependency (finding 39:4).
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed; it runs the arming JavaScript")
    conv = "issued-conversation"
    saved = "d9be5fb5-1ac6-46b0-b066-cbf651bc17c2"
    # (data-turn-key, holds a user bubble, the bubble's text)
    turns = [["53f2ceb5-27a4-4fec-90a5-8f1e01550234", True, "first"],
             [saved, True, "The issued last prompt."]]
    if case.endswith("foreign-turn"):
        turns[-1][0] = "another-conversations-user-id"
    elif case == "no-turn":
        turns = []
    elif case == "rendered-text-differs":
        turns[-1][2] = "The function step_1 in a nested name ...展開"
    elif case == "assistant-turn-last":
        # A keyed element with no user bubble is not a user turn.
        turns.append(["an-assistant-id", False, "OK"])
    elif case == "take-back-gained":
        turns.append(["the-owners-follow-up-id", True, "the owner's follow-up"])
    elif case == "take-back-foreign":
        turns = [["another-conversations-user-id", True, "x"]]
    seen = {"href": ask.CONVERSATION_URL + conv,
            "row": ask.CONVERSATION_PREFIX + conv,
            "state": {"composer": True, "generating": False,
                      "temporary": False, "last_turn": "earlier-turn"}}
    if case in ("no-row", "no-row-foreign-turn"):
        seen["row"] = None
    elif case == "foreign-row":
        seen["row"] = ask.CONVERSATION_PREFIX + "foreign"
    elif case == "foreign-route":
        seen["href"] = ask.CONVERSATION_URL + "foreign"
    elif case == "generating":
        seen["state"]["generating"] = True
    elif case == "missing-composer":
        del seen["state"]["composer"]
    monkeypatch.setattr(ask, "_js_snapshot", lambda: "(() => JSON.stringify(" +
                        json.dumps(seen) + "))")
    class ScriptPage:
        def evaluate(self, js):
            program = ("global.window = global; const TURNS = "
                + json.dumps(turns) + "; global.document = "
                "{querySelectorAll: s => s === " + json.dumps(ask.TURN)
                + " ? TURNS.map(([k, user, text]) => ({"
                "getAttribute: a => a === 'data-turn-key' ? k : null, "
                "querySelector: q => user && q === " + json.dumps(ask.USER_TURN)
                + " ? {textContent: text} : null})) : []}; "
                "const result = eval(" + json.dumps(js)
                + "); console.log(JSON.stringify(result)); "
                "if (window.__chatgptAppSendGuard) "
                "clearTimeout(window.__chatgptAppSendGuard.timer);")
            done = subprocess.run([node, "-e", program], check=True,
                                  capture_output=True, text=True)
            return json.loads(done.stdout)
    token, why = ask.arm_reply_guard(ScriptPage(), conv, saved,
                                     anywhere=case.startswith("take-back"))
    assert bool(token) is ready
    assert (why is None) is ready
    if case.endswith("foreign-turn") or case in ("no-turn", "take-back-foreign"):
        assert why == ask.REPLY_TURN_NOT_ISSUED


def test_a_reply_accepts_an_earlier_edit_while_its_answer_settles(
        world, capsys, monkeypatch):
    conv = start_conversation(world, capsys)
    poll = ask.poll_reply
    def changed(*args, **kwargs):
        world.account.conversations[conv][0] = "edited after registration"
        return poll(*args, **kwargs)
    monkeypatch.setattr(ask, "poll_reply", changed)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 0
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "earlier turns changed" not in captured.err
    assert world.windows[WORKER].clicks == 2


@pytest.mark.parametrize("route", ["fetch"])
@pytest.mark.parametrize("continued", [True, False])
def test_a_fetch_refuses_an_unreadable_saved_history(
        world, capsys, monkeypatch, route, continued):
    # Only a conversation a reply may have continued is held back: before any
    # reply, a fetch returns it as it stands (finding 16:8). An unreadable
    # proof is a local fault, never a refusal (exit 9) of a changed
    # conversation (finding 34:2).
    conv = start_conversation(world, capsys)
    if continued:
        open(ask.replied_file(conv), "a").close()
    with open(ask.history_file(conv), "w", encoding="utf-8") as handle:
        handle.write("{not json")
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    monkeypatch.setattr(sys, "argv", ["ask.py"] + args + ["--port", str(WORKER)])
    assert ask.run() == (1 if continued else 0)
    captured = capsys.readouterr()
    assert "saved conversation proof could not be read" in captured.err
    # Before any reply the warning is no refusal either: a later reply exits
    # 8 asking for the proof to be reported (finding 35:2).
    assert "refused" not in captured.err
    if continued:
        assert captured.out == ""
        return
    assert "report it to the owner" in captured.err
    if route == "fetch":
        assert [t["user"] for t in json.loads(captured.out)["turns"]] \
            == [PROMPT]
    else:
        assert PROMPT.splitlines()[0] in captured.out


def test_a_render_check_of_a_refused_conversation_exits_9(
        world, capsys, monkeypatch):
    conv = start_conversation(world, capsys)
    assert ask.main(["reply", conv, "More context."]) == 0
    capsys.readouterr()
    world.account.conversations[conv][0] = "edited"
    monkeypatch.setattr(sys, "argv", ["ask.py", "render-check", conv,
                                      "--port", str(WORKER)])
    assert ask.run() == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "earlier turns changed" in captured.err


def test_a_send_whose_history_proof_is_not_saved_is_not_settled(
        world, capsys, monkeypatch):
    # The send's id is issued, but without its saved proof a later reply
    # would refuse; the send says so now instead of exiting 0.
    os.makedirs(os.path.dirname(ask.ISSUED_PATH), exist_ok=True)
    with open(ask.ISSUED_PATH + ".history", "w", encoding="utf-8"):
        pass
    monkeypatch.setattr(sys, "argv", ["ask.py", PROMPT])
    assert ask.run() == 11
    captured = capsys.readouterr()
    assert captured.out == "c-0001\n"
    assert "history proof was not saved" in captured.err
    assert "NEXT:" in captured.err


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


def test_a_reply_click_never_meets_a_guard_that_expired_in_the_recheck(
        world, capsys, monkeypatch):
    # The armed record removes itself after a minute, and insertion can take
    # longer; the click must run on a record armed again just before it, not
    # refuse 'gone' with the text left typed.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    expiring_reply_guard(win, monkeypatch)
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.conversations[conv] == [PROMPT, "More context."]
    assert win.composer == ""


@pytest.mark.parametrize("answered", [True, False])
def test_a_send_keeps_its_exit_0_when_the_owner_adds_a_later_turn(
        world, capsys, monkeypatch, answered):
    # Turns after the send's own are the owner's (send_turn): the send's
    # history proof stops at its own turn, so an owner's follow-up, answered
    # or not yet, neither unsettles the send nor is saved as its proof.
    create, request = world.account.create, world.account.request
    def followed(prompt):
        conv = create(prompt)
        world.account.conversations[conv] = [
            world.account.conversations[conv], "the owner's follow-up"]
        return conv
    def unanswered(route, conv):
        got = request(route, conv)
        if route == ask.GRAPH_ROUTE and not answered:
            graph = got["body"]
            del graph["mapping"]["a2"]
            graph["mapping"]["u2"]["children"] = []
            graph["current_node"] = "u2"
        return got
    monkeypatch.setattr(world.account, "create", followed)
    monkeypatch.setattr(world.account, "request", unanswered)
    monkeypatch.setattr(sys, "argv", ["ask.py", PROMPT])
    assert ask.run() == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert [n["id"] for n in ask.issued_record("c-0001")["history"]] == [
        "root", "u", "a"]


@pytest.mark.parametrize("change", ["gained", "moved"])
def test_a_refused_recheck_takes_the_reply_back_on_a_guard_armed_again(
        world, capsys, monkeypatch, change):
    # The guard armed before the recheck can expire during it; the take-back
    # after the recheck refuses arms again, so the typed reply is not left in
    # the composer, and where that cannot be proven stderr and NEXT say so.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    def change_history():
        if change == "gained":
            world.account.conversations[conv] = [PROMPT, "the owner's follow-up"]
        else:
            win.conv = world.account.create("Unrelated conversation.")
    expiring_reply_guard(win, monkeypatch, change_history)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert win.typed == [PROMPT]
    if change == "gained":
        assert win.composer == ""
        assert "may be left" not in captured.err
    else:
        assert win.composer == "More context."
        assert "may be left in that conversation's composer" in captured.err


def test_a_reply_insert_that_leaves_part_of_the_text_says_so(
        world, capsys, monkeypatch):
    # Finding 10:4: a refused insertion can leave text in this existing
    # conversation's composer. The take-back empties only exactly the reply,
    # so a partial text stays, and stderr and NEXT name the composer.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def partial(name, js):
        if name == "insert":
            win.composer = "More"
            return {"send_guard_insert": True, "ok": False, "why": "not taken"}
        return step(name, js)
    monkeypatch.setattr(win, "step", partial)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == "" and win.clicks == 1
    assert "may be left in that conversation's composer" in captured.err


@pytest.mark.parametrize("operation", ["send", "reply"])
def test_a_held_draft_is_saved_before_replacement(world, capsys, monkeypatch, operation):
    import agent
    conv = start_conversation(world, capsys) if operation == "reply" else None
    win = world.windows[WORKER]
    draft = "  Private draft 日本語 😀\r\n\n`code`\t\ufeff  "
    prompt = "More context.\n\n" + "x" * 8100
    win.composer = draft
    before_clicks = win.clicks
    identity = "a" * 32
    monkeypatch.setenv("CHATGPT_APP_INVOCATION_ID", identity)
    step = win.step
    receipts = []
    def checked(name, js):
        if name == "insert":
            with ask.issued_lock():
                row = next(r for r in ask.attempts() if r["invocation_id"] == identity)
            saved = Path(row["saved_composer_path"])
            assert saved.parent == Path(ask.attempt_file(row["attempt_id"])).parent
            assert saved.read_bytes() == draft.encode("utf-8")
            assert stat.S_IMODE(saved.stat().st_mode) == 0o600
            assert row["saved_composer_length"] == len(draft)
            assert row["saved_composer_sha256"] == hashlib.sha256(draft.encode()).hexdigest()
            assert win.composer == draft and win.clicks == before_clicks
            receipts.append(row)
        if name == "send":
            assert win.composer == prompt
        return step(name, js)
    monkeypatch.setattr(win, "step", checked)
    argv = (["reply", conv] if conv else []) + [prompt]
    monkeypatch.setattr(sys, "argv", ["ask.py", *argv])
    assert ask.run() == 0
    captured = capsys.readouterr()
    assert len(receipts) == 1 and win.clicks == before_clicks + 1
    assert win.typed[-1] == prompt and win.composer == ""
    row = receipts[0]
    assert f"replaced {len(draft)} characters" in captured.err
    assert row["saved_composer_path"] in captured.err
    assert draft not in captured.out + captured.err
    assert captured.out == win.conv + "\n"
    assert world.windows[OWNER].typed == []
    inspected = ask.inspect_attempt(row["attempt_id"])
    ask.durable_json(str(agent.invocation_path(identity) / "invocation.json"),
                     {"state": "finished", "exit_code": 0})
    invocation = agent.inspect(identity)
    for field in ("saved_composer_path", "saved_composer_length", "saved_composer_sha256"):
        assert invocation["attempts"][0][field] == inspected[field] == row[field]
    assert draft not in json.dumps(invocation, ensure_ascii=False)


@pytest.mark.parametrize("operation", ["send", "reply"])
@pytest.mark.parametrize("failure", ["read-lost", "read-invalid", "file", "sync", "receipt"])
def test_an_unreadable_or_unsaved_draft_is_untouched(
        world, capsys, monkeypatch, operation, failure):
    conv = start_conversation(world, capsys) if operation == "reply" else None
    win = world.windows[WORKER]
    # Even a draft equal to the new prompt must not be taken back on failure.
    draft = "Private text equal to the requested prompt."
    win.composer = draft
    before_clicks = win.clicks
    step, opening, updating = win.step, ask.os.open, ask.update_attempt
    syncing = ask.os.fsync
    draft_fd = []
    def checked(name, js):
        if name == "read":
            if failure == "read-lost":
                return None
            if failure == "read-invalid":
                return {"send_guard_read": True, "ok": True, "text": None}
        assert name not in ("insert", "abandon", "send")
        return step(name, js)
    def open_file(path, *args, **kwargs):
        if str(path).endswith(".composer.txt") and failure == "file":
            raise OSError("private test write refused")
        fd = opening(path, *args, **kwargs)
        if str(path).endswith(".composer.txt"):
            draft_fd.append(fd)
        return fd
    def fsync(fd):
        if failure == "sync" and draft_fd and fd == draft_fd[0]:
            draft_fd.clear()
            raise OSError("private test sync refused")
        return syncing(fd)
    def update(clock, **changes):
        if "saved_composer_path" in changes and failure == "receipt":
            raise OSError("private test receipt refused")
        return updating(clock, **changes)
    monkeypatch.setattr(win, "step", checked)
    monkeypatch.setattr(ask.os, "open", open_file)
    monkeypatch.setattr(ask.os, "fsync", fsync)
    monkeypatch.setattr(ask, "update_attempt", update)
    monkeypatch.setattr(ask, "quit_if_free", lambda *args: pytest.fail("unsaved draft retired"))
    argv = (["reply", conv] if conv else []) + [draft]
    monkeypatch.setattr(sys, "argv", ["ask.py", *argv])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == "" and draft not in captured.err
    assert win.composer == draft and win.clicks == before_clicks
    assert "nothing replaced" in captured.err
    assert "NEXT:" in captured.err and "left untouched" in captured.err
    assert world.windows[OWNER].typed == []


@pytest.mark.parametrize("case", ["replace", "draft-changed", "partial-selection",
                                  "foreign-selection", "paste-ignored"])
def test_saved_draft_replacement_checks_the_actual_selection(
        monkeypatch, tmp_path, capsys, case):
    # Execute the production JavaScript: a model that assigns self.composer
    # cannot prove that the first paste replaces the whole saved draft.
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed; it runs the replacement JavaScript")
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "issued.jsonl"))
    monkeypatch.setattr(ask, "_js_snapshot", lambda: "(() => 'snapshot')")
    draft, prompt = "Private draft 日本語 😀\n\n  end  ", "New prompt\n" + "😀" * 4100
    clock = ask.SendClock(60)
    clock.port = WORKER
    ask.begin_attempt(clock, prompt)
    class ScriptPage:
        content = draft
        pastes = 0
        def evaluate(self, js):
            if "{send_guard_insert: true}" in js:
                row = ask.inspect_attempt(clock.attempt_id)
                assert Path(row["saved_composer_path"]).read_bytes() == draft.encode()
            program = r"""
              global.window = global;
              let content = INPUT.content, pastes = INPUT.pastes;
              const children = () => content.split('\n').map(data => ({
                nodeType: 1, nodeName: 'P', childNodes: [{nodeType: 3, data}]}));
              const e = {isConnected: true, get childNodes() {return children();},
                contains: n => n === e,
                focus: () => {if (INPUT.case === 'draft-changed') content += ' changed';},
                dispatchEvent: event => {
                  pastes++;
                  if (INPUT.case === 'paste-ignored') return;
                  const r = selection.range;
                  if (r.startContainer === e && r.startOffset === 0
                      && r.endOffset === e.childNodes.length) content = '';
                  content += event.clipboardData.data;
                  selection.range = {startContainer: e, endContainer: e,
                    startOffset: e.childNodes.length, endOffset: e.childNodes.length};
                }};
              const selection = {rangeCount: 0, anchorNode: null, focusNode: null,
                removeAllRanges() {this.rangeCount = 0;},
                addRange(r) {
                  this.range = r; this.rangeCount = 1;
                  this.anchorNode = this.focusNode = INPUT.case === 'foreign-selection' ? {} : e;
                  if (INPUT.case === 'partial-selection') r.startOffset = 1;
                }, getRangeAt() {return this.range;}};
              global.getSelection = () => selection;
              global.document = {querySelector: () => e, createRange: () => ({
                selectNodeContents(element) {
                  this.startContainer = this.endContainer = element;
                  this.startOffset = 0; this.endOffset = element.childNodes.length;
                }})};
              global.DataTransfer = class {setData(type, data) {this.data = data;}};
              global.ClipboardEvent = class {constructor(type, options) {Object.assign(this, options);}};
              window.__chatgptAppSendGuard = {token: 'token', armed: 'snapshot'};
              const result = eval(SCRIPT);
              console.log(JSON.stringify({result, content, pastes}));
            """
            setup = "const INPUT = " + json.dumps({"content": self.content,
                "pastes": self.pastes, "case": case}) + "; const SCRIPT = " + json.dumps(js) + ";"
            done = subprocess.run([node, "-e", setup + program], check=True,
                                  capture_output=True, text=True)
            got = json.loads(done.stdout)
            self.content, self.pastes = got["content"], got["pastes"]
            return got["result"]
    page = ScriptPage()
    ok, refusal = ask.insert_prompt(page, prompt, "token", clock=clock)
    assert ok is (case == "replace")
    assert (refusal is None) is ok
    row = ask.inspect_attempt(clock.attempt_id)
    assert Path(row["saved_composer_path"]).read_bytes() == draft.encode()
    assert draft not in capsys.readouterr().err
    if ok:
        assert page.content == prompt and page.pastes == 3
    elif case == "draft-changed":
        assert page.content == draft + " changed" and page.pastes == 0
    else:
        assert page.content == draft
        assert page.pastes == (3 if case == "paste-ignored" else 0)


@pytest.mark.parametrize("argv", [["reply"], ["reply", "now"]])
def test_a_prompt_that_reads_as_reply_is_sent_by_prompt_file(world, capsys, argv):
    # Finding 12:5: `reply` is a subcommand word, so a prompt that begins
    # with it cannot be the argument; the refusal says to use --prompt-file.
    assert ask.main(argv) in (2, 10)
    assert not world.windows[WORKER].typed


def test_a_reply_requires_its_prompt_to_be_the_last_user_message(
        world, capsys, monkeypatch):
    # Confirmation requires the typed prompt to remain the last user message.
    # An owner turn arriving before confirmation is a different last prompt.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step, request = win.step, world.account.request
    def followed(name, js):
        got = step(name, js)
        if name == "send":
            world.account.conversations[conv].append("the owner's follow-up")
        return got
    def unanswered(route, requested):
        got = request(route, requested)
        mapping = got.get("body", {}).get("mapping") or {}
        if route == ask.GRAPH_ROUTE and "a3" in mapping:
            del mapping["a3"]
            mapping["u3"]["children"] = []
            got["body"]["current_node"] = "u3"
        return got
    monkeypatch.setattr(win, "step", followed)
    monkeypatch.setattr(world.account, "request", unanswered)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "last stored user message is not the reply typed" in captured.err
    assert win.clicks == 2


@pytest.mark.parametrize("stored", ["typed", "other"])
def test_an_unknown_reply_does_not_block_a_later_reply(
        world, capsys, monkeypatch, stored):
    # An uncertain click is never repeated within that operation, but its
    # historical record cannot prevent a separately requested reply.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    win.lose = ["unreadable"]
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    assert capsys.readouterr().out == ""
    # The uncertain composer takes the worker off its home until a restart
    # clears its draft (docs/specs/chatgpt-app-uncertain-after-click.md):
    # a later reply waits that restart out, then runs on the restarted worker.
    assert ask.main(["reply", conv, "One more definition."]) == 6
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(ask, "launch", lambda *a, **k: (True, "started"))
    assert ask.start_managed(WORKER) == (True, "started")
    assert ask._click_records(WORKER) == []
    win.unreadable = False
    if stored == "other":
        world.account.conversations[conv][-1] = "Not the reply typed."
    # Historical uncertain and contradicted attempts remain inspectable and inert.
    rows = ask.attempts()
    prior = rows[-1]
    prior["outcome"] = "owner_hold" if stored == "typed" else "contradicted"
    prior["owner_action_required"] = True
    prior["composer"] = "uncertain"
    ask.durable_json(ask.attempt_file(prior["attempt_id"]), prior)
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.account.conversations[conv][-1] == "One more definition."
    assert ask.inspect_attempt(prior["attempt_id"]) == prior


def _reply_mark(conv):
    try:
        with open(ask.replied_file(conv), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


@pytest.mark.parametrize("earlier", ["never", "replied"])
def test_a_reply_whose_click_sent_nothing_leaves_the_reply_mark_as_it_was(
        world, capsys, monkeypatch, earlier):
    # The reply mark is left only once a reply's user message is saved, so a
    # click proven not to have sent (exit 8) leaves it as it was, and an
    # owner's later turn is still fetched.
    conv = start_conversation(world, capsys)
    if earlier == "replied":
        assert ask.main(["reply", conv, "More context."]) == 0
        capsys.readouterr()
    mark = _reply_mark(conv)
    click = ask.click_send
    monkeypatch.setattr(ask, "click_send",
                        lambda ws, token, prompt, **kw: (False, "no button"))
    assert ask.main(["reply", conv, "Never sent."]) == 8
    assert capsys.readouterr().out == ""
    assert _reply_mark(conv) == mark
    monkeypatch.setattr(ask, "click_send", click)
    prompts = world.account.conversations[conv]
    world.account.conversations[conv] = (
        [prompts] if isinstance(prompts, str) else prompts) + [
        "the owner's follow-up"]
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    assert "the owner's follow-up" in capsys.readouterr().out


@pytest.mark.parametrize("owner", [False])
def test_a_reply_registers_after_a_fetch_saved_past_its_turn(
        world, capsys, monkeypatch, owner):
    # A fetch on another window between the reply's click and its
    # registration can save the snapshot through the reply's answer; the
    # reply still registers and settles on its own turn, and its own save
    # leaves the snapshot through that turn and the reply mark.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def fetched(name, js):
        got = step(name, js)
        if name == "send":
            if owner:
                world.account.conversations[conv].append("the owner's turn")
            # The fetch saves only a finished answer, read after its user
            # turn's timestamp settled; the registration read still has null.
            pending = world.account.pending_user_timestamp
            world.account.pending_user_timestamp = False
            graph = world.account.request(ask.GRAPH_ROUTE, conv)["body"]
            world.account.pending_user_timestamp = pending
            assert ask.remember_history(conv, graph) is None
        return got
    monkeypatch.setattr(win, "step", fetched)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 0
    assert capsys.readouterr().out == conv + "\n"
    saved = [n["id"] for n in ask.issued_record(conv)["history"]]
    assert saved == ["root", "u", "a", "u2", "a2"] + (
        ["u3", "a3"] if owner else [])
    assert ask.replied(conv) is True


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
