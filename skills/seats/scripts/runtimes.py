#!/usr/bin/env python3
"""The runtime table: one row per plan a seat can be opened on.

A runtime used to be a branch. `grok` was the panel's default and four
places knew its name by heart: `catalog.RUNTIMES`, the launcher if-chain in
`dispatch.default_runner_for`, `rounds.RESUMABLE`, and two grok-only
capabilities ── a resolved environment captured per worktree root, and a
compaction threshold pinned on a resumed session. Adding a vendor meant
editing all four; removing one meant finding all four, which is the job in
front of this table now that the grok plan is being cancelled and the
replacement is not yet chosen.

Here a runtime is a row and what used to be a name test is a declared
capability: `resumable`, `inspector`, `compact_env`. Which runtime a panel
falls back on by default is a row too, read from SEATS_DEFAULT_RUNTIME, so a
panel can move off a plan without a call site or a catalogue entry being
edited. Adding a plan is a row plus the adapter module its `launcher` names.

The launcher is named rather than imported, so reading the table costs
nothing: `catalog.py` validates a seat's runtime without pulling four CLI
adapters into the process, and a row whose adapter is broken fails when it
is dispatched rather than when the catalogue is parsed.
"""

import importlib
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Runtime:
    """One plan's row. Every field answers a question a call site used to
    answer by comparing `seat.runtime` to a string literal."""

    name: str
    # "module:function" resolved on first dispatch, never at import.
    launcher: str
    # Who bills it. A panel drawn from one vendor buys breadth and not
    # independence (SKILL.md), so this is what the `contrast` role compares.
    vendor: str = ""
    # What this runtime runs at, declared here and read by the launcher, so
    # the one place that says which runtime also says which model. Pinned
    # rather than left to the host: a panel is read by comparing seats to
    # each other, so a seat that quietly drew a different model turns a
    # disagreement about the question into an artefact of the dispatch
    # (SKILL.md). Empty model = this runtime has no pin to offer; the row's
    # note says what decides instead, and the result's resolved_model
    # records what answered. effort None = the CLI has no such flag.
    model: str = ""
    effort: str | None = None
    # Catalogue tool tokens this runtime can honour, or None for all of
    # them. Declared for SELECTION only ── the launcher is still the
    # enforcer, and a test asserts the two cannot drift.
    tools: frozenset | None = None
    permissions: tuple = ("read", "write")
    # The launcher's build_command takes resume=<session id>, so rounds.py
    # may continue this seat in its own session instead of re-briefing a
    # fresh process.
    resumable: bool = False
    # "module:function" returning this CLI's resolved configuration for a
    # directory, or None when the CLI has no such command. Checked
    # 2026-08-13: `claude doctor` and `codex doctor` are health checks, not
    # resolved-config dumps, so only grok has one.
    inspector: str | None = None
    # Environment variable this CLI reads to compact a resumed session
    # before its context cliff, or None. The value is the percentage.
    compact_var: str | None = None
    # May a role pick this row on its own? False keeps the row working for
    # anything that names it outright ── `--runtime`, `--substitute-runtime`,
    # a seat's own entry ── while `contrast` and every future automatic
    # choice pass it by. It is what a plan on its way out gets: the day it
    # stops answering, no run changes, because no run was reaching for it
    # without being told to.
    auto_select: bool = True
    # Why the row is here, and what it is not.
    note: str = ""


