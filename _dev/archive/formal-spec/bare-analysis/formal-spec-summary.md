# formal-spec: bare check findings classified

22 findings, 2 runs. Per-finding records: `formal-spec-out.jsonl`.

## Counts

| kind | n |
| --- | --- |
| design_gap | 10 |
| outside_fact | 6 |
| inconsistency | 2 |
| spec_rules | 1 |
| scope | 1 |
| ordering | 1 |
| ambiguity | 1 |
| tree_fact | 0 |
| other | 0 |

| prevent | n |
| --- | --- |
| experiment | 8 |
| owner | 8 |
| write_once | 4 |
| model | 1 |
| none | 1 |
| tree_script | 0 |

Repeats: 1 (#19 of #10, crash realisation in model tests).

## Clearest examples by kind

- design_gap
  - formal-spec#7: how the lane obtains and verifies the pinned jar, and what the stage does without java, is undecided.
  - formal-spec#13: which agent family and model runs the model-test author is undecided.
- outside_fact
  - formal-spec#1: TLC writes `states/` beside the spec unless `-metadir` is given, breaking the "only *.tla and *.cfg" rule.
  - formal-spec#17: TLC can enumerate states from `TypeOK` only when each variable is first constrained as `x = e` or `x \in S`.
- inconsistency
  - formal-spec#2: item 9's list of open items omits the open items items 10 and 11 add.
  - formal-spec#14: the required `Ended` action cannot have the code-operation row items 2 and 3 demand.
- spec_rules
  - formal-spec#3: the new translation-check script has no path in Scope.
- scope
  - formal-spec#16: a per-file 60-second limit sets no overall budget as model-bearing Specs accumulate.
- ordering
  - formal-spec#20: nothing closes the "reviewer commit changed a model test" open item, so the lane can never finish.
- ambiguity
  - formal-spec#22: the Spec does not say which checkout receives `_dev/archive/formal-spec/bare-findings.md`.
- tree_fact, other: none.

## Ambiguity and inconsistency

- A definition stated in one item and extended in later items without updating it: item 9 enumerates open items exhaustively while items 10 and 11 add more (#2).
- A universal rule (every action of `Next` has a code row at an existing path) meeting a required construct that has no code counterpart (`Ended`) introduced in another item (#14).
- A path given without its location context, while a sibling path elsewhere names the checkout explicitly (#22): the same kind of fact stated in two forms.
- Two findings (#4, #6) were classed design_gap with ambiguity as `also`: "the correspondence" and "every abstract state within the bounds" are undefined terms, but settling them needs a design choice (a table format; reachable states or type domain), not only wording.
