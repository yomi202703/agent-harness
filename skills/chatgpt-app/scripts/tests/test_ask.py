"""Pure logic and app workflows exercised with fakes, never the real app."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

_real_quit_if_free = ask.quit_if_free
_real_saved_conversation_id = ask.saved_conversation_id


@pytest.fixture(autouse=True)
def _offline_app_world(monkeypatch, tmp_path):
    """A unit test must never reach the owner's app or the shared reaper."""
    def unmocked(*args, **kwargs):
        pytest.fail("unmocked network or subprocess call in an app unit test")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    monkeypatch.setattr(ask, "LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)


def test_only_the_bare_index_page_is_the_chat_window():
    assert cdp.is_main_target({"type": "page", "url": "app://-/index.html"})
    assert not cdp.is_main_target(
        {"type": "page", "url": "app://-/index.html?initialRoute=%2Favatar-overlay"})
    assert not cdp.is_main_target(
        {"type": "page", "url": "app://-/detached-window.html?initialRoute=%2Fdetached-window"})
    assert not cdp.is_main_target({"type": "webview", "url": "app://-/index.html"})


def test_launch_passes_the_port_to_the_app_not_to_open():
    cmd = ask.launch_command(9999)
    assert cmd[:4] == ["open", "-g", "-a", ask.APP]   # -g: never steal the screen
    assert cmd[cmd.index("--args") + 1] == "--remote-debugging-port=9999"


def test_launch_leaves_a_running_app_alone_and_grows_instead(monkeypatch):
    # The owner opened the app from the Dock: no port, and none can be added.
    monkeypatch.setattr(ask, "port_alive", lambda port=None: False)
    monkeypatch.setattr(ask, "app_running", lambda: True)
    called = []
    monkeypatch.setattr(ask.subprocess, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (
        9336, "started a headless instance on port 9336"))
    ok, msg = ask.launch()
    assert ok is True
    assert "9336" in msg
    assert "Quit" not in msg
    assert called == [], "the owner's app is never relaunched or killed"


def test_usage_error_is_exit_2(capsys):
    assert ask.main([]) == 2
    assert ask.main(["--bogus", "x"]) == 2


def test_selectors_are_the_measured_app_hooks():
    # The app is not chatgpt.com: no #prompt-textarea, no data-testid.
    assert "prompt-textarea" not in ask.COMPOSER
    assert "data-testid" not in ask.COMPOSER
    # 26.924: one [data-turn-key] per exchange, many assistant blocks in it.
    assert ask.ASSISTANT_BLOCK == '[data-markdown-text-style="assistant-message"]'
    assert ask.USER_TURN == "[data-user-message-bubble]"
    assert ask.TURN == "[data-turn-key]"


def test_a_second_instance_needs_its_own_profile_and_open_n():
    cmd = ask.launch_command(9335, profile="/tmp/codex-seat2")
    assert cmd[:5] == ["open", "-n", "-g", "-a", ask.APP]
    assert "--user-data-dir=/tmp/codex-seat2" in cmd
    assert "--remote-debugging-port=9335" in cmd


def test_launch_lets_a_second_instance_past_the_running_app_guard(monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: False)
    monkeypatch.setattr(ask, "app_running", lambda: True)
    called = []
    monkeypatch.setattr(ask.subprocess, "run", lambda *a, **k: called.append(a))
    ask.launch(9335, wait_s=0, profile="/tmp/codex-seat2")
    assert called, "a profiled launch is a new instance, not the running app"


def test_windows_are_ordered_by_id_not_by_activation():
    listed = [{"type": "page", "url": cdp.MAIN_URL, "id": "F6"},
              {"type": "page", "url": cdp.MAIN_URL, "id": "A1"},
              {"type": "page", "url": cdp.MAIN_URL + "?initialRoute=x", "id": "B2"}]
    got = sorted((t for t in listed if cdp.is_main_target(t)), key=lambda t: t["id"])
    assert [t["id"] for t in got] == ["A1", "F6"]


def test_a_closed_window_leaves_a_page_that_is_not_live():
    # Composer still in the DOM, header no longer rendering: nothing generates.
    assert ask.window_live({"composer": True, "picker": "5.6 高"})
    assert not ask.window_live({"composer": True, "picker": ""})
    assert not ask.window_live({"composer": False, "picker": "5.6 高"})


def test_flags_are_read_after_the_subcommand_too(monkeypatch):
    seen = {}
    monkeypatch.setattr(ask, "launch",
                        lambda port=None, profile=None, **kw: (
                            seen.update(port=port, profile=profile), (True, "ok"))[1])
    assert ask.main(["up", "--port", "9335", "--profile", "/tmp/p"]) == 0
    assert seen == {"port": 9335, "profile": "/tmp/p"}


def test_headless_is_a_launch_flag_on_a_second_instance_only():
    cmd = ask.launch_command(9336, profile="/tmp/codex-hl", headless=True)
    assert "--headless=new" in cmd
    assert "--headless=new" not in ask.launch_command(9336, profile="/tmp/codex-hl")
    # The owner's own app is never launched headless by accident.
    assert "--headless=new" not in ask.launch_command(9334)


def test_managed_instances_live_under_the_cache_dir_and_are_capped():
    assert ask.managed_profile(9336).startswith(ask.CACHE_DIR)
    assert 9334 not in ask.MANAGED_PORTS   # never the owner's own app
    assert ask.DEFAULT_MAX_INSTANCES <= len(ask.MANAGED_PORTS)


def test_growth_stops_at_max_instances(monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: True)
    launched = []
    monkeypatch.setattr(ask, "launch", lambda *a, **k: launched.append(a))
    port, msg = ask.grow(max_instances=1)
    assert port is None and "max-instances" in msg and launched == []


def test_a_pinned_port_never_grows_an_instance(monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: False)
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [])
    grew = []
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (grew.append(a), (None, "x"))[1])
    ws, reason, lock = ask.claim(9335, wait=0, pinned=True)
    assert ws is None and grew == []


def test_a_menu_click_puts_the_screen_back(monkeypatch):
    """Raising the app is the only screen-stealing route left; it is undone."""
    restored = []
    monkeypatch.setattr(ask, "_focus_now", lambda: ("wezterm-gui", "1"))
    monkeypatch.setattr(ask, "_focus_restore",
                        lambda proc, space: restored.append((proc, space)))
    monkeypatch.setattr(ask.subprocess, "run",
                        lambda *a, **k: type("R", (), {"stdout": "ok", "stderr": ""})())
    assert ask.menu_click(123, 3, ["x"]) == "ok"
    assert restored == [("wezterm-gui", "1")]
    restored.clear()
    ask.menu_click(123, 3, ["x"], keep_focus=False)
    assert restored == []


