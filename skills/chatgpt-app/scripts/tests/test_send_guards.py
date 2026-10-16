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
import io
import json
import os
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

    def cmd(self, method, params=None):
        # Page.navigate to MAIN_URL: the claim's reset of a used window.
        assert method == "Page.navigate"
        url = params["url"]
        assert url == cdp.MAIN_URL or url.startswith(cdp.CONVERSATION_URL)
        self.conv = None if url == cdp.MAIN_URL else url[len(cdp.CONVERSATION_URL):]
        self.previous_document = False
        return {}

    def evaluate(self, js):
        self.evaluations += 1
        self.cost = 0.0
        if self.unreadable:
            raise cdp.CDPError("the page did not answer")
        if js == "location.href":
            return self.snapshot()["href"]
        if "send_registered: true" in js:
            return json.dumps(dict(self.snapshot(), send_registered=True))
        self.hidden = False
        if "Request.safeGet" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            return json.dumps(self.account.request(args["route"],
                                                   args["conversation_id"]))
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
        step = re.search(r"\{send_guard_(insert|send|abandon): true\}", js)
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
        if name == "insert":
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

def test_reads_failing_until_the_deadline_are_unknown_not_a_mismatch(world, capsys):
    # The 2026-10-13 defect: the check's conversation reads answered HTTP 429
    # after the prompt was sent, and the send reported a stored mismatch
    # (exit 9). The outcome is unknown: the deadline's exit 5, saying the
    # prompt was sent, and never sent again.
    world.account.read_failure = {
        "error": "the app request failed: Error (HTTP 429)", "status": 429,
        "retry_after": 0}
    rc = ask.main(["--timeout", "120", PROMPT])
    captured = capsys.readouterr()
    assert rc == 5, f"exit {rc}, not the unknown outcome's 5: {captured.err}"
    assert "the prompt was sent" in captured.err
    assert captured.out == "" and world.issued() == []
    assert world.windows[WORKER].typed == [PROMPT], "sent once, never again"


def test_a_send_restores_a_callers_timer_in_real_time(world, capsys):
    # The acceptance runs pytest under `perl -e 'alarm ...'`. The deadline
    # restored that outer timer less the time spent on time.monotonic, which
    # the stand-in clock moves by the send's pauses, so it fired at once and
    # SIGALRM killed the run (exit 142) in the middle of the suite.
    import signal
    fired = []
    previous = signal.signal(signal.SIGALRM, lambda *_: fired.append(1))
    signal.setitimer(signal.ITIMER_REAL, 300)
    try:
        world.account.read_failure = {
            "error": "the app request failed: Error (HTTP 429)", "status": 429,
            "retry_after": 0}
        assert ask.main(["--timeout", "120", PROMPT]) == 5
        capsys.readouterr()
        left, _ = signal.getitimer(signal.ITIMER_REAL)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    assert not fired, "the caller's timer fired at once"
    assert 290 < left <= 300, f"the caller's timer was left at {left}"


def test_a_fired_deadline_counts_all_its_time_against_a_callers_timer():
    # Once the send's own timer fired, setitimer returns its 0.02 s repeat,
    # not 0; counting that as time left gave the caller's restored timer
    # back time the send had spent (finding 20:6).
    import signal
    import time
    fired = []
    previous = signal.signal(signal.SIGALRM, lambda *_: fired.append(1))
    signal.setitimer(signal.ITIMER_REAL, 10)
    try:
        clock = ask.SendClock(0.2)
        with pytest.raises(ask.cdp.SendDeadline):
            with clock.bounded():
                while True:
                    time.sleep(0.001)
        left, _ = signal.getitimer(signal.ITIMER_REAL)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    assert not fired, "the caller's timer fired at once"
    assert left <= 10 - 0.2 + 0.005, f"the caller's timer was left at {left}"


@pytest.mark.parametrize("lose,rc,typed,clicks", [
    # A turn appears: the send continues as a registered one.
    (["clicked"], 0, 1, 1),
    # The first click shows only after the registration reads, so the
    # retry's new-chat check refuses the page; the page then shows the turn.
    (["late"], 0, 1, 1),
    # The page answers and shows no turn: the existing attempt rules, a
    # checked retry after the first click, never a third click.
    (["not clicked"], 0, 1, 2),
    (["not clicked", "not clicked"], 1, 0, 2),
    # The page cannot be read: unknown, never a mismatch, never resent.
    (["unreadable"], 5, 1, 1),
], ids=["turn appears", "retry refused, turn appears", "no turn, retry sends",
        "no turn twice", "page unreadable"])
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
        assert "must not be resent before" in ask.main.next_move


