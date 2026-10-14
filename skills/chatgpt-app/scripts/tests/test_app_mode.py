"""A page in the app's Codex mode is never taken for a leftover page.

Since each managed port runs on its own CODEX_HOME (2026-10-13), a fresh home
comes up in the app's Codex mode, where the ChatGPT model picker is absent;
the claim read that as "a closed window's leftover page", opened a window,
grew a second instance and waited out its 900 s deadline. These pin the
repair: every start writes ChatGPT mode into the home's config.toml, a
managed page still in Codex mode is switched by its mode button before it is
claimed, and a page that stays in Codex mode, or is the owner's, is refused
at once by name. The mode is read by read_state's own JavaScript from a model
of the measured markup (mode_page.js), not stubbed. No app, no network.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tomllib

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ask  # noqa: E402
from test_ask import _FakeLock, _offline_app_world  # noqa: E402,F401

REAL_POPEN = subprocess.Popen


class ModePage:
    """One page of mode_page.js, driven by ask.py's own JavaScript."""

    SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "mode_page.js")

    def __init__(self, name):
        node = shutil.which("node")
        assert node, "node runs read_state's JavaScript; it is not on PATH"
        # Started with the real Popen: the app fixture forbids subprocesses.
        self.proc = REAL_POPEN([node, self.SCRIPT], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True)
        self._ask({"page": name})

    def _ask(self, req):
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        out = json.loads(self.proc.stdout.readline())
        assert "error" not in out, out["error"]
        return out.get("value")

    def evaluate(self, src):
        return self._ask({"src": src})

    def events(self):
        return self._ask({"events": True})

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=5)


@pytest.fixture
def pages():
    made = []

    def make(name):
        made.append(ModePage(name))
        return made[-1]
    yield make
    for page in made:
        page.close()


# ---- detection, from the markup ----------------------------------------

@pytest.mark.parametrize("name", ["codex", "codex-en"])
def test_a_codex_mode_page_is_named_codex_and_is_not_live(pages, name):
    state = ask.read_state(pages(name))
    assert state["app_mode"] == "codex"
    assert state["composer"] is True and state["picker"] is None
    # The intelligence button carries the effort attribute in Codex mode too.
    assert state["effort"] == "low"
    assert not ask.window_live(state)


def test_a_chatgpt_mode_page_is_named_chatgpt_and_is_live(pages):
    # Its picker also carries data-codex-intelligence-trigger, and the hidden
    # Codex mode button stays in the DOM: neither makes it Codex.
    state = ask.read_state(pages("chatgpt"))
    assert state["app_mode"] == "chatgpt"
    assert state["picker"] == "中程度" and state["effort"] == "medium"
    assert ask.window_live(state)


@pytest.mark.parametrize("name", ["leftover", "no-trigger"])
def test_a_page_without_a_visible_mode_button_has_no_mode(pages, name):
    state = ask.read_state(pages(name))
    assert state["app_mode"] is None
    assert not ask.window_live(state)


# ---- the switch --------------------------------------------------------

@pytest.fixture
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(ask.time, "sleep", lambda s: slept.append(s))
    return slept


def test_the_switch_opens_the_mode_menu_and_picks_chatgpt(pages, no_sleep):
    page = pages("codex")
    state, why = ask.switch_to_chatgpt(page)
    assert why is None
    assert state["app_mode"] == "chatgpt" and ask.window_live(state)
    assert page.events() == [["pointerdown", "Codex"], ["click", ""]]


def test_a_switch_that_does_not_take_is_bounded_and_says_so(pages, no_sleep):
    page = pages("stuck")
    state, why = ask.switch_to_chatgpt(page, wait_s=3)
    assert state["app_mode"] == "codex"
    assert "did not read ChatGPT mode" in why
    assert sum(no_sleep) <= 3 + 3 + 0.5


def test_a_page_with_no_mode_button_is_not_clicked(pages, no_sleep):
    page = pages("no-trigger")
    _state, why = ask.switch_to_chatgpt(page)
    assert "mode menu did not open" in why
    assert page.events() == []


class _Dropped:
    """A page whose connection drops at the `at`-th evaluate."""

    def __init__(self, page, at):
        self.page, self.at, self.calls = page, at, 0

    def evaluate(self, src):
        self.calls += 1
        if self.calls >= self.at:
            raise ConnectionResetError(54, "Connection reset by peer")
        return self.page.evaluate(src)


@pytest.mark.parametrize("at", [1, 2, 3])
def test_a_switch_whose_connection_drops_says_so(pages, no_sleep, at):
    _state, why = ask.switch_to_chatgpt(_Dropped(pages("codex"), at))
    assert why and "connection" in why and "ConnectionResetError" in why


