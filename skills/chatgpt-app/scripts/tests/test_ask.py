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
    monkeypatch.setattr(cdp, "_http_open", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    monkeypatch.setattr(ask, "LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "state" / "issued.jsonl"))
    monkeypatch.setattr(ask, "HOMES_DIR", str(tmp_path / "state" / "homes"))
    # Every managed instance here was started on its own home
    # (start_managed); on_home itself is pinned in test_draft_isolation.py.
    monkeypatch.setattr(ask, "on_home", lambda port: port in ask.MANAGED_PORTS)


def _issue(*ids):
    """Put ids in the issued record, as a send that passed its checks would."""
    os.makedirs(os.path.dirname(ask.ISSUED_PATH), exist_ok=True)
    with open(ask.ISSUED_PATH, "a", encoding="utf-8") as handle:
        for conv in ids:
            handle.write(json.dumps({"conversation_id": conv}) + "\n")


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
    """Wire claim()'s world: `windows` per port, `states` per target id.

    No managed instance, so these claims pin the owner's port: an unpinned
    claim never takes a window there (test_draft_isolation.py)."""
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
    ws, target, lock = ask.claim(ask.PORT, wait=0, pinned=True)
    assert target["id"] == "BBBB2222"      # never the owner's live thread
    assert lock.target_id == "BBBB2222"    # and the lock is on what we took


def test_new_opens_a_window_when_every_one_carries_a_conversation(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    fresh = {"id": "CCCC3333", "url": "app://-/index.html"}
    _stub_claim_world(monkeypatch, [busy], states, opened=fresh)
    ws, target, lock = ask.claim(ask.PORT, wait=0, pinned=True)
    assert target["id"] == "CCCC3333"


def test_new_says_which_window_it_refused_when_it_cannot_open_one(monkeypatch):
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states, opened=None)
    ws, reason, lock = ask.claim(ask.PORT, wait=0, pinned=True)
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
    ws, reason, lock = ask.claim(window="aaaa", wait=60)
    assert ws is None and "never typed into" in reason


def test_a_window_with_a_conversation_is_never_claimed(monkeypatch):
    # There is no claim that takes a conversation any more: --continue is gone.
    busy = {"id": "AAAA1111", "url": "app://-/index.html"}
    states = {"AAAA1111": {"composer": True, "picker": "max", "user_turns": 4,
                           "assistant_turns": 4}}
    _stub_claim_world(monkeypatch, [busy], states)
    ws, reason, lock = ask.claim(ask.PORT, wait=0, pinned=True)
    assert ws is None and "already carries a conversation" in reason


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
    ws, target, lock = ask.claim(wait=0)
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
    ws, target, lock = ask.claim(wait=0)
    assert target["id"] == "FC9012AC" and target["port"] == 9336
    assert reset == ["FC9012AC"]
    assert lock.target_id == "FC9012AC" and not lock.released


def test_new_does_not_reset_a_managed_window_that_is_still_generating(
        monkeypatch):
    states = {"FC9012AC": {"composer": True, "picker": "極高", "user_turns": 1,
                           "assistant_turns": 0, "generating": True}}
    reset = _managed_world(monkeypatch, states)
    ws, reason, lock = ask.claim(wait=0)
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
    ws, reason, lock = ask.claim(wait=0)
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
    monkeypatch.setattr(ask, "connect", lambda target: target["id"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: conv)
    monkeypatch.setattr(ask, "port_alive",
                        lambda port=None: viewer_up or port != ask.VIEWER_PORT)
    monkeypatch.setattr(ask, "launch", lambda port, **k: (
        calls["launched"].append((port, k)), (True, "up"))[1])
    monkeypatch.setattr(ask, "main_target", lambda port=None: viewer)
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws, **k: {})
    monkeypatch.setattr(ask, "open_conversation", lambda ws, c: (
        calls["opened"].append((ws, c)), True)[1])
    monkeypatch.setattr(ask, "raise_window", lambda port, tid: calls["raised"].append((port, tid)))
    return calls


def test_show_carries_a_headless_conversation_to_the_viewer(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=True, viewer_up=False)
    out, err = ask.show("6ac0-conv")
    assert err is None and out["conversation_id"] == "6ac0-conv"
    port, kw = calls["launched"][0]
    assert port == ask.VIEWER_PORT and not kw.get("headless")
    assert calls["opened"] == [("VVVV0000", "6ac0-conv")]
    assert calls["raised"] == [(ask.VIEWER_PORT, "VVVV0000")]


def test_prompts_never_claim_the_viewer():
    # Outside MANAGED_PORTS: claim() never sends into it, reset_chat() never
    # navigates it, and a bare `down` never quits it.
    assert ask.VIEWER_PORT not in ask.MANAGED_PORTS
    assert ask.VIEWER_PORT != ask.PORT


def test_show_flag_shows_after_the_reply_and_keeps_its_exit_code(monkeypatch, capsys):
    lock = _FakeLock(9336, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9336}, lock))
    def prompt(ws, target, *args, **kwargs):
        target["conversation_id"] = "saved-id"
        return 0
    monkeypatch.setattr(ask, "run_prompt", prompt)
    shown = []
    monkeypatch.setattr(ask, "show", lambda conv: (
        shown.append((conv, lock.released)), (None, "not saved"))[1])
    assert ask.main(["--show", "x"]) == 0
    assert shown == [("saved-id", True)]
    assert "could not show" in capsys.readouterr().err