REGISTRY: dict[str, Runtime] = {
    "grok": Runtime(
        name="grok",
        launcher="grok:run_grok_worker",
        vendor="xai",
        model="grok-4.6",
        effort="high",
        resumable=True,          # measured 2026-09-02
        inspector="grok:inspect_environment",
        compact_var="GROK_AUTO_COMPACT_THRESHOLD_PERCENT",
        # On its way out (2026-09-21): the plan is being cancelled, so no
        # role reaches for it any more. It still runs when named, and the
        # day it stops answering that is a seat the caller asked for, not a
        # panel that quietly lost its refuter.
        auto_select=False,
        note="The panel's historical default, pinned at grok-4.6 effort high"
             " in grok.py. The one runtime with a per-tool allow list and a"
             " named subagent primitive to deny. Reachable only by name"
             " while the plan lives.",
    ),
    "opus": Runtime(
        name="opus",
        launcher="opus:run_opus_worker",
        vendor="anthropic",
        # The full name, not the alias. `--model opus` means "the latest
        # opus", which is a pin that moves when Anthropic moves it, and a
        # seat that quietly drew a different model is the one thing this
        # column exists to stop. Measured 2026-09-21: alias `opus` and
        # `claude-opus-5` both billed modelUsage["claude-opus-5"], so the
        # pin costs nothing today and holds the day the alias moves.
        model="claude-opus-5",
        resumable=True,          # measured 2026-09-02
        note="Claude Code as a worker. Carries no measured deny-rule route,"
             " so its seats record empty deny_rules rather than an"
             " unverified containment claim (opus.py). No effort flag: the"
             " CLI has none.",
    ),
    "codex": Runtime(
        name="codex",
        launcher="codex:run_codex_worker",
        vendor="openai",
        model="gpt-5.6-sol",
        effort="medium",
        resumable=True,          # measured 2026-09-24
        note="The panel's standing runtime since 2026-09-21. Added"
             " 2026-08-06 as the runtime a seat is substituted onto when its"
             " own is unreachable (d-ah-20260805-014, d-ah-20260810-001)."
             " No catalogue entry names it. Resume"
             " measured 2026-09-24 (codex-cli 0.156.1): `codex exec resume"
             " <thread_id>` continues the same thread rather than forking"
             " it, and takes neither --sandbox nor -C, so codex.py pins the"
             " sandbox and the compaction threshold through -c instead"
             " (compact_var stays None because codex has no such environment"
             " variable, not because nothing is pinned). Before that it was"
             " re-briefed"
             " fresh every round: 228 of 228 dispatches over one 53-round"
             " audit re-read the whole plan. Pinned at"
             " gpt-5.6-sol effort medium and refuses a command missing either"
             " flag (codex.py, d-ah-20260806-007). No per-tool allow list,"
             " only a sandbox, so a read-only seat lands over-granted; also"
             " no subagent primitive at all, so depth 0 survives a"
             " substitution intact. Envelope and error shapes measured in"
             " reference/codex-json.md.",
    ),
    "chatgpt": Runtime(
        name="chatgpt",
        launcher="chatgpt:run_chatgpt_worker",
        vendor="openai",
        tools=frozenset({"web"}),
        permissions=("read",),
        note="Added 2026-09-15 (d-ah-20260915-009): the signed-in ChatGPT"
             " desktop app over its debug port, not an agent CLI. No tool"
             " allow list, so only a seat whose tools are `web` alone may"
             " name it; chatgpt.py refuses the rest. One seat does:"
             " `outside`.",
    ),
}

NAMES = tuple(REGISTRY)

# A seat may name a role instead of a runtime, and the catalogue in
# reference/seats.md does: `default` is whatever this panel is running on,
# `contrast` is a runtime from a different vendor. Pinning a vendor in a
# seat's entry made the catalogue a fifteen-place edit every time a plan
# changed, while what the seat actually needs is a set of tools and, for one
# seat, independence from the others. The role is resolved before dispatch
# and the seat's row records the runtime that ran, so the audit trail keeps
# naming a vendor even though the catalogue no longer does.
DEFAULT_ROLE = "default"
CONTRAST_ROLE = "contrast"
ROLES = (DEFAULT_ROLE, CONTRAST_ROLE)
CONTRAST_ENV = "SEATS_CONTRAST_RUNTIME"

# The runtime everything unnamed runs on: every `default` seat and the
# --baseline worker. There is no constant behind it on purpose. A constant
# is a decision nobody makes again: it was grok, the grok plan is being
# cancelled, and the first run after that would have gone to a dead plan
# without anyone choosing it. Unset means unset, and the caller is told to
# choose rather than handed the last answer someone wrote down.
DEFAULT_ENV = "SEATS_DEFAULT_RUNTIME"


def get(name):
    """The row, or a ValueError naming every runtime there is."""
    try:
        return REGISTRY[name]
    except KeyError:
        raise ValueError(
            f"unknown runtime {name!r} (one of {', '.join(REGISTRY)})"
        ) from None


def default():
    """The runtime chosen for this run, or a ValueError saying to choose.

    Reads SEATS_DEFAULT_RUNTIME, which `dispatch.py --runtime` also sets for
    its own process. Nothing is assumed when it is unset: a panel that picks
    a runtime nobody named this run is how a cancelled plan keeps getting
    dispatched to, and the failure arrives as sixteen dead seats rather than
    as a question.
    """
    raw = (os.environ.get(DEFAULT_ENV) or "").strip()
    if not raw:
        raise ValueError(
            f"no runtime chosen: set {DEFAULT_ENV} or pass --runtime"
            f" (one of {', '.join(REGISTRY)})"
        )
    if raw not in REGISTRY:
        raise ValueError(
            f"{DEFAULT_ENV}={raw!r} is not a runtime"
            f" (one of {', '.join(REGISTRY)})"
        )
    return raw


