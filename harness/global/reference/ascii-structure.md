# ASCII structure blocks

Read this when writing a plan doc, a grill question set, or an explanation of
how some code works. It defines the block that opens such a doc: a fixed-width
drawing that shows the whole shape on one screen, so the body is read only
where the reader decides to read it.

## Why a block and not a rendered diagram

The owner's perceptual reasoning runs well ahead of verbal reasoning, and
processing speed is average. Reading a doc top to bottom is the owner's slowest
path to its shape; seeing the shape laid out in space is the fastest. So the
doc leads with the shape.

Two forms were considered and rejected, for reasons that also tell you when NOT
to reach for them:

- A separate HTML view (an editor surface, a served page). It splits view from
  truth, which imposes freshness management and a server. A block that lives
  inside the same markdown file has neither. The owner ran that split before and
  the standing loop went unused (`docs/decisions/2026-07-19-ivy-skill-retirement.md`).
- Mermaid. Its layout engine, not the author, decides coordinates, so adding one
  node reshuffles the whole picture and spatial arrangement cannot carry meaning.
  Mermaid is widely used because it renders everywhere, which is distribution,
  not expressiveness. A hand-placed block keeps distribution (terminal, chat,
  diff, any markdown viewer all show the same thing) and returns placement to
  the author.

## Rules

- The main line runs vertically. Only branches that leave the main line and end
  (errors, rejects, logs) go sideways, and each such branch fits on one line.
  A main line growing sideways is the signal to redraw it vertically. Vertical
  space is unbounded; horizontal space is capped at 80 to 100 columns in a
  terminal or a chat pane, and that cap is the only hard wall.
- Open the block with the info string `structure`, so its fence line reads
  ```` ```structure ````. That marks it as a drawing rather than quoted code,
  makes every structure block greppable, and scopes the width rule below to
  drawings only.
- Every line inside a `structure` block stays within 100 display columns, with
  a full-width CJK character counting as 2. Other fenced blocks are unbounded:
  quoted markdown and code have their own reasons to be wide.
  Check it with `python3 scripts/check_ascii_width.py <path>...` in agent-harness.
- Every node resolves to a place in the body: a heading name (`§ Phase 2`) or a
  `file:line`. A block whose nodes point nowhere sends the reader back to
  reading top to bottom, which defeats the block.
- Fewer than four nodes: write prose instead. A block written as ceremony stops
  being written at all.
- Labels inside boxes and matrix headers are short ASCII identifiers. Japanese
  goes in a legend directly under the block or in the body. Full-width
  characters are two columns wide and not every font honours that exactly, so
  mixing them into a drawn box breaks alignment across environments.

## The three forms

### Plan: the map

Phases chained downward, each carrying its state, the current position, and the
body section that holds it.

```structure
  ┌ P1 base ───────────────┐ done
  │ terminal + multiplexer │      § Phase 1
  └──┬─────────────────────┘
     ↓
▶ ┌ P2 captain ────────────┐ open   ← current
  │ clone / spawn / gate   │      § Phase 2
  └──┬─────────────────────┘
     ↓
  ┌ P3 retire ─────────────┐ open
  │ drop the old runner    │      § Phase 3
  └────────────────────────┘
```

### Grill: the branch board plus the settled list

Open questions expand into their options; settled ones collapse to one line.
Both grow downward only.

Do NOT draw a tree of questions. A grill artifact is a flat set of `## Q`
headings, and what branches is the options under a question, not the questions
themselves. Hang a derived question one level under its parent only when one
actually arises; never as a standing hierarchy.

```structure
open
  Q1  when do we retire the old runner                § Q1
      ├ A at two weeks stable      fast / no undo
      ├ B all six checks pass      slow / safe      ◀ my read
      └ C keep it indefinitely     defers the call
  Q2  where is the crew model pinned                  § Q2
      ├ A settings, forced         certain / blunt   ◀ my read
      └ B spawn convention         precise / unverified

settled
  terminal      → wezterm                    § settled
  strategy      → management layer first
  nix           → deferred (owner)
```

### Logic: the flow

The main line runs down. The legend carries `file:line`, so a block that has
drifted from the source shows up as a reference that no longer resolves.

```structure
      input
       │
       ▼
  ┌──────────┐
  │  parse   │   src/reader.py:41
  └────┬─────┘
       ▼
  ┌──────────┐
  │  gate    │   src/gate.py:88    ← all judgment lands here
  └──┬────┬──┘
     │    └──▶ reject    src/gate.py:140 ──▶ log
     ▼
  ┌──────────┐
  │  emit    │   src/emit.py:12
  └────┬─────┘
       ▼
      output
```

## When density breaks the drawing

The default is a single node-link block. What follows is an escape route, not a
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

```structure
                 depends on →
             cfg  log  net  db  auth cache sess
  cfg         ·    ·    ·    ·    ·    ·    ·
  log         ●    ·    ·    ·    ·    ·    ·
  net         ●    ●    ·    ·    ·    ·    ·
  auth        ●    ●    ●    ●    ·    ·    ·
  session     ●    ●    ·    ●    ●    ●    ·
```