def _viewer_exits(conv):
    sys.exit(1)  # wait_signed_in found no composer on the viewer


def _viewer_raises(conv):
    raise RuntimeError("the viewer broke")


def _viewer_deadline(conv):
    raise cdp.SendDeadline()


def _viewer_returns(conv):
    return {"conversation_id": conv}, None


@pytest.mark.parametrize("failing_show,fail_left", [
    pytest.param(_viewer_exits, None, id="system-exit"),
    pytest.param(_viewer_raises, None, id="exception"),
    pytest.param(_viewer_deadline, None, id="send-deadline"),
    pytest.param(_viewer_returns, 1, id="left-timeout"),
    pytest.param(_viewer_returns, 2, id="bounded-left-timeout"),
])
def test_show_failure_after_issue_keeps_the_id_and_exit_zero(
        monkeypatch, capsys, failing_show, fail_left):
    # 2026-10-14: a send passed reply and check and was issued, then show()
    # reached wait_signed_in, whose sys.exit(1) ended the process before the
    # id was printed (d-ah-20261014-183707).
    lock = _FakeLock(9336, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9336}, lock))
    def prompt(ws, target, *args, **kwargs):
        target["conversation_id"] = "issued-id"
        return 0
    monkeypatch.setattr(ask, "run_prompt", prompt)
    before_show = []
    def show(conv):
        before_show.append(capsys.readouterr().out)
        if fail_left is not None:
            calls = 0
            def expired(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls >= fail_left:
                    raise TimeoutError("the page did not answer before the deadline")
                return 1
            # Fail the explicit post-show check or the bounded context's
            # final check, without changing the successful send's checks.
            monkeypatch.setattr(cdp, "_left", expired)
        return failing_show(conv)
    monkeypatch.setattr(ask, "show", show)
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--show", "x"])
    rc = ask.run()
    out, err = capsys.readouterr()
    assert rc == 0, f"issued send returned {rc}; stdout={before_show + [out]!r}"
    assert before_show == ["issued-id\n"]
    assert out == "", "the issued id is printed exactly once, before show"
    assert "ERROR: could not show: " in err
    if fail_left is not None:
        assert "cdp._left()" in err
    elif failing_show is _viewer_deadline:
        assert "SendDeadline" in err
    nexts = [l for l in err.splitlines() if l.startswith("NEXT:")]
    assert len(nexts) == 1 and "`ask.py show issued-id`" in nexts[0]


# --- show goes by conversation id, whichever instance answered (2026-10-06) --
# A run claimed a window on the owner's own app (port 9334, debug port on),
# and --show raised that process: AeroSpace focused its first window, a clean
# chat, because every window of the app is titled "ChatGPT". The id was
# printed nowhere, so the conversation could not be reopened.

def test_a_timed_out_send_is_not_shown(monkeypatch, capsys):
    # A send whose reply had not settled issued nothing, so there is no id
    # to show; the one NEXT line is the timeout's own.
    lock = _FakeLock(9334, "AAAA1111")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9334}, lock))
    monkeypatch.setattr(ask, "run_prompt", lambda ws, tgt, *a, **k: 5)
    monkeypatch.setattr(ask, "show", lambda conv: pytest.fail("showed an unissued run"))
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--show", "x"])
    assert ask.run() == 5
    nexts = [l for l in capsys.readouterr().err.splitlines()
             if l.startswith("NEXT:")]
    assert nexts == [f"NEXT: {ask.NEXT_MOVE[5]}"]


