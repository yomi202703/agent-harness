---
name: harvest-gh
description: >-
  The github / source-available-VCS specialization of harvest: reverse-engineer a git repo for transplant into the owner's harness/env. `git clone` hands over the source, so the front-end is cheap ── the value is reading the skeleton, commit scars, tests, and issues/PRs as evidence, never the README. Inherits the RE core (objective, artifact-grounding, cheap-then-deep, the 3-section brief, the ledger) from harvest verbatim; do not restate it here. Proposal only. Triggers: "harvest-gh this repo", "git clone して取り込めるか", "この repo 取り込める?", "reverse engineer this repo for adoption".
---

# harvest-gh

The github / source-available-VCS front-end of the `harvest` reverse-engineering-for-transplant family. You hand it a repo (URL or local clone); it clones, classifies from the skeleton, deep-reads only the surfaces that earn it, and returns a transplant brief. It stops at a proposal ── it never edits the owner's skills/config.

This skill owns only the git front-end. Everything after convergence (invariant extraction, the brief, the ledger) is the shared core's ── obey it, do not duplicate it.

## Inherits (read first, do not re-derive)

- `~/.claude/skills/harvest/reference/re-core.md` ── the shared RE discipline. The fixed objective (adopt-the-invariant-into-the-owner's-env, name the mechanism, discard the implementation language), the essence-lives-NOT-in-the-README rule, cheap-classify-then-deep-read, the 3-section transplant brief, and the ledger all live there and bind harvest-gh verbatim. This SKILL only adds the git-specific way of locating the essence.
- The non-negotiables (proposal only; ground in the artifact never a README or secondary summary; the ledger is a state-lane trace separate from the decisions ledger; adopt invariants not vendored code) are inherited from the core and from `harvest`'s SKILL. Referenced here, not re-explained.

## Read next (this skill's own front-end)

- `reference/classify.md` ── the cheap skeleton classification for a git repo (sonnet): what "the git skeleton" is, and the surface map it emits. Classify from the skeleton, never the README.
- `reference/lanes-gh.md` ── the github deep lanes (opus, fan out with /orchestrate): commit history, tests, issues/PRs, and the code. What git specifically gives you over generic RE.

## The frame (why the git front-end is its own skill)

Source-available repos are the owner's main harvest workflow, so the front-end is worth specializing. `git clone` removes the seam-finding that `harvest`'s closed donors need; in exchange git hands you evidence layers a closed app cannot: a full commit history (every fix is a scar), a test suite (pinned invariants), and an issue/PR trail (the design "why"). This skill's job is to mine those layers as primary evidence and feed the core's classify → deep-read → brief.

## Shared scripts (reference, do not copy)

`ledger.py` and `fulltext.py` live under `~/.claude/skills/harvest/scripts/` and are shared. harvest-gh calls them there:

- `python3 ~/.claude/skills/harvest/scripts/ledger.py seen <repo> [ref]` before analyzing; `... add <notes.json>` after; `... recall <query>` to answer "did I harvest this before, what did I take/leave". Semantics are in the core.
- `python3 ~/.claude/skills/harvest/scripts/fulltext.py <url>` when a surface's evidence is a served page/PDF rather than a file in the tree.

Do not copy these into harvest-gh.

## Non-negotiables (inherited ── stated so they are not lost)

- Proposal only. The brief proposes; the owner enacts. Never auto-edit the owner's skills, CLAUDE.md, or config.
- Ground in the artifact: real code / commits / tests / observed behavior. Never conclude from a README or a secondary summary.
- Pin every sub-agent's model explicitly: cheap skeleton classify = sonnet, deep-read + brief = opus. Never inherit the session model; Fable agents are NG.
- English for the brief and all model-facing output.
