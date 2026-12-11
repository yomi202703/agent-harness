# {name}

## Aim

## Scope

## Verification

- Test: End to end where it can be: the work is started from where it is
  started in use and runs for real as far as can be undone, and the item
  says what is seen.
- Test: A property where one can be stated: a rule that holds for every
  input of a kind, checked over many reproducibly generated inputs, with a
  result that depends neither on chance nor on how fast the test runs.
- Test: Mutation testing where a wrong result would not be tolerated:
  the code the work changes is altered on purpose, one small change at a
  time, and the item says which alterations no test noticed. Only the
  fast tests that reach the changed code run, one run at a time, never a
  test that drives a browser.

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

## Non-goals

## Follow-ups