def test_launch_does_not_send_the_owner_to_quit_an_app_that_is_reachable(monkeypatch):
    """One dead port is not an outage.

    The default port being dead while a managed instance is up is the normal
    state after any parallel run, and a prompt with no --port would still
    land. The refusal that tells the owner to Cmd+Q must not fire there.
    """
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port == 9336)
    monkeypatch.setattr(ask, "app_running", lambda: True)
    called = []
    monkeypatch.setattr(ask.subprocess, "run", lambda *a, **k: called.append(a))
    ok, msg = ask.launch(9334)
    assert ok is True
    assert "9336" in msg and "Quit" not in msg and "Cmd+Q" not in msg
    assert called == [], "nothing to launch when an instance is already up"


def test_status_on_a_dead_port_names_the_instance_that_is_alive(monkeypatch, capsys):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port == 9336)
    monkeypatch.setattr(ask, "attach", lambda port=None, window=None: (None, "not reachable"))
    assert ask.main(["status", "--port", "9335"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["alive"] is False
    assert out["alive_elsewhere"] == [9336]
    assert "9336" in out["reason"]


def test_effort_never_steps_onto_the_locked_pro_stop():
    # Past 極高 is Pro: locked on the plan, and landing there reads "medium".
    assert ask.EFFORT_STEPS[-1] == "max"
    assert ask.DEFAULT_EFFORT == "max"


def test_effort_flag_rejects_an_unknown_level():
    assert ask.main(["--effort", "pro", "x"]) == 2


# --- a reply is only ever a turn this send produced (2026-09-30) ---

class _FakeWS:
    """Enough of the ws surface for poll_reply and new_chat.

    `states` is consumed one read_state at a time; the last one repeats.
    `tail` is what last_assistant_text would return -- the open
    conversation's last assistant message.
    """

    def __init__(self, states, tail="", clicks_clear_after=None):
        self.states = list(states)
        self.tail = tail
        self.clicks = 0
        self.clicks_clear_after = clicks_clear_after

    def evaluate(self, js):
        if "innerText" in js and "click()" in js:
            self.clicks += 1
            if (self.clicks_clear_after is not None
                    and self.clicks >= self.clicks_clear_after):
                self.states = [{"user_turns": 0, "assistant_turns": 0}]
            return None
        st = self.states[0] if len(self.states) == 1 else self.states.pop(0)
        return json.dumps(st)


def test_a_send_that_draws_no_turn_returns_no_reply(monkeypatch):
    # The failure this guards: generating flickers, no assistant turn ever
    # lands, and the conversation already held someone else's answer.
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    monkeypatch.setattr(ask, "last_assistant_text",
                        lambda ws: "an unrelated conversation's last answer")
    ws = _FakeWS([{"user_turns": 1, "assistant_turns": 3, "generating": False,
                   "streaming": 0}])
    text, settled = ask.poll_reply(ws, base_assistant=3, timeout=0.01)
    assert text == ""
    assert settled is False


def test_a_partial_reply_from_a_real_new_turn_is_still_returned(monkeypatch):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    monkeypatch.setattr(ask, "last_assistant_text", lambda ws: "half an answer")
    ws = _FakeWS([{"user_turns": 1, "assistant_turns": 4, "generating": True,
                   "streaming": 1}])
    text, settled = ask.poll_reply(ws, base_assistant=3, timeout=0.01)
    assert text == "half an answer"
    assert settled is False


# --- --new is answered at the claim, not by a click (2026-09-30) ------------
# Measured on the owner's app: the New chat button is found and clicked and the
# conversation does not clear. A window open_window made is a clean chat, so
# --new claims one of those instead.

class _FakeLock:
    def __init__(self, port, target_id):
        self.target_id = target_id
        self.released = False

    def acquire(self, block=False):
        return True

    def release(self):
        self.released = True


def _stub_claim_world(monkeypatch, windows, states, opened=None):
    """Wire claim()'s world: `windows` per port, `states` per target id."""
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    monkeypatch.setattr(ask, "port_alive", lambda port=None: True)
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [])
    monkeypatch.setattr(ask, "chat_targets", lambda port: list(windows))
    monkeypatch.setattr(ask, "WindowLock", _FakeLock)
    monkeypatch.setattr(ask, "connect", lambda target: target["id"])
    monkeypatch.setattr(ask, "read_state", lambda ws: dict(states[ws]))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))

    def _open(port=ask.PORT, wait_s=25):
        if opened is None:
            return None, "the app refused"
        windows.append(opened)
        states[opened["id"]] = {"composer": True, "picker": "max", "user_turns": 0,
                                "assistant_turns": 0}
        return opened, "ok"

    monkeypatch.setattr(ask, "open_window", _open)


def test_new_claims_a_clean_window_over_the_owners_conversation(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    clean = {"id": "BBBB2222", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4},
              "BBBB2222": {"composer": True, "picker": "max", "user_turns": 0,
                           "assistant_turns": 0}}
    _stub_claim_world(monkeypatch, [busy, clean], states)
    ws, target, lock = ask.claim(fresh=True, wait=0)
    assert target["id"] == "BBBB2222"      # never the owner's live thread
    assert lock.target_id == "BBBB2222"    # and the lock is on what we took


