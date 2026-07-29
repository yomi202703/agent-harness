# doc-sync pass (ledger currency)

Loaded by rika-chan for the doc-sync pass, on the shared git scope from step 0. Bring the repo's four-role ledgers and its grill/plan to current: author what the scope's work changed into STATUS / TODO / decisions, and fold decided grill trees into plan and TODO. The inverse of supersession: supersession removes doc residue that points at a dead world, doc-sync writes the current world into the docs. Runs before the cleanup passes so the ledgers are current when the residue sweep reads them. Enacts the four-role governance defined in global CLAUDE.md; it does not redefine those roles.

## Scope
- Input is the step-0 understanding: the C0 diff and recent commits (what work happened), plus the repo's four-role docs and any `_dev/grill/` trees.
- Self-skip when the scope carries no material work and the ledgers already read current. Zero change is a valid result; say so.

## The four roles (author to current)
- STATUS: rewrite to a current snapshot, short. What is true now, not how it got there. A STATUS older than the latest decision is the signal it needs rewriting.
- TODO: future queue only. Move completed items out to decisions (do not leave them checked-off). Re-rank Active P0-P2. Every Deferred item names its concrete unblock trigger; a Deferred item with no trigger is surfaced as a governance smell, not kept. Delete done lines; rationale lives in decisions, never here.
- decisions: append-only. Append any material judgment made in the scope that is not yet recorded (the dated why, and what happened). Record only a judgment reached, never a speculative or draft entry; an unsettled question stays in grill, not the ledger. Never rewrite or delete a past entry; a wrong past entry is corrected by a new appended entry.
- decisions, which form: read it off the repo, never assume it. A repo whose ledger carries a freeze pointer (a README naming a unit path) is on the per-unit form; every other repo is on the prose ledger. On the prose ledger, route a topic-split entry to its topic file, defaulting to the cross-cutting bucket when unsure. On the unit form, appending to a frozen prose entry is forbidden: write one unit file per judgment with the fixed field list, and each relation as its own record, never nested in the unit. `unknown-then` and `retrigger` carry the projection to the failure catalogue, so an honest `UNKNOWN` is required where a value cannot be stated and a guess is worse than the gap. Field list, id shape, relation types, and the adopt path: `harness/global/reference/doc-governance-detail.md`.
- archive: untouched (frozen history).

