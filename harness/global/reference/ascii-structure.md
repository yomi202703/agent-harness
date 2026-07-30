# ASCII structure blocks

Read this when writing a plan doc, a design doc's question set, or an explanation of
how some code works. Those three kinds of doc are structured end to end: the
doc is the drawing, and the sentences hang off its nodes. A single block at the
head of an otherwise linear doc is the degenerate case. It is correct when the
doc is short and wrong when it is not.

## Why the whole doc, not a block at the head

The owner's perceptual reasoning runs well ahead of verbal reasoning, and
processing speed is average. Reading a doc top to bottom is the owner's slowest
path to its shape; seeing the shape laid out in space is the fastest.

A block at the head got that far and stopped. It still forced a round trip:
read the drawing, jump down into the prose, lose the drawing, scroll back up.
That round trip is the cost being removed here. When the sentences live inside
the structure, seeing the shape and reading the text are one movement.

ASCII carries this where a rendered format does not, for two reasons that have
nothing to do with distribution:

- Inventing a shape costs nothing. There is no styling step, so the shape can
  be chosen per doc rather than picked from a fixed set. Do not reach for a
  template. Draw what this particular doc is.
- Editing is cheap. A shape can be refined in place over several passes, so a
  first draft does not have to be right.

Two rendered forms were considered and rejected, for reasons that also tell you
when NOT to reach for them:

- A separate HTML view (an editor surface, a served page). It splits view from
  truth, which imposes freshness management and a server. The owner ran that
  split before and the standing loop went unused
  (`docs/decisions/2026-07-19-ivy-skill-retirement.md`).
- Mermaid. Its layout engine, not the author, decides coordinates, so adding
  one node reshuffles the whole picture and spatial arrangement cannot carry
  meaning. Mermaid is widely used because it renders everywhere, which is
  distribution, not expressiveness.

## Draw the skeleton first

Emit the nodes and the lines with no prose in them, and ask the owner once
whether the shape is right. Fill in the prose only after that answer.

Editing ASCII is cheap, but writing a whole doc onto the wrong shape is the one
expensive mistake available here. This step is what prevents it, and it is the
reason the drawing may be chosen freely: the owner sees the choice before it
costs anything.

## Rules

- Box rules are drawn on the left and on the top. Never close the right edge.
  Nothing then has to line up at the end of a line, so a full-width character
  that a font does not render at exactly two columns breaks nothing. This is
  what lets Japanese prose sit inside the structure at all.
- The main line runs vertically. Only branches that leave the main line and end
  (errors, rejects, logs) go sideways, and each such branch fits on one line.
  A main line growing sideways is the signal to redraw it vertically. Vertical
  space is unbounded; horizontal space is capped at 80 to 100 columns in a
  terminal or a chat pane, and that cap is the only hard wall.
- One `structure` fence per section. Markdown headings stay outside the fences.
  Wrapping a whole doc in one fence kills its headings and links; leaving the
  drawing unfenced lets a strict markdown renderer join consecutive lines and
  destroy it.
- Every line inside a `structure` block stays within 100 display columns, with
  a full-width CJK character counting as 2. In Japanese that is about 50
  characters, which is a reasonable line length for prose as well. Other fenced
  blocks are unbounded: quoted markdown and code have their own reasons to be
  wide. Check it with `python3 scripts/check_ascii_width.py <path>...` in
  agent-harness.
- A node that points outside the doc carries `file:line`. A drawing that has
  drifted from the source then shows up as a reference that no longer resolves.
  Nodes do not cross-reference sections of their own doc: the node holds the
  text, so there is nowhere else to send the reader.
- Fewer than four nodes: write prose instead. A block written as ceremony stops
  being written at all.

## The three forms

These are starting points, not templates. The shape is chosen per doc.

### Plan: the map

Phases chained downward, each carrying its state and the sentences that belong
to it.

```structure
▶ P1 base ── done
  │
  │ terminal and multiplexer land first. wezterm only, no fallback path.
  ↓
▶ P2 captain ── open ── current
  │
  │ the captain clones and spawns each crewmate
  │ the gate runs all six checks; a failure sends the work back to P1
  │ └ no retry, by design: a silent retry hides which check failed
  ↓
  P3 retire ── open
  │
  │ drop the old runner. keep its config file.
  ↓
  done
```

### Question set: the branch board plus the settled list

Open questions expand into their options and carry the reasoning under them;
settled ones collapse to one line. Both grow downward only.

Do NOT draw a tree of questions. A design doc's question set is a flat set of `## Q`
headings, and what branches is the options under a question, not the questions
themselves.

```structure
open
  Q1  when do we retire the old runner
      ├ A at two weeks stable      fast / no undo
      ├ B all six checks pass      slow / safe      ◀ my read
      └ C keep it indefinitely     defers the call
      │
      │ B costs about a week. A is the only one that cannot be undone,
      │ which is why the read lands on B rather than on speed.

settled
  terminal   → wezterm
  strategy   → management layer first
  nix        → deferred (owner)
```

### Logic: the flow

The main line runs down. Each node carries `file:line`, so a block that has
drifted from the source shows up as a reference that no longer resolves. This is
the degenerate linear case. To reverse-engineer real code into a full topology
(each mechanism drawn once, a typed legend, two completeness ledgers), use the
`logic` skill, which builds on these rules.

```structure
  input
   │
   ▼
  parse ── src/reader.py:41
   │
   │ tolerates a missing trailing newline. everything else is a hard error.
   ▼
  gate ── src/gate.py:88
   │
   │ all judgment lands here. nothing downstream re-decides.
   ├──▶ reject ── src/gate.py:140 ──▶ log
   ▼
  emit ── src/emit.py:12
   │
   ▼
  output
```

## When density breaks the drawing

The default is a single node-link shape. What follows is an escape route, not a
starting point. Do not reach for it before the drawing actually fails.

- 12 nodes or fewer, edges at most 1.5x the node count, within 100 columns:
  stay with node-link.
- Beyond that, or any back edge (a cycle): switch to an adjacency matrix. The
  diagonal becomes the reference line, so marks confined below it read as a
  cleanly layered structure and any mark above it is exactly where the cycle is.
  It also survives width: at four columns per node, 30 nodes fit in 100 columns.
- 50 nodes or so: give up on one drawing and split. Several small per-subsystem
  blocks plus one index.
- The escape is a different form, never a different notation. Density is a limit
  of node-link as a form, so mermaid, D2, or HTML degrade at the same density.

An adjacency matrix is the one place a right-hand edge appears, because its
columns must align. Keep its labels to short ASCII identifiers and put any
Japanese in the prose above or below it.

```structure
                 depends on →
             cfg  log  net  db  auth cache sess
  cfg         ·    ·    ·    ·    ·    ·    ·
  log         ●    ·    ·    ·    ·    ·    ·
  net         ●    ●    ·    ·    ·    ·    ·
  auth        ●    ●    ●    ●    ·    ·    ·
  session     ●    ●    ·    ●    ●    ●    ·
```