def test_new_opens_a_window_when_every_one_carries_a_conversation(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    fresh = {"id": "CCCC3333", "url": "app://-/index.html"}
    _stub_claim_world(monkeypatch, [busy], states, opened=fresh)
    ws, target, lock = ask.claim(fresh=True, wait=0)
    assert target["id"] == "CCCC3333"


def test_new_says_which_window_it_refused_when_it_cannot_open_one(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states, opened=None)
    ws, reason, lock = ask.claim(fresh=True, wait=0)
    assert ws is None and lock is None
    assert "already carries a conversation" in reason
    assert "could not open a new chat window" in reason


def test_a_named_window_with_a_conversation_is_refused_not_typed_into(monkeypatch):
    # A named window gets the same freshness as any other. One that is not a
    # managed worker is never reset, so the claim ends at once.
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, reason, lock = ask.claim(window="aaaa", fresh=True, wait=60)
    assert ws is None and "--continue" in reason


def test_continue_takes_the_named_window_with_its_conversation(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, target, lock = ask.claim(window="aaaa", fresh=False, wait=0)
    assert target["id"] == "AAAA1111"


def test_without_new_a_conversation_is_still_claimable(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, target, lock = ask.claim(wait=0)
    assert target["id"] == "AAAA1111"


def test_new_opens_a_window_on_a_managed_port_when_the_owners_port_is_dead(
        monkeypatch):
    # r41's outside seat holed here. The owner launches the app from the Dock,
    # so PORT carries no debug port and every window that exists belongs to a
    # managed instance. Once each of those had answered one prompt, --new found
    # only conversations and had nowhere to open a clean chat: the fallback was
    # gated on the owner's port being alive, which it never is. A hole, not a
    # busy app -- and it would have repeated every round.
    per_port = {
        9336: [{"id": "2EB7B2FB", "url": "app://-/index.html"}],
        9337: [{"id": "2AE8DED1", "url": "app://-/index.html"}],
    }
    states = {"2EB7B2FB": {"composer": True, "picker": "max", "user_turns": 1,
                           "assistant_turns": 1},
              "2AE8DED1": {"composer": True, "picker": "max", "user_turns": 1,
                           "assistant_turns": 1}}
    tried = []
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port in per_port)
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [9336, 9337])
    monkeypatch.setattr(ask, "chat_targets", lambda port: list(per_port[port]))
    monkeypatch.setattr(ask, "WindowLock", _FakeLock)
    monkeypatch.setattr(ask, "connect", lambda target: target["id"])
    monkeypatch.setattr(ask, "read_state", lambda ws: dict(states[ws]))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    # The reset route is refused here so the open_window fallback is what is
    # under test; the reset itself is covered below.
    monkeypatch.setattr(ask, "reset_chat", lambda ws, wait_s=15: False)

    def _open(port=ask.PORT, wait_s=25):
        tried.append(port)
        clean = {"id": f"CLEAN{port}", "url": "app://-/index.html"}
        per_port[port].append(clean)
        states[clean["id"]] = {"composer": True, "picker": "max",
                               "user_turns": 0, "assistant_turns": 0}
        return clean, "ok"

    monkeypatch.setattr(ask, "open_window", _open)
    ws, target, lock = ask.claim(fresh=True, wait=0)
    assert target["id"] == "CLEAN9336"
    assert tried == [9336]            # the dead owner port is not attempted


# --- a managed window with a finished conversation is reset, not skipped -----
# Measured 2026-10-01 on 26.928: File > New Window on a headless instance is
# clicked and no window appears, and both managed windows held one finished
# conversation each, so --new had no route and waited out its whole --wait.
# Page.navigate to the index page brings the same window back as a clean chat.

def _managed_world(monkeypatch, states, owner_alive=False):
    per_port = {9336: [{"id": "FC9012AC", "url": "app://-/index.html"}]}
    if owner_alive:
        per_port[ask.PORT] = [{"id": "0C295877", "url": "app://-/index.html"}]
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port in per_port)
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [9336])
    monkeypatch.setattr(ask, "chat_targets", lambda port: list(per_port[port]))
    monkeypatch.setattr(ask, "WindowLock", _FakeLock)
    monkeypatch.setattr(ask, "connect", lambda target: target["id"])
    monkeypatch.setattr(ask, "read_state", lambda ws: dict(states[ws]))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    monkeypatch.setattr(ask, "open_window",
                        lambda port=ask.PORT, wait_s=25: (None, "no window appeared"))
    reset = []

    def _reset(ws, wait_s=15):
        reset.append(ws)
        states[ws] = {"composer": True, "picker": "極高", "user_turns": 0,
                      "assistant_turns": 0}
        return True

    monkeypatch.setattr(ask, "reset_chat", _reset)
    return reset


def test_new_resets_a_managed_window_that_holds_a_finished_conversation(
        monkeypatch):
    states = {"FC9012AC": {"composer": True, "picker": "極高", "user_turns": 1,
                           "assistant_turns": 1, "generating": False}}
    reset = _managed_world(monkeypatch, states)
    ws, target, lock = ask.claim(fresh=True, wait=0)
    assert target["id"] == "FC9012AC" and target["port"] == 9336
    assert reset == ["FC9012AC"]
    assert lock.target_id == "FC9012AC" and not lock.released


def test_new_does_not_reset_a_managed_window_that_is_still_generating(
        monkeypatch):
    states = {"FC9012AC": {"composer": True, "picker": "極高", "user_turns": 1,
                           "assistant_turns": 0, "generating": True}}
    reset = _managed_world(monkeypatch, states)
    ws, reason, lock = ask.claim(fresh=True, wait=0)
    assert ws is None and reset == []
    assert "already carries a conversation" in reason


def test_new_never_resets_the_owners_window(monkeypatch):
    # The owner's thread stays on the owner's screen; only a managed instance's
    # window is navigated. Here the managed one is generating, so nothing is
    # clean and the owner's window with turns must be skipped, not reset.
    states = {"FC9012AC": {"composer": True, "picker": "極高", "user_turns": 1,
                           "assistant_turns": 0, "generating": True},
              "0C295877": {"composer": True, "picker": "極高", "user_turns": 3,
                           "assistant_turns": 3, "generating": False}}
    reset = _managed_world(monkeypatch, states, owner_alive=True)
    ws, reason, lock = ask.claim(fresh=True, wait=0)
    assert ws is None and reset == []


# --- show: the one route that takes the screen on purpose (2026-10-03) -------
# The owner asked to be shown a conversation sometimes. A window's
# conversation travels to the viewer by id; only a window with no id on an
# instance with a screen is raised as it is.

