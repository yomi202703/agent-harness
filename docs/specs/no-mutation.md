# no-mutation

## Aim

The Spec template no longer asks for mutation testing, so a new
investigation's Spec does not start with a mutation `Test:` item.

## Scope

The owner's words:

- 2026-12-11, in investigation test-kinds, of mutation testing:
  「mutationtestingって本当に必要な時だけやりたい、みたいな感じかなぁ。　これ、verificationに追記で書いておくべき、かもね。たとえば業務系の失敗が許されないものとか」;
  then 「ok」 to the template line that test-kinds item 5 added.
- 2026-12-12, in lane 1cdbac68-1 (remain-skill), after its two mutation
  tests took about eight and a half minutes a run:
  「あまりにも時間がかかりすぎているこれはテストをもう削って良いと思います」
  (round 7, 755097c5d, which removed that Spec's mutation item).
- 2026-12-13: 「あとmutationtestingに関しては記載消すべきだな。あれ重すぎる」
  (the mutation testing text should be removed; it is far too heavy). Asked
  whether to record it and fix it in a small investigation, or also tell
  running investigations meanwhile: 「1」 (record it, fix it in an
  investigation only).
- 2026-12-13, after a mutation run had taken down the machine's apps:
  「ほほほ。。。mutationtest結構諸刃の剣だな」 (mutation testing is quite a
  double-edged sword).
- 2026-12-13, asked whether the four open lanes of M6 should be told to
  drop their mutation items, load-line's among them: 「3」 (nothing is done,
  as with 「1」 above).
- 2026-12-13, asked whether the template should instead say mutation
  testing is done only when the owner asks: 「1」 (the item is removed and
  nothing is written in its place).
- 2026-12-13, shown the bare check's two findings (M2 missed two readers of
  the template; removing the item lets a draft that still holds it word for
  word be adopted, as the drafts of no-failure and land_records do) and
  offered to fix M2 and to keep the removed item among the lines
  `spec_form_breaks` refuses: 「ok」.

What is there today:

Measured on 2026-12-13 on agent-harness main at dbcc733bc.

- M1: `scripts/investigation-spec.md` holds three `Test:` items under
  Verification; the third is "Test: Mutation testing where a wrong result
  would not be tolerated: the code the work changes is altered on purpose,
  one small change at a time, and the item says which alterations no test
  noticed. Only the fast tests that reach the changed code run, one run at a
  time, never a test that drives a browser." It came with test-kinds item 5
  (lane b236f31d-1, adopted as d-ah-20261211-200130).
- M2: three places read the template, each through `SPEC_TEMPLATE` of
  `scripts/investigate.py`. `launch` in `scripts/investigate.py` (line 381)
  and `record_investigator` in `harness/supervisor/hosted.py` (line 368)
  write a new investigation's draft as the template with `{name}` replaced;
  `scripts/investigate.py` line 74 takes only its Constraints section.
  `unchanged_template_items` in `scripts/todo_v3.py` (line 199) reads its
  Verification items, and `spec_form_breaks` (line 343) reports each
  Verification item of a Spec that is one of them word for word, whitespace
  aside, as "a line of the template, to be rewritten for the work or
  removed". An item with lines of its own below it is not word for word.
- M2a: `spec_form_breaks` runs when a new Spec is admitted
  (`scripts/todo_v3.py` line 2175), at `/inv adopt`
  (`scripts/investigation_states.py` line 75), and at a lane's amend of its
  Spec, there only when the Spec before the amend has no break
  (`harness/farm/lane_agent.py` line 115). So today no Spec is adopted
  while it holds the template's mutation item word for word.
- M2b: none of the four open lanes' Specs of M6 holds the mutation item
  word for word as a Verification item (herdr-socket's has lines below it,
  the other three are reworded); `docs/specs/test-kinds.md` holds it in a
  fenced block under Scope, not under Verification.
- M3: `tests/test_test_kinds.py::test_the_spec_template_and_the_worker_brief_hold_the_agreed_lines`
  asserts that the template's Verification holds exactly three `Test:`
  items and that the third is the mutation line word for word
  (`MUTATION_LINE`, lines 388 to 403). `tests/EVIDENCE.jsonl` line 338 names
  that test with ground `contract`. `scripts/check_test_evidence.py` asks a
  line only of a test added since its base, so changing this test's body
  needs none, and renaming it would.
- M4: no skill, `WRITER_PREFACE`, `AGENTS.md` or other live text in the tree
  names mutation testing as a kind of check; the other hits for "mutation"
  are `scripts/mutation_guard.py` and its importers (an unrelated meaning:
  writes to state), records under `docs/`, and `_dev/archive/`.
- M5: a mutation run took down the machine's apps on 2026-12-13
  (f-ah-20261213-175326): investigation test-leftover's lane test
  `test_mutation.py`, in a throwaway clone, turned `any` into `all` in code
  that chooses which processes to stop, and each pytest run in the clone
  swept the machine's real process table through it; from 17:38:44 the
  owner's AeroSpace, Tailscale, Codex, Raycast, Okta, Google Drive,
  SketchyBar, ActivityWatch and WezTerm received SIGTERM, and the
  Supervisor, every lane round and nearly every agent session ended with
  them. That lane test is no longer under
  `_dev/explore/test-leftover/lane-tests/`.
