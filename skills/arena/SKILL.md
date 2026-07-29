---
name: arena
description: >-
  Run a sealed multi-agent debate to decide something: one grok seat per piece
  of material (a paper, a repo, a document), each reading only its own, taking
  a position on every proposition, cross-examining under a rule that an
  objection must carry a concrete alternative, then a bounded final pass where
  no new objection may be raised. A chair per agenda writes one plan carrying
  surviving disagreement; a second stage puts one seat per plan and converges
  to one result. Fires when the owner wants a corpus argued rather than
  summarised ("この論文群で議論させて", "arena 回して", "repo 同士を戦わせて").
  Not a search skill (that is right-research) and not a summariser: it produces
  a decision record with dissent, not a digest.
---

# arena

You issue rounds and read the record. You do not take a seat and you do not
judge a proposition yourself. Every seat and every chair is grok, pinned to
`grok-4.5` at effort `high` through `scripts/arena.py`.

Nothing about the protocol below was invented here. Each rule is taken from a
repository that implements it, and `reference/protocol.md` names which. Say so
when you report: a borrowed mechanism with no named source is not admissible
inside a run, and the same standard applies to the skill itself.

## What this is for, and what it cannot tell you

It is for deciding, from material, when a summary would flatten the thing you
need. Twenty-eight seats disagreeing is the product; one tidy answer is not.

It cannot tell you that its own two-stage shape beats a single-stage council.
That was put to 27 repo-seats on 2026-07-30 and no material in the field
supported it, because nobody has built it (`reference/findings.md`). Run it
because you want the disagreement recorded, not because two stages are known
to be better. Say this to the owner whenever the run is being justified.

## Hard rules

- A seat reads ONLY its own material. Not another seat's, not the web. A seat
  that borrows another's evidence is no longer that material's position, and
  the run stops being a measurement of the corpus.
- `not_applicable` is a real answer and must stay cheap to give. A seat that
  invents a position its material does not hold makes the whole run worthless,
  and this is the single most likely way a run silently fails.
- An objection carries a concrete alternative or it is discarded. Bare dissent
  is not admissible.
- The final pass admits no new objection and requires every inherited one to be
  resolved. This is what bounds the run. Do not relax it to "one more round".
- Never average two surviving positions into one. Disagreement that survived
  the final pass goes to `unresolved` with both sides and who decides.
- One file per seat per round. Seats never co-edit one document.

## Run it

```bash
S=~/harness/agent-harness/skills/arena/scripts
RUN=~/research/arena/<topic>
mkdir -p "$RUN"

# seats: one per subdirectory (repos, extracted trees) or one per file (papers)
python3 $S/arena.py seats-from-dirs  <dir>   --out "$RUN/seats.json"
python3 $S/arena.py seats-from-files '<glob>' --out "$RUN/seats.json"

# agendas.json: [{"id","title","proposition"}]  question.txt: the stage-2 question
python3 $S/arena.py stage1 --run "$RUN"
python3 $S/arena.py stage2 --run "$RUN"
python3 $S/arena.py report --run "$RUN"
```

Optional `seat_framing.txt` in the run directory is injected into every seat
prompt: use it to say what the material is when the seats are not code (a
paper's claim, a transcript's speaker). Env overrides: `ARENA_PARALLEL` (6),
`ARENA_TIMEOUT` (1500), `ARENA_MAX_OBJECTIONS` (4), `ARENA_WORD_CAP` (180).

Rounds are resumable: a seat whose output file already exists is not re-run, so
a killed run continues where it stopped.

## Writing the agendas

A proposition, not a topic. `"how should the venue work"` gives you seven
essays; `"the venue should be ONE document every participant rewrites"` gives
you a stance count that moves between round 0 and the final pass, which is the
measurement. State it as the strongest honest version of the position, so
opposing it costs something.

Five to eight agendas is the working range. Each seat answers all of them in
one call, so agendas are cheap and seats are not.

## Reading the result

`report.md` carries the stance table (round 0 against the final pass) and the
concession rate. Read the concession rate first. On the 2026-07-30 run it was
10 per cent: 290 objections, 28 concessions, 249 refusals. A low rate means the
seats hardened and the chair's synthesis is doing the work, which is a fact
about the run that a reader of the final answer alone would never see. Report
it every time.

Then read `unresolved` in `FINAL.json` before `design`. What did not converge is
the part that needs the owner, and it is the part a summary would delete.

`what_is_new` is the honest gap: which part of the result is in no seat's
material. When it says "nothing", that is a finding and not a failure.

## Failure modes measured on the first run

- Output truncation killed 5 of 84 workers (`max_tokens_truncation`), all in
  the rounds with the largest emissions. The word cap and objection cap exist
  because of this. Raising them brings it back.
- A seat that dies is a hole, not a retry: its round-0 position is already
  baked into the digest the next round was handed. Record the run as N of M and
  do not silently re-run one seat into a round that has moved on.

## Anti-triggers

- Finding material (use `right-research`).
- Summarising a corpus. Arena is expensive and adversarial by construction; a
  digest is neither.
- One question with one right answer. There is nothing to seat.
