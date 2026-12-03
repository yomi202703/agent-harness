# multi-spec: bare check findings classified

65 findings, 11 runs. Per-finding records: `multi-spec-out.jsonl`.

## Counts by kind

| kind | count |
| --- | --- |
| design_gap | 18 |
| ordering | 11 |
| tree_fact | 10 |
| inconsistency | 9 |
| spec_rules | 8 |
| ambiguity | 6 |
| scope | 2 |
| outside_fact | 1 |
| other | 0 |

## Counts by prevent

| prevent | count |
| --- | --- |
| model | 16 |
| write_once | 15 |
| tree_script | 15 |
| none | 11 |
| owner | 4 |
| experiment | 4 |

## Repeats

11 findings repeat an earlier one: #10 (of #1), #22 (of #17), #30 (of #20),
#34 (of #32), #37 (of #33), #42 (of #40), #50 (of #49), #51 (of #13),
#56 (of #44), #61 (of #25), #62 (of #28).

## Clearest examples per kind

- inconsistency
  - #41: Scope refuses a second adoption only while a lane is held; Non-goals exclude any second adoption.
  - #49: the preamble says an investigation with no added Spec behaves as today, but items 1 and 4 change that case.
- ambiguity
  - #59: "(item 2)" and "(item 4)" mean farm-rebuild's items but read as this Spec's own.
  - #24: "the selected main" is used for commands that run before any adoption has selected one.
- tree_fact
  - #14: do existing tools treat an `investigate/` branch or `investigate-` worktree as an investigation?
  - #39: the idea row's id suffix (claimed at start) can equal a new row's suffix (claimed at adoption), so lane names can collide.
- outside_fact
  - #38: git creates the `-b` branch before checking the worktree path, which leaves a stray branch behind. (This is the only finding of this kind.)
- ordering
  - #20: branches are created and Specs moved before `admit`, so a refused admission leaves a stuck state.
  - #64: two concurrent adoptions' `contract` steps can pick the same lane name before either records it.
- design_gap
  - #11: the remove-and-add remedy for a refused number throws away the written Spec.
  - #43: join work that needs two or more siblings has no place, because an `after` row waits for one row only.
- scope
  - #54: should the first real multi-Spec adoption be a Follow-up?
  - #57: old-form requests exist now, so checking them can be done now and need not wait for a Follow-up.
- spec_rules
  - #18: a Non-goals item prescribes ESCALATION behaviour instead of only excluding something.
  - #58: one Follow-ups item bundles two separate pieces of work.

## What caused the ambiguity and inconsistency findings

- The same fact stated in two sections that drifted apart: #1/#10 (farm-rebuild landed: Scope opening vs Preconditions), #41 (re-adoption: Scope vs Non-goals), #22 (Next-step Spec: item 4 vs Non-goal).
- A summary sentence at the top of Scope that over-claims what the items below it say: #49, and #50 after the preamble was narrowed but was still incomplete.
- One condition written separately at each place that tests it: #12 (free-N numbering vs `adopt.py check`), #55 (`start` checks the path, `check` checks the worktree).
- A stated consequence left unchecked against a mechanism: #3 (branching at investigate/NAME's merge vs "each PR carries only its own Spec").
- A term borrowed from another step's context without a definition: #24 ("the selected main").
- A bare citation that does not name the document it points to: #59.
- No marker for whether something already exists or must be built: #23 (row_material.py, land_records.py).
- An unstated referent or status: #7 (whose Follow-ups), #62 (whether the rule is `SPEC_RULES` text or an expected outcome), #6 ("holds its own Non-goals and Follow-ups" reads as mandatory headings).
