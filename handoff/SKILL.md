---
name: handoff
description: Hand a work stream to a separate main session that picks it up cold from files — main-to-main over files, not a lossy subagent summary you relay back. Use at a branch point when offloading work to a parallel session that may restart cold weeks later and must rejoin. Not for a quick delegated sub-task (use a subagent); not for the human-facing logic view (use ivy's logic genre).
---

When you offload a work stream to a separate main session, communicate by files it reads cold — not a summary you relay back. Two acts.

## Author foundation.md
Write the branch-point context that exists only in this conversation and has no file to point at: what is assumed, what was decided and why, the shape of the work. The separate main starts with zero conversation memory, so this authored file is the context it would otherwise lose. Point at existing files for everything they already hold — a design doc, the parent's decisions, specific sources — and author only what no file holds. Before adding a line, check whether an existing file already says it; if so, point, do not copy. Copy pre-context into the task dir and add a version-stamp string only when it would otherwise drift under the running stream. Put `do` and `output path` as one line each at the top of the stream's own TODO.md.

## Leave a Deferred join-item in your TODO
One line in your own TODO.md, so the stream is rejoinable. It is a join, not a linear blocker: its unblock trigger is "all of {the streams I branched} done", it points at each stream's dir where completion is recorded, and its fired-action is the owner-level validity judgment — collect the returned work, judge its whole validity (re-design included), route the verdict into decisions. It surfaces on its own because session-start governance reads TODO every session; checking whether the trigger fired is reading each stream dir's STATUS. Add a thin registry index only when fan-out is wide enough that re-reading N stream dirs each session is wasteful.

## Delegated
Use the four-role doc governance (TODO/STATUS/decisions/archive) for the task dir as-is → CLAUDE.md; the task dir is that set at task scope. Run ivy's decision genre (grill) before authoring when the reconvergence is non-trivial, to fix what the join measures. Keep the human-facing logic view out of foundation.md — that is ivy's logic-genre output (view ≠ truth).

## Dispatch (optional)
A stream may be launched eagerly into its own session at branch time (a Tabby tab running `claude` in the task dir) instead of waiting for a cold open; the files stay the source of truth. The opening prompt is nothing but the task dir path — you never author a launch prompt. Launching with cwd = the task dir loads its CLAUDE.md (four-role governance at task scope), and the resident pickup convention (a bare path to a `foundation.md`-dir = read foundation.md → TODO.md, execute, record STATUS) turns that path into the whole instruction. So the convention must live somewhere resident, not in the prompt — the operator's global CLAUDE.md, or the task dir's own CLAUDE.md. Mechanism: `_dev/decisions.md` 2026-06-27.
