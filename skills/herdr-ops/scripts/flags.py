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
# leaf, so `Bash(herdr machine connect*)` matches no real command. The real
# mutating leaves it misses -- `enable`, `disable`, `rename` -- are covered
# from HOUSE_DENIES below on the owner's ruling (d-ah-20260915-007); they are
# not added here, because this list is a record of what ran.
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
    # The `machine` leaves that mutate the machine set and are not in the
    # measured list. `add` and `remove` are there; these three are the rest of
    # the same surface (contract-0.9.0.md §1: list/add/rename/remove/enable/
    # disable, no `connect`). Like every rule here they are Bash patterns and
    # stop the accidental path, not a determined one.
    "Bash(herdr machine enable*)",
    "Bash(herdr machine disable*)",
    "Bash(herdr machine rename*)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(rm -rf *)",
]

FORBIDDEN_FLAGS = ("--permission-mode", "--tools")


def grok_args() -> list[str]:
    # Depth 0 is unconditional. A worker that must fan out is briefed as the
    # orchestra and spawns its children through spawn.py into tabs of their
    # own (recipes.md (a2)); grok's in-process Agent tool is never opened.
    args = ["-m", MODEL, "--effort", EFFORT, "--always-approve", "--disallowed-tools", "Agent"]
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


def args_for(kind: str) -> list[str]:
    if kind == "grok":
        return grok_args()
    if kind == "codex":
        return codex_args()
    if kind == "claude":
        return claude_args()
    return []
