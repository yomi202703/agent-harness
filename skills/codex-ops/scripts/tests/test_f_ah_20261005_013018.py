"""Guard for failure f-ah-20261005-013018.

`codex --ignore-user-config` does not only remove what the owner's
config.toml adds: the same file holds the owner's `[[skills.config]]
enabled = false` entries, so the flag puts disabled skills back into every
worker's context. Every argv the client builds keeps the owner's config and
removes the plugin and app surface with `--disable plugins --disable apps`
instead (d-ah-20261005-000855).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import client as cx  # noqa: E402

FAILURE = "f-ah-20261005-013018"
DROPS_CONFIG = "--ignore-user-config"
TOOLS_OFF = ("--disable", "plugins", "--disable", "apps")


def _has_run(argv, run):
    n = len(run)
    return any(tuple(argv[i:i + n]) == tuple(run) for i in range(len(argv) - n + 1))


def _exec_argvs(home, cwd):
    """Every exec argv the client builds: each access, fresh and resumed.

    Before d-ah-20261005-000855 the builder was `exec_command` over
    `SANDBOXES`; building through it lets the trial at tried.before reach the
    assertions below instead of stopping on a missing name.
    """
    if not hasattr(cx, "exec_argv"):
        return [cx.exec_command("hi", sandbox=s, cwd=cwd, resume=r)
                for s in cx.SANDBOXES for r in (None, "thread-1")]
    return [cx.exec_argv("hi", access=a, cwd=cwd, resume=r, home=home,
                         profile="p-guard" if a == cx.ISOLATED else None)
            for a in cx.ACCESS for r in (None, "thread-1")]


def test_every_exec_argv_keeps_the_owner_config(tmp_path, monkeypatch):
    monkeypatch.setattr(cx, "check_version", lambda *a, **k: None)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text('[[skills.config]]\npath = "x"\nenabled = false\n', encoding="utf-8")
    execs = _exec_argvs(home, tmp_path)
    for argv in [*execs, list(cx.tui_args())]:
        assert DROPS_CONFIG not in argv, argv
    for argv in execs:
        assert _has_run(argv, TOOLS_OFF), argv
    assert cx.auth_env({}, home=home)["CODEX_HOME"] == str(home)
    print(f"protected {FAILURE}: read docs/failures/failures.jsonl id {FAILURE} for the reason")
