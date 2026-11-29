# Clear the checks that fail on main

## Scope

- `scripts/check_superseded_citations.py` treats every file under
  `docs/specs/` as history, as it treats `docs/decisions/`. The two narrower
  Spec exclusions go: the Specs that terminal rows name, and a Spec whose
  SHA-256 a decision unit records (`pinned_digests` and the Spec half of
  `terminal_rows`). Their docstring entries are replaced by one for
  `docs/specs/`. Row state records stay judged as they are now. On main
  a1419d919, `pinned_digests` and `terminal_rows` have no caller outside
  this file, and no kept test exercises the Spec exclusions. On main
  a1419d919, the only Spec the check still judged was `docs/specs/todo-v3.md`,
  out of 178 tracked. Every other Spec is already history to the check,
  either because a terminal row names it or because its bytes match the
  SHA-256 its adoption unit records. That includes a Spec whose row has not
  run yet. `docs/specs/todo-v3.md` is named by no row on main, and its
  bytes match no digest a unit records (it has 56 commits of edits), so no
  lane builds from it. On main, no Spec a lane builds from loses a check it
  has today. In a lane's worktree, a Spec whose Execution notes changed its
  bytes was judged until now while its row was not terminal, and that check
  goes too, with the rest of `docs/specs/`. A draft under investigation is not judged today either. The check
  reads only tracked files (`git ls-files`), and a draft stays untracked in
  its investigation's worktree until `todo_v3.py admit` commits it together
  with the adoption unit that records its digest. `docs/specs/todo-v3.md`
  is not edited.
