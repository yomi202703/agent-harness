"""Guard for failure f-ah-20261005-013018.

`codex --ignore-user-config` does not only remove what the owner's
config.toml adds: the same file holds the owner's `[[skills.config]]
enabled = false` entries, so the flag puts disabled skills back into every
worker's context. Every argv the client builds keeps the owner's config and
removes the plugin and app surface with TOOL_ARGS instead.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import client as cx  # noqa: E402

FAILURE = "f-ah-20261005-013018"
DROPS_CONFIG = "--ignore-user-config"


def _has_run(argv, run):
    n = len(run)
    return any(tuple(argv[i:i + n]) == tuple(run) for i in range(len(argv) - n + 1))


def test_every_exec_argv_keeps_the_owner_config(tmp_path, monkeypatch):
    monkeypatch.setattr(cx, "check_version", lambda *a, **k: None)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text('[[skills.config]]\npath = "x"\nenabled = false\n', encoding="utf-8")
    built = []
    for access in cx.ACCESS:
        profile = "p-guard" if access == cx.ISOLATED else None
        for resume in (None, "thread-1"):
            built.append(cx.exec_argv("hi", access=access, cwd=tmp_path, resume=resume,
                                      home=home, profile=profile))
    built.append([*cx.tui_args()])
    for argv in built:
        assert DROPS_CONFIG not in argv, argv
    for argv in built[:-1]:
        assert _has_run(argv, cx.TOOL_ARGS), argv
    assert cx.auth_env({}, home=home)["CODEX_HOME"] == str(home)
    print(f"protected {FAILURE}: read docs/failures/failures.jsonl id {FAILURE} for the reason")
