"""Agent argv builders imported by spawn.py. Not a CLI.

The grok list is the argv that `agent start` actually ran in the 0.9.0
measurement (`live/spawn-retry.json` under
`_dev/plan/herdr-api-skill/research/probes-0.9.0/`, 3/3 spawns), plus four
house denials.

Containment is `--deny`, and neither `--permission-mode` nor `--tools` is ever
emitted from here. The grounds differ and the contract keeps them apart.
`--tools` voids its own allow-list on one unrecognised token, failing toward
more permission on exit 0. `--permission-mode` is a standing house rule rather
than a live measurement: the cancel was measured on grok 1.0.0 and
`contract-0.9.0.md` §12 lists it under traps that disappeared (false on 1.0.24
for echo), while §11 records that the cancel path depends on the deny set and
has not been measured per set. An unmeasured cancel is not a reason to start
passing it.
"""
from __future__ import annotations

MODEL = "grok-4.6"
EFFORT = "high"
CODEX_MODEL = "gpt-5.6-sol"
CODEX_EFFORT = "high"

# Recorded as passed in the 0.9.0 measurement and kept byte-identical for that
# reason, including one rule that binds nothing: `contract-0.9.0.md` §1 says
# `herdr machine` is list/add/rename/remove/enable/disable with no `connect`
# leaf, so `Bash(herdr machine connect*)` matches no real command. The inverse
# is the open gap: `enable`, `disable` and `rename` are real mutations of the
# machine set and no rule here covers them. Widening the containment is an
# owner call, not a docstring fix (d-ah-20260915-006).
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
