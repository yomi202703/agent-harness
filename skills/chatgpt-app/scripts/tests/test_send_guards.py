"""Guards of the send against a stand-in app (d-ah-20261014-133351).

The real ask.main() runs -- claim, run_prompt, the check, the issued record
-- against a small model of the app: chat windows that answer the JavaScript
ask.py sends over CDP by what each evaluation asks for, and a server that
answers the conversation reads of the app's request service. No app, no
process, no network. What the guards hold is in _dev/plan/test-reset-design.md
section 4: isolation (4.1) and an unknown outcome never reported as a stored
mismatch (4.3); and section 5: argv and file input load the same prompt.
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
            return {"body": {"status": self.stream}}

        def message(mid, role, text, **more):
            return {"id": mid, "author": {"role": role}, "status": ask.FINISHED,
                    "content": {"content_type": "text", "parts": [text]},
                    "create_time": 1000.0, "update_time": 1000.0,
                    "recipient": "all", "weight": 1.0,
                    "metadata": {"turn_exchange_id": "k1"},
                    "end_turn": None, "channel": None, **more}

        mapping = {
            "root": {"id": "root", "message": None, "parent": None,
                     "children": ["u"]},
            "u": {"id": "u", "parent": "root", "children": ["a"],
                  "message": message("u", "user", self.conversations[conv])},
            "a": {"id": "a", "parent": "u", "children": [],
                  "message": message("a", "assistant", "2", end_turn=True,
                                     channel="final")},
        }
        return {"body": {"conversation_id": conv, "title": "t",
                         "create_time": 999.0, "update_time": 1000.0,
                         "current_node": "a", "mapping": mapping}}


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

    def shown(self):
        return None if self.hidden else self.conv

    def snapshot(self):
        return {"href": (cdp.CONVERSATION_URL + self.shown()) if self.shown()
                else cdp.MAIN_URL, "row": self.row(),
                "state": {k: self.state()[k] for k in ask.NEW_CHAT_STATE}}

    def row(self):
        return ask.CONVERSATION_PREFIX + self.shown() if self.shown() else None

    def state(self):
        turns = 1 if self.shown() else 0
        return {"app_mode": "chatgpt", "last_turn": "k1" if turns else None,
                "last_answered": bool(turns), "composer": True, "login": False,
                "temporary": False, "picker": "極高", "effort": "max",
                "user_turns": turns, "assistant_turns": turns,
                "generating": False, "streaming": 0, "policy": False}

    def cmd(self, method, params=None):
        # Page.navigate to MAIN_URL: the claim's reset of a used window.
        assert (method, params) == ("Page.navigate", {"url": cdp.MAIN_URL})
        self.conv = None
        return {}

    def evaluate(self, js):
        self.evaluations += 1
        if self.unreadable:
            raise cdp.CDPError("the page did not answer")
        if "send_registered: true" in js:
            return json.dumps(dict(self.snapshot(), send_registered=True))
        self.hidden = False
        if "Request.safeGet" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            return json.dumps(self.account.request(args["route"],
                                                   args["conversation_id"]))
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

    def step(self, name, js):
        """The insertion takes the step's prompt; the send sends it."""
        marker = f"send_guard_{name}"
        if name == "insert":
            # JSON on one line: the prompt's own newlines are escaped.
            self.composer = json.loads(
                re.search(r"const PROMPT = (.*);\n", js).group(1))
            return {marker: True, "ok": True}
        if name == "abandon":
            self.composer = ""
            return {marker: True, "ok": True, "cleared": True}
        self.clicks += 1
        lost = self.lose.pop(0) if self.lose else None
        if lost != "not clicked":
            self.typed.append(self.composer)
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
                           connected=connected, issued=issued)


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
    assert rc == 5, f"exit {rc}, not the unknown outcome's 5: {captured.err}"
    assert "c-0001" in captured.err, captured.err
    if timeout == 600:
        assert "unknown" in captured.err
        assert "TIMEOUT" not in captured.err, "the deadline was not met"
    else:
        assert "TIMEOUT" in captured.err
    next_line = captured.err.splitlines()[-1]
    assert next_line.startswith("NEXT: ")
    assert "must not be resent before the owner has checked" in next_line
    assert "rerun" not in next_line and "longer --timeout" not in next_line
    assert captured.out == "" and world.issued() == []
    assert world.windows[WORKER].typed == [PROMPT], "sent once, never again"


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
