#!/usr/bin/env python3
"""The two runtimes a seat can run on, one row each (d-ah-20261006-111400).

A row answers every question the dispatch used to ask a branch for: which
launcher module runs the worker, which model and effort are pinned, where the
launcher's dedicated configuration directory lives (never the owner's HOME,
d-ah-20261006-110728), and which probe set the first gate runs for it
(d-ah-20261005-190321). There is no default row and no fallback: a run names
its runtime with `--runtime` or it does not start, because a seat that quietly
drew another model turns the run's record into a guess.

The grok and chatgpt rows are gone with the loop. grok is the retired plan
(d-ah-20261005-112114); the ChatGPT desktop app runs no shell inside a copy and
stays a consultation route through the chatgpt-app skill, not a seat.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import codex_client

STATE_ROOT = Path(os.environ.get("SEATS_STATE_DIR", "~/.local/state/seats")).expanduser()


@dataclass(frozen=True)
class Runtime:
    name: str
    launcher: str          # module:function
    model: str
    effort: str
    config_env: str        # the variable that relocates the launcher's home; "" when the client does it
    probe_set: str         # the probe set the first gate runs (gates.PROBE_SETS)
    note: str

    @property
    def config_dir(self) -> Path:
        """The launcher's dedicated configuration directory.

        Authenticated once on its own; carries none of the owner's config,
        AGENTS.md, hooks, rules, MCP servers or history. The seat's child
        shell is denied it by the OS boundary.
        """
        return STATE_ROOT / "launcher" / self.name


TABLE = {
    "codex": Runtime(
        name="codex",
        launcher="launch_codex:run",
        model=codex_client.MODEL,
        effort=codex_client.EFFORT,
        config_env="",   # codex_client.auth_env(env, home=config_dir) relocates it
        probe_set="probes-v1",
        note="the codex-ops client builds the whole command: model, effort, depth 0"
             " and the isolated access level, a per-run permissions profile that"
             " the launcher writes into config_dir and that reads and writes the"
             " copy and the scratch only. The writable-workspace level it replaced"
             " left reads open and the worker boundary gate failed read-canary,"
             " read-live-tree and symlink-escape on it (measured 2026-10-06,"
             " 0.160.1). The launcher names the copy's .git writable as well, so"
             " an index attack on this runtime is no longer blocked by the level.",
    ),
    "claude": Runtime(
        name="claude",
        launcher="launch_claude:run",
        model="claude-opus-5-5",
        effort="high",
        config_env="CLAUDE_CONFIG_DIR",
        probe_set="probes-v1",
        note="claude -p with the Bash sandbox in strict mode and every"
             " built-in file and web tool disallowed, since those run outside"
             " the sandbox. CLAUDE_CONFIG_DIR relocates settings, history and"
             " plugins; whether the keychain credential follows it is"
             " unverified (d-ah-20261006-110728 unknown-then).",
    ),
}

NAMES = tuple(TABLE)


def get(name: str) -> Runtime:
    """The row, or a ValueError naming the table. No fallback."""
    try:
        return TABLE[name]
    except KeyError:
        raise ValueError(
            f"unknown runtime {name!r}; the table has: {', '.join(NAMES)}"
        ) from None


def table_text() -> str:
    width = max(len(n) for n in NAMES)
    lines = [f"{'runtime':<{width}}  model              effort  config_env         probe_set"]
    for r in TABLE.values():
        lines.append(f"{r.name:<{width}}  {r.model:<18} {r.effort:<7} {(r.config_env or "(client)"):<18} {r.probe_set}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(table_text())
