"""ask.py's pure parts: target selection, launch shape, argument parsing.

Everything that touches the app is measured live (SKILL.md), not here; these
pin the decisions a reader could get wrong by reading the code alone.
"""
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
    assert cmd[:3] == ["open", "-a", ask.APP]
    assert cmd[cmd.index("--args") + 1] == "--remote-debugging-port=9999"


def test_launch_refuses_to_kill_a_running_app(monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: False)
    monkeypatch.setattr(ask, "app_running", lambda: True)
    called = []
    monkeypatch.setattr(ask.subprocess, "run", lambda *a, **k: called.append(a))
    ok, msg = ask.launch()
    assert ok is False
    assert "Quit" in msg
    assert called == []


def test_usage_error_is_exit_2(capsys):
    assert ask.main([]) == 2
    assert ask.main(["--bogus", "x"]) == 2


def test_selectors_are_the_measured_app_hooks():
    # The app is not chatgpt.com: no #prompt-textarea, no data-testid.
    assert "prompt-textarea" not in ask.COMPOSER
    assert "data-testid" not in ask.COMPOSER
    assert ask.ASSISTANT_TURN == '[data-markdown-text-style="assistant-message"]'
    assert ask.USER_TURN == '[data-markdown-text-tone="user-message"]'
