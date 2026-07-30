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

Arena is built on that shape. It has therefore never been shown better than a
single-stage council. Whoever quotes arena's output as authority should know
that the machine's own topology is the part with no evidence behind it.

## Four things did not converge

Carried by the final synthesis with both sides and who decides, rather than
averaged away:

1. Is a typed blackboard the venue contract, or optional transport under a
   file bus? (pinned to file bus; reopen only if the product claim changes)
2. Must every run form seats as distinct live vendor backends, or only when the
   run markets a multi-vendor independent check? (owner policy)
3. Should the two-stage paper-then-plan shape be dropped for a single-stage
   council over literature cards? (owner; empirically open)
4. After the barrier, is peer re-injection named or anonymised? (implementer,
   under an operator policy that still needs writing)