def _stub_show_world(monkeypatch, headless, conv="6ac0-conv", viewer_up=True,
                     screens=1):
    calls = {"launched": [], "raised": [], "opened": []}
    window = {"id": "AAAA1111", "url": "app://-/index.html"}
    viewer = {"id": "VVVV0000", "url": "app://-/index.html"}
    monkeypatch.setattr(ask, "find_window", lambda w: (9336, window))
    monkeypatch.setattr(ask, "instance_headless", lambda port: headless)
    monkeypatch.setattr(ask, "screen_window_count", lambda port: screens)
    monkeypatch.setattr(ask, "connect", lambda target: target["id"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: conv)
    monkeypatch.setattr(ask, "port_alive",
                        lambda port=None: viewer_up or port != ask.VIEWER_PORT)
    monkeypatch.setattr(ask, "launch", lambda port, **k: (
        calls["launched"].append((port, k)), (True, "up"))[1])
    monkeypatch.setattr(ask, "main_target", lambda port=None: viewer)
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws: {})
    monkeypatch.setattr(ask, "open_conversation", lambda ws, c: (
        calls["opened"].append((ws, c)), True)[1])
    monkeypatch.setattr(ask, "raise_window", lambda port, tid: calls["raised"].append((port, tid)))
    return calls


def test_show_raises_a_window_with_a_screen_only_when_it_has_no_id(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=False, conv=None)
    out, err = ask.show(window="AAAA")
    assert err is None and out["shown"] == "window"
    assert calls["raised"] == [(9336, "AAAA1111")]
    assert calls["launched"] == [] and calls["opened"] == []


def test_show_carries_a_headless_conversation_to_the_viewer(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=True, viewer_up=False)
    out, err = ask.show(window="AAAA")
    assert err is None and out["conversation_id"] == "6ac0-conv"
    port, kw = calls["launched"][0]
    assert port == ask.VIEWER_PORT and not kw.get("headless")
    assert calls["opened"] == [("VVVV0000", "6ac0-conv")]
    assert calls["raised"] == [(ask.VIEWER_PORT, "VVVV0000")]


def test_show_refuses_a_headless_window_with_nothing_saved_open(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=True, conv=None)
    out, err = ask.show(window="AAAA")
    assert out is None and "temporary" in err
    assert calls["launched"] == [] and calls["raised"] == []


def test_prompts_never_claim_the_viewer():
    # Outside MANAGED_PORTS: claim() never sends into it, reset_chat() never
    # navigates it, and a bare `down` never quits it.
    assert ask.VIEWER_PORT not in ask.MANAGED_PORTS
    assert ask.VIEWER_PORT != ask.PORT


def test_show_flag_cannot_carry_a_temporary_chat(capsys):
    assert ask.main(["--show", "--temporary", "x"]) == 2
    assert "temporary" in capsys.readouterr().err


def test_show_flag_shows_after_the_reply_and_keeps_its_exit_code(monkeypatch, capsys):
    lock = _FakeLock(9336, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9336}, lock))
    def prompt(ws, target, *args, **kwargs):
        target["conversation_id"] = "saved-id"
        return 5
    monkeypatch.setattr(ask, "run_prompt", prompt)
    shown = []
    monkeypatch.setattr(ask, "show", lambda **kwargs: (
        shown.append((kwargs, lock.released)), (None, "not saved"))[1])
    assert ask.main(["--show", "x"]) == 5
    assert shown == [({"conv": "saved-id"}, True)]
    assert "could not show" in capsys.readouterr().err


# --- show goes by conversation id, whichever instance answered (2026-10-06) --
# A run claimed a window on the owner's own app (port 9334, debug port on),
# and --show raised that process: AeroSpace focused its first window, a clean
# chat, because every window of the app is titled "ChatGPT". The id was
# printed nowhere, so the conversation could not be reopened.

def test_show_carries_a_visible_windows_conversation_to_the_viewer(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=False)
    out, err = ask.show(window="AAAA")
    assert err is None and out["shown"] == "conversation"
    assert out["conversation_id"] == "6ac0-conv"
    assert calls["opened"] == [("VVVV0000", "6ac0-conv")]
    assert calls["raised"] == [(ask.VIEWER_PORT, "VVVV0000")], \
        "the run's own window is never raised by process"


def test_show_refuses_to_raise_a_window_among_several(monkeypatch):
    # The raise lands on the process's first window; with two it may be the
    # other conversation, which is what the owner was shown on 2026-10-06.
    calls = _stub_show_world(monkeypatch, headless=False, conv=None, screens=2)
    out, err = ask.show(window="AAAA")
    assert out is None and "2 windows" in err
    assert calls["raised"] == [] and calls["opened"] == []
    assert "ask.py show CONVERSATION_ID" in ask.show.next_move


def test_a_refused_show_subcommand_ends_with_its_own_next_line(monkeypatch, capsys):
    _stub_show_world(monkeypatch, headless=False, conv=None, screens=2)
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "show", "--window", "AAAA"])
    assert ask.run() == 1
    nexts = [l for l in capsys.readouterr().err.splitlines() if l.startswith("NEXT:")]
    assert len(nexts) == 1 and "show CONVERSATION_ID" in nexts[0]


def test_a_refused_show_flag_keeps_the_exit_code_and_says_next(monkeypatch, capsys):
    _stub_show_world(monkeypatch, headless=False, conv=None, screens=2)
    lock = _FakeLock(9334, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9334}, lock))
    monkeypatch.setattr(ask, "run_prompt", lambda *a, **k: 0)
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--show", "x"])
    assert ask.run() == 0
    err = capsys.readouterr().err
    nexts = [l for l in err.splitlines() if l.startswith("NEXT:")]
    assert "could not show" in err
    assert len(nexts) == 1 and "show CONVERSATION_ID" in nexts[0]


def test_a_refused_show_on_a_timed_out_run_says_one_next_line(monkeypatch, capsys):
    # A timeout takes no id without waiting, so the show is refused, and the
    # timeout has its own advice: both go in one line.
    _stub_show_world(monkeypatch, headless=False, conv=None, screens=2)
    lock = _FakeLock(9334, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9334}, lock))
    monkeypatch.setattr(ask, "run_prompt", lambda *a, **k: 5)
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--show", "x"])
    assert ask.run() == 5
    nexts = [l for l in capsys.readouterr().err.splitlines()
             if l.startswith("NEXT:")]
    assert len(nexts) == 1
    assert ask.NEXT_MOVE[5] in nexts[0] and "show CONVERSATION_ID" in nexts[0]


def test_show_with_an_id_never_looks_at_the_window(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=False)
    monkeypatch.setattr(ask, "find_window", lambda w: pytest.fail("looked up"))
    out, err = ask.show(9334, "AAAA1111", "6ac0-given")
    assert err is None and out["conversation_id"] == "6ac0-given"
    assert calls["opened"] == [("VVVV0000", "6ac0-given")]