def _silent_ws():
    """ask.py's own WS on a socket whose peer never answers (no network)."""
    import socket
    ours, peer = socket.socketpair()
    ws = ask.WS.__new__(ask.WS)
    ws.sock, ws._buf, ws._id, ws.path = ours, b"", 0, "/devtools/page/p"
    ws.deadline, ws.timed_out = None, False
    return ws, peer


def test_a_switch_on_a_page_that_never_answers_ends_by_the_clock():
    import time as real_time
    ws, peer = _silent_ws()
    try:
        start = real_time.monotonic()
        _state, why = ask.switch_to_chatgpt(ws, wait_s=1)
        took = real_time.monotonic() - start
        assert took <= 1 + ask.MODE_MENU_S + 0.5, took
        assert why and "did not answer" in why
        # A frame cut short leaves the stream unreadable: the connection is
        # dropped, and a later call raises at once without touching it.
        assert ws.timed_out and ws.sock.fileno() == -1 and ws.deadline is None
        with pytest.raises(TimeoutError):
            ws.evaluate("1")
    finally:
        ws.sock.close()
        peer.close()


def test_a_switch_is_bounded_by_the_clock_not_by_counts(pages, monkeypatch):
    # Sleeps that take no time and reads that each take two seconds: the
    # counts alone would allow 3 + 2 * wait_s reads.
    page = pages("stuck")
    clock = [0.0]
    monkeypatch.setattr(ask.time, "sleep", lambda s: None)
    monkeypatch.setattr(ask.time, "monotonic", lambda: clock[0])
    real = page.evaluate

    def slow(src):
        clock[0] += 2
        return real(src)
    page.evaluate = slow
    _state, why = ask.switch_to_chatgpt(page, wait_s=3)
    assert why and clock[0] <= 3 + ask.MODE_MENU_S + 2


# ---- the claim ---------------------------------------------------------

def _claim_world(monkeypatch, pages, layout, owner=()):
    """`layout` maps port -> page name; `owner` lists ports the owner runs."""
    events = []
    made = {}
    clock = [0.0]

    def sleep(s):
        events.append(("sleep", s))
        clock[0] += s
    # A fake clock: before the repair these claims waited out the deadline.
    monkeypatch.setattr(ask.time, "time", lambda: clock[0])
    monkeypatch.setattr(ask.time, "sleep", sleep)
    monkeypatch.setattr(ask, "port_alive", lambda p=None: p in layout)
    monkeypatch.setattr(ask, "managed_ports",
                        lambda alive_only=True: sorted(
                            p for p in layout if p in ask.MANAGED_PORTS))
    monkeypatch.setattr(ask, "signing_in", lambda p: False)
    monkeypatch.setattr(ask, "on_home", lambda p: p in ask.MANAGED_PORTS
                        and p not in owner)
    monkeypatch.setattr(ask, "chat_targets", lambda p: [{"id": f"W{p}"}])
    monkeypatch.setattr(ask, "WindowLock", _FakeLock)
    monkeypatch.setattr(ask, "mark_used", lambda p: None)

    def connect(target):
        port = int(target["id"][1:])
        if port not in made:
            made[port] = pages(layout[port])
        return made[port]
    monkeypatch.setattr(ask, "connect", connect)
    monkeypatch.setattr(ask, "open_window", lambda p: (
        events.append(("open", p)), (None, "no new window"))[-1])
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (
        events.append(("grow",)), (None, "at the cap"))[-1])
    return events, made


def test_a_managed_codex_page_is_switched_then_claimed(monkeypatch, pages):
    events, made = _claim_world(monkeypatch, pages, {9336: "codex"})
    ws, target, lock = ask.claim(wait=900)
    assert ws is made[9336] and target["port"] == 9336
    assert ask.read_state(ws)["app_mode"] == "chatgpt"
    assert events == [("sleep", 0.5)] * len(events), "no open, no growth"


def test_a_codex_page_that_stays_codex_is_refused_at_once(monkeypatch, pages):
    events, _made = _claim_world(monkeypatch, pages, {9336: "stuck"})
    ws, reason, lock = ask.claim(wait=900)
    assert ws is None and lock is None
    assert "Codex mode" in reason and "leftover" not in reason
    assert not [e for e in events if e[0] in ("open", "grow")]
    # Bounded by the switch alone, never by the claim's deadline.
    assert sum(e[1] for e in events if e[0] == "sleep") <= 3 + ask.MODE_SWITCH_S
    assert ask.claim.wrong_mode == (9336, True)


def test_a_named_codex_window_is_never_claimed_unswitched(monkeypatch, pages):
    _claim_world(monkeypatch, pages, {9336: "stuck"})
    ws, reason, _lock = ask.claim(9336, window="W9336", wait=900, pinned=True)
    assert ws is None and "Codex mode" in reason


