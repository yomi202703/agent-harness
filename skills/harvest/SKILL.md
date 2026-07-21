---
name: harvest
description: >-
  Reverse-engineer a named donor system for transplant into the owner's harness/env. Directed (you hand it a target), not discovery. The objective is fixed: "what invariant can I adopt into my env" ── adopt the mechanism, not the implementation; proposal only. This is the general-medium skill (closed apps via seam-finding, web systems, binaries); source-available git repos go to harvest-gh, which shares this skill's RE core. Triggers: "harvest this app", "解析して取り込めるか", "この app/binary こじ開けて", "reverse engineer for adoption".
---

# harvest

Directed reverse engineering whose only question is: what can I adopt into MY harness/env? You hand it a named donor (a closed app, a web system, a binary). It locates where the essence lives, grounds every claim in the actual artifact, extracts the invariant, names the mechanism in the owner's vocabulary, and returns a transplant brief. It stops at a proposal ── it never edits the owner's skills/config.

Source-available git repos are the owner's main workflow and go to the sibling `harvest-gh` (clone / commit history / tests / issues-PRs deep lanes). harvest-gh shares the RE core defined here; this skill owns the non-git media front-ends.

## Read first

- `reference/re-core.md` ── the shared RE discipline (essence-location, artifact-grounding, cheap-then-deep, invariant extraction, the 3-section brief, the ledger). Both harvest and harvest-gh obey it.
- `reference/seams.md` ── this skill's front-ends: recovering the artifact from a closed app / web system / binary, then converging on the core's classify → deep-read → brief.

## The frame (why this skill exists)

The owner clones and pries open systems constantly and asks "what can I take?". Said as a bare "解析して" it leaks three ways, which this skill closes by construction:

- Coverage gap → classify from the skeleton (structure, entry points, schemas, tests, history), never from the README. See re-core.md.
- Restating intent every time → the objective is baked: adopt-invariants-into-my-env, proposal-only. You never say it again.
- Token cost → cheap skeleton classify (sonnet) flags donor-candidate surfaces; deep-read (opus) only those; surfaces deliberately skipped are logged, never silently dropped.

## Non-negotiables

- Proposal only. Never auto-edit the owner's skills, CLAUDE.md, or config. The brief proposes; the owner enacts.
- Screen before you read. Every donor clears the stage-0 provenance and payload gate in re-core.md before any deep lane is dispatched. A MALICIOUS or unresolved-SUSPECT verdict ends the harvest: no lanes, no execution, a rejection brief, and the owner told immediately.
- Ground in the artifact. Never conclude from a README (human-facing marketing) or a secondary summary (including a prior decision doc). Read the real code / DB / traffic; run it only under the stage-0 verdict and sandbox conditions in re-core.md, never via the donor's own install path.
- Closed-system seam-finding applies to systems the owner runs or is authorized against. Do not extend it to defeating a third party's protections ── the technique being identical does not move that line.
- The ledger (`scripts/ledger.py`, `~/.claude/harvest-lib/ledger.jsonl`) is a state-lane trace (deposit/sense/decay), separate from the permanent decisions ledger. Do not conflate them.
- Adopt invariants, not vendored code. Do not add a dependency / vendor tree / runtime install to the harness by default.
- Pin every sub-agent's model explicitly: judgment (deep-read, brief) = opus, mechanical (cheap classify) = sonnet. Never inherit the session model; Fable agents are NG.
