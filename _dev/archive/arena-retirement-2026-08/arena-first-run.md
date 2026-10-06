# arena: what the first run measured

Maintenance record for `skills/arena`, kept out of the skill's runtime path so
the executor is not handed provenance it does not act on. `SKILL.md` points
here for the two numbers a run should be compared against.

One run, 2026-07-30. Twenty-eight GitHub repositories as seats, seven
propositions, 113 grok workers. Read this before quoting arena as evidence for
anything: a single run is an existence proof that the machine works, not a
result about debate in general.

Raw record: `~/research/gh/agent-debate/arena/`.

## Completion

```
r0 sealed        27/28        r1 cross    25/28        r2 final pass  27/28
chair per agenda  7/7         s0 7/7      s1 7/7       s2 7/7          final 1/1
```

Five losses, every one `max_tokens_truncation` on the emission, concentrated in
the rounds with the largest required output. This is why arena caps words per
field and objections per seat. A seat that dies is a hole and not a retry: its
round-0 position was already baked into the digest handed to round 1.

## Nobody moved much

```
objections raised at round 1     290
resolved on the final pass       277
  conceded                        28   (10%)
  refused                        249   (90%)
```

Ten per cent is the number to carry forward. The premise behind "let them argue
and it gets better" predicts something much higher. What actually produced the
result was the chair: the seats hardened, and synthesis over a hardened record
did the work. Report the concession rate with every arena result, because a
reader of the final answer alone cannot see this.

## Where the debate did move

Stance counts, round 0 against the final pass, out of 27 seats:

```
                                     r0  sup/par/opp/na      r2  sup/par/opp/na
Q1  one shared document                   4/11/12/0               1/11/14/1
Q2  typed blackboard, not a log           6/15/ 6/0               5/14/ 7/1
Q3  termination by procedure              5/19/ 3/0               3/15/ 8/1
Q4  anonymity plus voting                 1/ 8/18/0               1/ 8/15/3
Q5  heterogeneous vendors                 4/12/ 7/4               7/ 4/ 9/7
Q6  verbatim-quote grounding              1/15/ 7/4               2/11/10/4
Q7  the two-stage paper design            0/ 0/ 5/22              0/ 1/ 3/23
```

Q1 moved against the shared document. Q5 polarised: `partial` collapsed from 12
to 4 as seats picked a side. Q3 lost support even though it is the rule arena
itself runs on, which is worth remembering before treating arena's own protocol
as vindicated.

## The result that matters most is an absence

Twenty-three of 27 seats answered `not_applicable` on Q7, the two-stage
paper-then-plan design. They were told, in the prompt, that inventing a position
their material does not hold is the one failure that makes the run worthless.
They took the exit.

So: no surveyed repository has standing on that design, because none implements
it. The chair's verdict was `reject` -- meaning do not ship it as a default
product claim -- and the final synthesis recorded the honest form of it:

> No surveyed repository implements that two-stage paper-then-plan factory as a
> proven default; the field supplies only the parts. Wiring those parts into
> this topology is new product surface, not a port.

Arena was built on that shape. The comparison below then ran, and it lost.

## Four things did not converge

Carried by the final synthesis with both sides and who decides, rather than
averaged away:

1. Is a typed blackboard the venue contract, or optional transport under a
   file bus? (pinned to file bus; reopen only if the product claim changes)
2. Must every run form seats as distinct live vendor backends, or only when the
   run markets a multi-vendor independent check? (owner policy)
3. Should the two-stage paper-then-plan shape be dropped for a single-stage
   council over literature cards? (measured and decided; see below)
4. After the barrier, is peer re-injection named or anonymised? (implementer,
   under an operator policy that still needs writing)

## The A/B that demoted the staged reduction

Raw record: `~/research/gh/agent-debate/ab/`.

What was compared is narrower than it sounds, and reading it wider is the
mistake to avoid. Both arms received the identical evidence, 463,271 characters
of it: every objection from round 1 and every final position and resolution from
round 2, across all seven propositions. Both answered the identical question.
The only difference was how that record was reduced:

```
arm A  staged   7 agenda chairs -> 7 plans -> the plans debate (s0/s1/s2)
                -> one final chair
arm B  single   one chair, whole record at once -> one result
```

Contamination controls, in the order they had to happen. A grok worker wrote the
eight criteria from the question alone, shown neither result, and the rendered
rubric was hashed (`756e27ce4e9e046e...`) before arm B existed, so it could not
be bent toward whichever output looked better. The rubric was required to carry
at least one criterion a longer answer would lose, and it does
(`minimal-executable`). Arm B was generated only after that hash was on disk.
Three grok judges then scored blind, seeing `candidate_1` and `candidate_2` with
the arm labels stripped and the order fixed once.

```
judge 1   single   margin indistinguishable
judge 2   single   margin narrow
judge 3   single   margin clear
          single 3 / staged 0 / tie 0

criterion              single  staged  tie
venue-operational        2       0      1
contribution-schema      2       0      1
stop-predicate           1       0      2
pipeline-handoffs        1       0      2
single-build-path        2       0      1
implementer-gaps         2       0      1
minimal-executable       2       1      0
one-plan-reduction       1       0      2
```

The judges agree on why, independently: the two are the same design in different
wording. Judge 1 lists the shared substance and calls the non-tie a
`minimal-executable` difference alone. Judge 2 records stop, handoffs and
one-plan reduction as tied on substance and puts the win on fewer open forks.
Judge 3 is the only one that reads the gap as wide.

So the staged path did not produce a worse design. It paid two extra rounds and
arrived at the same one, carrying more text that changed nothing about how the
system runs.

Two readings to refuse. First, single-stage did not win by being shorter: it is
the longer output (11,813 characters against 7,547) and still took
`minimal-executable` two votes to one, so the win is density, not brevity.
Second, this says nothing about whether the paper agent being designed should be
two-stage; both arms designed a two-stage product, because the question asked
for one. What lost is arena's own reduction cascade, not the product topology.

Limits, all of them:

1. n=1. One question, one corpus, one run.
2. Arm A already existed and was produced by the same party that built arena;
   arm B was generated for the comparison. Same day, same model, same effort,
   but not the same generation order.
3. The rubric author and all three judges are grok, so the instrument fails the
   cross-vendor independence that proposition Q5 was about. Putting judges on a
   second vendor is the cheapest way to close this and it was not done.
4. Arm B took 463,271 characters in one context. Whether that holds on a larger
   corpus is untested, and it is the condition `--staged` now exists for.

The owner demoted the staged reduction to an opt-in on this evidence, with
limits 1 and 3 known and accepted.
