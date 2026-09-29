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
