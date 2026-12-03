# settled: bare check findings classified

40 findings, 7 runs. Per-finding records: `settled-out.jsonl`.

## Counts

| kind | n |
| --- | --- |
| design_gap | 11 |
| ordering | 8 |
| tree_fact | 6 |
| inconsistency | 5 |
| spec_rules | 5 |
| ambiguity | 3 |
| scope | 2 |
| outside_fact | 0 |
| other | 0 |

| prevent | n |
| --- | --- |
| owner | 13 |
| model | 8 |
| write_once | 8 |
| tree_script | 7 |
| none | 4 |
| experiment | 0 |

Repeats: 5 (#22 of #20, #29 of #16, #31 of #17, #35 of #6, #38 of #18).

## Clearest examples by kind

- design_gap
  - settled#15: if the owner leaves every finding as it is, no edit follows, so the exclusions never reach the adopted Spec.
  - settled#40: findings left as they are that are not exclusions (conflicts, rule violations) have no defined record.
- ordering
  - settled#7: `settled` reads, compares and writes `status.json` with no stated lock, a check-then-act race with `checking`.
  - settled#33: `bare_running` stays true after the `[review]` message is delivered, so the agent waits for a message that never comes again.
- tree_fact
  - settled#11: unknown whether `require_reviewed_spec` accepts a Spec whose completed review had findings.
  - settled#18: which existing code reads `agent_state` and how it handles a third value.
- inconsistency
  - settled#2: the command compares against the last completed review, the brief against "the last review".
  - settled#28: one Non-goals item says the exclusion stays in `bare-history.json`, the next says `settled` records nothing anywhere.
- spec_rules
  - settled#9: Scope item 3 replaces the docstring and subcommand choices without naming the old versions.
  - settled#32: a Non-goals item states positive behaviour, not an exclusion.
- ambiguity
  - settled#13: "or has had none" can mean no `[review]` message or no question for the owner.
  - settled#36: "since the Spec was last reviewed" can mean when the review read it or when its message arrived.
- scope
  - settled#21: no Follow-up for a live investigation run, although the Constraints require measuring what becomes measurable.
  - settled#26: no test file for `state settled` is named although the cases are testable now.
- outside_fact, other: none.

## Ambiguity and inconsistency

- The same fact stated in two places with different wording caused most inconsistencies: the reference review appears in the command (last completed) and in the brief (last review) (#2); where the owner's exclusion lives is stated in two Non-goals items that disagree (#28).
- A general rule stated once with a later exception it does not allow for: "the agent sets the state last in its turn" against the branch that sets no state (#19) and against the branch that tells the owner after the state command (#22, which came from the fix to #20).
- A message wording that fits one of its two covered cases only (#1): one sentence written for two conditions.
- Undefined referent in a short elliptical clause: "or has had none" (#13).
- An undefined time anchor: "since the Spec was last reviewed" names neither the read point nor the delivery point (#36).
- Two rules in the brief for owner answers ("leaving the matter as it is" versus "leaving the matter out of the work") whose cases overlap, with no stated precedence (#39).
