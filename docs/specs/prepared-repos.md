# Fixed Constraint: every repository is taken to be in setup_repo.py's state

## Scope

1. `scripts/investigation-spec.md`, the Spec template, ends its fixed
   `## Constraints` section with a fourth item after the three it holds,
   which stay as they are:

   > Every repository the work touches, whether it is done in, changes or
   > reads it, the repository of the lane's own worktree included and a
   > repository the work itself creates excluded, is taken to hold everything the
   > latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
   > without this work's own change to it. What a repository has since
   > written into a file that `setup_repo.py` only creates is part of the
   > rest of its content. This is taken as given: an
   > investigation does not confirm it, and a difference from it that an
   > investigation or a bare check sees is not raised. A lane that cannot
   > finish because of such a difference reports that as it reports any
   > other reason it cannot finish. The work does not handle any way a
   > repository differs from it, whatever the cause. This item does not
   > bind what the work's own Scope sets out to change. What the hosting
   > service holds or allows, and the rest of a repository's content, are
   > not covered by this item.

   `scripts/investigate.py` `render_spec` already puts the template's
   Constraints into every Spec it renders for a bare check and for `/adopt`,
   and it does not change. No `.md` file outside `docs/decisions/`,
   `docs/specs/` and `_dev/` describes the fixed Constraints.

2. In `scripts/investigate.py`, the Spec writing rules (`SPEC_RULES`), which
   the investigate agent and the bare check both read, gain an exception to
   the premises an investigation confirms. The sentence that now ends "and
   whether an input the work reads exists where the lane will run." is
   followed by: "What the fixed Constraints take a repository to hold from
   `scripts/setup_repo.py` is not such a premise: they take it as given, and
   a difference from it that an investigation or a bare check sees is not
   raised." The rest of the rule stays as it is. No `.md` file outside
   `docs/decisions/`, `docs/specs/` and `_dev/` describes that rule.

## Preconditions

- A repository not set up is taken to be set up (owner, 2026-11-29:
  「setupされていないrepoに関してはsetupされた状態として考える」), and this
  holds for every repository the work touches except one the work itself
  creates (owner, 2026-11-29, choosing that boundary, with that exception,
  over repositories that hold a `.agent-harness.json`). A
  repository not set up is one that differs in part from the latest
  agent-harness setup (owner, 2026-11-29:
  「部分的に最新のagentharness既定実装と異なる部分があるもの」).
- A repository set up by an earlier `setup_repo.py` is not brought up to
  date by a work (owner, 2026-11-29, asked whether a work should update
  them: 「必要ない」), and an investigation or a bare check that sees such a
  difference says nothing (owner, 2026-11-29: 「何も言わない」).
- The owner sets up every new repository with `scripts/setup_repo.py`
  before working in it (owner, 2026-11-29: 「0からのrepoでは必ずsetupする」).
- The owner accepted, on 2026-11-29, that `/adopt` of an investigation
  whose last bare check ran before the agent-harness checkout that
  `/barecheck` and `/adopt` run from holds the fourth item refuses until a
  new bare check of it completes. `idle` records the sha256 of the rendered
  Spec, Constraints included, and `require_reviewed_spec` in
  `scripts/todo_v3.py` compares it with the Spec `/adopt` renders.

## Non-goals

- Specs already admitted under `docs/specs/` are not rewritten. They keep the
  Constraints they were adopted with.
- The fourth item names no step, and no one, that brings an existing
  repository to the setup state. The work adds no rule that a Spec
  changing `setup_repo.py` must list a rerun of it on repositories set up
  before as a Follow-up.
- The work does not record which `setup_repo.py` set a repository up, and
  adds no check that reports a repository's differences from the setup
  state.
- The work does not bring the fourth item into the agent-harness checkout
  that `/barecheck` and `/adopt` run from, does not start the new bare
  checks of investigations whose last bare check ran before that, and adds
  nothing to `/adopt`'s check for them. No Follow-up tracks them.
- The bare check's own instructions (`skills/barecheck/reference/check.md`)
  do not change.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.
