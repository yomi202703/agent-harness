# Logic-view router: which shape fits which code

This is the router for the logic skill. Its `SKILL.md` holds the invariant
floor (each mechanism drawn once, two ledgers, file:line, topology over spine).
This holds the part that is not invariant: which shape and which legend to reach
for, given the kind of code in front of you. That judgment cannot be frozen into
rules; it is grown by review.

The law is right-research's law, applied to writing instead of routing. Judgment
lives in the examples below, not in a prescriptive table. When a shape choice
turns out wrong, fix or add an example; never add a rule. A pile of rules here
would rot into a hand-maintained routing table, which is the failure this
structure exists to avoid.

## How to use it

- Before drawing a subsystem, read the entries. Find the nearest code-kind and
  borrow its shape and legend as a starting point, not a template. The shape is
  still chosen for the code in front of you; the entry only saves you starting
  from nothing.
- After the owner reviews the drawing, append an entry: the code-kind you saw,
  the shape and legend you chose, why it fit, the verdict, and a pointer to the
  view. This is the training step. The router grows one reviewed view at a time.
- The map below is a reading of the current entries, re-derived from them, not a
  separate thing to maintain. Do not edit it in place of adding an entry.

## What the current entries show

```structure
code-kind seen                           shape that fit                     entry
  dispatcher / router function           short spine + ├─▶ early-exits      ascii-dag
  fan-out to lanes, then reconverge      ┌┬┬┐ diverge + └┴┘ converge, ╳     mono-diagram
  pipeline with a human approval gate    spine + a STOP node + sideways ✗   gh-seek
  multi-step pipeline + external I/O     spine + STEP anchors + ~ext~ type  Mapr
  preprocessing + one language switch    numbered stages + [lang?] switch   dep-tree
  two entries → one store → two paths     converge to the store, then split  code-review-graph
  many-in → one graph → many-out          hourglass \|/ then /|\, typed []   codegenome
  two processes across a boundary        parallel columns + ║ rail + cross  code-diagram-gen
```

## Entries (evidence base: `~/research/gh/ascii-logic-view/views/`)

The seed is the run that validated the method: gh-seek is the design origin, and
the other seven were produced by cold-context agents and reviewed by the owner.

- gh-seek (the design origin; Python)
  - code-kind: a linear discovery pipeline with one owner-approval gate and
    several sideways reject branches, writing and reading vault artifacts.
  - shape: a vertical spine (Drawing A) with the approval gate as its own STOP
    node; the five stage names are connective tissue, defined once and only
    titled in Drawings B-E, which the spine reaches with `═══▶ [see Block X]`.
  - legend: flow-edge `│ ▼`, divergence/convergence `├ ┴ ┬`, `▸ STOP`, reject
    `╌╌► (X)`, `»file` produces / `«file` reads, `‹...›` resolver.
  - why: a pipeline whose defining feature is a human gate reads best as a spine
    with the gate drawn as a distinct node the eye lands on.
  - verdict: the seed the other views were cut against.
  - view: `gh-seek-logicview.md`

- AshutoshMahala/ascii-dag (Rust)
  - code-kind: a renderer whose top function is a dispatcher: three special
    cases leave sideways and end, only the general case descends into layout.
  - shape: a short spine with `├─▶ … ⟨return⟩` early-exits for the special
    cases, then a vertical descent; later blocks reached with `═══▶ [see Block]`.
  - legend: box (left+top) for stages, bare for helpers, `[Data]`, `‹…›`; edges
    `─▶` call, `═══▶` next block, produces/reads, `◀─loop`, `├─▶…⟨return⟩`.
  - why: a dispatcher is divergence off a short spine; the special cases are the
    sideways branches that leave and end.
  - verdict: reviewed.
  - view: `ascii-dag.md`

- Wayoung7/mono-diagram (Rust)
  - code-kind: read one file, split it, dispatch each block by tag to one of six
    independent lanes, then converge every lane back into one byte buffer.
  - shape: divergence `┌───┬───┬───┐` to the six lanes and convergence
    `└───┴───┘` back to one, with `╳` marking the tag dispatch.
  - legend: `──▶` control, `══▶` transform-produce, `┈▶/◀┈` read/produce, `╳`
    dispatch (one input picks exactly one lane), `↺` loop, `╌╌▶ ✗` reject.
  - why: tag-dispatch to parallel lanes that reconverge is the textbook
    divergence-then-convergence shape; the `╳` names the routing point.
  - verdict: reviewed.
  - view: `mono-diagram.md`