@pytest.mark.parametrize("pending,timeout", [
    ("stream", 600),
    ("stream", 30),
    ("429", 120),
    ("reply", 300),
], ids=["tries exhausted", "stream deadline", "429 deadline", "reply pending"])
def test_an_unproven_snapshot_is_unknown_not_a_mismatch(
        world, capsys, monkeypatch, pending, timeout):
    # d-ah-20261015-133924 (b): the check's tries ran out, well inside the
    # deadline, on a stream never reported complete, and the send reported a
    # stored mismatch (exit 9) without a stored prompt found different.
    # Since d-ah-20261016-114849 the id is issued at registration, so a
    # stored prompt that was read and matched leaves a reply not proven
    # settled: exit 11 with the id printed; reads that never answer leave
    # the outcome unknown (5, nothing issued). Never 9 either way.
    if pending == "429":
        world.account.read_failure = {
            "error": "the app request failed: Error (HTTP 429)", "status": 429,
            "retry_after": 0}
    elif pending == "reply":
        monkeypatch.setattr(ask, "poll_reply", lambda *a, **k: ("2", False))
    else:
        world.account.stream = "IN_PROGRESS"
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", str(timeout), PROMPT])
    rc = ask.run()
    captured = capsys.readouterr()
    assert "c-0001" in captured.err, captured.err
    if timeout in (600, 300):
        assert "TIMEOUT" not in captured.err, "the deadline was not met"
    else:
        assert "TIMEOUT" in captured.err
    next_line = captured.err.splitlines()[-1]
    assert next_line.startswith("NEXT: ")
    assert "rerun" not in next_line and "longer --timeout" not in next_line
    assert world.windows[WORKER].typed == [PROMPT], "sent once, never again"
    if pending == "429":
        assert rc == 5, f"exit {rc}, not the unknown outcome's 5: {captured.err}"
        assert "must not be resent before the owner has checked" in next_line
        assert captured.out == "" and world.issued() == []
        return
    assert rc == 11, f"exit {rc}, not the unsettled outcome's 11: {captured.err}"
    assert "unsettled" in captured.err or "had not settled" in captured.err
    assert "ask.py fetch c-0001" in next_line and "never resend" in next_line
    assert captured.out == "c-0001\n" and world.issued() == ["c-0001"]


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
def test_a_fetch_polls_and_reports_an_unsettled_reply_never_9_never_a_reply(
        world, capsys, monkeypatch, writing, rc):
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
    start = world.now[0]
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "300", "fetch", conv])
    got = ask.run()
    captured = capsys.readouterr()
    assert got == rc, f"exit {got}, not {rc}: {captured.err}"
    assert world.account.reads > 3, "the fetch asked more than once"
    assert world.now[0] - start <= 300 + ask.FETCH_EVERY_S
    if rc == 0:
        out = json.loads(captured.out)
        assert out["settled"] is True and out["turns"][0]["assistant"] == "2"
        return
    assert captured.out == "", "an unsettled reply is never printed"
    assert "unsettled" in captured.err and "ERROR" not in captured.err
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
    assert "NEXT: retry `ask.py show c-0001`" in captured.err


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
    ("register", "register", "the click may have sent the prompt", 1),
    ("reply", "reply", "the prompt was sent and its id issued", 1),
    ("check", "check", "the prompt was sent", 1),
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
    assert ask.main.next_move, "a NEXT line follows"
    assert window.hang == "hung", "the page stopped answering where asked"
    assert window.asked[-1] == hang, f"nothing asked after the hang: {window.asked}"
    assert page.now[0] - start <= 60, "the send ended by its deadline"
    assert window.asked.count("click") == clicks, "a cut-off click is never repeated"
    assert all(s.closed for s in page.sockets if s.window is window
               and s.ready == float("inf")), "the connection is dropped"
    issued = ["c-0001"] if hang == "reply" else []
    assert captured.out == "".join(c + "\n" for c in issued)
    assert page.issued() == issued


# --- d-ah-20261013-210432 / t-ah-20261013-210903: same-conversation reply ---


def start_conversation(world, capsys):
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    return "c-0001"


@pytest.mark.parametrize("hang,what,clicks", [
    ("insert", "the composer may hold the prompt", 0),
    ("click", "the click may have sent the prompt", 1),
])
def test_a_reply_whose_page_stops_answering_ends_at_the_timeout(
        page, capsys, hang, what, clicks):
    # Finding 27:2: a reply that met its --timeout while inserting or
    # clicking exited 8 with a take-back message; as a send's, it exits 5
    # naming the stage, asks nothing more of the page and never clicks again.
    conv = start_conversation(page, capsys)
    window = page.windows[WORKER]
    window.asked.clear()
    window.hang = hang
    start = page.now[0]
    rc = ask.main(["reply", conv, "More context.", "--timeout", "60"])
    captured = capsys.readouterr()
    assert rc == 5, f"exit {rc}: {captured.err}"
    assert f"TIMEOUT after 60s, in the send's {hang} stage" in captured.err, \
        captured.err
    assert what in captured.err and f"conversation {conv} is known" in captured.err
    assert ask.main.next_move, "a NEXT line follows"
    assert window.hang == "hung" and window.asked[-1] == hang, window.asked
    assert page.now[0] - start <= 60, "the reply ended by its deadline"
    assert window.asked.count("click") == clicks, "a cut-off click is never repeated"
    assert captured.out == ""


def test_a_reply_whose_insertion_was_cut_off_is_not_taken_back(
        world, capsys, monkeypatch):
    # Finding 27:2: an insertion whose answer the deadline cut off (the
    # connection dropped, a refusal returned) exits 5 in the insert stage,
    # not 8 after a take-back that would ask the page again.
    conv = start_conversation(world, capsys)
    insert = ask.insert_prompt
    def cut_off(ws, prompt, token, **kw):
        insert(ws, prompt, token, **kw)
        ws.timed_out = True
        return None, "the page did not answer"
    monkeypatch.setattr(ask, "insert_prompt", cut_off)
    taken = []
    monkeypatch.setattr(ask, "_take_back_reply",
                        lambda *a: taken.append(a) or False)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    captured = capsys.readouterr()
    assert "in the send's insert stage" in captured.err, captured.err
    assert "the composer may hold the prompt" in captured.err
    assert ask.REPLY_LEFT not in captured.err and not taken
    assert captured.out == ""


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
    assert f"another reply to {conv} is still running" in ask.main.next_move
    assert world.windows[WORKER].typed == [PROMPT]
    assert "another reply" in client.EXIT_MEANING[6]