def test_show_flag_shows_the_recorded_conversation_in_the_viewer(monkeypatch, capsys):
    lock = _FakeLock(9334, "AAAA1111")
    target = {"id": "AAAA1111", "port": 9334}
    monkeypatch.setattr(ask, "claim", lambda *a, **k: ("ws", target, lock))

    def _run(ws, tgt, *a, **k):
        tgt["conversation_id"] = "6ac0-answered"
        return 0
    monkeypatch.setattr(ask, "run_prompt", _run)
    shown = []
    monkeypatch.setattr(ask, "show", lambda conv: (
        shown.append(conv),
        ({"shown": "conversation", "conversation_id": conv}, None))[1])
    assert ask.main(["--show", "x"]) == 0
    assert shown == ["6ac0-answered"]
    assert "6ac0-answered" in capsys.readouterr().err


def test_the_conversation_id_is_waited_for_until_the_turn_is_saved(monkeypatch):
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    seen = iter([None, None, "6ac0-saved"])
    monkeypatch.setattr(ask, "conversation_id", lambda ws: next(seen))
    assert ask.saved_conversation_id("ws") == "6ac0-saved"
    monkeypatch.setattr(ask, "conversation_id", lambda ws: None)
    assert ask.saved_conversation_id("ws", wait_s=1) is None


# --- read: what the owner sees, taken without taking their place -----------

def test_a_conversation_route_is_still_the_chat_window():
    assert cdp.is_main_target({"type": "page", "url": cdp.CONVERSATION_URL + "6ac0"})


def test_conversation_id_falls_back_to_the_route_in_the_url():
    class _WS:
        def evaluate(self, expr):
            return cdp.CONVERSATION_URL + "6ac0-abc" if expr == "location.href" else None
    assert ask.conversation_id(_WS()) == "6ac0-abc"


@pytest.mark.parametrize("key", [
    "chatgpt:conversation:local-chatgpt:0f1e2d3c-4b5a-4968-8776-655443322110",
    "local-chatgpt:0f1e2d3c-4b5a-4968-8776-655443322110"])
def test_an_unsaved_conversations_local_id_is_no_conversation_id(key):
    # 26.1007.30912 keys a conversation the server has not saved by a local
    # id the app made (local-chatgpt:<uuid>); the graph route refuses it
    # (HTTP 400), and the server's id replaces it later. Nor does a route
    # the window was opened on name the unsaved conversation it now holds.
    class _WS:
        def evaluate(self, expr):
            if expr == "location.href":
                return cdp.CONVERSATION_URL + "6ac0-older"
            return key
    assert ask.conversation_id(_WS()) is None


def test_a_saved_rows_key_is_its_conversation_id():
    class _WS:
        def evaluate(self, expr):
            return (cdp.MAIN_URL if expr == "location.href" else
                    "chatgpt:conversation:0f1e2d3c-4b5a-4968-8776-655443322110")
    assert ask.conversation_id(_WS()) == "0f1e2d3c-4b5a-4968-8776-655443322110"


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


def test_a_reply_in_a_long_conversation_is_found_although_the_count_stays_put():
    # The app keeps four turns in the DOM: the fifth replaces the first.
    before = {"assistant_turns": 4, "last_turn": "k4"}
    after = {"assistant_turns": 4, "last_turn": "k5", "last_answered": True}
    assert not ask.new_reply(before, 4, "k4")
    assert ask.new_reply(after, 4, "k4")
    assert not ask.new_reply({**after, "last_answered": False}, 4, "k4")