def test_a_named_managed_codex_window_is_switched_then_claimed(monkeypatch, pages):
    _claim_world(monkeypatch, pages, {9336: "codex"})
    ws, target, _lock = ask.claim(9336, window="W9336", wait=900, pinned=True)
    assert ws is not None and ask.read_state(ws)["app_mode"] == "chatgpt"


def test_the_owners_codex_window_is_refused_and_never_switched(monkeypatch, pages):
    events, made = _claim_world(monkeypatch, pages, {9334: "codex"})
    ws, reason, _lock = ask.claim(9334, wait=900, pinned=True)
    assert ws is None
    assert "Codex mode" in reason and "not a managed instance" in reason
    assert made[9334].events() == [], "the owner's app is never clicked"
    assert ask.claim.wrong_mode == (9334, False)
    assert events == []


def test_a_chatgpt_page_is_claimed_without_touching_its_mode(monkeypatch, pages):
    events, made = _claim_world(monkeypatch, pages, {9336: "chatgpt"})
    ws, _target, _lock = ask.claim(wait=900)
    assert ws is made[9336] and made[9336].events() == []
    assert events == []


def test_a_closed_windows_leftover_page_is_still_skipped(monkeypatch, pages):
    _claim_world(monkeypatch, pages, {9336: "leftover"})
    ws, reason, _lock = ask.claim(wait=0)
    assert ws is None and "closed window's leftover page" in reason


def test_a_send_refused_for_codex_mode_exits_1_naming_the_next_step(
        monkeypatch, pages, capsys):
    _claim_world(monkeypatch, pages, {9336: "stuck"})
    monkeypatch.setattr(ask, "run_prompt",
                        lambda *a, **k: pytest.fail("nothing is sent"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "hello"])
    assert ask.run() == 1
    err = capsys.readouterr().err.splitlines()
    assert "Codex mode" in err[-2]
    assert err[-1].startswith("NEXT:") and "ask.py down --port 9336" in err[-1]


def test_a_switch_whose_connection_drops_is_refused_by_mode(
        monkeypatch, pages, capsys):
    _claim_world(monkeypatch, pages, {9336: "codex"})
    plain = ask.connect
    monkeypatch.setattr(ask, "connect",
                        lambda t: _Dropped(plain(t), at=3))
    monkeypatch.setattr(ask, "run_prompt",
                        lambda *a, **k: pytest.fail("nothing is sent"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "hello"])
    assert ask.run() == 1
    assert ask.claim.wrong_mode == (9336, True)
    err = capsys.readouterr().err.splitlines()
    assert "Codex mode" in err[-2] and "ConnectionResetError" in err[-2]
    assert err[-1].startswith("NEXT:") and "ask.py down --port 9336" in err[-1]


def test_the_owners_refusal_names_a_managed_send(monkeypatch, pages, capsys):
    _claim_world(monkeypatch, pages, {9334: "codex"})
    monkeypatch.setattr(sys, "argv", ["ask.py", "--port", "9334", "hello"])
    assert ask.run() == 1
    last = capsys.readouterr().err.splitlines()[-1]
    assert last.startswith("NEXT:") and "no --port or --window" in last


def test_the_page_is_in_chatgpt_mode_before_effort_is_set(monkeypatch, pages):
    _claim_world(monkeypatch, pages, {9336: "codex"})
    seen = []

    def run_prompt(ws, target, prompt, **kw):
        # run_prompt is where the effort is set (ensure_effort).
        seen.append(ask.read_state(ws)["app_mode"])
        return 0
    monkeypatch.setattr(ask, "run_prompt", run_prompt)
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)
    monkeypatch.setattr(sys, "argv", ["ask.py", "hello"])
    ask.run()
    assert seen == ["chatgpt"]


# ---- launch ------------------------------------------------------------