- redstone-md/Mapr (Bun/TypeScript)
  - code-kind: a linear multi-step pipeline (crawl, surface-scan, LLM swarm,
    map, emit) with heavy external and untrusted I/O.
  - shape: a vertical spine with STEP anchors, `├─ … ──x` sideways early-exits,
    `····>` mode dispatch, and per-step cross-references.
  - legend: `[Name]` stage / `(Name)` data / `<<< THE MAP >>>` convergence
    artifact / `#agent` swarm agent / `~net~ ~LLM~` external untrusted I/O.
  - why: a linear crawl-to-emit pipeline reads as a spine with STEP anchors;
    external I/O earns its own legend type so the untrusted boundary is visible.
  - verdict: reviewed.
  - view: `Mapr.md`

- gabotechs/dep-tree (Go)
  - code-kind: infer the language, run three preprocessing stages, fold imports
    BFS into one graph, then hand that one graph to five terminal commands.
  - shape: a vertical spine with numbered stages `(1) (2) (3)` and a `[lang?]`
    dispatch whose arms converge `─┐ … ─┘` onto one language interface.
  - legend: text arrows `>>` control, `==>` transform-produce, `[lang?]`
    dispatch, `(S)` data structure, `~loop~`, `->x` reject, `*N` convergence.
  - why: a preprocessing pipeline with a single dispatch point; plain text
    arrows suit a Go tool and stay legible without box-drawing.
  - verdict: reviewed.
  - view: `dep-tree.md`

- tirth8205/code-review-graph (Python)
  - code-kind: two entries (a CLI and an MCP server) converge onto one service
    facade and one SQLite store, which then splits into a write and a read path.
  - shape: two entry columns converge `└────┬────┘` onto the facade, then diverge
    into write/read around the store as the pivot; a bus `├──┬──┬` left open.
  - legend: `name file:line` (each once), `{Store}`, `fN` fan-out file; `──▶`
    control, `==▶` produce, `◀·· / ··▶` store write/read, `──╳` reject,
    `▶ Drawing X` cross-ref.
  - why: two-entries-one-store-two-paths is convergence then divergence around a
    central store; the store is the pivot the whole view turns on.
  - verdict: reviewed.
  - view: `code-review-graph.md`

- Ogro-Projukti/codegenome (Python, tree-sitter)
  - code-kind: an hourglass: many input surfaces converge to one knowledge
    graph, which is persisted and then re-served to many output surfaces.
  - shape: an explicit hourglass, `\ | /` converging to `build()` and `{Graph}`,
    two persistence hops, then `/ | \` diverging to the surfaces.
  - legend: distinct brackets per role, `[entry] (stage) {data} <<store>>
    |surface|`; `->` control, `=>` produce, `..>` read graph, `~>` rebuild,
    `==>` convergence, `//` reject.
  - why: a many-in-one-graph-many-out engine is literally an hourglass; the
    distinct bracket types make the five node roles scannable at a glance.
  - verdict: reviewed.
  - view: `codegenome.md`

- seandearnaley/code-diagram-generator (TypeScript + Python)
  - code-kind: two processes (a Next.js form and a FastAPI backend) talking over
    an HTTP boundary, carrying a dead/vestigial branch and a root-split bug.
  - shape: two parallel process columns separated by a `║` boundary rail, with
    cross-boundary `═══╬═══>` HTTP edges; the dead and split code is drawn, not
    hidden.
  - legend: `[Name]` node once, `-->` control, `==>` HTTP crossing (`║` at
    `:8000`), `<==` response, `~>` transform, `::` data, `DIVERGES`,
    `[VESTIGIAL]/DEAD`, `┈┈>` reject, `[rootA]/[rootB]`.
  - why: a two-process client/server system needs a boundary rail and
    cross-boundary edges; here the each-once discipline surfaced dead and split
    code, which the legend then names as its own types.
  - verdict: reviewed; this is the view where the method's diagnostic by-product
    (flushing out dead/vestigial code) was most visible.
  - view: `code-diagram-generator.md`