def honours(name, tools=(), permission="read"):
    """Can this runtime grant what the seat's entry asks for?"""
    rt = get(name)
    if permission not in rt.permissions:
        return False
    return rt.tools is None or set(tools or ()) <= rt.tools


def contrast(tools=(), permission="read"):
    """A runtime from a vendor other than the default's, or a ValueError.

    SEATS_CONTRAST_RUNTIME picks it outright; otherwise the first row in
    table order that is a different vendor, is auto-selectable, and can
    honour the seat. Table order rather than anything cleverer, because the
    choice has to be the same on two machines reading the same catalogue,
    and because a panel whose refuter moved vendor between runs is not
    comparable to itself.
    """
    base = get(default()).vendor
    raw = (os.environ.get(CONTRAST_ENV) or "").strip()
    # An outright name reaches a row a role may not pick: the operator said
    # this one, and saying so is the whole difference.
    if raw:
        if raw not in REGISTRY:
            raise ValueError(
                f"{CONTRAST_ENV}={raw!r} is not a runtime"
                f" (one of {', '.join(REGISTRY)})")
        if get(raw).vendor == base:
            raise ValueError(
                f"{CONTRAST_ENV}={raw!r} is the same vendor ({base!r}) as the"
                f" default runtime; a contrast seat exists to be off-vendor")
        if not honours(raw, tools, permission):
            raise ValueError(
                f"{CONTRAST_ENV}={raw!r} cannot grant"
                f" {sorted(set(tools or ()))} at permission {permission!r}")
        return raw
    for rt in REGISTRY.values():
        if not rt.auto_select:
            continue
        if rt.vendor != base and honours(rt.name, tools, permission):
            return rt.name
    raise ValueError(
        f"no runtime from a vendor other than {base!r} can grant"
        f" {sorted(set(tools or ()))} at permission {permission!r};"
        f" set {CONTRAST_ENV}, or the panel has no independence left")


def resolve(name, tools=(), permission="read"):
    """A concrete runtime name from a runtime name or a role."""
    if name in REGISTRY:
        return name
    if name == DEFAULT_ROLE:
        chosen = default()
        if not honours(chosen, tools, permission):
            raise ValueError(
                f"the default runtime {chosen!r} cannot grant"
                f" {sorted(set(tools or ()))} at permission {permission!r}")
        return chosen
    if name == CONTRAST_ROLE:
        return contrast(tools, permission)
    raise ValueError(
        f"unknown runtime {name!r} (one of"
        f" {', '.join(tuple(REGISTRY) + ROLES)})")


def _resolve(dotted):
    module_name, _, attr = dotted.partition(":")
    return getattr(importlib.import_module(module_name), attr)


def launcher_for(name):
    """The launcher callable for a runtime, imported on first use."""
    return _resolve(get(name).launcher)


def inspector_for(name):
    """The resolved-config capture for a runtime, or None if it has none."""
    dotted = get(name).inspector
    return _resolve(dotted) if dotted else None


def inspects(name):
    return get(name).inspector is not None


def sole_inspector():
    """The one runtime's config capture, when exactly one row declares one.

    The environment map is keyed by directory, not by runtime, so it can
    carry one CLI's view and no more. Today exactly one row sets an
    inspector; zero means there is nothing to capture and several means the
    map's shape has to change first. Both answer None, and the caller only
    reaches here with roots that some row's inspector asked for.
    """
    found = [rt for rt in REGISTRY.values() if rt.inspector]
    return _resolve(found[0].inspector) if len(found) == 1 else None


def resumable_names():
    """Runtimes whose launcher takes resume=<session id>."""
    return {n for n, rt in REGISTRY.items() if rt.resumable}


def compact_env(name, percent):
    """The environment overlay that compacts a resumed session, or None.

    None covers both "no percentage asked for" and "this runtime has no
    such variable", which are the same instruction to the caller: send no
    overlay.
    """
    if percent is None:
        return None
    var = get(name).compact_var if name in REGISTRY else None
    return {var: str(int(percent))} if var else None