def test_a_reply_without_a_settled_proof_exits_8_and_names_the_fetch(
        world, capsys):
    # Findings 19:2 and 23:5: a reply with no settled proof sent nothing and
    # contradicts nothing, so it is exit 8 and its NEXT names the fetch;
    # exit 9 stays a contradiction that is never retried.
    import client
    conv = start_conversation(world, capsys)
    os.remove(ask.history_file(conv))
    assert ask.main(["reply", conv, "More context."]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "no settled saved history" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert world.windows[WORKER].typed == [PROMPT]
    assert "not yet settled" in client.EXIT_MEANING[8]
    assert "not yet settled" not in client.EXIT_MEANING[9]
    assert "not yet settled" in " ".join(ask.__doc__.split())


def test_a_history_proof_saves_digests_not_the_conversation(world, capsys):
    # Finding 29:3: the proof held every message whole (content, metadata),
    # so each large prompt was copied to disk again. It now holds what the
    # comparison reads, the content by its digest; a proof saved whole by an
    # earlier version still continues.
    big = "Material line " + "x" * 4000    # under the stand-in's BIG_PASTE
    conv = start_conversation(world, capsys)
    assert ask.main(["reply", conv, big]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    raw = open(ask.history_file(conv), encoding="utf-8").read()
    assert "xxxx" not in raw and PROMPT.splitlines()[0] not in raw
    assert "metadata" not in raw and len(raw) < 2048
    graph = world.account.request(ask.GRAPH_ROUTE, conv)["body"]
    whole, _err = ask.history_path(graph)
    with open(ask.history_file(conv), "w", encoding="utf-8") as handle:
        json.dump(whole, handle)
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert world.windows[WORKER].typed[-1] == "More context."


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
    assert ask.main.next_move.startswith(
        "reply only to an id a send of this script printed on stdout")
    captured = capsys.readouterr()
    assert captured.out == ""


@pytest.mark.parametrize("change,refused", [
    ("prompt", True), ("answer", True), ("message id", True), ("branch", True),
    ("metadata", False), ("timestamp", False)])
def test_a_reply_refuses_changed_earlier_turns(world, capsys, monkeypatch,
                                               change, refused):
    # An earlier message is unchanged when its id, author role, content and
    # status are; the server's metadata and update_time may move (20:2, 20:4).
    conv = start_conversation(world, capsys)
    request = world.account.request

    def changed(route, requested):
        got = request(route, requested)
        if route == ask.GRAPH_ROUTE:
            graph = got["body"]
            mapping = graph["mapping"]
            if change == "prompt":
                mapping["u"]["message"]["content"]["parts"] = ["edited"]
            elif change == "answer":
                mapping["a"]["message"]["content"]["parts"] = ["3"]
            elif change == "message id":
                # A whole graph whose answer node and message both carry a
                # new id: a malformed one is exit 8 (finding 22:2).
                node = mapping.pop("a")
                node["id"] = node["message"]["id"] = "regenerated"
                mapping["regenerated"] = node
                mapping["u"]["children"] = ["regenerated"]
                graph["current_node"] = "regenerated"
            elif change == "metadata":
                mapping["a"]["message"]["metadata"]["citations"] = ["added"]
            elif change == "timestamp":
                mapping["u"]["message"]["update_time"] = 1001.0
            else:
                graph["current_node"] = "u"
                mapping["u"]["children"] = []
                del mapping["a"]
        return got

    monkeypatch.setattr(world.account, "request", changed)
    rc = ask.main(["reply", conv, "More context."])
    captured = capsys.readouterr()
    if refused:
        assert rc == 9
        assert captured.out == ""
        assert world.windows[WORKER].typed == [PROMPT]
        assert world.windows[WORKER].clicks == 1
        assert "nothing sent" in captured.err
    else:
        assert rc == 0
        assert captured.out == conv + "\n"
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


@pytest.mark.parametrize("when", ["arm", "insert", "click"])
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


@pytest.mark.parametrize("name", ["insert", "send"])
def test_a_reply_step_refusal_names_the_issued_conversation(
        world, capsys, monkeypatch, name):
    # A reply's step proves an issued conversation, so a page changed since
    # arming is not called "no longer the empty new chat" (finding 28:5).
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def changed(step_name, js):
        if step_name == name:
            return {f"send_guard_{name}": True, "ok": False, "why": "changed"}
        return step(step_name, js)
    monkeypatch.setattr(win, "step", changed)
    assert ask.main(["reply", conv, "More context."]) == 8
    err = capsys.readouterr().err
    assert ask.REPLY_STEP_REFUSALS["changed"] in err
    assert ask.SEND_STEP_REFUSALS["changed"] not in err
    assert win.typed == [PROMPT]
    # The refused step left the typed reply in that conversation's
    # composer; it is taken back, so a rerun is not refused as a draft
    # (finding 29:2).
    assert win.composer == ""
    assert "nothing sent" in err and "may be left" not in err


@pytest.mark.parametrize("why", ["changed", "gone", "no composer"])
def test_a_reply_click_refusal_whose_take_back_fails_says_the_reply_is_left(
        world, capsys, monkeypatch, why):
    # Finding 29:2: when the take-back after a refused click step cannot
    # prove the conversation, the caller is told the reply may be left.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def refused(step_name, js):
        if step_name == "send":
            win.conv = world.account.create("Unrelated conversation.")
            return {"send_guard_send": True, "ok": False, "why": why}
        return step(step_name, js)
    monkeypatch.setattr(win, "step", refused)
    assert ask.main(["reply", conv, "More context."]) == 8
    err = capsys.readouterr().err
    assert win.composer == "More context."
    assert "may be left in that conversation's composer" in err
    assert ask.main.next_move.startswith(
        "report to the owner that that conversation's composer")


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
        assert "NEXT:" in captured.err and "resen" in captured.err


def test_a_reply_registration_uses_the_send_deadline(page, capsys, monkeypatch):
    conv = start_conversation(page, capsys)
    win = page.windows[WORKER]
    step = win.step
    def hung(name, js):
        got = step(name, js)
        if name == "send":
            win.hang = "check"
        return got
    monkeypatch.setattr(win, "step", hung)
    start = page.now[0]
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "register stage" in captured.err
    assert "no id was issued" not in captured.err
    assert f"conversation {conv} is known" in captured.err
    assert page.now[0] - start <= 30
    assert win.clicks == 2 and len(win.typed) == 2
    assert page.sockets[-1].closed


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
    assert "fetch" in ask.main.next_move and "never resend" in ask.main.next_move
    history = ask.issued_record(conv)["history"]
    assert history[-1]["message"]["content_sha256"] == ask.prompt_digest(
        json.dumps({"content_type": "text", "parts": ["More context."]},
                   sort_keys=True, ensure_ascii=False))
    world.account.writing = 0
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    got = json.loads(capsys.readouterr().out)
    assert len(got["turns"]) == 2 and got["settled"] is True
    assert ask.issued_record(conv)["history"][-1]["id"] == "a2"


def test_a_reply_after_an_unsettled_reply_asks_for_a_fetch_first(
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
    capsys.readouterr()
    monkeypatch.setattr(win, "step", step)
    world.account.writing = 0
    assert ask.main(["reply", conv, "One more definition."]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "fetch it before replying" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert win.typed == [PROMPT, "More context."]
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert world.account.conversations[conv] == [
        PROMPT, "More context.", "One more definition."]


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


@pytest.mark.parametrize("route", ["fetch", "read"])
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
    assert ask.main.next_move.startswith("report the changed conversation")
    assert "retry" not in ask.main.next_move


@pytest.mark.parametrize("route", ["fetch", "read"])
def test_a_fetch_of_a_conversation_never_replied_to_returns_owner_edits(
        world, capsys, monkeypatch, route):
    # Before any reply, an owner's edit in a shown conversation is returned
    # as before (reference/owner-view.md); its saved proof is kept, so a
    # later reply still refuses it.
    conv = start_conversation(world, capsys)
    saved = ask.issued_record(conv)["history"]
    world.account.conversations[conv] = "edited by the owner"
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    assert ask.main(args + ["--port", str(WORKER)]) == 0
    assert "edited by the owner" in capsys.readouterr().out
    assert ask.issued_record(conv)["history"] == saved
    assert ask.main(["reply", conv, "More context."]) == 9
    assert "earlier turns changed" in capsys.readouterr().err
    assert world.windows[WORKER].typed == [PROMPT]


@pytest.mark.parametrize("route", ["fetch", "read"])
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
    assert ask.main(["reply", conv, "More context."]) == 9
    assert "earlier turns changed" in capsys.readouterr().err
    assert world.windows[WORKER].typed == [PROMPT]


@pytest.mark.parametrize("change", ["earlier-before-click", "earlier-after-click",
                                    "stored-reply"])
def test_a_reply_checks_history_and_exact_storage_at_the_send(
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
    assert ask.run() == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "NEXT:" in captured.err
    assert win.clicks == (1 if change == "earlier-before-click" else 2)
    assert ask.issued_record(conv)["history"][-1]["id"] == "a"


@pytest.mark.parametrize("case,ready", [("selected-row", True), ("no-row", True),
    ("foreign-row", False), ("foreign-route", False), ("generating", False),
    ("missing-composer", False), ("no-row-foreign-turn", False),
    ("selected-row-foreign-turn", False), ("no-turn", False),
    ("rendered-text-differs", True), ("assistant-turn-last", True),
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


def test_a_reply_refuses_a_proven_history_change_while_its_answer_settles(
        world, capsys, monkeypatch):
    conv = start_conversation(world, capsys)
    poll = ask.poll_reply
    def changed(*args, **kwargs):
        world.account.conversations[conv][0] = "edited after registration"
        return poll(*args, **kwargs)
    monkeypatch.setattr(ask, "poll_reply", changed)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 9
    captured = capsys.readouterr()
    # Registration was proven before the subsequent edit, so the original
    # conversation id was printed; a proven mismatch is not unsettled (11).
    assert captured.out == conv + "\n"
    assert "history mismatch" in captured.err and "NEXT:" in captured.err
    assert world.windows[WORKER].clicks == 2


def test_a_reply_whose_settled_proof_is_not_saved_is_unsettled_not_refused(
        world, capsys, monkeypatch):
    # The settled conversation matches what was sent; only saving its proof
    # failed. Like a send, that is unsettled (11) and a fetch saves it.
    conv = start_conversation(world, capsys)
    poll, replace = ask.poll_reply, os.replace
    def unwritable(*args, **kwargs):
        def boom(*_args):
            raise OSError("disk full")
        monkeypatch.setattr(ask.os, "replace", boom)
        return poll(*args, **kwargs)
    monkeypatch.setattr(ask, "poll_reply", unwritable)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "mismatch" not in captured.err and "could not be saved" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    monkeypatch.setattr(ask.os, "replace", replace)
    monkeypatch.setattr(ask, "poll_reply", poll)
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    assert ask.issued_record(conv)["history"][-1]["message"]["author"]["role"] \
        == "assistant"


def test_a_reply_whose_settled_proof_cannot_be_read_is_unsettled_not_refused(
        world, capsys, monkeypatch):
    # After registration the saved proof cannot be read: that contradicts
    # nothing sent or saved, so the reply is unsettled (11), as a send's
    # settled_snapshot treats it, never a refusal (9) (finding 33:2).
    conv = start_conversation(world, capsys)
    poll, record = ask.poll_reply, ask.issued_record
    def unreadable(*args, **kwargs):
        def boom(*_args):
            raise ValueError("not JSON")
        monkeypatch.setattr(ask, "issued_record", boom)
        return poll(*args, **kwargs)
    monkeypatch.setattr(ask, "poll_reply", unreadable)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "mismatch" not in captured.err
    assert "could not be read" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    monkeypatch.setattr(ask, "issued_record", record)


def test_a_fetch_of_a_replied_conversation_whose_proof_is_not_saved_returns_it(
        world, capsys, monkeypatch):
    # Unchanged earlier turns plus the owner's follow-up: nothing contradicts
    # the proof, so a failed save is not a refusal (9).
    conv = start_conversation(world, capsys)
    assert ask.main(["reply", conv, "More context."]) == 0
    capsys.readouterr()
    world.account.conversations[conv].append("the owner's follow-up")
    def boom(*_args):
        raise OSError("disk full")
    monkeypatch.setattr(ask.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["ask.py", "fetch", conv,
                                      "--port", str(WORKER)])
    assert ask.run() == 0
    captured = capsys.readouterr()
    assert [t["user"] for t in json.loads(captured.out)["turns"]][-1] \
        == "the owner's follow-up"
    assert "could not be saved" in captured.err


@pytest.mark.parametrize("route", ["fetch", "read"])
@pytest.mark.parametrize("continued", [True, False])
def test_a_fetch_refuses_an_unreadable_saved_history(
        world, capsys, monkeypatch, route, continued):
    # Only a conversation a reply may have continued is held back: before any
    # reply, a fetch returns it as it stands (finding 16:8). An unreadable
    # proof is a local fault, never a refusal (exit 9) of a changed
    # conversation (finding 34:2).
    conv = start_conversation(world, capsys)
    if continued:
        assert ask.mark_replied(conv)[0] is None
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
        assert "NEXT:" in captured.err and "retry" not in ask.main.next_move
        assert "changed conversation" not in ask.main.next_move
        assert ask.history_file(conv) in ask.main.next_move
        return
    assert "report it to the owner" in captured.err
    if route == "fetch":
        assert [t["user"] for t in json.loads(captured.out)["turns"]] \
            == [PROMPT]
    else:
        assert PROMPT.splitlines()[0] in captured.out


@pytest.mark.parametrize("route", ["fetch", "read", "render-check", "reply"])
def test_an_unreadable_reply_mark_is_a_local_fault_not_a_refusal(
        world, capsys, monkeypatch, route):
    # A malformed reply mark contradicts nothing, like an unreadable proof
    # (findings 33:2, 34:2): fetch, read --all and render-check exit 1 naming
    # the mark, and a registered reply is unsettled (11), never refused (9)
    # (finding 38:3).
    conv = start_conversation(world, capsys)
    def spoil():
        with open(ask.replied_file(conv), "w", encoding="utf-8") as handle:
            handle.write("{not json")
    if route == "reply":
        poll = ask.poll_reply
        def spoiled(*args, **kwargs):
            spoil()
            return poll(*args, **kwargs)
        monkeypatch.setattr(ask, "poll_reply", spoiled)
        monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv,
                                          "More context."])
        assert ask.run() == 11
        captured = capsys.readouterr()
        assert captured.out == conv + "\n"
        assert "mismatch" not in captured.err
        assert "reply mark could not be read" in captured.err
        assert f"ask.py fetch {conv}" in ask.main.next_move
        return
    assert ask.main(["reply", conv, "More context."]) == 0
    capsys.readouterr()
    spoil()
    args = {"fetch": ["fetch", conv], "read": ["read", "--all", conv],
            "render-check": ["render-check", conv]}[route]
    monkeypatch.setattr(sys, "argv", ["ask.py"] + args + ["--port", str(WORKER)])
    assert ask.run() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "reply mark could not be read" in captured.err
    assert "refused" not in captured.err
    assert "changed conversation" not in ask.main.next_move
    assert ask.replied_file(conv) in ask.main.next_move


def test_a_reply_after_owner_turns_asks_for_a_fetch_then_goes_ahead(
        world, capsys):
    # The owner typed a turn after the saved proof: its earlier turns are
    # unchanged, so the refusal names a fetch, and the reply then continues.
    conv = start_conversation(world, capsys)
    world.account.conversations[conv] = [PROMPT, "the owner's follow-up"]
    assert ask.main(["reply", conv, "More context."]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "gained turns" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert "do not retry" not in ask.main.next_move
    assert world.windows[WORKER].typed == [PROMPT]
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    assert ask.main(["reply", conv, "More context."]) == 0
    assert world.account.conversations[conv] == [
        PROMPT, "the owner's follow-up", "More context."]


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
    assert "NEXT:" in captured.err and "retry" not in ask.main.next_move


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


def test_a_send_whose_settled_conversation_contradicts_its_proof_exits_9(
        world, capsys, monkeypatch):
    # Finding 23:4: the settled snapshot was read and its first prompt no
    # longer matches the issued digest; that is a refusal, not unsettled (11),
    # and the id it already printed stays issued.
    import client
    poll = ask.poll_reply
    def edited(*args, **kwargs):
        world.account.conversations["c-0001"] = "edited after issue"
        return poll(*args, **kwargs)
    monkeypatch.setattr(ask, "poll_reply", edited)
    monkeypatch.setattr(sys, "argv", ["ask.py", PROMPT])
    assert ask.run() == 9
    captured = capsys.readouterr()
    assert captured.out == "c-0001\n"
    assert "history proof was refused" in captured.err
    assert "the issued first prompt changed" in captured.err
    assert ask.main.next_move == ask.SEND_REFUSED_NEXT
    assert "fetch" not in ask.main.next_move
    assert "printed" in client.EXIT_MEANING[9]
    assert world.windows[WORKER].clicks == 1


@pytest.mark.parametrize("route", ["fetch", "read"])
def test_a_fetch_of_a_changed_never_replied_conversation_names_no_fetch(
        world, capsys, route):
    # Another fetch never replaces a contradicted proof, so the warning must
    # not tell the caller to fetch again before a reply; that advice is only
    # right when the proof could not be saved.
    conv = start_conversation(world, capsys)
    world.account.conversations[conv] = "edited by the owner"
    args = ["fetch", conv] if route == "fetch" else ["read", "--all", conv]
    assert ask.main(args + ["--port", str(WORKER)]) == 0
    err = capsys.readouterr().err
    assert "earlier turns changed" in err
    assert "fetch again" not in err
    assert "a reply to it is refused" in err


def test_a_reply_whose_registration_proof_is_not_saved_is_unsettled(
        world, capsys, monkeypatch):
    # The new user turn was proven stored exactly; only writing its proof
    # failed. That is unsettled (11) with the id printed, as for a send,
    # never a refusal (9), and a fetch then saves the proof.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step, replace = win.step, os.replace
    def unwritable(name, js):
        got = step(name, js)
        if name == "send":
            def boom(*_args):
                raise OSError("disk full")
            monkeypatch.setattr(ask.os, "replace", boom)
        return got
    monkeypatch.setattr(win, "step", unwritable)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "could not be saved" in captured.err and "NEXT:" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert win.clicks == 2
    monkeypatch.setattr(ask.os, "replace", replace)
    monkeypatch.setattr(win, "step", step)
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    capsys.readouterr()
    assert ask.issued_record(conv)["history"][-1]["message"]["author"]["role"] \
        == "assistant"
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert world.account.conversations[conv] == [
        PROMPT, "More context.", "One more definition."]


def test_a_reply_whose_deadline_meets_its_registration_proof_is_unsettled(
        world, capsys, monkeypatch):
    # Finding 16:6: the new user turn was proven stored exactly before its
    # proof is written, so a deadline met in that write is unsettled (11)
    # with the id printed, never the unknown exit 5.
    conv = start_conversation(world, capsys)
    remember = ask.remember_history
    def expires(conv_, graph, registration=False, **kwargs):
        if registration:
            # The OS timer fires inside the write, at the deadline.
            world.now[0] += ask.DEFAULT_TIMEOUT + 1
            raise ask.cdp.SendDeadline()
        return remember(conv_, graph, registration=registration, **kwargs)
    monkeypatch.setattr(ask, "remember_history", expires)
    assert ask.main(["reply", conv, "More context."]) == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "register stage" in captured.err
    assert "proven stored" in captured.err
    assert "not proven" not in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert world.windows[WORKER].clicks == 2


def test_a_reply_click_never_meets_a_guard_that_expired_in_the_recheck(
        world, capsys, monkeypatch):
    # The armed record removes itself after a minute, and the recheck between
    # insertion and click can take longer; the click must run on a record
    # armed after that recheck, not refuse 'gone' with the text left typed.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    evaluate, step = win.evaluate, win.step
    seen = {"token": None, "inserted": False, "expired": set()}
    def timed(js):
        if "reply_guard: true" in js:
            seen["token"] = re.search(r'const TOKEN = "(\w+)"', js).group(1)
        elif "Request.safeGet" in js and seen["inserted"]:
            seen["expired"].add(seen["token"])
        return evaluate(js)
    def guarded(name, js):
        if name == "insert":
            seen["inserted"] = True
        token = re.search(r'g\.token !== "(\w+)"', js).group(1)
        if token in seen["expired"]:
            return {f"send_guard_{name}": True, "ok": False, "why": "gone"}
        return step(name, js)
    monkeypatch.setattr(win, "evaluate", timed)
    monkeypatch.setattr(win, "step", guarded)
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
    evaluate, step = win.evaluate, win.step
    seen = {"token": None, "inserted": False, "expired": set()}
    def timed(js):
        if "reply_guard: true" in js:
            seen["token"] = re.search(r'const TOKEN = "(\w+)"', js).group(1)
        elif "Request.safeGet" in js and seen["inserted"]:
            if seen["token"] not in seen["expired"]:
                seen["expired"].add(seen["token"])
                if change == "gained":
                    world.account.conversations[conv] = [
                        PROMPT, "the owner's follow-up"]
                else:
                    win.conv = world.account.create("Unrelated conversation.")
        return evaluate(js)
    def guarded(name, js):
        if name == "insert":
            seen["inserted"] = True
        token = re.search(r'g\.token !== "(\w+)"', js).group(1)
        if token in seen["expired"]:
            return {f"send_guard_{name}": True, "ok": False, "why": "gone"}
        return step(name, js)
    monkeypatch.setattr(win, "evaluate", timed)
    monkeypatch.setattr(win, "step", guarded)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert win.typed == [PROMPT]
    if change == "gained":
        assert win.composer == ""
        assert "may be left" not in captured.err
        assert f"ask.py fetch {conv}" in ask.main.next_move
        assert "composer" not in ask.main.next_move
    else:
        assert win.composer == "More context."
        assert "may be left in that conversation's composer" in captured.err
        assert ask.main.next_move.startswith(
            "report to the owner that that conversation's composer")


@pytest.mark.parametrize("when", ["first", "recheck"])
def test_a_reply_whose_history_read_proves_no_snapshot_is_not_refused(
        world, capsys, monkeypatch, when):
    # Finding 10:2: a read that proves no snapshot (here the stream still
    # open) leaves the history unknown; nothing is sent and it exits 8 with
    # the rerun NEXT, never 9 "report the changed conversation".
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    snapshot = ask._snapshot
    calls = []
    def open_stream(ws, requested):
        calls.append(requested)
        graph, err, why = snapshot(ws, requested)
        if len(calls) == (1 if when == "first" else 2):
            return graph, "the conversation's stream status is 'IN_PROGRESS'", \
                "stream IN_PROGRESS"
        return graph, err, why
    monkeypatch.setattr(ask, "_snapshot", open_stream)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert win.typed == [PROMPT] and win.clicks == 1
    assert win.composer == ""
    assert "nothing sent" in captured.err and "may be left" not in captured.err
    assert f"NEXT: {ask.NEXT_MOVE[8]}" in captured.err
    assert "report the changed conversation" not in captured.err


@pytest.mark.parametrize("shape", ["graph", "turns"])
def test_a_reply_whose_history_fails_its_shape_check_is_not_refused(
        world, capsys, monkeypatch, shape):
    # Finding 22:2: a graph that is not one whole tree, or a branch that
    # fails the turn checks while the saved proof is unchanged, contradicts
    # nothing saved; nothing is sent and it exits 8, never 9.
    conv = start_conversation(world, capsys)
    request = world.account.request
    def malformed(route, requested):
        got = request(route, requested)
        if route == ask.GRAPH_ROUTE:
            mapping = got["body"]["mapping"]
            if shape == "graph":
                mapping["x"] = {"id": "x", "parent": "gone", "children": [],
                                "message": None}
            else:
                mapping["a"]["message"]["metadata"]["turn_exchange_id"] = "k9"
        return got
    monkeypatch.setattr(world.account, "request", malformed)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert world.windows[WORKER].clicks == 1
    assert "nothing sent" in captured.err
    assert "report the changed conversation" not in captured.err


def test_a_reply_whose_answer_fails_its_shape_check_is_unsettled_not_refused(
        world, capsys, monkeypatch):
    # Finding 22:3: after registration, an answer carrying another
    # turn_exchange_id (the open handoff case) contradicts nothing sent or
    # saved: like a send, the reply is unsettled (11), never refused (9).
    conv = start_conversation(world, capsys)
    request = world.account.request
    def handoff(route, requested):
        got = request(route, requested)
        if route == ask.GRAPH_ROUTE:
            answer = got["body"]["mapping"].get("a2")
            if answer:
                answer["message"]["metadata"]["turn_exchange_id"] = "k9"
        return got
    monkeypatch.setattr(world.account, "request", handoff)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 11
    captured = capsys.readouterr()
    assert captured.out == conv + "\n"
    assert "mismatch" not in captured.err
    assert "does not carry its prompt's turn_exchange_id" in captured.err
    assert f"ask.py fetch {conv}" in ask.main.next_move
    assert world.windows[WORKER].clicks == 2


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
    assert ask.main.next_move.startswith(
            "report to the owner that that conversation's composer")


def test_a_reply_into_a_composer_holding_a_draft_does_not_claim_the_draft(
        world, capsys, monkeypatch):
    # Finding 17:7: a composer that held text before the reply was typed
    # ('not empty') was reported as 'the typed reply may be left', and NEXT
    # told the caller to empty it. Nothing was typed: the draft is left as it
    # is, never taken back, and stderr and NEXT say it was there before.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step = win.step
    def drafted(name, js):
        if name == "insert":
            win.composer = "owner draft"
            return {"send_guard_insert": True, "ok": False, "why": "not empty"}
        return step(name, js)
    monkeypatch.setattr(win, "step", drafted)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 8
    captured = capsys.readouterr()
    assert captured.out == "" and win.clicks == 1
    assert win.composer == "owner draft"
    assert "already held text before the reply was typed" in captured.err
    assert "may be left" not in captured.err
    assert ask.main.next_move == ask.REPLY_DRAFT_NEXT
    assert f"NEXT: {ask.REPLY_DRAFT_NEXT}" in captured.err


@pytest.mark.parametrize("when", ["claimed", "opened"])
def test_a_reply_dismisses_the_workspace_policy_modal(
        world, capsys, monkeypatch, when):
    # Finding 17:8: run_prompt dismisses the workspace-policy modal before
    # typing and run_reply did not, so a reply window behind it failed with
    # exit 8. The modal is up when the reply starts, or comes up over the
    # conversation's navigation; either way it is dismissed and the reply goes.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    win.policy = when == "claimed"
    state, cmd = win.state, win.cmd
    monkeypatch.setattr(win, "state", lambda: dict(
        state(), policy=getattr(win, "policy", False),
        composer=not getattr(win, "policy", False)))
    def navigate(method, params=None):
        got = cmd(method, params)
        if (when == "opened" and not dismissed
                and params["url"].startswith(cdp.CONVERSATION_URL)):
            win.policy = True
        return got
    monkeypatch.setattr(win, "cmd", navigate)
    evaluate = win.evaluate
    monkeypatch.setattr(win, "evaluate", lambda js: False if js.startswith(
        "new RegExp(") else evaluate(js))     # open_conversation's failed page
    dismissed = []
    def dismiss(ws, tries=3):
        dismissed.append(win.conv)
        win.policy = False
        return True
    monkeypatch.setattr(ask, "dismiss_policy", dismiss)
    monkeypatch.setattr(ask, "window_live",
                        lambda st: not st.get("policy"))
    assert ask.main(["reply", conv, "More context."]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert dismissed, "the modal was dismissed"
    assert world.account.conversations[conv] == [PROMPT, "More context."]


@pytest.mark.parametrize("pending", ["status", "exchange"])
def test_a_reply_whose_user_turn_registers_slowly_is_not_refused(
        world, capsys, monkeypatch, pending):
    # Finding 11:5: the new user message read before it is finished, or
    # before it carries its turn_exchange_id, contradicts nothing that was
    # sent; the registration asks again, as stored_prompt does for a send,
    # and refuses only a stored turn that is not the reply typed.
    conv = start_conversation(world, capsys)
    request, slow = world.account.request, [2]
    def registering(route, requested):
        got = request(route, requested)
        if (route == ask.GRAPH_ROUTE and slow[0]
                and isinstance(world.account.conversations[requested], list)):
            slow[0] -= 1
            msg = got["body"]["mapping"]["u2"]["message"]
            if pending == "status":
                msg["status"] = "in_progress"
            else:
                msg["metadata"] = {}
        return got
    monkeypatch.setattr(world.account, "request", registering)
    monkeypatch.setattr(sys, "argv", ["ask.py", "reply", conv, "More context."])
    assert ask.run() == 0
    captured = capsys.readouterr()
    assert captured.out == conv + "\n", captured.err
    assert slow[0] == 0, "the slow reads were met"
    assert world.windows[WORKER].clicks == 2
    assert ask.issued_record(conv)["history"][-1]["id"] == "a2"


def test_a_reply_whose_registration_proof_is_not_saved_still_marks_it_replied(
        world, capsys, monkeypatch):
    # Finding 12:7: the reply's mark is left before its click, so a reply
    # that may have continued the conversation makes a later fetch refuse
    # changed earlier turns even when its registration proof was not saved.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    step, replace = win.step, os.replace
    def unwritable(name, js):
        got = step(name, js)
        if name == "send":
            def boom(*_args):
                raise OSError("disk full")
            monkeypatch.setattr(ask.os, "replace", boom)
        return got
    monkeypatch.setattr(win, "step", unwritable)
    assert ask.main(["reply", conv, "More context."]) == 11
    capsys.readouterr()
    monkeypatch.setattr(ask.os, "replace", replace)
    monkeypatch.setattr(win, "step", step)
    assert ask.replied(conv) is True
    request = world.account.request

    def changed(route_name, requested):
        got = request(route_name, requested)
        if route_name == ask.GRAPH_ROUTE:
            got["body"]["mapping"]["u"]["message"]["content"]["parts"] = ["edited"]
        return got

    monkeypatch.setattr(world.account, "request", changed)
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 9
    assert capsys.readouterr().out == ""


def test_a_refused_fetch_names_the_routes_that_still_show_it(
        world, capsys, monkeypatch):
    # Finding 12:6: a fetch refused for a replied conversation the owner
    # changed names read and show, which show it as it stands.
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
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 9
    capsys.readouterr()
    assert f"ask.py read {conv}" in ask.main.next_move
    assert f"ask.py show {conv}" in ask.main.next_move


@pytest.mark.parametrize("argv", [["reply"], ["reply", "now"]])
def test_a_prompt_that_reads_as_reply_is_sent_by_prompt_file(world, capsys, argv):
    # Finding 12:5: `reply` is a subcommand word, so a prompt that begins
    # with it cannot be the argument; the refusal says to use --prompt-file.
    assert ask.main(argv) in (2, 10)
    assert "--prompt-file" in ask.main.next_move
    assert not world.windows[WORKER].typed


def test_a_reply_with_a_prompt_file_names_its_extra_argument(
        world, capsys, tmp_path):
    # Finding 34:3: the usage error names the argument to remove, which for
    # a reply follows its id, never the word reply itself.
    conv = start_conversation(world, capsys)
    path = tmp_path / "prompt.txt"
    path.write_text("More context.", encoding="utf-8")
    assert ask.main(["reply", conv, "--prompt-file", str(path), "extra"]) == 2
    err = capsys.readouterr().err
    assert "'extra' cannot also be given" in err
    assert "'reply'" not in err
    assert len(world.windows[WORKER].typed) == 1


def test_exit_5_meaning_covers_a_reply_whose_id_was_already_issued():
    # Finding 12:8: a reply's exit 5 comes after its id was issued by the
    # original send, so the meaning cannot say only that no id was printed.
    import client
    meaning = client.EXIT_MEANING[5]
    assert "reply" in meaning and "issued by its send" in meaning


def test_exit_5_meaning_gives_a_reply_the_next_move_its_next_line_gives(
        page, capsys, monkeypatch):
    # Finding 16:7: a reply's exit 5 says NEXT that the owner checks first,
    # so the caller's meaning of exit 5 gives that move, not a fetch first.
    import client
    conv = start_conversation(page, capsys)
    win = page.windows[WORKER]
    step = win.step
    def lost(name, js):
        got = step(name, js)
        if name == "send":
            win.hang = "check"
        return got
    monkeypatch.setattr(win, "step", lost)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    capsys.readouterr()
    assert ask.main.next_move == ask.CHECK_BEFORE_RESEND_NEXT
    meaning = client.EXIT_MEANING[5]
    assert "owner has checked" in meaning
    assert "fetch it before" not in meaning


def test_a_reply_keeps_its_exit_0_when_the_owner_adds_a_later_turn(
        world, capsys, monkeypatch):
    # Finding 13:5: as a send's (9:5), a reply's settled proof stops at its
    # own turn, so an owner's unanswered follow-up after the reply neither
    # holds the reply unsettled until the deadline nor is saved as its proof.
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
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 0
    assert capsys.readouterr().out == conv + "\n"
    assert [n["id"] for n in ask.issued_record(conv)["history"]] == [
        "root", "u", "a", "u2", "a2"]


@pytest.mark.parametrize("stored", ["typed", "other"])
def test_a_fetch_after_an_unknown_reply_checks_the_stored_turn(
        world, capsys, monkeypatch, stored):
    # Finding 13:6: a reply that exits 5 after its click leaves its typed
    # text's digest on the reply mark; the fetch its NEXT asks for saves the
    # new user turn only if it is exactly that reply, and refuses otherwise.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    win.lose = ["unreadable"]
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    assert capsys.readouterr().out == ""
    win.unreadable = False
    if stored == "other":
        world.account.conversations[conv][-1] = "Not the reply typed."
    before = ask.issued_record(conv)["history"]
    got = ask.main(["fetch", conv, "--port", str(WORKER)])
    captured = capsys.readouterr()
    if stored == "other":
        assert got == 9 and captured.out == ""
        assert "not the reply typed" in captured.err
        assert ask.issued_record(conv)["history"] == before
        return
    assert got == 0
    assert [t["user"] for t in json.loads(captured.out)["turns"]] == [
        PROMPT, "More context."]
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert world.account.conversations[conv] == [
        PROMPT, "More context.", "One more definition."]


def _reply_mark(conv):
    try:
        with open(ask.replied_file(conv), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


@pytest.mark.parametrize("earlier", ["never", "replied"])
def test_a_reply_whose_click_sent_nothing_leaves_the_reply_mark_as_it_was(
        world, capsys, monkeypatch, earlier):
    # Finding 14:5: the reply mark is left before the click; a click proven
    # not to have sent (exit 8) puts it back as it was, so an owner's later
    # turn is never refused as "not the reply typed".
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


@pytest.mark.parametrize("owner", [False, True])
def test_a_reply_registers_after_a_fetch_saved_past_its_turn(
        world, capsys, monkeypatch, owner):
    # Finding 14:6: a fetch on another window between the reply's click and
    # its registration can save the proof through the reply's answer (and an
    # owner's later turn); the reply's own proofs are then already covered,
    # not "earlier turns changed", and its answer is its own turn's.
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


@pytest.mark.parametrize("pending", ["unfinished", "unanswered"])
def test_a_reply_after_an_owner_turn_still_being_written_is_not_refused(
        world, capsys, monkeypatch, pending):
    # Finding 15:5: an unchanged saved branch followed by an owner turn still
    # being written contradicts nothing saved: nothing sent, exit 8, never 9,
    # and once it is written the reply goes the gained-turns way.
    conv = start_conversation(world, capsys)
    world.account.conversations[conv] = [PROMPT, "the owner's follow-up"]
    request = world.account.request

    def writing(route_name, requested):
        got = request(route_name, requested)
        if route_name == ask.GRAPH_ROUTE:
            mapping = got["body"]["mapping"]
            if pending == "unfinished":
                mapping["a2"]["message"]["status"] = "in_progress"
            else:
                mapping["u2"]["children"] = []
                del mapping["a2"]
                got["body"]["current_node"] = "u2"
        return got

    monkeypatch.setattr(world.account, "request", writing)
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "still being written" in captured.err
    assert "do not retry" not in (ask.main.next_move or "")
    assert world.windows[WORKER].typed == [PROMPT]
    monkeypatch.setattr(world.account, "request", request)
    assert ask.main(["reply", conv, "More context."]) == 8
    assert "gained turns" in capsys.readouterr().err


def test_a_fetch_refusing_an_unknown_reply_names_the_mark_that_releases_it(
        world, capsys):
    # Finding 15:7: after a reply exits 5 whose click in fact sent nothing,
    # the owner's own later turn is refused as not the reply typed; NEXT
    # names the mark, and once the owner empties it a fetch saves that turn
    # and a later reply goes ahead.
    conv = start_conversation(world, capsys)
    win = world.windows[WORKER]
    win.lose = ["unreadable"]
    assert ask.main(["reply", conv, "More context.", "--timeout", "30"]) == 5
    capsys.readouterr()
    win.unreadable = False
    world.account.conversations[conv][-1] = "the owner's own turn"
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 9
    assert "not the reply typed" in capsys.readouterr().err
    assert ask.replied_file(conv) in ask.main.next_move
    assert "never resend" in ask.main.next_move
    with open(ask.replied_file(conv), "w", encoding="utf-8"):
        pass
    assert ask.main(["fetch", conv, "--port", str(WORKER)]) == 0
    assert "the owner's own turn" in capsys.readouterr().out
    assert ask.main(["reply", conv, "One more definition."]) == 0
    assert world.account.conversations[conv][-1] == "One more definition."
