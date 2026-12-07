# spec-drift

## Aim

The review of an investigation reads the adopted Specs it is given as what was
agreed, not as what the repository holds now, and still raises a Spec whose
work breaks an agreement that stands. In use this shows in the first ten
investigation reviews that read the new text: no finding says, with an adopted
Spec as its ground, that something is or is not in the repository now, and
where the work of the Spec under review breaks an agreement that stands without
saying so, a finding names that adopted Spec.

## Scope

The *review* is the one `scripts/investigate.py bare` runs, and its
instructions are the section "Investigation review" of
`harness/barecheck/reference/check.md`. The work rewrites the passages of that
section that items 1 and 2 replace, and names no other file for rewriting: no
other `.md` file outside `docs/specs/` and `_dev/` holds any of them or says in
other words how the review reads the adopted Specs or when a difference from
one is a finding. This changes what a review reads and judges, which a Non-goal
of `docs/specs/auto-adopt.md` keeps unchanged.

1. **What the adopted Specs are.** The item of that section on `adopted`
   reads, in place of its present text:

   > `adopted` holds the Specs adopted before this one. Each says what was
   > agreed when it was adopted. None says what the repository holds now: a
   > change that no Spec records may since have removed or changed what a
   > Spec's work made, so an adopted Spec is no ground for a finding that
   > something is or is not in the repository. Where two of them differ, the
   > one listed first holds, and the Spec under review is later than all of
   > them.

2. **When a difference is a finding.** In the sentence of that section that
   makes a break of an adopted Spec or a contradiction with a draft a finding,
   "the Spec under review breaks what an adopted Spec still says without saying
   that this changes, and when it and a draft contradict each other" reads "the
   work the Spec under review sets out breaks an agreement that an adopted Spec
   made and the order above among the adopted Specs leaves standing, and the
   Spec under review does not say that this changes, and when the Spec under
   review and a draft contradict each other". The rest of that sentence stays.
   In the sentence of that section that has the reviewer report these findings
   besides those of the checklist, "these two contradictions" reads "the two
   kinds of finding above".

## Verification

- Test: Started from the lane's worktree, the lane's code builds for real,
  without calling a reviewer, each kind of prompt for a review that the code of
  the latest main commit the lane's branch holds builds, from the same Spec
  under review and the same adopted and draft Specs as main's code is given. In
  the part of each that comes from `check.md`, the item on `adopted` is the
  quoted text of Scope item 1 and the two sentences Scope item 2 changes read
  as it says; apart from those changes each is the prompt main's code builds
  from the same Specs.

## Preconditions

- The work of `docs/specs/bare-specs.md` has landed on main.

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

- Beyond what item 1's text says, the review is not told how to treat an
  adopted Spec's Non-goals, Execution notes or Preconditions, a Spec under
  review that only relies on something an adopted Spec removed or leaves
  unnamed a file that only an adopted Spec says describes what it replaces, or
  a Spec amended after its adoption began.
- Nothing checks, after the landing, whether the review reads the adopted
  Specs as the Aim says.

## Follow-ups

- t-ah-bfd4a2276f55aa63efcf827cde49fe27: The prompt the review of an
  investigation is given, `check.md`, `checklist.md` and the Spec writing
  rules, is reviewed so that its findings are fewer and to the point.

## Execution notes

- Edited only `harness/barecheck/reference/check.md`, section "Investigation
  review": the `adopted` item now reads Scope item 1's text, the finding
  sentence reads Scope item 2's replacement, and the sentence naming the
  reviewer's extra findings reads "the two kinds of finding above".
- Built, without calling a reviewer, the prompt from
  `investigation_prompt` in `harness/barecheck/scripts/bare.py` for the lane's
  code and for main's code (main commit 67952df3a, the latest the branch holds),
  from the same Spec under review, the same `adopted` and `drafts` lists and the
  Spec writing rules. `diff` of the two shows exactly three hunks: the `adopted`
  item, the finding sentence and "these two contradictions"; the checklist, the
  rules, the lists and the numbered Spec are identical. `harness/barecheck`
  tests pass (55).
- No other `.md` or `.py` file outside `docs/specs/` and `_dev/` holds the
  replaced passages. No premise was contradicted, so no failure record is filed.