- What d-ah-20261129-121946 removes is removed, and nothing takes its place:
  - In `scripts/investigate.py` `PROHIBITIONS`, the sentences "Put in the
    Spec only what the owner's words, a source you read or existing
    behaviour leads to." and "Write into it no behaviour that these do not
    lead to: no unrequested exception handling, retries, fallbacks,
    automatic recovery or input limits, and no failure hidden
    (d-ah-20261018-042132)." go. The rest of `PROHIBITIONS` stays.
  - In `scripts/todo_v3.py`, `NO_UNASKED_BEHAVIOUR` and the comment above it
    go, and `worker_brief` no longer adds it to the worker brief.
  - In `harness/workers/scripts/outside_check.py` `prompt`, the "code to
    spec" and "code to generality" directions go, along with "Do not report
    a missing handler for a rare case the Spec does not name.". The count of
    directions the prompt names follows.
  - In `skills/barecheck/reference/check.md` (implementation checking), the
    `over-built` kind goes, along with "A rare case, input or failure the
    authority does not name is not a defect when left unhandled.".
    `design-gap` is no longer narrowed to a case the ordinary path always
    reaches. The count of kinds the text names follows. `over-built` leaves
    `KINDS` in `skills/barecheck/scripts/bare.py`, and the answer schema
    `bare.py` builds from `KINDS` follows it.
  The decision's confirmation then holds: `grep -c -E
  "NO_UNASKED_BEHAVIOUR|over-built|code to generality|always reaches"
  scripts/todo_v3.py harness/workers/scripts/outside_check.py
  skills/barecheck/reference/check.md skills/barecheck/scripts/bare.py`
  prints a count of 0 for every file (`<file>:0`, and grep exits 1 when
  nothing matches). On main a1419d919, nothing else in the tree outside
  `docs/` and `_dev/` refers to `NO_UNASKED_BEHAVIOUR`, `over-built` or the
  count of `outside_check.py` directions, kept tests included. Nothing
  there asserts the removed sentences, the "code to spec" and "code to
  generality" directions, or the "always reaches" narrowing either. Only
  the files named above and closed lanes' contracts under `contracts/` hold
  them. Those contracts are TOML files of closed lanes, history to the
  citation check, and they are not edited. On the same
  main, the citations of d-ah-20261018-042132 without its successor outside
  `docs/specs/` are `scripts/investigate.py` line 74 and
  `scripts/todo_v3.py` line 73, both in the text removed here.
- `scripts/new_decision.py relation` refuses a relation whose subject or
  object names no unit in the tree it writes the relation into. That tree is
  the worktree `todo_v3.record_checkout` gives, at the main checkout's HEAD,
  or a lane's own worktree, where a unit file the lane wrote under `units/`
  counts whether or not it is staged or committed. That is how
  `check_decision_records.py` reads that tree: `validate_tree` resolves
  endpoints against the unit files present in the directory. Only its
  rewrite check (`_staged_rewrites`) reads the staged diff. The refusal
  resolves the new relation's own subject and object against the set of unit
  ids `validate_tree` builds from `units/`. That set is taken out of
  `check_decision_records.py` and shared, not copied, so the two refuse the
  same relations. The refusal does not run the whole-tree validation, so an
  unrelated record error elsewhere in the tree refuses no relation. In a
  lane, a unit file left uncommitted is already caught by the lane's rule
  that a record written in the lane is committed with its work
  (`todo_v3.py` `record_filing_rule`), since the round then reports the
  worktree not clean. A unit whose own landing was refused is not in that tree, so a
  relation naming it is refused. `record_checkout` adds a fresh detached
  worktree at the main checkout's HEAD for each filing and removes it
  afterwards, and a refused landing leaves its record only on its
  `records/` branch, so that tree does not hold it. In a lane's worktree, a
  unit that reached main after the lane branched is not in the tree either,
  and the relation is refused, as `check_decision_records.py` would refuse
  it in that tree. A unit filed just before from the main checkout, whose
  landing returned `landed: true` without `main_not_followed`, is in the
  tree. `land_records.land` merges the PR (`merge_branch`) and then
  fast-forwards the main checkout (`integrate.follow_remote`) before it
  returns `landed: true`, so the next filing's worktree starts from the new
  main. Two cases leave the unit out, and the relation is refused. One is a
  landing that returned `landed: false`, which leaves the unit unmerged. The
  other is `landed: true` with `main_not_followed`, where the main checkout
  did not reach the new main. The refusal resolves against that local tree
  and fetches nothing, so a unit the owner merged on the remote that the
  main checkout has not followed is refused too. The message names the end,
  and the filer files again once the main checkout has followed. The
  refusal comes before an id is taken and
  before anything is written, committed or landed, and names the end that
  does not resolve (f-ah-20261129-143650, f-ah-20261129-174551). The
  `new_decision.py` `validate()` docstring sentence saying a live validator run after the
  write settles endpoint resolution is removed. `check_decision_records.py`
  keeps its endpoint check unchanged. On main a1419d919, the one kept test
  that writes a relation through the command
  (`tests/test_decisions_json.py::test_new_relation_carries_description_and_supersedes_extent`)
  writes both its ends as unit files first, so the refusal leaves it
  passing.
- `harness/global/reference/governance-decisions.md` is rewritten where it
  describes writing a relation with `new_decision.py`: the paragraph on
  allocating from the clock, and Writing a relation. It gains the endpoint
  refusal. No other `.md` outside `docs/decisions/`, `docs/specs/` and
  `_dev/` describes the relation write. None describes the Spec exclusions
  of `check_superseded_citations.py`. None but
  `skills/barecheck/reference/check.md`, rewritten above, describes the rule
  removed above. Searched on main a1419d919.

- With this work applied to main eedd8f0ad, which holds the Preconditions,
  `python3 scripts/check_decision_records.py` and
  `python3 scripts/check_superseded_citations.py` pass. That was confirmed on
  a detached copy of eedd8f0ad with `docs/specs/` treated as history and the
  two citations removed: both printed their OK line and exited 0. The pass
  is promised for the failures named in this Spec. A red check that reaches
  main later is outside it (Non-goals).

## Preconditions

- d-ah-20261129-121946 is on main, on a1419d919 and earlier. Its choice names what goes from
  `scripts/investigate.py`, `scripts/todo_v3.py`,
  `harness/workers/scripts/outside_check.py` and
  `skills/barecheck/reference/check.md`, and its confirmation is the grep
  named in Scope.
- `docs/decisions/relations/r-ah-20261129-143327.json`, whose subject
  d-ah-20261129-143325 names no unit, is removed from main. Relation
  r-ah-20261129-143624 records the same edge under d-ah-20261129-143551, the
  unit that was written. The owner chose this deletion on 2026-11-29 as an
  exception to append-only, because the relation's subject was never
  written as a unit. It landed in PR #510 (merge 414893562) together with
  the merge below. That PR was landed by the investigate agent's mistaken
  simulation (f-ah-20261129-194836), not by the owner's merge, and the owner
  accepted it on 2026-11-29. On main eedd8f0ad,
  `python3 scripts/check_decision_records.py` passes.
- Row t-ah-20261129-173103 has been merged by `todo_v3.py merge` into idea
  row t-ah-20261129-194745 (PR #510). The investigate agent wrote its
  summary line, "The farm simulator decision d-ah-20260805-015 is superseded
  by d-ah-20261109-140655.", and the old row is dropped. Its state record
  `docs/rows/20261129-173106.json` is history to
  `scripts/check_superseded_citations.py`, and the new row's records name
  the successor (f-ah-20261129-174645).

## Follow-ups

- Keep a `supersedes` relation filed outside a lane from turning main's
  `check_superseded_citations.py` red while live files outside
  `docs/specs/` still cite its object without the successor, as
  r-ah-20261129-122021 did (f-ah-20261129-150309).
- Keep a row record that `todo_v3.py idea` or `merge` lands on main from
  turning `check_superseded_citations.py` red by citing a superseded unit,
  as row t-ah-20261129-173103 did (f-ah-20261129-174645).
- Make a committed deletion or rewrite of a decision unit or relation
  already on main fail the common check. Today `check_records.py` does not
  cover `docs/decisions/`, and `check_decision_records.py`'s rewrite check
  reads only staged changes (f-ah-20261129-174619).

## Non-goals

- The lanes stopped on these red checks, among them 043124-1
  (prepared-repos), are not resumed, re-run or judged by this work. The
  owner, 2026-11-29: 「判断を返さなくていいんじゃない？止めたままで」.
- `docs/specs/todo-v3.md`, which also holds the removed rule's text, is not
  edited.
- The lane does not touch `docs/decisions/`. The removal of
  r-ah-20261129-143327 is the owner's (Preconditions).
- A red check that reaches main after eedd8f0ad is not cleared by this
  work. Neither is a citation of a superseded unit other than the ones
  named here.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Execution notes

- `check_superseded_citations.py`: `docs/specs/` joins `EXCLUDED_PREFIXES`; `terminal_rows`, `pinned_digests`, `DIGEST_RE` and the digest branch are gone, replaced by `row_history` (state records only).
- Removed the d-ah-20261129-121946 text from `investigate.py`, `todo_v3.py` (`NO_UNASKED_BEHAVIOUR`), `outside_check.py` (now "both directions"), `check.md` (three kinds) and `bare.py` `KINDS`; the confirmation grep prints 0 for all four files.
- `new_decision.py`: `refuse_unresolved_ends` runs at the start of `allocate` for a relation, before any id claim; it resolves ends with `check_decision_records.resolvable_unit_ids`, which `validate_tree` now also uses (plus `load_unit_records`).
- `governance-decisions.md`: id-allocation paragraph and Writing a relation describe the refusal.
- `python3 scripts/check.py`: 34/34 passed, including both named checks.
- Review: `todo_v3.record_filing_rule` and `_common.SPEC_SCOPE_RULE`, which said the command does not check a relation's endpoints, now say it refuses one naming no unit in the tree.
