# model-choice: bare check findings classified

223 findings across 26 runs. Per-finding rows are in `model-choice-out.jsonl`.

## Counts by kind

| kind | count |
| --- | --- |
| outside_fact | 68 |
| design_gap | 44 |
| spec_rules | 36 |
| inconsistency | 31 |
| ordering | 27 |
| tree_fact | 11 |
| ambiguity | 4 |
| scope | 2 |
| other | 0 |

## Counts by prevent

| prevent | count |
| --- | --- |
| experiment | 70 |
| none | 40 |
| tree_script | 36 |
| write_once | 27 |
| owner | 25 |
| model | 25 |

## Repeats

55 findings have a `repeat_of`. The largest repeat cluster is #137: 9 later findings (#143, #144, #150, #158, #165, #173, #179, #190, #200) say that Preconditions rest on the unlanded farm-rebuild lane 171211-1. Other clusters:

- #151: the Supervisor's launchd agent, which that lane deletes (#159, #166, #174, #180, #191).
- #176/#116: Codex's `service_tier=default` (#185, #197, #214).
- #182: the first-pass ordering (#187, #194).
- #58: a delivered prompt picking the model switch (#189, #213).
- #78: the Fable consent prompt (#216, #218).

## Clearest examples per kind

- outside_fact
  - #51: Codex `supported_reasoning_levels` is a list of objects, so a plain membership test never matches.
  - #114: on Fable 5.2, `fastMode` in settings has no effect until `/fast` is run.
- design_gap
  - #36: setting only the provider override starts a Codex worker on a Claude model.
  - #217: the Spec does not say whether unknown tables or keys in `models.toml` are refused or ignored.
- spec_rules
  - #1: Opus is made the default outside checker without naming the current unit that makes Codex the default.
  - #143: Preconditions record a lane that is still running, which is not completed work.
- inconsistency
  - #124: two adjacent sentences disagree on whether a failed read keeps the old list.
  - #193: one passage says the time limit stops `update_codex()`; another says an over-limit update is not stopped.
- ordering
  - #103: another Codex process refreshes the shared `models_cache.json` between the print and the compare.
  - #167: every start is refused until the Supervisor restarts, and the restart is a Follow-up that needs a start (deadlock).
- tree_fact
  - #106: the spawn ledger already records model and effort, against the premise that old records do not name them.
  - #212: whether `python3` resolves on the Supervisor's PATH.
- ambiguity
  - #207: "live" session is undefined against the registry's `open`/`unknown`/`closed`.
  - #92: two different commits are each given as origin/main on the same date.
- scope
  - #55: whether this work appends a superseding decision record.
  - #94: whether a pre-landing check of `models.toml` belongs in this work.

## What caused the ambiguity and inconsistency findings

- The same fact stated in two sections with different content:
  - Preconditions vs Scope: #122, #178.
  - Non-goals vs Scope: #95, #157, #219.
  - Item vs item: #53, #193, #206.
- Restating a rule in the next sentence drifted from it (#124).
- Absolute words ("only", "nothing", "never") that later items or exceptions contradict (#110, #111, #146).
- Enumerated lists of places, callers or readers that did not keep up with the Scope (#104, #112, #210).
- Positional cross-references "(below)" that pointed the wrong way after edits (#108, #109).
- A citation or quotation that does not match its source: #91, #196 (outside docs), #67 (alias vs transcript id).
- Premises copied from a main the unlanded lane changes, which gives two accounts of the Supervisor (#130, #151, #166, #174).
- Undefined terms or referents: "live" (#207), "main" pinned to two commits (#92), a record "lacking either field" that fits two groups (#170), and a row merge that may be done already or still to do (#222).
- A rule written for one provider's record shape and applied to another's (#209).