def test_show_flag_shows_the_recorded_conversation_in_the_viewer(monkeypatch, capsys):
    lock = _FakeLock(9334, "AAAA1111")
    target = {"id": "AAAA1111", "port": 9334}
    monkeypatch.setattr(ask, "claim", lambda *a, **k: ("ws", target, lock))

    def _run(ws, tgt, *a, **k):
        tgt["conversation_id"] = "6ac0-answered"
        return 0
    monkeypatch.setattr(ask, "run_prompt", _run)
    shown = []
    monkeypatch.setattr(ask, "show", lambda port=ask.PORT, window=None, conv=None: (
        shown.append((port, window, conv)),
        ({"shown": "conversation", "conversation_id": conv}, None))[1])
    assert ask.main(["--show", "x"]) == 0
    assert shown == [(ask.PORT, None, "6ac0-answered")]
    assert "6ac0-answered" in capsys.readouterr().err


def test_the_conversation_id_is_waited_for_until_the_turn_is_saved(monkeypatch):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    seen = iter([None, None, "6ac0-saved"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: next(seen))
    assert ask.saved_conversation_id("ws") == "6ac0-saved"
    monkeypatch.setattr(ask, "conversation_id", lambda ws: None)
    assert ask.saved_conversation_id("ws", wait_s=1) is None


def _stub_send_world(monkeypatch, conv, temporary=False):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    states = iter([{"user_turns": 0, "assistant_turns": 0, "temporary": temporary}]
                  * 3 + [{"user_turns": 1, "assistant_turns": 0}] * 10)
    monkeypatch.setattr(ask, "read_state", lambda ws: next(states))
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws: {})
    monkeypatch.setattr(ask, "insert_prompt", lambda ws, p: True)
    monkeypatch.setattr(ask, "click_send", lambda ws: None)
    monkeypatch.setattr(ask, "read_model", lambda ws: "m")
    monkeypatch.setattr(ask, "poll_reply", lambda *a, **k: ("the answer", True))
    asked = []
    monkeypatch.setattr(ask, "saved_conversation_id", lambda ws: (
        asked.append(ws), conv)[1])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: conv)
    return asked


def test_every_run_records_its_conversation_id(monkeypatch, capsys, tmp_path):
    _stub_send_world(monkeypatch, "6ac0-run")
    target = {"id": "AAAA1111", "port": 9334}
    meta = tmp_path / "meta.json"
    rc = ask.run_prompt("ws", target, "x", port=9334, new=True, effort="keep",
                        meta_path=str(meta))
    assert rc == 0
    assert target["conversation_id"] == "6ac0-run"
    assert json.loads(meta.read_text())["conversation_id"] == "6ac0-run"
    err = capsys.readouterr().err
    assert "chatgpt-app: conversation 6ac0-run" in err


def test_a_run_waits_for_the_id_only_when_show_or_meta_uses_it(monkeypatch, capsys):
    asked = _stub_send_world(monkeypatch, "6ac0-there")
    target = {"id": "AAAA1111", "port": 9334}
    assert ask.run_prompt("ws", target, "x", port=9334, effort="keep") == 0
    assert asked == [], "a plain run does not wait"
    assert target["conversation_id"] == "6ac0-there"   # still recorded
    assert "chatgpt-app: conversation 6ac0-there" in capsys.readouterr().err
    asked = _stub_send_world(monkeypatch, "6ac0-there")
    assert ask.run_prompt("ws", dict(target), "x", port=9334, effort="keep",
                          want_id=True) == 0
    assert asked == ["ws"], "--show waits for the save"


def test_a_meta_run_waits_for_the_id_without_show(monkeypatch, tmp_path):
    asked = _stub_send_world(monkeypatch, "6ac0-meta")
    target = {"id": "AAAA1111", "port": 9334}
    meta = tmp_path / "meta.json"
    assert ask.run_prompt("ws", target, "x", port=9334, effort="keep",
                          meta_path=str(meta), want_id=False) == 0
    assert asked == ["ws"], "--meta records the id, so it waits for the save"
    assert json.loads(meta.read_text())["conversation_id"] == "6ac0-meta"


def test_a_timed_out_run_does_not_wait_for_the_id(monkeypatch, capsys):
    asked = _stub_send_world(monkeypatch, None)
    monkeypatch.setattr(ask, "poll_reply", lambda *a, **k: ("half", False))
    target = {"id": "AAAA1111", "port": 9334}
    assert ask.run_prompt("ws", target, "x", port=9334, effort="keep",
                          want_id=True) == 5
    assert asked == [] and target["conversation_id"] is None


def test_a_temporary_window_records_no_id_and_does_not_wait_for_one(monkeypatch, capsys):
    asked = _stub_send_world(monkeypatch, "never", temporary=True)
    target = {"id": "AAAA1111", "port": 9334}
    assert ask.run_prompt("ws", target, "x", port=9334, effort="keep") == 0
    assert asked == [] and target["conversation_id"] is None
    assert "conversation" not in capsys.readouterr().err


# --- read: what the owner sees, taken without taking their place -----------

def test_a_conversation_route_is_still_the_chat_window():
    assert cdp.is_main_target({"type": "page", "url": cdp.CONVERSATION_URL + "6ac0"})


def test_conversation_id_falls_back_to_the_route_in_the_url():
    class _WS:
        def evaluate(self, expr):
            return cdp.CONVERSATION_URL + "6ac0-abc" if expr == "location.href" else None
    assert ask.conversation_id(_WS()) == "6ac0-abc"


def _stub_read_world(monkeypatch, shown, generating=False):
    view = {"conv": shown, "navigated": []}
    monkeypatch.setattr(ask, "port_alive", lambda port=None: True)
    monkeypatch.setattr(ask, "main_target", lambda port=None: {"id": "VVVV0000"})
    monkeypatch.setattr(ask, "connect", lambda target: "ws")
    monkeypatch.setattr(ask, "conversation_id", lambda ws: view["conv"])
    monkeypatch.setattr(ask, "read_state", lambda ws: {"generating": generating})
    monkeypatch.setattr(ask, "last_assistant_text", lambda ws: f"reply of {view['conv']}")

    def _open(ws, conv, refresh=False):
        view["navigated"].append(conv)
        view["conv"] = conv
        return True
    monkeypatch.setattr(ask, "open_conversation", _open)
    return view


