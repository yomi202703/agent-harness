---
name: logic
description: >-
  Reverse-engineer a real codebase or subsystem into a byte-honest ASCII logic
  view: a 2D topology where every mechanism is drawn exactly once, with a typed
  legend, file:line resolvers, and two completeness ledgers. Reachable from the
  design line: when understanding how existing code works is the blocker to
  designing or planning, produce a logic view here and return with it. Consults a
  grown router (reference/logic-view-router.md) for which shape fits which code,
  and trains it by appending each owner-reviewed view. Not for writing new code,
  and not for a design or plan doc's own head diagram (that is the ascii-structure
  convention, harness/global/reference/ascii-structure.md).
---

# logic

Produce a byte-honest ASCII overview of how real code works: a view a person can take in at a glance, where every mechanism appears exactly once and the shape carries the structure. This is a comprehension artifact, not a plan.

It fires when understanding an existing subsystem is the blocker. From the design line that is the "先にコードを読む" step: when reading the code well enough to design or plan needs a real topology, come here, produce the view, and return with it. This skill does not write the plan; it hands the view back to `superpowers:brainstorming` / `superpowers:writing-plans`.

All the drawing rules ── box rules on the left and top only, the 100-column width cap, one `structure` fence per section, skeleton-first, the adjacency-matrix escape at density ── are inherited from `harness/global/reference/ascii-structure.md` and not repeated here. `ascii-structure.md`'s "Logic: the flow" form is the degenerate linear case; this skill is the full method for real code. What follows is only the code-specific delta.

## Topology, not a spine

A single vertical spine hides structure. It reads like a flat question list: a list you scroll, not a shape you see. A logic view must make convergence (several nodes feeding one) and divergence (one node fanning to several) visible in two dimensions. If the drawing has flattened into one line down the page, it is not yet a logic view.

```structure
divergence                         convergence
  render_to  ascii.rs:49             parse:41 ┐
    ├─▶ empty ──▶ "Empty DAG"        cache:88 ┤─▶ merge  build.py:120
    ├─▶ cycle ──▶ render_cycle:85    fetch:12 ┘
    └─▶ chain ──▶ render_horiz:143
```

The narrative / question list is a different artifact: minimal, information-stripped, agent-only. The logic view is the human's overview, and its whole value is that the topology is legible.

## Each mechanism drawn once (the decomposition rule)

This is normalization applied to the drawing. Every mechanism ── a function, a gate, a reject branch, a produced artifact ── is drawn in exactly one block. When a name recurs it is connective tissue: defined once where it is drawn, only titled elsewhere. A drawing that repeats a node has not been normalized, and the repetition hides whether the two mentions are even the same thing.

When one view needs several blocks, a node hands off to the block that owns it with a cross-reference, and that block carries the full definition:

```structure
  compute_layout  graph.rs:854  ═══▶ [see Block B]  ─produces─▶ [LayoutIR]
```

## Declare a typed legend once

At the top of the view, declare the node kinds and edge kinds it uses, then use only those. The legend is chosen to fit the code, the same way the shape is; it is not a fixed set. A worked legend from a real view:

```structure
node kinds
  ┌─ Name  file:LINE     a function or a pipeline stage (box: left + top only)
  Name  file:LINE        a bare step or helper (no box)
  [Data]  file:LINE      a data structure produced or read
  ‹...›                  a resolver: a heading, a doc section, or file:line

edge kinds
  ─▶            control passes / a call
  ═══▶          continues into another block
  ─produces─▶   / ◀─reads   a data structure is written / consumed
  ◀─loop        an iteration that repeats a stage
  ├─▶ … ⟨return⟩   a branch that leaves the main line and ends (early exit)
  ┐ … ┘         several lines converge onto one target
```

## Every node resolves to file:line

Every node carries `path:LINE` from the tree root. This is the completeness and freshness gate in one: a node with no resolvable source is either invented or has drifted, and a stale drawing shows up as a reference that no longer resolves. Resolvers that point at a heading or a section of another doc use `‹...›`.

## The two completeness ledgers

A logic view claims to account for the subsystem, so it must show what it did not draw. Two ledgers at the foot close it:

- Left out on purpose ── seen and deliberately not drawn, each with a reason
  (boilerplate, logging, a guard that never fires in the path being described).
- Could not place ── seen but it did not fit the topology. This is the valuable
  one: forcing each-mechanism-once flushes out code that connects to nothing. A
  "Could not place" entry is usually dead or vestigial code, and naming it is a
  diagnostic by-product of the method, not a gap in it.

A view with neither ledger has not been checked for completeness; it has only been drawn until it looked done.

## The router: consult it, then train it

Which shape and legend to reach for is not invariant; it is grown by review, and it lives in `reference/logic-view-router.md`. Its law is right-research's law applied to writing: the judgment lives in the examples, not in a prescriptive table. Before drawing, read the router, find the nearest code-kind, and borrow its shape and legend as a starting point (not a template). After the owner reviews the drawing, append an entry ── code-kind, shape, legend, why, verdict, pointer. That append is the training step; the router grows one reviewed view at a time. When a shape choice turns out wrong, fix or add an example, never add a rule.

## Producing one

The dispatch, which holds across Rust, Go, Python and TypeScript:

- Settle the target to one subsystem or one clear question.
- Consult `reference/logic-view-router.md` and pick the nearest code-kind's shape
  and legend as a starting point.
- Decompose into subsystems small enough that one drawing each stays under the
  density limit (`ascii-structure.md`, "When density breaks the drawing").
- Dispatch one cold-context agent per subsystem. Each gets this SKILL.md and the
  router as its brief, a shared glossary of the project's domain terms, and the
  source tree read-only. Cold context is deliberate: an agent that did not watch
  the code being written draws what the code is, not what it was meant to be. Pin
  each agent to opus or sonnet (Fable is NG).
- Gate each returned block on width (`python3 scripts/check_ascii_width.py <path>`
  in agent-harness) and on both ledgers being present and non-evasive.
- The owner reviews; feedback returns to the same agents (in-context learning).
  The owner is the reviewer, not a co-author: the agent self-corrects against the
  review rather than the owner rewriting the drawing.
- Assemble the per-subsystem blocks into one doc with an index, then append each
  reviewed view to the router.

## Handoff

The view is a comprehension artifact. Hand it back to whatever needed the understanding: `superpowers:brainstorming` (so the design questions can be built from facts) or `superpowers:writing-plans`. This skill does not write the plan or the questions; it produces the topology they stand on.

## What this does not restate

Box rules, the 100-column width cap, one fence per section, skeleton-first, and the adjacency-matrix escape at density all live in `ascii-structure.md`. A node pointing outside the doc carrying `file:line`, and fewer-than-four-nodes-write-prose, are the same rules there. This skill is only the code-specific delta on top of them.