# --- the script decides, the caller does not (2026-10-03) -------------------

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
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws, **k: {})
    monkeypatch.setattr(ask, "ensure_effort", lambda ws, level: False)
    monkeypatch.setattr(ask, "insert_prompt", lambda ws, p, t, retry=False: sent.append(p))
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
    monkeypatch.setattr(ask, "wait_signed_in", lambda ws, **k: {})
    monkeypatch.setattr(ask, "ensure_effort", lambda ws, level: True)
    monkeypatch.setattr(ask, "insert_prompt", lambda ws, p, t, retry=False: (True, None))
    monkeypatch.setattr(ask, "click_send", lambda ws, t, p: (True, None))
    monkeypatch.setattr(ask.time, "sleep", lambda s: None)
    monkeypatch.setattr(ask, "poll_reply", lambda *a, **k: (
        "<html>backend-api/ios/attestation_challenge 再試行", True))
    # No turns (a clean chat) and generating, so the send registers at once.
    monkeypatch.setattr(ask, "read_state", lambda ws: {"composer": True, "generating": True})
    monkeypatch.setattr(ask, "send_registered", lambda ws: True)
    monkeypatch.setattr(ask, "conversation_id", lambda ws: None)
    monkeypatch.setattr(ask, "arm_new_chat_guard", lambda ws: ("t", None))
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
    assert set(ask.NEXT_MOVE) == {1, 2, 3, 5, 6, 7, 8, 9, 10}
    monkeypatch.setattr(sys, "argv", ["ask.py", "--continue", "hi"])
    assert ask.run() == 2
    assert capsys.readouterr().err.strip().splitlines()[-1].startswith("NEXT: ")


def test_an_exit_from_deep_inside_still_gets_its_next_move(monkeypatch, capsys):
    def boom():
        sys.exit(3)
    monkeypatch.setattr(ask, "main", boom)
    assert ask.run() == 3
    assert "sign in" in capsys.readouterr().err


# --- a send leaves shutdown to the detached idle reaper (2026-10-13)

def test_a_delivered_reply_leaves_shutdown_to_the_reaper(monkeypatch):
    _stub_run_world(monkeypatch, [0])
    started = []
    monkeypatch.setattr(ask, "start_reaper", lambda: started.append(True))
    assert ask.main(["hello"]) == 0
    assert started and _stub_run_world.quit == []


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

    monkeypatch.setattr(cdp, "_http_open", timeout)
    monkeypatch.setattr(sys, "argv", ["ask.py", "--port", "9336", "--wait", "0",
                                      "--window", "W1", "prompt"])
    assert ask.run() == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and "port 9336 endpoint /json/list" in err
    assert err.strip().splitlines()[-1].startswith("NEXT:")
    assert "Traceback" not in err


@pytest.mark.parametrize("command", [["windows"], ["instances"], ["status"],
                                    ["show", "shown-id"],
                                    ["read", "shown-id"]])
def test_cdp_timeout_in_subcommands_has_error_and_next(monkeypatch, capsys, command):
    _issue("shown-id")
    monkeypatch.setattr(ask, "port_alive", lambda port: True)

    def timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(cdp, "_http_open", timeout)
    monkeypatch.setattr(sys, "argv", ["ask.py"] + command)
    assert ask.run() == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and "/json/list" in err
    assert err.strip().splitlines()[-1].startswith("NEXT:")
    assert "Traceback" not in err


def test_show_refuses_a_viewer_locked_by_another_run(monkeypatch):
    calls = _stub_show_world(monkeypatch, headless=True)
    held = ask.WindowLock(ask.VIEWER_PORT, "VVVV0000")
    assert held.acquire()
    try:
        monkeypatch.setattr(ask, "connect", lambda target: pytest.fail("read a busy window"))
        out, err = ask.show("6ac0-conv")
        assert out is None and "busy" in err
        assert calls["opened"] == calls["raised"] == []
    finally:
        held.release()


@pytest.mark.parametrize("whole", [False, True])
def test_read_scoped_to_shown_refuses_no_id_before_touching_app(monkeypatch, capsys, whole):
    monkeypatch.setattr(ask, "port_alive", lambda *args: pytest.fail("touched the app"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "read"] + (["--all"] if whole else []))
    assert ask.run() == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "NEXT:" in captured.err and "CONVERSATION_ID" in captured.err


def test_read_scoped_to_shown_reloads_a_viewer_already_on_the_id(monkeypatch):
    view = _stub_read_world(monkeypatch, shown="shown-conv")
    text, state, err = ask.read_conversation(conv="shown-conv")
    assert err is None and text == "reply of shown-conv"
    assert view["navigated"] == ["shown-conv", "shown-conv"]


