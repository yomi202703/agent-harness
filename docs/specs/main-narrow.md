# main-narrow

## Aim

The main session can start an investigation for a fix by the narrow path in
one step. Today that takes `/main inv NAME` and then `/inv narrow` in the new
agent's tab (owner, 2026-12-15: 「mainもnarrow打てるようにしたいかもな。」).
With this work, the owner's `/main narrow NAME` starts the investigation as
`/main inv NAME` does, and its Spec may hold `## Narrow path` from the start,
with no `/inv narrow` typed in its tab. Its agent is told in its brief that
it was started to make a fix by the narrow path, as a split-off agent is
told today. In use this shows as an investigation started by
`/main narrow NAME` whose `status.json` records `narrow` true and whose
brief holds a section headed `# The narrow path`. The adoption of such a
Spec lands its items and then opens its lane, as for any Spec (owner,
2026-12-15, shown a new word, a flag on `inv` and a landing with no
investigation: 「`/main narrow NAME`で、laneはそのまま開いていい」).

What stands today:

- `word_inv` of `scripts/main` passes the understanding to
  `scripts/investigate.py start`, which calls `launch` with no parent;
  `launch` records `investigation_tools.fresh(narrow=parent is not None)`,
  so only `spin-off` starts an investigation with `narrow` true.
- `brief_text` of `scripts/investigate.py` adds `# The narrow path`
  (`narrow_section`) only for a split-off investigation, and that text says
  the investigation was split off.
- `/inv narrow` (`scripts/investigation_tools.py`) records `narrow` true in
  the agent's tab while the investigation is `discussing`.
- Of the eight investigations under `_dev/explore/` on 2026-12-15, two
  (main-route, self-echo) record `narrow` true, both through `/inv narrow`
  after a `/main inv` start; none was split off.

## Repository

~/harness/agent-harness

## Scope

1. **`/main narrow NAME`.** `WORDS` of `scripts/main` holds `narrow`, with
   the usage `narrow NAME [WORDS]`, between `inv` and `resume`. It takes
   what `inv` takes, `--model` and `--effort` included, and the same
   standard input (a first line `idea-row: ID` or `summary: TEXT`, then the
   understanding), and runs `scripts/investigate.py start` as `inv` does,
   adding `--narrow`.
2. **`investigate.py start --narrow`.** `start` takes `--narrow`; with it,
   `launch` records `narrow` true in the `inv` record of the new
   investigation's `status.json`, as `/inv narrow` records it, and the
   brief holds `# The narrow path` after the understanding (and after the
   failure records when there are any). Without it, `start` is as today.
3. **The brief's narrow-path section.** `narrow_section` says how the
   investigation came to make a fix by the narrow path: split off, as
   today, or started by the owner's `/main narrow NAME`. The rest of the
   section (the Spec holds the fix as items of `## Narrow path`, Scope
   written with them done, the lane makes the rest of Scope and runs
   Verification after the items land, and the item form of `narrow_form`)
   is as today.
4. **The skill `main`.** `skills/main/SKILL.md` holds `narrow NAME [WORDS]`
   in its Commands table, running `investigate.py start --narrow`, and its
   "Only when the owner asks" and "Starting an investigation" sections say
   that `narrow` is started as `inv` is, only on the owner's word, with the
   same standard input. The skill's `description`, which lists what the
   owner may ask for in plain words, names starting a fix by the narrow
   path. `skills/main/scripts/script_ownership.json` holds the hash of the
   changed `skills/main/SKILL.md` as `reviewed_sha256`, its status staying
   `reviewed-clear`.
5. **`README.md`.** The investigations section says that `/main narrow
   NAME` starts an investigation whose Spec may hold `## Narrow path` with
   no `/inv narrow`. In the paragraph of the states, "which a Spec holds
   only after the owner's `/inv narrow`, or when the investigation was split
   off with `/inv split NEW`" names also an investigation started with
   `/main narrow`.

## Verification

- Test: From the lane's worktree, `scripts/main narrow NAME` runs
  `scripts/investigate.py start` with the arguments `scripts/main inv NAME`
  gives it and `--narrow` besides, `--model` and `--effort` included, and
  `scripts/main` with no WORD lists `narrow NAME [WORDS]` after
  `inv NAME [WORDS]`.
- Test: From the lane's worktree, `start` of `scripts/investigate.py` with
  `--narrow`, run in a scratch repository with `herdr_call` and the lookup
  of the main session replaced by stand-ins, makes an investigation whose
  `status.json` records `narrow` true and whose brief holds
  `# The narrow path` saying it was started by `/main narrow`; without
  `--narrow` it records `narrow` false and its brief holds no such section;
  the brief of a `spin-off` still says the investigation was split off.
- Test: From the lane's worktree, `form_breaks` of
  `scripts/investigation_states.py` names no break for a well-formed draft
  holding `## Narrow path` of an investigation started with `--narrow`, and
  names the break that `## Narrow path` stands without the owner's
  `/inv narrow` for the same draft of one started without it.
- Test: From the lane's worktree, `python3 scripts/non_grill_inventory.py`
  exits 0 with the changed `skills/main/SKILL.md`.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

- The `## Narrow path` section and its landing at the adoption
  (docs/specs/narrow-path.md), `/inv narrow` (docs/specs/inv-toolkit.md) and
  the split-off brief's narrow-path section (docs/specs/split-narrow.md) are
  on main.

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

- Landing a fix on main without an investigation, a Spec or an adoption.
- An adoption that opens no lane (d-ah-20261207-202043 stands).
- Removing `/inv narrow` or changing `/inv split NEW`.
- Refusing a Spec started by `/main narrow` that holds no narrow-path item.
- Any change to how narrow-path items land at the adoption.
