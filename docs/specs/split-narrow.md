# split-narrow

## Aim

Split is the way to the narrow path. The owner's `/inv split NEW` in an
investigate agent's tab is used mainly to cut out a fix to be made by the
narrow path, and the texts that tell an agent what split is for say so
(owner, 2026-12-14: 「splitをnarrow用途で使うことしかない」; 2026-12-15:
「splitの用途をnarrowメインにする、って感じかな。別にそこに色々制限とか必要
ないと思うよ」). The same route carries a fix that an adopted Spec's lane or
its steps need: split is taken until the investigation ends, so the kept
agent of an adopted Spec splits off the fix and its narrow-path items reach
main at the split-off Spec's adoption (owner, 2026-12-14: 「ああまあでも
split narrowで対応できるっちゃできるのか」). Nothing new is refused. In use
this shows as a split-off agent told in its brief to carry the part as
narrow-path items, and its Spec holding `## Narrow path` with no
`/inv narrow` typed in its tab.

What stands today:

- `/inv narrow` (docs/specs/inv-toolkit.md items 9 and 10) records `narrow`
  in `status.json`; `narrow_unasked` of `scripts/investigation_states.py`
  names a draft holding `## Narrow path` without it as a break. Split
  (`/inv split NEW`, `investigate.py spin-off`) records `spin_off` and is
  not tied to the narrow path; `ROLE` of `scripts/investigate.py` says
  "Work that is its own matter is started with the owner's
  `/inv split NEW`.", and `README.md` says "Work that is its own matter is
  split off on the owner's `/inv split NEW`".
- Narrow path used without split: strip-ivy (ivy), drop-text-gate and
  seiritsu-popup (TDF), each one item and a lane, and main-skill
  (agent-harness), with a lane, all ended; codex-parity (agent-harness),
  adopted, its item N1 landed by PR #1153; impl-gap (agent-harness), its
  item N1 landed by PR #986; test-prune (agent-harness), adopted, its items
  N1 to N3 landed by PR #1152.
- Split used: closure-login (TDF, from dev-release, one item N1, landed as
  4ba3d4c by PR #282 at its adoption, its lane ba619185-1 still open);
  html-spec-main (TDF, from pr226, split with the words 「split
  narrowpathで対応するか」, adopting on 2026-12-15 with items N1 to N3,
  `/inv narrow` typed in its tab besides the split); page-panels (kotodane, from
  ui-tune) and landing-recheck (agent-harness, from leak-early), both
  ended with no narrow path.

## Repository

~/harness/agent-harness

## Scope

1. **A split-off investigation may hold `## Narrow path`.** `spin-off` of
   `scripts/investigate.py` records `narrow` true in the `inv` record of the
   new investigation's `status.json`, as `/inv narrow` records it, so its
   Spec holds the section with no `/inv narrow` typed in its tab.
   `/inv narrow` stays for an investigation started by `start`.
2. **The text of `/inv split NEW`.** `WHAT["split NEW"]` says that a fix to
   be made by the narrow path is split off into investigation NEW. The text
   `tool_text` gives the agent for `split` says, before what it says today,
   that NEW's Spec carries the part as items of `## Narrow path`, which land
   on main at NEW's adoption before NEW's lane opens.
3. **The brief of a split-off agent.** `brief_text` of
   `scripts/investigate.py` for an investigation started by `spin-off` holds,
   after the link section, a section headed `# The narrow path`. It says
   that the investigation was split off to make a fix by the narrow path,
   that its Spec holds that fix as items of `## Narrow path` with Scope
   written with them done, and that its lane makes the rest of Scope and
   runs Verification after the items land. It gives the item form as
   `narrow_text` of `scripts/investigation_tools.py` gives it today.
4. **The role.** In `ROLE` of `scripts/investigate.py`, the sentence "Work
   that is its own matter is started with the owner's `/inv split NEW`."
   says instead that a fix better made by the narrow path, apart from a
   lane, is split off on the owner's `/inv split NEW` into an investigation
   whose Spec carries it as narrow-path items, a fix that an adopted Spec's
   lane or steps need included; and that other work that is its own matter
   is sent to the main session with the agent's understanding of it, for
   the owner to start with `/main inv`.
5. **`README.md`.** The investigations section says what items 2 and 4 say
   where it says what split is for, and its spin-off paragraph says that
   `spin-off` starts NEW to make a fix by the narrow path, its Spec holding
   `## Narrow path` with no `/inv narrow`. In the paragraph of the states,
   "which a Spec holds only after the owner's `/inv narrow`" names also an
   investigation split off with `/inv split NEW`.
6. **No test.** No test is added or changed for items 1 to 5: no test on
   main checks the role's or the brief's wording, and docs/specs/test-prune.md
   keeps it so.

The decision this work records carries
`- supersedes: d-ah-20261204-172032 partial` (what a split-off investigation
is for: mainly a fix by the narrow path, other work of its own going to the
main session) and `- supersedes: d-ah-20261208-120146 partial`
(docs/specs/inv-toolkit.md item 10: a split-off investigation's Spec holds
`## Narrow path` with no `/inv narrow`).

## Verification

- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

- The `## Narrow path` section, its landing at the adoption
  (docs/specs/narrow-path.md) and `/inv narrow` (docs/specs/inv-toolkit.md)
  are on main.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- A split-off investigation with no lane, ending at the landing of its
  narrow-path items.
- Refusing a split-off Spec without narrow-path items, or a Spec not split
  off that holds them.
- Removing `/inv narrow`.
- Linking an investigation the owner starts from what an agent sent to the
  main session.
- Any change to how narrow-path items land at the adoption.
