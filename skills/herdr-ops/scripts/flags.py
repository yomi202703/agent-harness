"""Agent argv builders imported by spawn.py. Not a CLI.

The grok list is the argv that `agent start` actually ran in the 0.9.0
measurement (`research/probes-0.9.0/live/spawn-retry.json`, 3/3 spawns), plus
four house denials. Containment is `--deny`; `--permission-mode` silently
cancels work and `--tools` voids its own allow-list on one bad token, so
neither is ever emitted from here.
"""
from __future__ import annotations

MODEL = "grok-4.6"
EFFORT = "high"
CODEX_MODEL = "gpt-5.6-sol"
CODEX_EFFORT = "high"

MEASURED_DENIES = [
    "Bash(herdr server *)",
    "Bash(herdr update*)",
    "Bash(herdr session stop*)",
    "Bash(herdr workspace close*)",
    "Bash(herdr workspace create*)",
    "Bash(herdr pane zoom*)",
    "Bash(herdr pane close*)",
    "Bash(herdr tab close*)",
    "Bash(herdr integration *)",
    "Bash(herdr machine add*)",
    "Bash(herdr machine remove*)",
    "Bash(herdr machine connect*)",
]

HOUSE_DENIES = [
    "Bash(herdr tab create*)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(rm -rf *)",
]

FORBIDDEN_FLAGS = ("--permission-mode", "--tools")


def grok_args(allow_subagents: bool) -> list[str]:
    args = ["-m", MODEL, "--effort", EFFORT, "--always-approve"]
    if not allow_subagents:
        args += ["--disallowed-tools", "Agent"]
    for rule in MEASURED_DENIES + HOUSE_DENIES:
        args += ["--deny", rule]
    assert not any(flag in args for flag in FORBIDDEN_FLAGS)
    return args


def codex_args() -> list[str]:
    # Model and effort are pinned at the dispatch site, never left to
    # ~/.codex/config.toml (d-ah-20260806-007). Codex has no deny flags; its
    # sandbox is the containment.
    return ["-m", CODEX_MODEL, "-c", f"model_reasoning_effort={CODEX_EFFORT}"]


def claude_args() -> list[str]:
    # Claude's deny-flag equivalents at `agent start --` are unmeasured
    # (REPORT-0.9.0 Gaps); the observed default is auto mode. Nothing is
    # invented here.
    return []


def args_for(kind: str, allow_subagents: bool) -> list[str]:
    if kind == "grok":
        return grok_args(allow_subagents)
    if kind == "codex":
        return codex_args()
    if kind == "claude":
        return claude_args()
    return []