def test_launch_stops_waiting_on_a_page_that_stays_in_codex_mode(
        monkeypatch, pages):
    slept = []
    page = pages("stuck")
    monkeypatch.setattr(ask.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setattr(ask, "port_alive", lambda p=None: bool(slept))
    monkeypatch.setattr(ask, "main_target", lambda p=None: {"id": "W"})
    monkeypatch.setattr(ask, "connect", lambda t: page)
    monkeypatch.setattr(ask, "app_running", lambda: False)
    monkeypatch.setattr(ask.subprocess, "run", lambda *a, **k: None)
    ok, msg = ask.launch(9336, wait_s=40, profile="/tmp/p", home="/tmp/h")
    assert ok and "Codex mode" in msg
    assert len(slept) == 3


# ---- the persisted setting --------------------------------------------

def _mode(home):
    with open(os.path.join(home, "config.toml"), "rb") as handle:
        return tomllib.load(handle)


def test_a_fresh_home_is_started_in_chatgpt_mode(tmp_path):
    home = ask.prepare_home(9336)
    assert home.startswith(ask.HOMES_DIR + os.sep)
    assert _mode(home) == {"desktop": {"conversationDetailMode": "STEPS_PROSE",
                                       "composerPlainTextMode": True}}
    assert ask.desktop_settings(home) == ask.DESKTOP_SETTINGS
    mode = os.stat(os.path.join(home, "config.toml")).st_mode
    assert stat.S_IMODE(mode) == 0o600


def test_a_codex_setting_is_replaced_and_nothing_else_moves(tmp_path):
    home = str(tmp_path / "h")
    os.makedirs(home)
    text = ('notify = ["x"]\n\n[desktop]\nfollowUpQueueMode = "queue"\n'
            'conversationDetailMode = "STEPS_COMMANDS"\n'
            'composerPlainTextMode = false\n'
            '"ambient-suggestions-enabled" = false\n\n'
            '[plugins."a@b"]\nenabled = true\n')
    with open(os.path.join(home, "config.toml"), "w") as handle:
        handle.write(text)
    assert ask.set_chatgpt_mode(home) is None
    got = _mode(home)
    assert got["desktop"] == {"followUpQueueMode": "queue",
                              "conversationDetailMode": "STEPS_PROSE",
                              "composerPlainTextMode": True,
                              "ambient-suggestions-enabled": False}
    assert got["notify"] == ["x"] and got["plugins"] == {"a@b": {"enabled": True}}


@pytest.mark.parametrize("text", [
    '[desktop]\nfollowUpQueueMode = "queue"\n\n[mcp_servers.x]\ncommand = "y"\n',
    '[mcp_servers.x]\ncommand = "y"',
])
def test_the_setting_is_added_to_a_config_without_it(tmp_path, text):
    home = str(tmp_path / "h")
    os.makedirs(home)
    with open(os.path.join(home, "config.toml"), "w") as handle:
        handle.write(text)
    before = tomllib.loads(text)
    assert ask.set_chatgpt_mode(home) is None
    got = _mode(home)
    assert got["desktop"].pop("conversationDetailMode") == "STEPS_PROSE"
    assert got["desktop"].pop("composerPlainTextMode") is True
    assert got == dict(before, desktop=before.get("desktop", {}))


@pytest.mark.parametrize("text", [
    'desktop = { followUpQueueMode = "queue" }\n',
    'desktop.followUpQueueMode = "queue"\n',
    'this is not toml\n',
])
def test_a_config_it_cannot_edit_safely_is_left_as_it_was(tmp_path, text):
    home = str(tmp_path / "h")
    os.makedirs(home)
    path = os.path.join(home, "config.toml")
    with open(path, "w") as handle:
        handle.write(text)
    assert ask.set_chatgpt_mode(home)
    with open(path) as handle:
        assert handle.read() == text
    assert os.listdir(home) == ["config.toml"], "no temporary copy is left"


def test_a_home_already_in_chatgpt_mode_is_not_rewritten(tmp_path):
    home = str(tmp_path / "h")
    os.makedirs(home)
    path = os.path.join(home, "config.toml")
    with open(path, "w") as handle:
        handle.write('[desktop]\nconversationDetailMode = "STEPS_PROSE" # kept\n'
                     'composerPlainTextMode = true\n')
    os.utime(path, (1, 1))
    assert ask.set_chatgpt_mode(home) is None
    assert os.stat(path).st_mtime == 1


def test_a_home_in_chatgpt_mode_without_the_plain_text_composer_gets_it(
        tmp_path):
    # A home an older ask.py prepared holds the mode alone; the composer's
    # plain-text mode is added and the mode line is left as it was.
    home = str(tmp_path / "h")
    os.makedirs(home)
    path = os.path.join(home, "config.toml")
    with open(path, "w") as handle:
        handle.write('[desktop]\nconversationDetailMode = "STEPS_PROSE" # kept\n')
    assert ask.desktop_settings(home) == {"conversationDetailMode": "STEPS_PROSE",
                                          "composerPlainTextMode": None}
    assert ask.set_chatgpt_mode(home) is None
    with open(path) as handle:
        assert '"STEPS_PROSE" # kept' in handle.read()
    assert ask.desktop_settings(home) == ask.DESKTOP_SETTINGS


@pytest.mark.parametrize("value", ["1", "1.0"])
def test_plain_text_mode_requires_a_boolean_not_an_equal_number(tmp_path, value):
    home = tmp_path / "home"
    home.mkdir()
    path = home / "config.toml"
    path.write_text('[desktop]\nconversationDetailMode = "STEPS_PROSE"\n'
                    f'composerPlainTextMode = {value}\n')
    assert ask.set_chatgpt_mode(str(home)) is None
    assert ask.desktop_settings(str(home))["composerPlainTextMode"] is True