def test_read_by_id_puts_the_owners_conversation_back(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="owner-conv")
    text, state, err = ask.read_conversation(conv="other-conv")
    assert err is None and text == "reply of other-conv"
    assert view["navigated"] == ["other-conv", "owner-conv"]


def test_read_by_id_never_navigates_away_from_a_reply_being_written(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="owner-conv", generating=True)
    text, state, err = ask.read_conversation(conv="other-conv")
    assert text is None and "writing" in err and view["navigated"] == []


def test_read_scoped_to_shown_refuses_an_idless_read(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="owner-conv")
    text, state, err = ask.read_conversation()
    assert text is None and state is None and "requires a conversation id" in err
    assert view["navigated"] == []


def test_a_reply_in_a_long_conversation_is_found_although_the_count_stays_put():
    # The app keeps four turns in the DOM: the fifth replaces the first.
    before = {"assistant_turns": 4, "last_turn": "k4"}
    after = {"assistant_turns": 4, "last_turn": "k5", "last_answered": True}
    assert not ask.new_reply(before, 4, "k4")
    assert ask.new_reply(after, 4, "k4")
    assert not ask.new_reply({**after, "last_answered": False}, 4, "k4")


# --- the script decides, the caller does not (2026-10-03) -------------------

def test_a_bare_prompt_is_a_new_chat(monkeypatch):
    seen = {}
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        seen.update(k), (None, "stop here", None))[1])
    ask.main(["hello"])
    assert seen["fresh"] is True


def test_continue_needs_a_named_window(capsys):
    assert ask.main(["--continue", "hello"]) == 2
    assert "--window" in capsys.readouterr().err


def test_the_viewer_never_takes_a_new_chat(monkeypatch, capsys):
    monkeypatch.setattr(ask, "find_window", lambda w: (ask.VIEWER_PORT, {"id": w}))
    assert ask.main(["--port", str(ask.VIEWER_PORT), "hello"]) == 2
    assert ask.main(["--window", "D431", "hello"]) == 2
    assert "viewer" in capsys.readouterr().err


def test_a_named_window_is_found_on_whichever_instance_holds_it(monkeypatch):
    seen = {}
    monkeypatch.setattr(ask, "find_window", lambda w: (9337, {"id": "AAAA1111"}))
    monkeypatch.setattr(ask, "claim", lambda port, *a, **k: (
        seen.update(port=port), (None, "stop here", None))[1])
    ask.main(["--window", "AAAA", "hello"])
    assert seen["port"] == 9337


def test_an_effort_that_will_not_set_stops_the_run_before_the_send(monkeypatch):
    sent = []
    monkeypatch.setattr(ask, "read_state", lambda ws: {"composer": True, "effort": "medium"})
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws: {})
    monkeypatch.setattr(ask, "ensure_effort", lambda ws, level: False)
    monkeypatch.setattr(ask, "insert_prompt", lambda ws, p: sent.append(p))
    assert ask.run_prompt("ws", {"id": "A"}, "hello") == 7
    assert sent == []


def test_growth_rechecks_the_cap_under_one_allocation_lock(monkeypatch):
    held = []

    class _Lock:
        def __init__(self, port, name):
            self.name = name

        def acquire(self, block=False):
            held.append((self.name, block))
            return True

        def release(self):
            held.append((self.name, "released"))

    monkeypatch.setattr(ask, "WindowLock", _Lock)
    # The neighbour that held the lock started the second instance meanwhile.
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [9336, 9337])
    launched = []
    monkeypatch.setattr(ask, "launch", lambda *a, **k: launched.append(a))
    port, msg = ask.grow(max_instances=2)
    assert port is None and launched == []
    assert held == [("allocate", True), ("allocate", "released")]


# --- the attestation challenge and idle instances need no caller (2026-10-03)

def _stub_run_world(monkeypatch, results, port=9336):
    runs, retired = [], []
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": port}, _FakeLock(port, "AAAA1111")))
    monkeypatch.setattr(ask, "run_prompt", lambda *a, **k: (
        runs.append(1), results[len(runs) - 1])[1])
    monkeypatch.setattr(ask, "retire", lambda p: retired.append(p))
    monkeypatch.setattr(ask, "mark_used", lambda p: None)
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    quit_ports = []
    monkeypatch.setattr(ask, "quit_if_free", lambda p: (quit_ports.append(p), True)[1])
    _stub_run_world.quit = quit_ports
    return runs, retired


def test_an_attestation_challenge_is_retried_once_on_a_fresh_instance(monkeypatch):
    runs, retired = _stub_run_world(monkeypatch, [ask.RETRY_FRESH, 0])
    assert ask.main(["hello"]) == 0
    assert len(runs) == 2 and retired == [9336]


def test_a_second_challenge_is_reported_not_retried_again(monkeypatch, capsys):
    runs, retired = _stub_run_world(monkeypatch, [ask.RETRY_FRESH, ask.RETRY_FRESH])
    assert ask.main(["hello"]) == 1
    assert len(runs) == 2 and "fresh instance hit it too" in capsys.readouterr().err


def test_the_owners_app_is_never_retired_for_a_challenge(monkeypatch):
    runs, retired = _stub_run_world(monkeypatch, [ask.RETRY_FRESH], port=ask.PORT)
    assert ask.main(["hello"]) == 1
    assert retired == []


def test_the_challenge_page_is_not_returned_as_a_reply(monkeypatch):
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws: {})
    monkeypatch.setattr(ask, "ensure_effort", lambda ws, level: True)
    monkeypatch.setattr(ask, "insert_prompt", lambda ws, p: True)
    monkeypatch.setattr(ask, "click_send", lambda ws: True)
    monkeypatch.setattr(ask.time, "sleep", lambda s: None)
    monkeypatch.setattr(ask, "poll_reply", lambda *a: (
        "<html>backend-api/ios/attestation_challenge 再試行", True))
    # No turns (a clean chat) and generating, so the send registers at once.
    monkeypatch.setattr(ask, "read_state", lambda ws: {"composer": True, "generating": True})
    assert ask.run_prompt("ws", {"id": "A"}, "hello") == ask.RETRY_FRESH


