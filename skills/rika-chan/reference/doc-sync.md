# doc-sync pass (ledger currency)

Loaded by rika-chan for the doc-sync pass, on the shared git scope from step 0. Bring the repo's four-role ledgers and its `_dev/plan/` docs to current: author what the scope's work changed into STATUS / TODO / decisions. The inverse of supersession: supersession removes doc residue that points at a dead world, doc-sync writes the current world into the docs. Runs before the cleanup passes so the ledgers are current when the residue sweep reads them. Enacts the four-role governance defined in global CLAUDE.md, plus the optional must-read-minimum state layer where the repo has adopted it; it does not redefine those roles.

## Scope
- Input is the step-0 understanding: the C0 diff and recent commits (what work happened), plus the repo's four-role docs and any `_dev/plan/` docs.
- Self-skip when the scope carries no material work and the ledgers already read current. Zero change is a valid result; say so.

## The four roles (author to current)
- STATUS: rewrite to a current snapshot, short. What is true now, not how it got there. A STATUS older than the latest decision is the signal it needs rewriting.
- TODO: future queue only. Move completed items out to decisions (do not leave them checked-off). Re-rank Active P0-P2. Every Deferred item names its concrete unblock trigger; a Deferred item with no trigger is surfaced as a governance smell, not kept. Delete done lines; rationale lives in decisions, never here.
- decisions: append-only. Append any material judgment made in the scope that is not yet recorded (the dated why, and what happened). Record only a judgment reached, never a speculative or draft entry; an unsettled question stays in the design doc, not the ledger. Never rewrite or delete a past entry; a wrong past entry is corrected by a new appended entry.
- decisions, which form: read it off the repo, never assume it. A repo whose ledger carries a freeze pointer (a README naming a unit path) is on the per-unit form; every other repo is on the prose ledger. On the prose ledger, route a topic-split entry to its topic file, defaulting to the cross-cutting bucket when unsure. On the unit form, appending to a frozen prose entry is forbidden: write one unit file per judgment with the fixed field list, and each relation as its own record, never nested in the unit. `unknown-then` and `retrigger` carry the projection to the failure catalogue, so an honest `UNKNOWN` is required where a value cannot be stated and a guess is worse than the gap. Field list, id shape, relation types, and the adopt path: `harness/global/reference/doc-governance-detail.md`.
- archive: untouched (frozen history).
- Must-read-minimum state layer, adoption read off the repo, never assumed: the repo's entry doc (CLAUDE.md / AGENTS.md) startup section names always-read state files (knowledge = durable domain facts, rulings = the owner's standing will) and possibly a write gate. Boundary: will goes to rulings, facts to knowledge, why and choices to decisions; there is no narrative role. These files are current-state, not ledgers: merge or overwrite the topic line, never append a dated entry; every bullet keeps a provenance pointer into decisions; hard line caps apply. A PreToolUse gate may refuse a non-conforming write; the refusal message names the rule, so comply with it rather than rerouting the content elsewhere. Detail: `harness/global/reference/doc-governance-detail.md`.

## Staleness signatures (what to catch)
- STATUS older than the latest decision. Generate this candidate mechanically before the pass writes anything (the pass rewrites STATUS/TODO and resets their timestamps, so read it first): `git log -1 --format=%cI -- <docs>/STATUS.md` against the same on the decisions file(s); STATUS older is a flag. Also `git rev-list --count <STATUS's last commit>..HEAD -- <scope>` > 0 surfaces landed work the snapshot predates, with the count as the staleness weight. Git timestamps, not an embedded doc date. The count is a candidate; read the intervening `git log <since>..HEAD` to judge whether the drift is material. A gitignored ledger (a skill's `_dev/` STATUS, say) has no git history, so the oracle returns empty there: that is silence, not freshness, and the check falls back to reading STATUS against the latest decision directly.
- A completed item still sitting in TODO Active.
- A decision reversed by a later one whose TODO or STATUS still asserts the old state.
- A reverse orphan: a recent decision that asserts a change with no TODO/plan item cut and no enacting code, or a plan phase with no TODO fragment. Grep TODO/plan/code for each recent decision's enactment; report both directions, auto-fix neither. This is the miss where a decided phase freezes because its queue item was never cut.
- On a repo with the state layer: a durable fact or standing ruling that landed in decisions during the scope with no line merged into knowledge/rulings (an unpromoted finding), and its inverse, a dated diary entry accreting inside a state file (the layer's unit is the topic, not the date).

## Compliance verdict (global CLAUDE.md 準拠判定)
An explicit judgment layer on top of currency: after bringing the ledgers current, judge the four-role docs and the scope's output style against global CLAUDE.md and report a verdict (準拠 / N violations with locations). Currency fixes the mechanical; this makes the judgment explicit in the return so a lapsed convention is surfaced, not silently carried. Fix the mechanically-certain, surface the judgment calls (confidence gate).

### Four-role structural conformance (decisions / STATUS / TODO)
Check each against the global-CLAUDE.md role definitions:
- TODO: no completed item left Active (belongs in decisions); every Deferred item names a concrete unblock trigger (a trigger-less Deferred is either Active or a won't-do, not Deferred); no rationale hoarded (multi-line why belongs in decisions, one line per item here); no won't-do index kept in TODO (won't-do lives in decisions only; grep decisions to recall rejected items); two states only, Active ranked P0-P2 and Deferred.
- STATUS: not older than the latest decision; short snapshot (current state, not history); rewritten for the session.
- decisions: append-only. If the scope's diff rewrote or deleted a past decisions entry (check the C0 diff / git history against the decisions file), that is a violation to surface and revert; corrections are appended, never in-place. On the unit form three more violations are checkable: an append to a frozen prose entry, a relation nested inside a unit rather than standing as its own record, and a required field left blank rather than carrying `UNKNOWN`.
- Cross-role: no STATUS↔TODO contradiction; rationale sits in decisions, not TODO; state (Active/Deferred) is orthogonal to priority.
- State layer (adopting repos only): the always-read files are not violations of the four-role structure, so do not flag their existence; do flag a pointerless bullet, a file over its stated cap, a dated entry appended instead of a merged line, and an owner ruling whose current form sits only in decisions instead of rulings.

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
- Memory-layer content (CLAUDE.md, orientation map) is claude-md's pass. Code, file, and git-metadata residue is supersession's. This pass owns only the four-role ledger currency.

## Unobserved (the pass's 未観測 count)
Report a count with its breakdown, zero included. What it counts here:
- A ledger whose staleness oracle returned empty rather than fresh: a gitignored `_dev/` STATUS has no git history, and the silence above is not a reading. One per ledger read that way.
- Material work in the scope that could not be routed into a role, because the repo's ledger form could not be read off it or no ledger holds that role.
- A reverse orphan whose enactment could not be settled in either direction: neither an enacting change nor its absence was established.
A finding that was surfaced rather than fixed is not unobserved: it was seen and routed. Unobserved is what the pass tried to look at and could not.