- M6: the Specs of four open lanes hold a mutation `Test:` item:
  `docs/specs/herdr-socket.md` (2b1465bc-1), `docs/specs/lane-load.md`
  (870d1083-1), `docs/specs/load-line.md` (40c6dba7-1, "Mutation testing of
  the stop") and `docs/specs/session-follow.md` (16acfe37-1). The drafts of
  investigations land_records and no-failure, both discussing, hold the
  template's mutation item.

Items:

1. Template. The mutation `Test:` item of M1 is removed from
   `scripts/investigation-spec.md`; its other lines stay as they are.
2. Test. The test of M3 keeps its name and asserts that the template's
   Verification holds exactly two `Test:` items, the end-to-end item and the
   property item, and no line naming mutation testing; its assertion on
   `WRITER_PREFACE` stays. `MUTATION_LINE` is removed.
3. Removed line. The mutation item of M1 is kept, word for word, among the
   items `spec_form_breaks` refuses: a Verification item of a Spec that is
   that item word for word, whitespace aside, is reported, the report
   naming it as a line the template no longer holds, to be rewritten for
   the work or removed. A template item left unchanged is reported as
   today.

## Verification

- Test: End to end where it can be: the work is started from where it is
  started in use and runs for real as far as can be undone, and the item
  says what is seen.
  - `launch` of `scripts/investigate.py`, run in a repository made by the
    test, writes a draft whose Verification holds the end-to-end item and
    the property item and no line naming mutation testing.
  - Item 3. `todo_v3.py admit` of a new Spec, in a repository made by the
    test, is refused when its Verification holds the mutation item of M1
    word for word, the refusal naming it as a line the template no longer
    holds, and admits the same Spec with that item removed.
- Test: A property where one can be stated: a rule that holds for every
  input of a kind, checked over many reproducibly generated inputs, with a
  result that depends neither on chance nor on how fast the test runs.
  - None is stated: the work is the removal of one fixed item.
- Test: Item 3. `spec_form_breaks` reports the mutation item of M1 under
  Verification word for word and with its whitespace changed, and reports
  nothing for it with a line of its own below it, for it inside a fenced
  block under Scope, or for each of the four Specs of M6 as main holds
  them.
- Test: Item 2. The test of M3 passes on the changed template and fails on
  the template at dbcc733bc.

## Preconditions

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

- Investigations running now are not told of this change, and the Specs of
  the open lanes of M6 keep their mutation items (owner, 2026-12-13: 「1」,
  then 「3」).
- Nothing takes the removed item's place in the template: no line saying
  when mutation testing is or is not done (owner, 2026-12-13: 「1」).
- Adopted Specs and their records under `docs/` are not rewritten,
  test-kinds' among them; `tests/EVIDENCE.jsonl` line 338 stays.
- `scripts/mutation_guard.py` and its importers, whose "mutation" means a
  write to state.

## Execution notes

2026-12-13, attempt 062f9978f0f84eafb8366c96ae495e91.

- Items 1 to 3 are done. The removed item is `REMOVED_TEMPLATE_ITEMS` in
  `scripts/todo_v3.py`; `unchanged_template_items` reads it beside the
  template. Item 3 has one new guard in `tests/test_spec_headings.py`.
- Seen end to end in a repository made for the run: `launch` wrote a draft
  holding the end-to-end and property items and no line naming mutation
  (`herdr_call` and `bind_session` were replaced, so no agent was started).
  `todo_v3.py admit` in a lane worktree refused the Spec holding the item,
  as "a line the template no longer holds", and admitted it with the item
  removed.
- The test of item 2 failed on the unchanged template (the same blob as at
  dbcc733bc, 3 items) and passes on the changed one.
- `spec_form_breaks` reported the item word for word, respaced and
  rewrapped, and nothing with a line below it or fenced under Scope.
- For the four Specs of M6 as main holds them (at 4f7bfb2ed),
  `spec_form_breaks` reports nothing for the mutation item, as the third
  `Test:` item of Verification asks. It does report their
  `## Execution notes` headings (session-follow also a `###` heading under
  it), as it does for any Spec holding Execution notes, this one included;
  with Execution notes taken off it reports nothing for all four.
- Review, attempt 7babb00839f64725b621f5abb9868649: the probes above and
  the test of item 2 against the template at dbcc733bc were rerun with the
  same results; `todo_v3.py acceptance` for the row passed (523 tests).
- `ruff check`, `check_test_evidence.py` and 55 tests in six files passed
  (`test_spec_headings`, `test_test_kinds`, `test_inv_toolkit`,
  `test_row_rewrite`, `test_review_rethink`, `test_link_while_starting`).
- Review, attempt 2ae6e8ecfea3400c9e65023619c2453b: main at b794d0492 was
  merged (both added lines of `tests/EVIDENCE.jsonl` kept). On the merge,
  the four lane tests (14 cases) passed, as did the gate's `ruff check`,
  `check_test_evidence.py` and `todo_v3.py acceptance` for the row
  (979 passed, 2 skipped).