def _stub_reap_world(monkeypatch, idle, busy):
    stopped = []
    monkeypatch.setattr(ask, "quit_if_free", _real_quit_if_free)
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [9336])
    monkeypatch.setattr(ask, "is_managed", lambda p: True)
    monkeypatch.setattr(ask, "idle_seconds", lambda p: idle)
    monkeypatch.setattr(ask, "chat_targets", lambda p: [{"id": "W1"}, {"id": "W2"}])

    class _Lock(_FakeLock):
        def acquire(self, block=False):
            return self.target_id not in busy
    monkeypatch.setattr(ask, "WindowLock", _Lock)
    monkeypatch.setattr(ask, "stop_instance", lambda p, **k: stopped.append(p))
    return stopped


def test_an_idle_managed_instance_is_quit(monkeypatch):
    stopped = _stub_reap_world(monkeypatch, idle=ask.IDLE_SECONDS + 1, busy=())
    assert ask.reap_once() == [9336] and stopped == [9336]


def test_an_instance_with_a_window_in_use_is_never_reaped(monkeypatch):
    stopped = _stub_reap_world(monkeypatch, idle=ask.IDLE_SECONDS + 1, busy=("W2",))
    assert ask.reap_once() == [] and stopped == []


def test_a_recently_used_instance_is_left_up(monkeypatch):
    stopped = _stub_reap_world(monkeypatch, idle=10, busy=())
    assert ask.reap_once() == [] and stopped == []


def test_the_viewer_and_the_owners_app_are_not_reaped():
    assert ask.VIEWER_PORT not in ask.MANAGED_PORTS and ask.PORT not in ask.MANAGED_PORTS


def test_every_failure_code_ends_with_a_next_move(monkeypatch, capsys):
    assert set(ask.NEXT_MOVE) == set(range(1, 8))
    monkeypatch.setattr(sys, "argv", ["ask.py", "--continue", "hi"])
    assert ask.run() == 2
    assert capsys.readouterr().err.strip().splitlines()[-1].startswith("NEXT: ")


def test_an_exit_from_deep_inside_still_gets_its_next_move(monkeypatch, capsys):
    def boom():
        sys.exit(3)
    monkeypatch.setattr(ask, "main", boom)
    assert ask.run() == 3
    assert "sign in" in capsys.readouterr().err


# --- an instance quits once its reply is delivered (2026-10-03)

def test_a_delivered_reply_quits_its_managed_instance(monkeypatch):
    _stub_run_world(monkeypatch, [0])
    assert ask.main(["hello"]) == 0
    assert _stub_run_world.quit == [9336]


@pytest.mark.parametrize("rc", [5, 7, 1])
def test_an_undelivered_reply_leaves_the_instance_for_the_reaper(monkeypatch, rc):
    _stub_run_world(monkeypatch, [rc])
    assert ask.main(["hello"]) == rc
    assert _stub_run_world.quit == []


def test_a_named_window_stays_up_after_its_reply(monkeypatch):
    _stub_run_world(monkeypatch, [0])
    monkeypatch.setattr(ask, "find_window", lambda w: (9336, {"id": w}))
    assert ask.main(["--window", "AAAA1111", "hello"]) == 0
    assert _stub_run_world.quit == []


def test_the_owners_app_is_never_quit_after_a_reply(monkeypatch):
    _stub_run_world(monkeypatch, [0], port=ask.PORT)
    assert ask.main(["hello"]) == 0
    assert _stub_run_world.quit == []


def test_an_instance_with_another_run_on_it_is_not_quit(monkeypatch):
    stopped = _stub_reap_world(monkeypatch, idle=0, busy=("W2",))
    assert _real_quit_if_free(9336) is False and stopped == []


