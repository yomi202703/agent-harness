"""Agent argv builders imported by spawn.py. Not a CLI.

The grok list is the argv that `agent start` actually ran in the 0.9.0
measurement (`live/spawn-retry.json` under
`_dev/plan/herdr-api-skill/research/probes-0.9.0/`, 3/3 spawns), plus four
house denials.

For grok, containment is `--deny`, and neither `--permission-mode` nor
`--tools` is ever emitted from here. The grounds differ and the contract keeps them apart.
`--tools` voids its own allow-list on one unrecognised token, failing toward
more permission on exit 0. `--permission-mode` is a standing house rule rather
than a live measurement: the cancel was measured on grok 1.0.0 and
`contract-0.9.0.md` §12 lists it under traps that disappeared (false on 1.0.24
for echo), while §11 records that the cancel path depends on the deny set and
has not been measured per set. An unmeasured cancel is not a reason to start
passing it.

The codex argv comes from codex-ops (`codex_client.tui_args`); none of the
grok containment above applies to it.
"""
from __future__ import annotations

import codex_client  # scripts/codex_client.py -> ../../codex-ops/scripts/client.py

CodexOpsError = codex_client.CodexOpsError

# grok's effort. Codex takes codex_client.EFFORT instead.
DEFAULT_EFFORT = "high"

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
    # Published v0.9.1, not installed on this machine (pin stays 0.9.0).
    # `herdr --machine <label>` forwards the following leaf to a saved SSH
    # machine, so the `herdr machine …` rules above do not match it. The same
    # tag's vendor card says an omitted `pane split` target is the calling
    # pane when HERDR_PANE_ID is set (d-ah-20260925-124135).
    "Bash(herdr --machine*)",
    "Bash(herdr pane split*)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(rm -rf *)",
]

FORBIDDEN_FLAGS = ("--permission-mode", "--tools")


# A writing worker runs in a worktree of its own on a `deleg/*` branch, where a
# commit moves only that branch, so this one rule is lifted for it; push stays
# denied for everyone, and a reader, which runs in the delegating agent's tree,
# keeps both (d-ah-20261003-091100).
WRITER_ALLOWED = ("Bash(git commit *)",)


def denies(write: bool = False) -> list[str]:
    rules = MEASURED_DENIES + HOUSE_DENIES
    if write:
        rules = [rule for rule in rules if rule not in WRITER_ALLOWED]
    return rules


def grok_args(model: str, effort: str = DEFAULT_EFFORT, write: bool = False) -> list[str]:
    # Depth 0 is unconditional. A worker that must fan out is briefed as the
    # orchestra and spawns its children through spawn.py into tabs of their
    # own (recipes.md (a2)); the in-process Agent tool is never opened.
    # `model` is the caller's id. This builder does not choose one.
    args = ["-m", model, "--effort", effort, "--always-approve", "--disallowed-tools", "Agent"]
    for rule in denies(write):
        args += ["--deny", rule]
    assert not any(flag in args for flag in FORBIDDEN_FLAGS)
    return args


def codex_args(model: str | None = None, effort: str | None = None) -> list[str]:
    # The argv is codex-ops' `tui_args`, not built here (d-ah-20260930-041326,
    # d-ah-20260930-034248); its model and effort are the client's pin. A
    # caller may restate the pin but not change it. Both refusals, and the
    # binary's, are CodexOpsError.
    if (model, effort) != (model and codex_client.MODEL, effort and codex_client.EFFORT):
        raise codex_client.CodexOpsError(
            "argument", f"codex runs codex-ops' pin {codex_client.MODEL}/{codex_client.EFFORT}, "
            f"not {model or codex_client.MODEL}/{effort or codex_client.EFFORT}")
    return codex_client.tui_args()


def claude_args(model: str | None = None) -> list[str]:
    # Deny-flag equivalents at `agent start --` are unmeasured
    # (REPORT-0.9.0 Gaps); the observed default is auto mode. A model id,
    # when the caller passes one, is `--model`. Effort is not passed: the
    # flag for it has not been measured.
    if model:
        return ["--model", model]
    return []


def args_for(
    kind: str,
    model: str | None = None,
    effort: str | None = None,
    write: bool = False,
) -> list[str]:
    if kind == "grok":
        if not model:
            raise ValueError("model")
        return grok_args(model, effort or DEFAULT_EFFORT, write=write)
    if kind == "codex":
        # Omitted model and effort land on codex-ops' pin, not on grok's
        # DEFAULT_EFFORT; another model or effort is refused.
        return codex_args(model, effort)
    if kind == "claude":
        if effort:
            raise ValueError("effort")
        return claude_args(model)
    if model or effort:
        raise ValueError("kind")
    return []