## grill fold
- For each `_dev/grill/<topic>.md` that is decided (no open questions remain, a terminal judgment is reached), enact the fold: distil it into `_dev/plan/<topic>.md`, cut the next execution fragment into TODO, then move the settled tree to `_dev/archive/grill/<topic>.md` (frozen history, so `_dev/grill/` holds only live trees). The fold+archive method is owned by the `grill-plan` skill (its "Output" section); doc-sync triggers and enacts it during a maintenance run. Read `skills/grill-plan/SKILL.md` for the plan shape and the settle-to-archive move rather than restating them. The plan stays in `_dev/plan/` (durable role); only the tree is archived.
- A grill tree with open questions is left as-is. Do not fold an undecided tree, and do not answer its questions here (that is grill's forge, and owner-facing questions wait for the owner).
- plan is a durable upstream role; TODO is the fragment cut from it, and TODO stays the single source of what is next. Do not invert plan and TODO.

## Staleness signatures (what to catch)
- STATUS older than the latest decision. Generate this candidate mechanically before the pass writes anything (the pass rewrites STATUS/TODO and resets their timestamps, so read it first): `git log -1 --format=%cI -- <docs>/STATUS.md` against the same on the decisions file(s); STATUS older is a flag. Also `git rev-list --count <STATUS's last commit>..HEAD -- <scope>` > 0 surfaces landed work the snapshot predates, with the count as the staleness weight. Git timestamps, not an embedded doc date. The count is a candidate; read the intervening `git log <since>..HEAD` to judge whether the drift is material. A gitignored ledger (a skill's `_dev/` STATUS, say) has no git history, so the oracle returns empty there: that is silence, not freshness, and the check falls back to reading STATUS against the latest decision directly.
- A completed item still sitting in TODO Active.
- A decision reversed by a later one whose TODO or STATUS still asserts the old state.
- A decided grill tree that was never folded into plan/TODO (forward orphan).
- A reverse orphan: a recent decision that asserts a change with no TODO/plan item cut and no enacting code, or a plan phase with no TODO fragment. Grep TODO/plan/code for each recent decision's enactment; report both directions, auto-fix neither. This is the miss where a decided phase freezes because its queue item was never cut.

## Compliance verdict (global CLAUDE.md 準拠判定)
An explicit judgment layer on top of currency: after bringing the ledgers current, judge the four-role docs and the scope's output style against global CLAUDE.md and report a verdict (準拠 / N violations with locations). Currency fixes the mechanical; this makes the judgment explicit in the return so a lapsed convention is surfaced, not silently carried. Fix the mechanically-certain, surface the judgment calls (confidence gate).

### Four-role structural conformance (decisions / STATUS / TODO)
Check each against the global-CLAUDE.md role definitions:
- TODO: no completed item left Active (belongs in decisions); every Deferred item names a concrete unblock trigger (a trigger-less Deferred is either Active or a won't-do, not Deferred); no rationale hoarded (multi-line why belongs in decisions, one line per item here); no won't-do index kept in TODO (won't-do lives in decisions only; grep decisions to recall rejected items); two states only, Active ranked P0-P2 and Deferred.
- STATUS: not older than the latest decision; short snapshot (current state, not history); rewritten for the session.
- decisions: append-only. If the scope's diff rewrote or deleted a past decisions entry (check the C0 diff / git history against the decisions file), that is a violation to surface and revert; corrections are appended, never in-place. On the unit form three more violations are checkable: an append to a frozen prose entry, a relation nested inside a unit rather than standing as its own record, and a required field left blank rather than carrying `UNKNOWN`.
- Cross-role: no STATUS↔TODO contradiction; rationale sits in decisions, not TODO; state (Active/Deferred) is orthogonal to priority.

### Output-style conformance (AI-writing tells)
Applies to the scope's AI-authored surface: the scope's commit messages and the docs created or changed in the scope (the four-role docs are always in scope, since STATUS/TODO get rewritten each run). Not a full-repo historical sweep of owner-typed prose.
- Apply the canonical detector table in reference/detectors.md (open it): bold-emphasis, em-dash, history-voice, hedging, show-dont-tell, and the commit-tells check. Each row carries its pattern, scope, and fix-mode; the self-referential-FP and anti-bloat rules live there too. Run each grep yourself over the in-scope files rather than restating the patterns here.

### Fix vs report (confidence gate)
- doc-sync fixes directly: currency (completed TODO → decisions, STATUS rewrite) and unambiguous style in docs the pass itself authors (strip `**`; never emit an em-dash).
- Surface for the owner (do not auto-rewrite owner-authored text): em-dash replacement in existing prose (the right substitution is context-dependent: `-`, `:`, a new bullet, or `──`), and the judgment calls (is this rationale-hoarding, is this Deferred trigger concrete). Report location and the suggested fix.
- Recorded divergence: before surfacing an owner-authored style or governance finding (em-dash in existing prose, `**` in an owner ledger, a deliberately loose Deferred trigger), consult the repo's divergence record; a divergence recorded there (naming the global-CLAUDE.md section it diverges from, dated, with rationale) is never re-flagged, only new or unrecorded conflicts surface. The record is append-only and lives in the decisions layer: a `decisions/divergences.md` topic file on the prose ledger, or an ordinary unit whose `choice` states the divergence on the unit form. Never in a forward-voice reference doc. This is the same suppress-individually shape leak-check uses (`leak-ok`, denylist): the pattern is never loosened, the settled case is recorded once.
- Cite-or-don't-raise: every surfaced finding carries file:line plus the specific global-CLAUDE.md section it violates, or it is not raised.
- Produce the verdict by applying the canonical detector table (reference/detectors.md) plus skill-shape's forward-voice gate (no dates, no history, no changelog, no emphasis) to every instruction doc in scope. Do not improvise a narrower grep from memory: the gist drops detectors the reference holds. Docs the pass itself authored during this run are in scope, and "my own edits complied" is the least trustworthy assumption (same-process bias): audit them against the detectors explicitly rather than waving them through.
- The run's return carries a 準拠判定 line: `準拠` or `N件違反` with file:line and whether each was fixed or surfaced.

## How
- Author in the owner's voice, concise. For a STATUS or TODO rewrite of existing content, propose and show the diff, and let the owner edit. A decisions append is safe to write directly (append-only, additive).
- Truth comes from executed/entrypoint-reachable code and the scope's diff, not from what an old doc asserts. When code and the latest decision disagree, that conflict is itself a finding: surface it, do not auto-resolve.

## Boundary
- Memory-layer content (CLAUDE.md, orientation map) is claude-md's pass. Code, file, and git-metadata residue is supersession's. This pass owns only the four-role ledger currency and the grill fold.