def test_show_after_first_turn_waits_for_the_saved_id(monkeypatch, capsys):
    _stub_send_world(monkeypatch, None)
    monkeypatch.setattr(ask, "saved_conversation_id", _real_saved_conversation_id)
    ids = iter([None, None, "first-turn-id"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: next(ids))
    target = {"id": "AAAA1111", "port": 9336}
    lock = _FakeLock(9336, target["id"])
    monkeypatch.setattr(ask, "claim", lambda *args, **kwargs: ("ws", target, lock))
    seen = []

    def show(**kwargs):
        seen.append((kwargs, lock.released))
        return {"conversation_id": kwargs["conv"]}, None

    monkeypatch.setattr(ask, "show", show)
    assert ask.main(["--show", "--effort", "keep", "prompt"]) == 0
    assert seen == [({"conv": "first-turn-id"}, True)]
    assert "the answer" in capsys.readouterr().out


@pytest.mark.parametrize("rc", [0, 5])
def test_show_after_first_turn_missing_id_has_error_and_next(monkeypatch, capsys, rc):
    _stub_run_world(monkeypatch, [rc])
    monkeypatch.setattr(ask, "show", lambda *a, **k: pytest.fail("looked up a reused window"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "--show", "prompt"])
    assert ask.run() == rc
    err = capsys.readouterr().err
    assert "ERROR: could not show" in err
    assert "no saved conversation id" in err
    nexts = [line for line in err.splitlines() if line.startswith("NEXT:")]
    assert len(nexts) == 1 and "ask.py show CONVERSATION_ID" in nexts[0]
    assert _stub_run_world.quit == []


def test_claim_cdp_timeout_uses_another_instance(monkeypatch):
    windows = [{"id": "healthy-window"}]
    states = {"healthy-window": {"composer": True, "picker": "max"}}
    _stub_claim_world(monkeypatch, windows, states)
    monkeypatch.setattr(ask, "managed_ports", lambda: [9336])

    def targets(port):
        if port == ask.PORT:
            raise TimeoutError("timed out")
        return windows

    monkeypatch.setattr(ask, "chat_targets", targets)
    ws, target, lock = ask.claim(wait=0)
    assert ws == "healthy-window" and target["port"] == 9336
    lock.release()


def test_claim_cdp_timeout_prints_error_and_next(monkeypatch, capsys):
    monkeypatch.setattr(ask, "port_alive", lambda port: True)
    monkeypatch.setattr(ask, "managed_ports", lambda: [])

    def timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", timeout)
    monkeypatch.setattr(sys, "argv", ["ask.py", "--port", "9336", "--wait", "0",
                                      "--continue", "--window", "W1", "prompt"])
    assert ask.run() == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and "port 9336 endpoint /json/list" in err
    assert err.strip().splitlines()[-1].startswith("NEXT:")
    assert "Traceback" not in err


@pytest.mark.parametrize("command", [["windows"], ["instances"], ["status"],
                                    ["show", "--window", "W1"],
                                    ["read", "shown-id"]])
def test_cdp_timeout_in_subcommands_has_error_and_next(monkeypatch, capsys, command):
    monkeypatch.setattr(ask, "port_alive", lambda port: True)

    def timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", timeout)
    monkeypatch.setattr(sys, "argv", ["ask.py"] + command)
    assert ask.run() == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and "/json/list" in err
    assert err.strip().splitlines()[-1].startswith("NEXT:")
    assert "Traceback" not in err


def test_show_refuses_a_window_locked_by_another_run(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=True)
    held = ask.WindowLock(9336, "AAAA1111")
    assert held.acquire()
    try:
        monkeypatch.setattr(ask, "connect", lambda target: pytest.fail("read a busy window"))
        out, err = ask.show(window="AAAA")
        assert out is None and "busy with another run" in err
        assert calls["opened"] == calls["raised"] == []
    finally:
        held.release()


@pytest.mark.parametrize("whole", [False, True])
def test_read_scoped_to_shown_refuses_no_id_before_touching_app(monkeypatch, capsys, whole):
    monkeypatch.setattr(ask, "port_alive", lambda *args: pytest.fail("touched the app"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "read"] + (["--all"] if whole else []))
    assert ask.run() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "ERROR:" in captured.err and "NEXT:" in captured.err
    assert "ask.py read CONVERSATION_ID" in captured.err


def test_read_scoped_to_shown_all_excludes_the_owners_other_conversation(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="owner-conv")
    monkeypatch.setattr(ask, "conversation_turns", lambda ws: [
        {"user": f"question in {view['conv']}", "assistant": f"reply in {view['conv']}"}])
    text, state, err = ask.read_conversation(conv="shown-conv", whole=True)
    assert err is None and state["conversation_id"] == "shown-conv"
    assert "shown-conv" in text and "owner-conv" not in text
    assert view["conv"] == "owner-conv"


def test_read_scoped_to_shown_reloads_a_viewer_already_on_the_id(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="shown-conv")
    text, state, err = ask.read_conversation(conv="shown-conv")
    assert err is None and text == "reply of shown-conv"
    assert view["navigated"] == ["shown-conv", "shown-conv"]


@pytest.mark.parametrize("whole", [False, True])
def test_read_scoped_to_shown_discards_text_if_owner_switches_during_capture(monkeypatch, whole):
    view = _stub_read_world(monkeypatch, shown="owner-conv")

    def switched(ws):
        view["conv"] = "unrelated-conv"
        return [{"assistant": "private unrelated text"}] if whole else "private unrelated text"

    monkeypatch.setattr(ask, "conversation_turns" if whole else "last_assistant_text", switched)
    text, state, err = ask.read_conversation(conv="shown-conv", whole=whole)
    assert text is state is None and "changed conversation" in err
    assert view["conv"] == "owner-conv"


def test_read_scoped_to_shown_refuses_a_locked_viewer(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="owner-conv")
    held = ask.WindowLock(ask.VIEWER_PORT, "VVVV0000")
    assert held.acquire()
    try:
        text, state, err = ask.read_conversation(conv="shown-conv")
        assert text is state is None and "busy" in err
        assert view["navigated"] == []
    finally:
        held.release()


def test_show_after_first_turn_id_lookup_timeout_keeps_the_reply(monkeypatch, capsys):
    _stub_send_world(monkeypatch, None)
    target = {"id": "AAAA1111", "port": 9336}
    monkeypatch.setattr(ask, "claim", lambda *args, **kwargs: (
        "ws", target, _FakeLock(9336, target["id"])))

    def timeout(ws):
        raise TimeoutError("saved id lookup timed out")

    monkeypatch.setattr(ask, "saved_conversation_id", timeout)
    monkeypatch.setattr(sys, "argv", ["ask.py", "--show", "--effort", "keep", "prompt"])
    assert ask.run() == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "the answer"
    assert "ERROR: could not show" in captured.err
    assert "saved id lookup timed out" in captured.err
    assert "NEXT:" in captured.err and "ask.py show CONVERSATION_ID" in captured.err


def test_read_scoped_to_shown_rejects_a_mismatched_named_window(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="unrelated-conv")
    monkeypatch.setattr(ask, "find_window", lambda w: (9336, {"id": "W1"}))
    text, state, err = ask.read_conversation(window="W1", conv="shown-conv")
    assert text is state is None and "drop --window" in err
    assert view["navigated"] == []


def test_read_scoped_to_shown_keeps_its_own_generating_reply(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="shown-conv", generating=True)
    text, state, err = ask.read_conversation(conv="shown-conv")
    assert err is None and text == "reply of shown-conv"
    assert state["generating"] is True and view["navigated"] == []


def test_read_scoped_to_shown_navigation_checks_rendered_identity(monkeypatch):
    navigated = []

    class WS:
        def cmd(self, method, params):
            navigated.append((method, params))

        def evaluate(self, expr):
            return False

    monkeypatch.setattr(ask.time, "sleep", lambda s: None)
    monkeypatch.setattr(ask, "read_state", lambda ws: {
        "composer": True, "picker": "max", "user_turns": 2})
    ids = iter(["unrelated-conv", "shown-conv"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: next(ids))
    assert ask.open_conversation(WS(), "shown-conv", wait_s=1, refresh=True)
    assert navigated == [("Page.navigate", {"url": cdp.CONVERSATION_URL + "shown-conv"})]


def test_read_scoped_to_shown_waits_for_the_previous_document_to_leave(monkeypatch):
    checks = iter([True, False])

    class WS:
        def cmd(self, *args):
            pass

        def evaluate(self, expr):
            return next(checks) if "=== true" in expr else None

    monkeypatch.setattr(ask.time, "sleep", lambda s: None)
    reads = []
    monkeypatch.setattr(ask, "read_state", lambda ws: (
        reads.append(ws), {"composer": True, "picker": "max", "user_turns": 2})[1])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: "shown-conv")
    assert ask.open_conversation(WS(), "shown-conv", wait_s=1, refresh=True)
    assert len(reads) == 1, "old document turns are never treated as the reloaded conversation"


def test_show_after_first_turn_keeps_an_already_open_generating_viewer(monkeypatch):
    monkeypatch.setattr(ask, "conversation_id", lambda ws: "shown-conv")
    monkeypatch.setattr(ask, "read_state", lambda ws: {"user_turns": 1, "generating": True})
    assert ask.open_conversation(object(), "shown-conv")
