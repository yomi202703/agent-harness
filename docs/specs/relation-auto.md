# relation-auto

## Scope

### The owner's words

- 2026-12-02: 「あとそういやrelationが全然充実していないのはglobal mdに記載ないから？」
- 2026-12-03, after a lane asked to add its new decision's id to a comment
  that cited an older decision: 「いや、古いやつはrelationで対応するもので、置き換えるという機能はあんまり納得できない。」,
  「書く、というのがよくないな。本来機械的に書かれるはずなのに」
- 2026-12-04, shown ways to lead a reader to the newer decision and ways to
  have relations written, a section of the Spec among them:
  「specには置換など何も書くべきではない。decisionへの修正など言及するべきではない。というかそれをやるならinvestigate中に変更するべきだし。 relationというのはその決定の更新を繋げるものだ、でagentがかく。というかrelationで繋げるのであればその前のdecisionunitに書く必要はないんだよな。relationされているより新しいunitが存在するのを示せたらいいんだ。ただ、globalmdにrelationに関する言及がない（refにはあるが誰も読まない）のが問題である。　機械的にの部分は紐付けだけで十分そうだ」
- 2026-12-04, asked whether a reader who opens only the earlier unit's file
  is to learn of the newer one: 「1relationがあるとわかるようにするためにはどうしたらいいか？decisionunitだけを読んだとして。てかdecisionってまだmdなんだっけ？jsonなんだっけ？jsonならrelation trueみたいな感じでかけるけどね。」,
  and 「1はい」 to a mark that a script writes into a replaced unit, as the one
  exception to a record never being changed.
- 2026-12-04, asked whether the investigate agent also records at once a
  decision that changes no earlier one: 「a」, which is yes, for the choices
  whose reason someone will want to know later and not for details of how the
  work is built. The limit is on decisions that change no earlier one.
- 2026-12-04, asked what the agent does when a record does not reach main,
  and whether the start brief tells the agent to record decisions again, which
  d-ah-20261129-130335 had taken out of it because the brief was too long:
  「a 2変える」, which is that the agent tells the owner and waits, with no
  procedure for each way it can fail, and that the brief says it again, in
  short.

### Aim

The agent that records a decision changing an earlier one links the two in
the same act. The link leads a reader of the earlier decision to the newer
one: a script marks the earlier decision as having a newer one, nobody writes
anything into it or beside a citation of it, and no lane is stopped over
either. A *unit* is a decision record under `docs/decisions/units/`; a
*relation* is a record under `docs/decisions/relations/` that links two units;
both are written by `scripts/new_decision.py`, whose `show ID` follows
`supersedes` relations from a unit to the current answer.

The aim is reached when, in the investigations and lanes that follow, the
units that change an earlier one reach main with their relations, and no lane
stops over a relation or over a citation of an earlier decision. A missing
relation shows when an agent looks up the decisions that bear on a choice, as
the investigate agent does before it offers one: two units with no relation
between them then answer one question differently. A stopped lane shows as a
question or a failure record. The first real run, with its landing, is the
follow-up t-ah-20261204-142631.

### The work

1. **A unit and its relations are written by one run.** The body
   `new_decision.py unit` reads may hold, besides the fields of the unit, one
   line, not indented, for each relation from the new unit to an existing one:
   `- supersedes: ID EXTENT DESCRIPTION`, `- constrained-by: ID DESCRIPTION`
   or `- enabled-by: ID DESCRIPTION`. ID is the existing unit, EXTENT is
   `whole` or `partial`, and DESCRIPTION is the rest of the line.
   - Each such line becomes a relation record of its own, with the new unit
     as its subject and the unit's provenance as its provenance. The unit
     record holds none of these lines.
   - The run refuses, before it takes an id or writes a file, when an ID
     names no unit in the tree it writes into, when an EXTENT or a
     DESCRIPTION is missing, when two lines have the same type and ID, when an
     indented line stands between such a line and the next unindented one, and
     when the unit or a relation breaks a rule of
     `scripts/check_decision_records.py` for new records. The message names
     what is wrong and, for a relation, its line.
   - Where the command commits and lands what it writes, the unit and its
     relations are one commit and one landing. Such a run writes and commits
     in a worktree of its own, as today, so two runs at the same time share no
     file, and a failure before the commit is made, a refused commit included,
     leaves nothing in the main checkout.
   - Where the command writes and does not commit, as in a lane's worktree, a
     run of `unit` or `relation` whose writing fails part way removes the
     files it wrote and takes back the marks of item 2 it wrote.
   - It prints the path of the unit first and then that of each relation, one
     on a line.
   - In all else a body without such a line is handled as today, and so is
     `new_decision.py relation`, which links two units that both exist, except
     for item 2.
