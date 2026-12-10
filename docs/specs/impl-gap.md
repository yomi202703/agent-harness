# impl-gap

## Aim

The check that the owner's `/inv discussed` prints to an investigate agent
also asks whether the Spec differs from the implementation as it stands now.
The separate review that read only Specs and the web is gone
(`docs/specs/review-rethink.md`); the agent that makes the check reads the
repository, so the check asks what only that agent can answer.

It is reached when `/inv discussed` prints a check that holds the question
Current beside Conflict and Outside.

## Scope

1. **The question Current.** `check_text` in `scripts/investigation_tools.py`
   holds, under Questions, after Conflict and before Outside (N1):

   > - Current: Does what the Spec says or takes as given about the
   >   implementation differ from the implementation as it stands now?

2. **The rest of the check stays** as `docs/specs/review-rethink.md` item 2
   has it.
3. **The texts.** The docstring of `check_text` names this Spec beside
   `docs/specs/review-rethink.md` item 2 (N1).
4. **The decision.** A decision unit records that the investigate agent's
   check asks whether the Spec differs from the implementation as it stands
   now, with its relations to `d-ah-20261205-171729` (the review did not
   judge what the repository holds now) and `d-ah-20261208-031025` (two
   questions). This unit, a record, is the lane's work.

## Verification

- Test: `/inv discussed` prints a check whose Questions are Conflict,
  Current and Outside in that order, Current reading as item 1 quotes it;
  the rest of the text is as it was, and the investigation's state and
  records are unchanged. `test_discussed_prints_the_check_naming_the_spec_and_changes_nothing`
  of `tests/test_review_rethink.py` holds this (N1).
- Test: a decision unit records item 4 with its two relations.

## Preconditions

- The owner, 2026-12-10, in the main session:
  「あとあれだな。今findingで2つしか聞いていないが、現在の実装と乖離はないか？も質問に足したいね」.
- The owner, 2026-12-10, in this investigation:
  「reviewはinvestigate自身になったからこそのやるべき交信ですね。」 (the aim);
  「1a だがまあopenな質問でも問題ないと思っている」 (item 1, the gaps of the
  Spec under check alone, asked as an open question); 「narrowでよい」 and
  `/inv narrow` (`## Narrow path`).
- `d-ah-20261205-171729` left what the repository holds now to the lanes and
  their tests, because the separate review then read only Specs and the web.
  Since `docs/specs/review-rethink.md` the check is made by the investigate
  agent itself, which reads the repository.

## Narrow path

### N1

- change: `check_text` of `scripts/investigation_tools.py` holds the question
  Current of item 1 between Conflict and Outside, and its docstring names
  this Spec; `test_discussed_prints_the_check_naming_the_spec_and_changes_nothing`
  of `tests/test_review_rethink.py` asserts that the Questions are Conflict,
  Current and Outside in that order and that Current reads as item 1 quotes
  it.
- reason: it adds one sentence to a text that an agent reads and one
  assertion to the test that already guards that text; nothing else reads
  the text, and the common check runs the test.
- script: _dev/explore/impl-gap/n1.py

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

- The check does not ask whether an adopted Spec still matches the
  repository; a gap between an adopted Spec and main that the Spec under
  check does not rest on is not a finding.
- The check does not tell the agent of the item of
  `scripts/investigation-lane-constraints.md` on what `scripts/setup_repo.py`
  sets up, which the draft does not hold; a finding of Current on such a
  difference only reaches the owner and holds no adoption back. The owner,
  2026-12-10: 「a」.

## Follow-ups

## Execution notes

- Items 1 to 3 were already on main when the lane opened, landed as N1
  (commit feea3f3c7, PR #986). The lane changed no code or test.
- Item 4: `d-ah-20261210-154116`, which supersedes in part
  `d-ah-20261205-171729` and `d-ah-20261208-031025`.
