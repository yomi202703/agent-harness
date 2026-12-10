# verify-kinds

## Aim

An investigate agent that writes a Spec's `## Verification` is led towards
end-to-end checks and property-based checks without being bound to them: the
Spec template opens the section with two items that point that way, which the
agent rewrites for its work or removes. The aim is reached when every new
draft holds the two items, and no Spec is adopted or admitted while one of
them stands in it unchanged, and when the Python environment that this
repository's checks, kept tests and lane tests run in holds Hypothesis.

## Scope

The *template items* are the two items of `## Verification` in the template
`scripts/investigation-spec.md`, as item 1 gives them. An item stands
*unchanged* when its kind and its text are those of a template item once each
run of whitespace in both, line breaks and indentation included, is read as
one space.

1. **The template opens `## Verification` with two items.** Under the heading
   `## Verification` of `scripts/investigation-spec.md` stand these two items,
   in this order, and nothing else of the template changes:

   ```
   - Test: End to end where it can be: the work is started from where it is
     started in use and runs for real as far as can be undone, and the item
     says what is seen.
   - Test: A property where one can be stated: a rule that holds for every
     input of a kind, checked over many reproducibly generated inputs, with a
     result that depends neither on chance nor on how fast the test runs.
   ```

   A draft made after this work lands, by `scripts/investigate.py` from the
   template as today, therefore holds them.
2. **A template item left unchanged breaks the form.** `spec_form_breaks` of
   `scripts/todo_v3.py` reports each item of `## Verification` that stands
   unchanged, with its line, and says that it is a line of the template to be
   rewritten for the work or removed. It reads the template items from the
   template file, so the two texts are defined once. Every caller of
   `spec_form_breaks` goes on calling it, so the adoption the owner starts with
   `/inv adopt` is held with this break, the admission refuses the Spec, and
   an amendment that brings a template item back unchanged is refused.
3. **Drafts made before the work lands.** A draft made from the earlier
   template holds no template item, so nothing of this work touches it, and
   an admitted Spec is not checked again.
4. **Hypothesis is in the environment.** `harness/requirements.txt` pins
   `hypothesis` with `==` at its latest release on PyPI when the lane does the
   work, and pins with `==` each package that release needs and the file does
   not hold yet. Its opening comment names `hypothesis` among the direct
   packages. The environment that `harness/agent_host/environment.py` makes
   from the file, in which the kept tests and the lane tests of an
   agent-harness lane run, therefore holds it. `.gitignore` gains the line
   `.hypothesis/`, so that the directory Hypothesis makes, where it is run, to
   keep the inputs it has tried leaves a worktree clean to git.

## Verification

- Test: End to end: a new investigation started with `scripts/investigate.py`
  as an investigation is started in use makes a draft whose `## Verification`
  holds the two items of Scope item 1, in their order, with their text.
- Test: End to end: the owner's `/inv adopt`, run as `scripts/inv NAME tool
  adopt` on a draft whose `## Verification` holds one template item unchanged
  beside an item of the work's own, is held in discussing with a break that
  names the line of that item and says to rewrite or remove it; with that item
  removed, the break of item 2 is no longer among what holds it.
- Test: A property, checked over many reproducibly generated Spec texts, with
  a result that depends neither on chance nor on how fast the test runs:
  an item whose text is a template item's with its whitespace changed in any
  way, line breaks, indentation and runs of spaces included, gives the break of
  Scope item 2; an item whose text differs from each template item's in at
  least one character that is not whitespace, or whose kind differs, gives no
  such break.

- Test: End to end: the Python that `harness/agent_host/environment.py`,
  run as a command in the lane's worktree, makes and prints imports
  `hypothesis` at the version `harness/requirements.txt` pins, and a lane test
  of an agent-harness lane, run by `harness/workers/scripts/lane_tests.py` as
  it runs one, imports it too; a lane test that runs a Hypothesis test with its
  default example database from the worktree passes, the worktree being clean
  after it.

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

- No Spec is required to hold an end-to-end or a property-based item; an
  agent may remove both template items.
- `VERIFICATION_HOLDS` of `scripts/todo_v3.py`, the request for lane tests in
  `harness/farm/kept.py` and the investigate agent's start brief do not change.
- No script judges whether an item the agent wrote in place of a template item
  is end to end or a property.
- No kept test is rewritten to use Hypothesis.

## Follow-ups

## Execution notes

- Items 1, 2: the two items are in `scripts/investigation-spec.md`. `unchanged_template_items` in `scripts/todo_v3.py` reads them from that file (path taken from `SPEC_TEMPLATE` of `scripts/investigate.py`), and `spec_form_breaks` reports each unchanged one with its first line and line number. No caller changed.
- Item 4: `hypothesis==6.170.40`, the latest release on PyPI on 2026-12-10; the one package it needs that the file lacked is `sortedcontainers==2.4.0`. `.gitignore` holds `.hypothesis/`.
- Checked at ab9352c22 or the same code before its commit: `scripts/check.py` 59/59; the environment's Python imports 6.170.40; `lane_tests.run` in a disposable clone ran an import test and a test writing the default example database, both passing with the clone clean after.
- Checked with disposable tests: `investigate.py start` writes the two items; `investigate.py tool adopt` is held in discussing naming the item's line, and is not held once the template items are gone (herdr spawn and delivery, the Supervisor's socket and the adoption hand-over were stood in for, so no live agent or Supervisor was used); a derandomized Hypothesis property over 400 inputs for each direction of the third Verification item; an amendment bringing the items back is refused.
- No kept test added. No premise of the Spec turned out wrong.