2. **A replaced unit says that a newer one exists.** The mark of a replaced
   unit is `"relation": true` directly after its `id`. It names no newer unit;
   `show` does.
   - The table under `### The mark of a unit` says when a unit gets the mark.
   - The marked files are part of the commit and landing of the records.
   - The mark changes no other line of the file (M2). Two branches that mark
     the same unit merge (M1).
   - `scripts/check_decision_records.py` accepts the field `relation` in a
     unit only as the JSON value `true` and only when a `supersedes` relation
     of the tree has the unit as its object. Its guard against a staged change
     of an existing record passes a change that adds this mark to a unit and
     changes nothing else, and refuses every other one as today. It does not
     report a replaced unit without the mark, which stays so until T1.
   - The body of a new unit that holds a `relation` field is refused.
   - This work marks this repository's replaced units, 186 on 2026-12-04.
3. **The always-loaded file says when a relation is written.**
   `harness/global/CLAUDE.md` has a rule of its own under
   `## Documentation governance`, saying that a decision that changes an
   earlier one is recorded with its relation to that one in the same
   `new_decision.py unit` run, with the line of item 1 for `supersedes`
   written out, that nothing is written by hand into the earlier unit or
   beside a citation of it, and that `"relation": true` in a unit means a newer
   one exists, which `show` on its id prints.
   `harness/generated/AGENTS.md` is rendered from it.
4. **The investigate agent records decisions when the owner makes them.** The
   start brief (`ROLE` of `scripts/investigate.py`) tells the agent the
   following in one short paragraph or list. It holds until the agent's tab
   closes, the time its lane runs included.
   - When the owner settles a choice that changes an earlier decision, a detail
     of how the work is built included, the agent records it at once as a unit
     with its relation, with the run of item 1 in the repository's main
     checkout.
   - When the owner settles a choice that changes no earlier decision, the
     agent records it at once as a unit in the same way if someone will want to
     know its reason later. A detail of how the work is built is no such
     choice.
   - A recorded unit holds whether or not the work has landed. When the owner
     decides otherwise, the agent records a newer unit that supersedes it.
   - The agent starts the run only while the main checkout's HEAD is on main or
     detached. A run that refuses the body has written nothing; the agent
     corrects the body and starts it again. When HEAD is elsewhere, when the
     agent cannot correct the body, or when the run ends in any other way
     without printing that the record landed, the agent tells the owner the
     reason and what the run left, and does nothing more about that record, or
     about a newer choice that replaces it, until the owner says what to do.
   - Before it sets `stopped`, which closes its tab, the agent asks the owner
     which of the units it recorded no longer hold, and records a newer unit
     for those only. It does not set `stopped` while a run is going on or while
     the owner has yet to say what to do about a record that did not land.
5. **A Spec says nothing of changing decisions.** `PROHIBITIONS` of
   `scripts/investigate.py`, which only the investigate agent's start brief
   carries, says that the Spec names no unit or relation to be written and
   does not say which decision it changes. `SPEC_RULES`, which the Spec's
   review reads too, stays without text about decisions. The sentences that
   have a lane's worker write a unit or relation its Spec asks for are
   removed from `SPEC_SCOPE_RULE` of `harness/workers/scripts/_common.py` and
   `record_filing_rule` of `scripts/todo_v3.py`, with what they say of a
   relation's subject and object; what both say of failure records stays.
   `new_decision.py` goes on accepting a unit or relation in a lane's
   worktree, which a Spec adopted before this work lands may ask for.
6. **No file has to name a newer decision beside an older one.**
   `scripts/check_superseded_citations.py` and its entry and comment in
   `scripts/check.py` are removed.
7. **The documents say the same.**
   `harness/global/reference/governance-decisions.md` and
   `docs/decisions/README.md` describe the run of item 1 in place of writing
   the unit and each relation by a run of its own, and name the mark of item 2
   as the one change made to a record once written. The former no longer names
   a lane's worktree as the place for a unit or relation the lane's Spec asks
   for. The docstrings of `scripts/new_decision.py` and
   `scripts/check_decision_records.py` say the same.

### The mark of a unit

A *replaced* unit is one that is the object of a `supersedes` relation, of
either extent, in the tree a run writes into, the relations the run itself
writes included.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | unmarked | a run of `unit` or `relation` writes a `supersedes` relation | the unit is replaced and is a `.json` file, and the run completes its writing | marked | the run writes the mark |
| T2 | unmarked | a run of `unit` or `relation` writes a `supersedes` relation | otherwise | unmarked | none |
| T3 | unmarked | this work marks this repository's units | the unit is replaced | marked | the mark is written |
| T4 | unmarked | this work marks this repository's units | otherwise | unmarked | none |
| T5 | unmarked | `*` | — | unmarked | none; `migrate`, which makes a markdown unit a `.json` file, writes no mark |
| T6 | marked | `*` | — | marked | none |

