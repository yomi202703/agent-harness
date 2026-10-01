"""ask.py's pure parts: target selection, launch shape, argument parsing.

Everything that touches the app is measured live (SKILL.md), not here; these
pin the decisions a reader could get wrong by reading the code alone.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402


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


def test_new_chat_reports_the_click_that_did_not_land(monkeypatch):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    ws = _FakeWS([{"user_turns": 2, "assistant_turns": 2}])
    assert ask.new_chat(ws, tries=3) is False
    assert ws.clicks == 3


def test_new_chat_is_satisfied_by_a_conversation_with_no_turns(monkeypatch):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    ws = _FakeWS([{"user_turns": 1, "assistant_turns": 1}],
                 clicks_clear_after=2)
    assert ask.new_chat(ws, tries=3) is True
    assert ws.clicks == 2


# --- --new is answered at the claim, not by a click (2026-09-30) ------------
# Measured on the owner's app: the New chat button is found and clicked and the
# conversation does not clear. A window open_window made is a clean chat, so
# --new claims one of those instead.

class _FakeLock:
    def __init__(self, port, target_id):
        self.target_id = target_id
        self.released = False

    def acquire(self):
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


def test_a_named_window_is_taken_as_named_even_with_turns_in_it(monkeypatch):
    # --window is the caller saying which window; --new does not override it.
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, target, lock = ask.claim(window="aaaa", fresh=True, wait=0)
    assert target["id"] == "AAAA1111"


def test_without_new_a_conversation_is_still_claimable(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, target, lock = ask.claim(wait=0)
    assert target["id"] == "AAAA1111"


def test_new_chat_does_not_click_in_a_window_that_is_already_clean():
    # claim(fresh=True) hands run_prompt an empty window; clicking the sidebar
    # there is a DOM mutation with nothing to gain.
    ws = _FakeWS([{"user_turns": 0, "assistant_turns": 0}])
    assert ask.new_chat(ws) is True
    assert ws.clicks == 0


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
