---
name: seats
description: >-
  Open several grok CLI seats on work you are already doing, each with a
  different reasoning mode and a different thing withheld from it, then rank
  what they return. One agenda, many roles. Fires on "grok cli を活用して複数
  agent を", "反証と検証の agent も立てて", "1 だが grok agent を使って", "複数の
  grok に並列で見させて", or any ask for a panel of verifying, refuting,
  corroborating or reviewing workers over one question. Not for a debate with
  several agendas and a sealed final pass (that is arena), not for one question
  with one right answer, not for a long unattended search loop.
---

# seats

You are already doing the work. This opens seats beside it: several grok
workers, each given one role, one reasoning mode, and one thing it is not shown.
You keep the work, you keep the merge, and you rank what comes back. The seats
do not decide anything.

Every seat is `grok-4.5` at effort `high`. One exception: `refuter` runs on
opus. A panel drawn from one provider buys breadth and not independence, and the
seat whose job is to kill the other seats' claims is where that distinction
costs the most.

## The one stop point

You propose the seats in one line and wait for a yes. That is the only pause.
After it, you dispatch, rank, and report without asking again.

Do not dispatch before the yes. Do not ask a second time to confirm the ranking.

## Hard rules

- A seat is a scope, not a title. If you cannot say what a seat is NOT shown,
  it is not a seat. `reference/seats.md` refuses an entry whose `withhold` is
  empty for exactly this reason, and `catalog.py` enforces it.
- Depth 0. A seat never opens seats. A failure inside a nested spawn cannot be
  attributed to a seat, and a panel you cannot attribute is not a measurement.
- A dead seat is a hole. Never retried, never softened into an empty findings
  list. Both make a seat that never ran read as a seat that looked and found
  nothing, which is the misreading this whole skill exists to prevent.
- `findings: []` is a real answer and must stay cheap to give. A seat that
  cannot say "nothing here" invents something instead.
- Copying a readonly seat is refused. It redraws the same distribution and sells
  correlation as independence. Copying a writing seat is allowed: that is a
  bake-off, and you pick the winner. `plan.py` holds this and will tell you.
- Merging is yours. Seats never co-edit one file, and no seat merges another's
  work.

## Choosing the seats

Read `reference/seats.md`. Sixteen seats in six groups: independence, breadth,
evidence, gap, corroboration, build. Four inspection seats is the default; the
caps are 12 inspection and 3 writing, counted as separate budgets.

Starting points by what the work is:

- implementing something ── `attacker`, `repro`, `assumption`, `reach`
- deciding a design ── `refuter`, `backward`, `analogy`, `external`
- investigating a claim ── `citation`, `primary`, `execute`, `coldread`
- taking stock of a tree ── `enumerate`, `reach`, `domain`, `completeness`

These are starting points, not templates. Pick for the question in front of you
and say in one line why those seats and not others.

## Readonly or write

Default is readonly: every seat reads, only you change the tree. Two seats may
run commands (`execute`, `repro`) and both are limited to commands that do not
mutate the target tree; `repro` writes its tests to the scratchpad.

A write run is opt-in and needs a git repository. Cut one worktree per writing
seat before dispatching, and merge in the main tree yourself:

```bash
git worktree add ../seat-implement-1 -b seat/implement-1
```

Inspection seats stay readonly even in a write run. The refuter especially: a
seat that can change the thing it is judging is no longer judging it.

## Writing the briefs

Each brief has a common part and a seat-specific part.

Common: the question, the paths in scope, what counts as done, and the shape to
return. Seat-specific: the reasoning mode, the tools it may use, and what it is
not shown.

Every seat is withheld two things by default, and you never write them into a
brief: the other seats' existence and results, and your own hunch about where
the problem is. The hunch is the important one. Handing it over turns a panel
into an echo, and you can look at your own suspicion yourself once the seats are
out.

`completeness` is the one exception and runs last, after everything else has
returned, because it is the only seat that reads the other seats' findings.

## Running it

```bash
S=~/harness/agent-harness/skills/seats/scripts
DEST=<scratchpad>/seats-<topic>

python3 $S/catalog.py list                       # the sixteen seats
python3 $S/plan.py enumerate citation attacker   # check the set against the limits
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST"
```

`briefs.json` is `[{"seat": "<id>", "brief": "<text>"}, ...]`, one entry per
seat, in the order you want them numbered. Repeat a seat id only for a writing
bake-off. `dispatch.py` writes one JSON file per seat into `--dest` and prints a
row per seat as it lands. `SEATS_PARALLEL` (default 6) bounds concurrency.

## Ranking what comes back

You are the ranker. Nothing downstream does this for you.

- Drop any finding whose evidence field is empty. A claim with no evidence is a
  guess wearing a seat's name.
- Show what you dropped, one line each. A silent drop is indistinguishable from
  a seat that found nothing.
- Report the holes by name. "11 of 12 seats returned" is the honest form.
- If every seat agrees at high confidence, say so as a suspicion rather than as
  a result. Then answer this before counting the agreement: was disagreement
  actually possible given what each seat was shown? If you cannot say yes, the
  unanimity measures the briefs, not the question.

## What this is not for

- A debate with several agendas, cross-examination, and a sealed final pass.
  That is `arena`, and it is a different shape: many agendas, few seats.
- One question with one right answer. There is nothing to seat.
- An unattended loop. Seats run once per dispatch; you read the results.
- Finding material. That is `right-research`.