def test_read_scoped_to_shown_discards_text_if_owner_switches_during_capture(monkeypatch):
    # Plain read is what the viewer shows; read --all is the snapshot and
    # never reads the viewer (test_new_conversation.py).
    view = _stub_read_world(monkeypatch, shown="owner-conv")

    def switched(ws):
        view["conv"] = "unrelated-conv"
        return "private unrelated text"

    monkeypatch.setattr(ask, "last_assistant_text", switched)
    text, state, err = ask.read_conversation(conv="shown-conv")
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


# --- the prompt's source: an argument, or --prompt-file (2026-10-13) --------

@pytest.mark.parametrize("argv, why", [
    (["--prompt-file"], "--prompt-file takes PATH"),
    (["--prompt-file", "{f}", "a second prompt"], "cannot also be given"),
    (["--prompt-file", "{f}", "--prompt-file", "{f}"], "given once"),
    (["--prompt-file", "{f}", "fetch", "c-1"], "cannot also be given"),
    (["--prompt-file", "{missing}"], "--prompt-file"),
    (["--prompt-file", "{empty}"], "empty"),
    (["--prompt-file", "{latin1}"], "not UTF-8 at byte 3"),
], ids=["no-path", "two-sources", "two-files", "with-subcommand", "missing", "empty",
        "not-utf8"])
def test_a_prompt_source_given_twice_or_unreadable_is_a_usage_error(
        monkeypatch, capsys, tmp_path, argv, why):
    paths = {"f": tmp_path / "p.txt", "missing": tmp_path / "none.txt",
             "empty": tmp_path / "empty.txt", "latin1": tmp_path / "l.txt"}
    paths["f"].write_text("a prompt from a file")
    paths["empty"].write_bytes(b"")
    paths["latin1"].write_bytes(b"abc\xe9")
    monkeypatch.setattr(ask, "claim", lambda *a, **k: pytest.fail("claimed"))
    monkeypatch.setattr(sys, "argv", ["ask.py"] + [
        a.format(**{k: str(v) for k, v in paths.items()}) for a in argv])
    assert ask.run() == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    err = captured.err
    assert why in err
    assert err.rstrip().splitlines()[-1].startswith("NEXT: give the prompt once")
    assert "a prompt from a file" not in err


def test_a_prompt_file_is_decoded_exactly_then_trimmed_before_sending(monkeypatch, tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes("line one\n\n  indented ü\n".encode())
    assert ask.read_prompt_file(str(path)) == ("line one\n\n  indented ü\n", None)
    sent = []
    monkeypatch.setattr(ask, "claim", lambda *a, **k: (
        "ws", {"id": "AAAA1111", "port": 9336}, _FakeLock(9336, "AAAA1111")))
    monkeypatch.setattr(ask, "run_prompt", lambda ws, target, prompt, **k: (
        sent.append(prompt), 0)[1])
    monkeypatch.setattr(ask, "mark_used", lambda p: None)
    assert ask.main(["--prompt-file", str(path)]) == 0
    assert sent == ["line one\n\n  indented ü"]


def test_a_cdp_message_above_the_argv_limit_travels_whole_both_ways():
    # The insertion is one Runtime.evaluate message holding the whole prompt,
    # and the check reads the graph back holding it again: both are frames
    # with a 64-bit length. No chunking and no cut, either way.
    import socket
    import struct
    import threading
    # A socketpair: no network, and the fixture leaves it alone.
    ours, peer = socket.socketpair()
    ws = cdp.WS.__new__(cdp.WS)
    ws.sock, ws._buf, ws._id, ws.deadline = ours, b"", 0, None
    text = json.dumps({"expression": "差分\n" * 400000})
    assert len(text.encode()) > 1048576
    got = {}

    def read_masked():
        buf = b""
        while len(buf) < 14 or len(buf) < 14 + struct.unpack(">Q", buf[2:10])[0]:
            buf += peer.recv(1 << 20)
        assert buf[0] == 0x81 and buf[1] == 0x80 | 127
        mask, body = buf[10:14], buf[14:]
        got["text"] = bytes(b ^ mask[i % 4] for i, b in enumerate(body)).decode()
    reader = threading.Thread(target=read_masked)
    reader.start()
    ws._send_frame(text)
    reader.join(30)
    assert got["text"] == text
    data = text.encode()
    sender = threading.Thread(target=lambda: peer.sendall(
        bytes([0x81, 127]) + struct.pack(">Q", len(data)) + data))
    sender.start()
    assert ws._recv_frame() == text
    sender.join(30)
    ours.close()
    peer.close()
