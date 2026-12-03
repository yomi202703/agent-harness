# main-guard: classified bare check findings

112 findings, 16 runs. Per-finding records: `main-guard-out.jsonl`.

## Counts by kind

| kind | count |
| --- | --- |
| outside_fact | 35 |
| design_gap | 33 |
| ordering | 11 |
| spec_rules | 11 |
| scope | 8 |
| inconsistency | 7 |
| tree_fact | 6 |
| ambiguity | 1 |
| other | 0 |

## Counts by prevent

| prevent | count |
| --- | --- |
| experiment | 48 |
| owner | 26 |
| write_once | 15 |
| model | 11 |
| tree_script | 10 |
| none | 2 |

## Repeats

36 of 112 findings repeat an earlier finding (76 distinct concerns). The
largest clusters: Codex's own git and `/undo` snapshots (#33, repeated by
#69, #73, #79, #90, #100, #105, #108); the dependency on the unlanded
farm-rebuild work (#38 -> #44, then #47, #48, #57, #58, #61); per-call
wrapper cost (#21 -> #26, #89, #96); `docs/decisions/` left out of the
`.md` naming (#70 -> #76, #91, #95).

## Clearest examples per kind

- outside_fact
  - #7: `git status` writes the index unless `--no-optional-locks`, yet is listed as changing no index.
  - #50: Python ignores SIGPIPE at start-up and that survives `exec`, so the real git inherits it.
- design_gap
  - #27: what the wrapper does when its own judgement fails (fail open or closed) is not decided.
  - #12: whether git the owner types through a session's `!` mode is refused is not decided.
- ordering
  - #110: a fault report sent to the Supervisor while the Supervisor itself runs git can deadlock its loop.
  - #86: the runtime pid can stop being an ancestor between the wrapper's walk and the Supervisor's check.
- spec_rules
  - #22: a Non-goals item states behaviour rather than an exclusion.
  - #70: a replacing Spec exempts `docs/decisions/` from the `.md` files it must name.
- scope
  - #44: Scope relies on Supervisor code that only the unlanded farm-rebuild work adds.
  - #21: no budget is set for the start-up delay every git call on the machine now pays.
- inconsistency
  - #30: item 1 says inspection commands skip the Supervisor; item 3 asks it for every typed git first.
  - #66: item 1 runs git on any error before a verdict; item 3 refuses on socket errors raised before a verdict.
- tree_fact
  - #38: Preconditions say farm-rebuild landed on main, citing only the owner's ordering instruction.
  - #49: what the running Supervisor replies to an unknown request decides pass versus refuse.
- ambiguity
  - #63: "the landing scripts' repair" is undefined, and it is unclear whether the scripts already call `/usr/bin/git` or must be changed (the only ambiguity finding).
- other: none.

## What caused the ambiguity and inconsistency findings

- One fact stated in two places, differently: the cost/Supervisor-contact rule in item 1 is restated by item 3 or item 5 and they drift (#30, #39, #77); the fault rule in item 1 and the refusal rule in item 3 both cover socket errors (#66).
- Scope items against Non-goals: a Scope rule refuses what a Non-goal says is not refused (#1, #97; also #109 as a secondary kind).
- A prose summary against the item's own precise rule: item 2 says script git runs unasked while its ancestor rule counts `bash x.sh` as a shell (#23).
- A list against the stated definition it should satisfy: inspection commands "change no index/working tree" yet the list includes `status`, `-o` writers, `grep -O` (#7, #8, #15 as secondary).
- Undefined referent: "the landing scripts' repair" with no existing/new marker (#63); "one kind of fault" (#82) and "compared after resolving" (#80) as secondary ambiguity.
- Long items with nested conditions (item 3's per-case refusal bullets, item 5's fetch clause) are where most of the drift sits; each revision added a clause in one item without updating the others.