### Measurements

- M1: in a throwaway repository, two branches that each put
  `"relation": true` into the same unit merged without a conflict; two
  branches that each put a list with a different id there conflicted
  (2026-12-04).
- M2: each of the 1162 units of this repository is, byte for byte, what
  `dump_json` of `scripts/check_decision_records.py` writes of it
  (2026-12-04).
- M3: in the Claude transcripts of this machine from 2026-11-15 to
  2026-12-04, 142 tool calls named a unit's file by its path and 22 used
  `show` with a unit's id. 14 of the 142 named a unit already replaced.
- M4: the main checkout held 41 local branches whose names begin with
  `records/unit-` or `records/relation-`, and the remote's main held the
  commits of all 41 (2026-12-04).

### Other designs considered

- A section of the Spec from which the adoption writes the units and
  relations: the owner's words of 2026-12-04 keep decisions out of the Spec.
- A script that writes the newer id into the files citing the older one: it
  keeps what the owner's words of 2026-12-03 object to, and it edits files a
  lane may not touch.
- The newer units' ids in the earlier unit, in place of `true`: two
  investigations that replace the same unit at the same time would conflict
  (M1).
- `show` alone, without a mark: most readers open the file (M3).
- A procedure in the start brief for each way a record can fail to land: it
  makes the brief long for what none of the 41 branches of M4 shows, and the
  owner chose to be told instead.
- A model that searches for the decisions a new one changes: the agent that
  records the decision knows which it changes, and a search can miss or
  misname one.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing. What the Spec rests on is not an
  example: a real path, observed output, the owner's words, the id of a record.

## Non-goals

- The ids of newer decisions already written beside older ones in the tree
  are not taken out.
- No check reports a unit that lacks a relation it should have.
- Nothing cleans up what a killed run of `new_decision.py` leaves, and nothing
  lands by itself a record whose landing failed. The owner says what to do.

## Follow-ups

- t-ah-20261204-142631: Once the lane of docs/specs/relation-auto.md has landed on main, record the decision of that investigation with its relations in one new_decision.py unit run: an agent that records a decision changing an earlier one links the two in the same run; a script marks the replaced unit with "relation": true, the one change made to a record once written; a Spec does not say which decisions it changes; no live file has to name the newer decision beside a citation of the older one; and the start brief of the investigate agent again tells it, in short, to record decisions when the owner makes them, and to tell the owner and wait when a record does not land. The new unit supersedes d-ah-20261001-231348 (the check that required the newer id in the citing file) and d-ah-20261026-020535 (what that check leaves out) as a whole, d-ah-20260920-123138 in part (its refusal of every change to an existing record), and d-ah-20261129-130335 in part (the brief saying nothing of how to record decisions). It waits for the landing because scripts/check_superseded_citations.py fails on main as soon as one of the first two is superseded while that check exists. Owner, 2026-12-04, asked whether to record it right after the lane lands: 「2OK」; on the mark: 「1はい」; on telling the owner when a record does not land, and on changing d-ah-20261129-130335: 「a 2変える」.

## Execution notes

- Items 1-7 are implemented. `marked_text` of `scripts/check_decision_records.py`
  is the one definition of the mark: it inserts one line after the `id` line,
  the writer writes its result and the staged guard passes only that result.
- T3: 186 units of this repository are marked, one added line each. A
  `supersedes` relation that reaches main by a run of the old code after this
  lane branched leaves its object unmarked until a later run supersedes it.
- A staged change that only adds the mark is also left out of the numeric-claim
  gate, which would otherwise judge an old unit's text again.
- A run that must mark a `.json` unit whose `id` is not on a line of its own
  fails and takes back what it wrote; no unit of this repository is such a one.
- The rule in `harness/global/CLAUDE.md` points at d-ah-20261204-144150, the
  admission unit of this Spec: every block of that file needs a unit pointer,
  and the decision of t-ah-20261204-142631 does not exist yet.
- The worker rules now say "record no decision of your own" in place of "every
  other decision"; a lane's `unit` and `relation` runs are still accepted.
- The investigate brief's sentence forbidding changes in the main checkout now
  excepts what the commands it names do, which the `unit` run is one of.
- Checked in throwaway repositories: each refusal of item 1 takes no id and
  writes nothing; a part-way failure removes records and marks; a local landing
  puts unit, relations and mark in one commit; a refused commit leaves nothing
  in the main checkout; two branches marking one unit merge. The common check
  passed 35/35. At the lane's base it failed only on the check this removes.
  No live investigation or hosted landing was run (t-ah-20261204-142631).
